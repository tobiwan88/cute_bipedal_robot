#include "boot_bench.hpp"

#include "bny_controller.hpp"
#include "bny_face.hpp"
#include "bny_policy_pie.h"
#include "bny_policy_reference.h"
#include "bny_timing.hpp"
#include "esp_cpu.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "sdkconfig.h"
#include "task_util.hpp"
#include "weights.hpp"
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <memory>

constexpr const char* kTag = "bench";

namespace bnyfw {
namespace {

constexpr int kIters = 300;
constexpr int kWarm = 20;
constexpr size_t kObsCount = bny::cfg::kBaseObservationCount;
constexpr size_t kActCount = bny::cfg::kActionCount;

template <typename T> using CapsPtr = std::unique_ptr<T[], decltype([](T* ptr) { heap_caps_free(ptr); })>;

#ifdef CONFIG_PM_ENABLE
constexpr uint32_t kFixedCpuMHz = 0;
#else
constexpr uint32_t kFixedCpuMHz = CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ;
#endif

// The bench task outranks IDLE on its core; yielding between measurements keeps the idle watchdog fed.
void let_idle_run() {
    vTaskDelay(pdMS_TO_TICKS(20));
}

struct Timer {
    int64_t start_us = esp_timer_get_time();
    esp_cpu_cycle_count_t start_cycles = esp_cpu_get_cycle_count();

    void log(const char* what, int iterations, double sink) const {
        const auto cycles = bny::elapsed_cycles(start_cycles, esp_cpu_get_cycle_count());
        const int64_t us = esp_timer_get_time() - start_us;
        if (!bny::cycle_count_fits(us, kFixedCpuMHz)) {
            ESP_LOGW(kTag, "%s: %.1f us/call, cycle count unavailable", what, (double)us / iterations);
            return;
        }
        ESP_LOGI(kTag,
                 "%s: %.1f us/call, %llu cycles/call (sink %.4f)",
                 what,
                 (double)us / iterations,
                 (unsigned long long)(cycles / (uint64_t)iterations),
                 sink);
    }
};

// Times kIters calls of step(obs, q_target); q_targets land in out (kIters x kActCount) when given.
template <typename Step> bool time_runner(const char* what, const float* obs_seq, float* out, Step step) {
    std::array<float, kActCount> q_target{};
    float sink = 0.0f; // keeps every step from being optimized away
    for (int i = 0; i < kWarm; ++i)
        if (!step(obs_seq + (size_t)i * kObsCount, q_target.data())) return false;
    const Timer timer;
    for (int i = 0; i < kIters; ++i) {
        if (!step(obs_seq + (size_t)i * kObsCount, q_target.data())) return false;
        sink += q_target[0];
        std::copy(q_target.begin(), q_target.end(), out + (size_t)i * kActCount);
    }
    timer.log(what, kIters, sink);
    let_idle_run();
    return true;
}

void bench_policy(const bny_policy_i8_t& net, const float* q0, const float* obs_seq) {
    CapsPtr<float> out_i8(static_cast<float*>(heap_caps_malloc(sizeof(float) * kIters * kActCount, MALLOC_CAP_SPIRAM)));
    CapsPtr<float> out_pie(
        static_cast<float*>(heap_caps_malloc(sizeof(float) * kIters * kActCount, MALLOC_CAP_SPIRAM)));
    if (!out_i8 || !out_pie) {
        ESP_LOGE(kTag, "alloc failed");
        return;
    }
    static bny_policy_pie_ctx_t pie;
    bny_ctrl_state_t ctrl_i8, ctrl_pie;
    bny_ctrl_init(&ctrl_i8, bny::cfg::kDefaultHistoryLength, &bny::cfg::kActionMap, obs_seq);
    bny_ctrl_init(&ctrl_pie, bny::cfg::kDefaultHistoryLength, &bny::cfg::kActionMap, obs_seq);
    const bool scalar_ok = time_runner("policy i8", obs_seq, out_i8.get(), [&](const float* obs, float* q_target) {
        return bny_policy_step_i8(&net, &ctrl_i8, obs, q0, q_target);
    });
    const bool pie_ok = time_runner("policy pie", obs_seq, out_pie.get(), [&](const float* obs, float* q_target) {
        return bny_policy_step_pie(&net, &pie, &ctrl_pie, obs, q0, q_target);
    });
    if (!scalar_ok || !pie_ok) {
        ESP_LOGE(kTag, "policy benchmark rejected the model");
        return;
    }
    float max_diff = 0.0f;
    for (size_t i = 0; i < (size_t)kIters * kActCount; ++i)
        max_diff = std::max(max_diff, std::abs(out_pie[i] - out_i8[i]));
    ESP_LOGI(kTag, "pie vs i8: max |dq| = %.4f rad over %d steps", (double)max_diff, kIters);

    alignas(16) static int8_t activations[BNY_MAX_STRIDE];
    for (unsigned i = 0; i < BNY_MAX_STRIDE; ++i)
        activations[i] = (int8_t)(i * 37);
    for (uint8_t layer = 0; layer < net.num_layers; ++layer) {
        const bny_layer_i8_t& l = net.layers[layer];
        const uint32_t n = l.stride ? l.stride : l.in_dim;
        constexpr int kDotIters = 20000;
        int64_t sink = 0;
        const Timer timer;
        for (int i = 0; i < kDotIters; ++i)
            sink += bny_policy_pie_dot_s8(activations, l.w + (size_t)(i % l.out_dim) * n, n) >> 8;
        timer.log(layer == 0 ? "pie dot, layer 0" : "pie dot, later layer", kDotIters, (double)sink);
        let_idle_run();
    }
}

void bench_controller(const bny_policy_i8_t& net, const bny::JointAngles& pose) {
    bny::Controller controller(&net, pose);
    const bny::EstSnapshot level{.initialized = true, .sampled_at = bny::Milliseconds{}};
    bny::Cmd walk;
    walk.mode = bny::Mode::Walk;
    walk.forward_speed = bny::MillimetresPerSecond{200};
    float sink = 0.0f;
    const Timer timer;
    for (int i = 0; i < kIters; ++i) {
        const auto result = controller.tick(level, {walk, {}, true}, bny::Seconds{1.0f / bny::cfg::kPolicyHz});
        if (!result.policy_ran) {
            ESP_LOGE(kTag, "controller benchmark rejected the model");
            return;
        }
        sink += result.q_target[0].value;
    }
    timer.log("controller tick", kIters, sink);
    let_idle_run();
}

void bench_face() {
    CapsPtr<uint16_t> fb(static_cast<uint16_t*>(
        heap_caps_malloc((size_t)bny::kFaceW * bny::kFaceH * 2, MALLOC_CAP_SPIRAM | MALLOC_CAP_DMA)));
    if (!fb) return;
    const std::array<std::pair<bny::Expr, const char*>, 6> faces{{{bny::Expr::Idle, "face idle"},
                                                                  {bny::Expr::Happy, "face happy"},
                                                                  {bny::Expr::Sleep, "face sleep"},
                                                                  {bny::Expr::Focus, "face focus"},
                                                                  {bny::Expr::Error, "face error"},
                                                                  {bny::Expr::LowBatt, "face lowbatt"}}};
    for (const auto& [expr, name] : faces) {
        bny::FaceParams params;
        params.expr = expr;
        constexpr int kFaceIters = 100;
        uint64_t sink = 0;
        const Timer timer;
        for (int i = 0; i < kFaceIters; ++i) {
            bny::render_face({fb.get(), (size_t)bny::kFaceW * bny::kFaceH}, bny::kFaceW, bny::kFaceH, params);
            sink += fb[i * 977 % (bny::kFaceW * bny::kFaceH)];
        }
        timer.log(name, kFaceIters, (double)sink);
        let_idle_run();
    }
}

#ifdef CONFIG_FREERTOS_GENERATE_RUN_TIME_STATS
// Per-task CPU share over a 20 s steady-state window. Tasks are bucketed into cores by name (SMP TaskStatus_t has
// no core id); per-core busy time comes from the IDLE tasks.
void bench_cpu_load() {
    constexpr int kWindowMs = 20000;
    const UBaseType_t n = uxTaskGetNumberOfTasks();
    CapsPtr<TaskStatus_t> before(
        static_cast<TaskStatus_t*>(heap_caps_malloc(n * sizeof(TaskStatus_t), MALLOC_CAP_INTERNAL)));
    CapsPtr<TaskStatus_t> after(
        static_cast<TaskStatus_t*>(heap_caps_malloc(n * sizeof(TaskStatus_t), MALLOC_CAP_INTERNAL)));
    if (!before || !after) return;
    uint32_t total = 0;
    uxTaskGetSystemState(before.get(), n, &total);
    const int64_t start_us = esp_timer_get_time();
    vTaskDelay(pdMS_TO_TICKS(kWindowMs));
    uxTaskGetSystemState(after.get(), n, &total);
    const double window_us = (double)(esp_timer_get_time() - start_us);
    double idle_us[2] = {0.0, 0.0};
    for (UBaseType_t i = 0; i < n; ++i) {
        double delta = 0.0;
        for (UBaseType_t j = 0; j < n; ++j)
            if (before[j].xHandle == after[i].xHandle)
                delta = (double)(uint32_t)(after[i].ulRunTimeCounter - before[j].ulRunTimeCounter);
        const char* name = after[i].pcTaskName;
        if (strncmp(name, "IDLE", 4) == 0 && (name[4] == '0' || name[4] == '1')) idle_us[name[4] - '0'] = delta;
        if (100.0 * delta / window_us >= 0.05) ESP_LOGI(kTag, "cpu %s %.2f%%", name, 100.0 * delta / window_us);
    }
    for (int core = 0; core < 2; ++core)
        ESP_LOGI(kTag, "cpu core%d busy %.2f%%", core, 100.0 - 100.0 * idle_us[core] / window_us);
}
#endif

class BenchTask {
   public:
    void run() {
        if (const bny_policy_i8_t* net = bny_weights_i8()) {
            CapsPtr<float> obs_seq(
                static_cast<float*>(heap_caps_malloc(sizeof(float) * kIters * kObsCount, MALLOC_CAP_SPIRAM)));
            if (obs_seq) {
                uint32_t rng = 42; // deterministic pseudo-random observations in [-0.8, 0.8]
                for (size_t i = 0; i < (size_t)kIters * kObsCount; ++i) {
                    rng = rng * 1664525u + 1013904223u;
                    obs_seq[i] = ((float)(rng >> 8) / 16777216.0f * 2.0f - 1.0f) * 0.8f;
                }
                bench_policy(*net, bny_weights_q0(), obs_seq.get());
            }
            bench_controller(*net, bny::cfg::kNeutralPose);
        } else {
            ESP_LOGW(kTag, "no generated weights, policy rows skipped");
        }
        bench_face();
#ifdef CONFIG_FREERTOS_GENERATE_RUN_TIME_STATS
        bench_cpu_load();
#endif
        ESP_LOGI(kTag, "done");
        vTaskDelete(nullptr);
    }
};

BenchTask g_bench;

} // namespace

void boot_bench_start() {
    if (!detail::start_pinned_task(
            "bench", &detail::task_trampoline<BenchTask>, &g_bench, 16384, 6, bny_pins::kCoreControl))
        ESP_LOGE(kTag, "task create failed");
}

} // namespace bnyfw
