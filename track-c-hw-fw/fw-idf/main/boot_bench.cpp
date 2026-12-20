#include "boot_bench.hpp"

#include "bny_controller.hpp"
#include "bny_face.hpp"
#include "bny_policy_pie.hpp"
#include "bny_policy_reference.hpp"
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
#include <span>

constexpr const char* kTag = "bench";

namespace bnyfw {
namespace {

constexpr int kIters = 300;
constexpr int kWarm = 20;
constexpr std::size_t kObsCount = bny::cfg::kBaseObservationCount;
constexpr std::size_t kActCount = bny::cfg::kActionCount;

template <typename T> using CapsPtr = std::unique_ptr<T[], decltype([](T* ptr) { heap_caps_free(ptr); })>;

#ifdef CONFIG_PM_ENABLE
constexpr std::uint32_t kFixedCpuMHz = 0;
#else
constexpr std::uint32_t kFixedCpuMHz = CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ;
#endif

// The bench task outranks IDLE on its core; yielding between measurements keeps the idle watchdog fed.
void let_idle_run() {
    vTaskDelay(pdMS_TO_TICKS(20));
}

struct Timer {
    std::int64_t start_us = esp_timer_get_time();
    esp_cpu_cycle_count_t start_cycles = esp_cpu_get_cycle_count();

    void log(const char* what, int iterations, double sink) const {
        const auto cycles = bny::elapsed_cycles(start_cycles, esp_cpu_get_cycle_count());
        const std::int64_t us = esp_timer_get_time() - start_us;
        if (!bny::cycle_count_fits(us, kFixedCpuMHz)) {
            ESP_LOGW(kTag, "%s: %.1f us/call, cycle count unavailable", what, static_cast<double>(us) / iterations);
            return;
        }
        ESP_LOGI(kTag,
                 "%s: %.1f us/call, %llu cycles/call (sink %.4f)",
                 what,
                 static_cast<double>(us) / iterations,
                 static_cast<unsigned long long>(cycles / static_cast<std::uint64_t>(iterations)),
                 sink);
    }
};

// Times kIters calls of step(observation); the q_targets land in out (kIters entries).
template <typename Step>
bool time_runner(const char* what,
                 std::span<const bny::PolicyObservation> observations,
                 std::span<bny::PolicyJointRadians> out,
                 Step step) {
    float sink = 0.0f; // keeps every step from being optimized away
    for (int i = 0; i < kWarm; ++i)
        if (!step(observations[i])) return false;
    const Timer timer;
    for (int i = 0; i < kIters; ++i) {
        const auto target = step(observations[i]);
        if (!target) return false;
        sink += (*target)[0];
        out[i] = *target;
    }
    timer.log(what, kIters, sink);
    let_idle_run();
    return true;
}

void bench_policy(const bny::PolicyNetwork& net,
                  const bny::PolicyJointRadians& q0,
                  std::span<const bny::PolicyObservation> observations) {
    CapsPtr<bny::PolicyJointRadians> out_reference(static_cast<bny::PolicyJointRadians*>(
        heap_caps_malloc(sizeof(bny::PolicyJointRadians) * kIters, MALLOC_CAP_SPIRAM)));
    CapsPtr<bny::PolicyJointRadians> out_pie(static_cast<bny::PolicyJointRadians*>(
        heap_caps_malloc(sizeof(bny::PolicyJointRadians) * kIters, MALLOC_CAP_SPIRAM)));
    if (!out_reference || !out_pie) {
        ESP_LOGE(kTag, "alloc failed");
        return;
    }
    static bny::PieEvaluator pie;
    bny::PolicyState state_reference(bny::cfg::kDefaultHistoryLength, bny::cfg::kActionMap, observations[0]);
    bny::PolicyState state_pie(bny::cfg::kDefaultHistoryLength, bny::cfg::kActionMap, observations[0]);
    const bool reference_ok = time_runner(
        "policy i8", observations, {out_reference.get(), kIters}, [&](const bny::PolicyObservation& observation) {
            return bny::reference_step(net, state_reference, observation, q0);
        });
    const bool pie_ok = time_runner(
        "policy pie", observations, {out_pie.get(), kIters}, [&](const bny::PolicyObservation& observation) {
            return pie.step(net, state_pie, observation, q0);
        });
    if (!reference_ok || !pie_ok) {
        ESP_LOGE(kTag, "policy benchmark rejected the model");
        return;
    }
    float max_diff = 0.0f;
    for (int i = 0; i < kIters; ++i)
        for (std::size_t joint = 0; joint < kActCount; ++joint)
            max_diff = std::max(max_diff, std::abs(out_pie[i][joint] - out_reference[i][joint]));
    ESP_LOGI(kTag, "pie vs i8: max |dq| = %.4f rad over %d steps", static_cast<double>(max_diff), kIters);

    alignas(16) static std::array<std::int8_t, bny::kMaxStride> activations;
    for (std::size_t i = 0; i < activations.size(); ++i)
        activations[i] = static_cast<std::int8_t>(i * 37);
    for (std::uint8_t layer = 0; layer < net.num_layers; ++layer) {
        const bny::PolicyLayer& l = net.layers[layer];
        const auto n = static_cast<std::uint32_t>(l.row_pitch());
        constexpr int kDotIters = 20000;
        std::int64_t sink = 0;
        const Timer timer;
        for (int i = 0; i < kDotIters; ++i)
            sink += bny::dot_s8(activations, l.weights.subspan(static_cast<std::size_t>(i % l.out_dim) * n, n)) >> 8;
        timer.log(layer == 0 ? "pie dot, layer 0" : "pie dot, later layer", kDotIters, static_cast<double>(sink));
        let_idle_run();
    }
}

void bench_controller(const bny::PolicyNetwork& net, const bny::JointAngles& pose) {
    bny::Controller controller(net, pose);
    const bny::EstimateSnapshot level{.initialized = true, .sampled_at = bny::Milliseconds{}};
    bny::Command walk;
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
    CapsPtr<std::uint16_t> fb(static_cast<std::uint16_t*>(
        heap_caps_malloc(static_cast<std::size_t>(bny::kFaceW) * bny::kFaceH * 2, MALLOC_CAP_SPIRAM | MALLOC_CAP_DMA)));
    if (!fb) return;
    const std::array<std::pair<bny::Expression, const char*>, 6> faces{{{bny::Expression::Idle, "face idle"},
                                                                        {bny::Expression::Happy, "face happy"},
                                                                        {bny::Expression::Sleep, "face sleep"},
                                                                        {bny::Expression::Focus, "face focus"},
                                                                        {bny::Expression::Error, "face error"},
                                                                        {bny::Expression::LowBatt, "face lowbatt"}}};
    for (const auto& [expr, name] : faces) {
        bny::FaceParams params;
        params.expr = expr;
        constexpr int kFaceIters = 100;
        std::uint64_t sink = 0;
        const Timer timer;
        for (int i = 0; i < kFaceIters; ++i) {
            bny::render_face(
                {fb.get(), static_cast<std::size_t>(bny::kFaceW) * bny::kFaceH}, bny::kFaceW, bny::kFaceH, params);
            sink += fb[i * 977 % (bny::kFaceW * bny::kFaceH)];
        }
        timer.log(name, kFaceIters, static_cast<double>(sink));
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
    std::uint32_t total = 0;
    uxTaskGetSystemState(before.get(), n, &total);
    const std::int64_t start_us = esp_timer_get_time();
    vTaskDelay(pdMS_TO_TICKS(kWindowMs));
    uxTaskGetSystemState(after.get(), n, &total);
    const double window_us = static_cast<double>(esp_timer_get_time() - start_us);
    double idle_us[2] = {0.0, 0.0};
    for (UBaseType_t i = 0; i < n; ++i) {
        double delta = 0.0;
        for (UBaseType_t j = 0; j < n; ++j)
            if (before[j].xHandle == after[i].xHandle)
                delta = static_cast<double>(
                    static_cast<std::uint32_t>(after[i].ulRunTimeCounter - before[j].ulRunTimeCounter));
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
        if (const auto net = policy_network()) {
            using Observations = CapsPtr<bny::PolicyObservation>;
            Observations observations(static_cast<bny::PolicyObservation*>(
                heap_caps_malloc(sizeof(bny::PolicyObservation) * kIters, MALLOC_CAP_SPIRAM)));
            if (observations) {
                std::uint32_t rng = 42; // deterministic pseudo-random observations in [-0.8, 0.8]
                for (int i = 0; i < kIters; ++i)
                    for (float& value : observations[i]) {
                        rng = rng * 1664525u + 1013904223u;
                        value = (static_cast<float>(rng >> 8) / 16777216.0f * 2.0f - 1.0f) * 0.8f;
                    }
                bench_policy(
                    *net, neutral_pose_radians().value_or(bny::PolicyJointRadians{}), {observations.get(), kIters});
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
    if (!detail::start_task(tasks::kBench, g_bench)) ESP_LOGE(kTag, "task create failed");
}

} // namespace bnyfw
