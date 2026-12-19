#include "bench_task.hpp"

#include "bny_bench.hpp"
#include "bny_estimator.hpp"
#include "bny_face.hpp"
#include "bny_face_assets_gen.hpp"
#include "bny_log.hpp"
#include "bny_obs.hpp"
#include "bny_policy_iface.hpp"
#include "bny_weights.hpp"
#include "esp_cpu.h"
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "sdkconfig.h"
#include "task_util.hpp"
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <math.h>
#include <memory>

static const char* TAG = "bench"; // log module tag

namespace bnyfw {
namespace {

// Boot-time PSRAM/internal buffers with RAII free (the bench is one-shot:
// anything not freed here is lost for the rest of the boot).
template <typename T> using CapsPtr = std::unique_ptr<T[], decltype([](T* ptr) { heap_caps_free(ptr); })>;
using CapsObjPtr = std::unique_ptr<void, decltype([](void* ptr) { heap_caps_free(ptr); })>;

} // namespace

void BenchTask::start() {
    // Boot one-shot: pin to the control core at prio 6 so core0 BLE/face/INA work
    // cannot preempt the timed loops (R2's core0/prio3 placement inflated the
    // TFLM row to 1493 us/call from preemption, target-verified). Prio 6 also
    // sits above the 50 Hz control task (prio 5), so the bench is not waited on;
    // it self-deletes after one pass and nothing depends on its timing.
    if (!detail::start_pinned_task(
            "bench", &detail::task_trampoline<BenchTask>, this, 16384, 6, bny_pins::kCoreControl))
        BNY_LOGE(TAG, "task create failed");
}

void BenchTask::run() {
    run_once(); // locals (RAII buffers) destruct here, before the self-delete below
    vTaskDelete(nullptr);
}

// Policy bench (D66/O37, R3): C INT8 runner vs PIE INT8 vs TFLite Micro on the real S31, compute-only.
// Backend blocks run when the corresponding bny_weights accessor is non-null
// (generated header present at build time); log format unchanged from main/.
void BenchTask::run_once() {
    constexpr int kIters = 300;
    constexpr int kWarm = 20;
    constexpr size_t kArenaBytes = 64 * 1024;
    CapsPtr<float> obs_seq(static_cast<float*>(
        heap_caps_malloc(sizeof(float) * kIters * bny::cfg::kBaseObservationCount, MALLOC_CAP_SPIRAM)));
    CapsPtr<float> out_i8(
        static_cast<float*>(heap_caps_malloc(sizeof(float) * kIters * bny::cfg::kActionCount, MALLOC_CAP_SPIRAM)));
    if (!obs_seq || !out_i8) {
        BNY_LOGE(TAG, "alloc failed");
        return;
    }
    uint32_t rng = 42;
    for (int i = 0; i < kIters * bny::cfg::kBaseObservationCount;
         ++i) { // deterministic pseudo-random obs, both backends see it
        rng = rng * 1664525u + 1013904223u;
        obs_seq[(size_t)i] = ((float)(rng >> 8) / 16777216.0f * 2.0f - 1.0f) * 0.8f;
    }
    const bny_policy_i8_t* net = bny_weights_i8();
    const float* gen_q0 = bny_weights_q0();
    static constexpr std::array<float, bny::cfg::kActionCount> q0_zero{};
    const float* q0 = gen_q0 ? gen_q0 : q0_zero.data();
    auto run_timed = [&](bny::Policy& p, float* store, uint64_t& cycles_out, float& sink_out) -> long long {
        std::array<float, bny::cfg::kActionCount> qt{};
        float sink = 0.0f; // anti-elision: forces every step to actually compute
        int ok = 0;
        for (int i = 0; i < kWarm; ++i)
            (void)p.step(std::span<const float, bny::cfg::kBaseObservationCount>(
                             obs_seq.get() + (size_t)(i % kIters) * bny::cfg::kBaseObservationCount,
                             bny::cfg::kBaseObservationCount),
                         std::span<const float, bny::cfg::kActionCount>(q0, bny::cfg::kActionCount),
                         qt);
        const long long t0 = esp_timer_get_time();
        const uint64_t c0 = esp_cpu_get_cycle_count();
        for (int i = 0; i < kIters; ++i) {
            if (p.step(
                    std::span<const float, bny::cfg::kBaseObservationCount>(
                        obs_seq.get() + (size_t)i * bny::cfg::kBaseObservationCount, bny::cfg::kBaseObservationCount),
                    std::span<const float, bny::cfg::kActionCount>(q0, bny::cfg::kActionCount),
                    qt)) {
                ++ok;
                sink += qt[0];
                if (store) {
                    for (int j = 0; j < bny::cfg::kActionCount; ++j)
                        store[(size_t)i * bny::cfg::kActionCount + (size_t)j] = qt[(size_t)j];
                }
            }
        }
        cycles_out = esp_cpu_get_cycle_count() - c0;
        sink_out = sink;
        BNY_LOGI(TAG, "bench run: ok=%d/%d sink=%.4f", ok, kIters, (double)sink);
        return esp_timer_get_time() - t0;
    };
    bool i8_ran = false;
    if (net) {
        static bny::I8Ctx ictx;
        bny::Policy ip;
        if (bny::make_i8_policy(ip, ictx, net, 3, obs_seq.get())) {
            i8_ran = true;
            uint64_t cyc = 0;
            float sink = 0.0f;
            const long long us = run_timed(ip, out_i8.get(), cyc, sink);
            BNY_LOGI(TAG,
                     "bench i8: %lld us/call, %llu cycles/call (sink %.4f, scratch %u B)",
                     us / kIters,
                     (unsigned long long)(cyc / (uint64_t)kIters),
                     (double)sink,
                     ip.scratch_bytes);
        } else {
            BNY_LOGE(TAG, "bench i8: make failed");
            std::fill_n(out_i8.get(), (size_t)kIters * bny::cfg::kActionCount, 0.0f);
        }
    }
    if (net) {
        static bny::PieCtx pctx;
        bny::Policy pp;
        CapsPtr<float> out_p(
            static_cast<float*>(heap_caps_malloc(sizeof(float) * kIters * bny::cfg::kActionCount, MALLOC_CAP_SPIRAM)));
        if (out_p && bny::make_i8_pie_policy(pp, pctx, net, 3, obs_seq.get())) {
            uint64_t cyc = 0;
            float sink = 0.0f;
            const long long us = run_timed(pp, out_p.get(), cyc, sink);
            BNY_LOGI(TAG,
                     "bench i8-pie: %lld us/call, %llu cycles/call (sink %.4f, scratch %u B)",
                     us / kIters,
                     (unsigned long long)(cyc / (uint64_t)kIters),
                     (double)sink,
                     pp.scratch_bytes);
            if (i8_ran) {
                float md = 0.0f;
                for (int i = 0; i < kIters * 10; ++i) {
                    const float d = out_p[i] > out_i8[i] ? out_p[i] - out_i8[i] : out_i8[i] - out_p[i];
                    if (d > md) md = d;
                }
                BNY_LOGI(
                    TAG, "bench parity pie-vs-i8: max |q_pie - q_i8| = %.4f rad over %d steps", (double)md, kIters);
            }
        } else {
            BNY_LOGE(TAG, "bench i8-pie: make failed (out=%p)", (void*)out_p.get());
        }
    }
    size_t model_len = 0;
    const uint8_t* model = bny_weights_tflm(&model_len);
    if (model) {
        CapsObjPtr ctxs(heap_caps_malloc(bny::tflm_ctx_bytes(), MALLOC_CAP_INTERNAL));
        CapsPtr<uint8_t> arena(static_cast<uint8_t*>(heap_caps_malloc(kArenaBytes, MALLOC_CAP_INTERNAL)));
        bny::Policy tp;
        if (ctxs && arena && model &&
            bny::make_tflm_policy(
                tp, ctxs.get(), bny::tflm_ctx_bytes(), model, model_len, arena.get(), kArenaBytes, 3, obs_seq.get())) {
            CapsPtr<float> out_t(static_cast<float*>(
                heap_caps_malloc(sizeof(float) * kIters * bny::cfg::kActionCount, MALLOC_CAP_SPIRAM)));
            uint64_t cyc = 0;
            float sink = 0.0f;
            const long long us = run_timed(tp, out_t.get(), cyc, sink);
            BNY_LOGI(TAG,
                     "bench tflm: %lld us/call, %llu cycles/call (sink %.4f, arena used %u B, model %u B)",
                     us / kIters,
                     (unsigned long long)(cyc / (uint64_t)kIters),
                     (double)sink,
                     (unsigned)bny::tflm_arena_used_bytes(tp),
                     (unsigned)model_len);
            if (net && out_t) {
                float md = 0.0f;
                for (int i = 0; i < kIters * 10; ++i) {
                    const float d = out_i8[i] > out_t[i] ? out_i8[i] - out_t[i] : out_t[i] - out_i8[i];
                    if (d > md) md = d;
                }
                BNY_LOGI(TAG, "bench parity: max |q_tflm - q_i8| = %.4f rad over %d steps", (double)md, kIters);
            }
            bny::tflm_policy_destroy(tp); // ctx/arena storage is freed by the CapsPtr guards below
        } else {
            BNY_LOGE(TAG, "bench tflm: make failed (ctx=%p arena=%p)", ctxs.get(), (void*)arena.get());
        }
    }
    // Sub-benches: isolate where the PIE eval / face / estimator time goes.
    auto report = [&](const char* what, long long iters, long long t0, uint64_t c0, double sink) {
        const long long us = esp_timer_get_time() - t0;
        const uint64_t cyc = esp_cpu_get_cycle_count() - c0;
        BNY_LOGI(TAG,
                 "bench %s: %.1f us/call, %llu cycles/call (sink %.4f)",
                 what,
                 (double)us / (double)iters,
                 (unsigned long long)(cyc / (uint64_t)iters),
                 sink);
    };
    if (net) {
        alignas(16) static int8_t qbuf[BNY_MAX_WIDTH];
        for (int i = 0; i < BNY_MAX_WIDTH; ++i) {
            rng = rng * 1664525u + 1013904223u;
            qbuf[i] = (int8_t)(uint8_t)(rng >> 8);
        }
        for (uint8_t li = 0; li < net->num_layers; ++li) {
            const int32_t n = net->layers[li].stride ? net->layers[li].stride : net->layers[li].in_dim;
            const uint32_t rows = net->layers[li].out_dim;
            int32_t sink = 0;
            constexpr int kDotIters = 20000;
            const long long t0 = esp_timer_get_time();
            const uint64_t c0 = esp_cpu_get_cycle_count();
            for (int i = 0; i < kDotIters; ++i) {
                const int8_t* wr = net->layers[li].w + (size_t)(i % (int)rows) * (size_t)n;
                sink += bny_policy_pie_dot_s8(qbuf, wr, (uint32_t)n) >> 8;
            }
            // Deferred logging stores format+args by value: the layer name
            // goes through %d instead of a transient %s stack buffer (a
            // pointer into `what` would dangle by drain time).
            {
                const long long us = esp_timer_get_time() - t0;
                const uint64_t cyc = esp_cpu_get_cycle_count() - c0;
                BNY_LOGI(TAG,
                         "pie-dot n=%d: %.1f us/call, %llu cycles/call (sink %.4f)",
                         (int)n,
                         (double)us / (double)kDotIters,
                         (unsigned long long)(cyc / (uint64_t)kDotIters),
                         (double)sink);
            }
        }
        { // diagnostic: layer-0 row read as n=144 (9 B past the row) — isolates the scalar-tail cost of n=135
            int32_t sink = 0;
            constexpr int kPadIters = 20000;
            const long long t0 = esp_timer_get_time();
            const uint64_t c0 = esp_cpu_get_cycle_count();
            for (int i = 0; i < kPadIters; ++i)
                sink += bny_policy_pie_dot_s8(qbuf, net->layers[0].w, 144u) >> 8;
            report("pie-dot n=144(row0)", kPadIters, t0, c0, (double)sink);
        }
        { // diagnostic: n=135 on row 0 only (aligned start) vs cycling rows above
            int32_t sink = 0;
            constexpr int kPadIters = 20000;
            const long long t0 = esp_timer_get_time();
            const uint64_t c0 = esp_cpu_get_cycle_count();
            for (int i = 0; i < kPadIters; ++i)
                sink += bny_policy_pie_dot_s8(qbuf, net->layers[0].w, net->layers[0].in_dim) >> 8;
            report("pie-dot n=135(row0)", kPadIters, t0, c0, (double)sink);
        }
        { // activation mix of one eval: 320 ELU (expm1f on y<0) + 10 tanh
            float sink = 0.0f;
            constexpr int kActIters = 300;
            const long long t0 = esp_timer_get_time();
            const uint64_t c0 = esp_cpu_get_cycle_count();
            for (int i = 0; i < kActIters; ++i) {
                for (int j = 0; j < 320; ++j) {
                    const float y = obs_seq[(i * 320 + j) % (kIters * 45)] * 3.0f;
                    sink += y >= 0.0f ? y : expm1f(y);
                }
                for (int j = 0; j < 10; ++j)
                    sink += tanhf(obs_seq[(i * 10 + j) % (kIters * 45)] * 2.0f);
            }
            report("act elu+tanh(330)", kActIters, t0, c0, (double)sink);
        }
        { // ELU LUT replica (mirrors elu_fast in bny_policy_pie.c), same value mix as above
            static float lut[513];
            for (int i = 0; i <= 512; ++i)
                lut[i] = expm1f(-(float)i / 32.0f);
            float sink = 0.0f;
            constexpr int kActIters = 300;
            const long long t0 = esp_timer_get_time();
            const uint64_t c0 = esp_cpu_get_cycle_count();
            for (int i = 0; i < kActIters; ++i) {
                for (int j = 0; j < 320; ++j) {
                    const float y = obs_seq[(i * 320 + j) % (kIters * 45)] * 3.0f;
                    if (y >= 0.0f) {
                        sink += y;
                    } else if (y <= -16.0f) {
                        sink -= 1.0f;
                    } else {
                        const float x = -y * 32.0f;
                        const int idx = (int)x;
                        const float frac = x - (float)idx;
                        sink += lut[idx] + (lut[idx + 1] - lut[idx]) * frac;
                    }
                }
                for (int j = 0; j < 10; ++j)
                    sink += tanhf(obs_seq[(i * 10 + j) % (kIters * 45)] * 2.0f);
            }
            report("act elu-lut+tanh(330)", kActIters, t0, c0, (double)sink);
        }
        { // quantize replica (mirrors quantize_act_s8 in bny_policy_pie.c), n=128
            static float qx[128];
            static int8_t qq[128];
            for (int i = 0; i < 128; ++i)
                qx[i] = obs_seq[i * 7 % (kIters * 45)] * 2.0f;
            float sink = 0.0f;
            constexpr int kQIters = 2000;
            const long long t0 = esp_timer_get_time();
            const uint64_t c0 = esp_cpu_get_cycle_count();
            for (int it = 0; it < kQIters; ++it) {
                float amax = 0.0f;
                for (int i = 0; i < 128; ++i) {
                    const float v = fabsf(qx[i]);
                    if (v > amax) amax = v;
                }
                const float inv = 127.0f / amax;
                for (int i = 0; i < 128; ++i) {
                    const float v = qx[i] * inv;
                    int32_t qi = (int32_t)(v >= 0.0f ? v + 0.5f : v - 0.5f);
                    qi = qi > 127 ? 127 : (qi < -127 ? -127 : qi);
                    qq[i] = (int8_t)qi;
                }
                sink += (float)qq[it % 128];
            }
            report("quantize n=128", kQIters, t0, c0, (double)sink);
        }
        { // quantize magic-rounding replica (mirrors quantize_act_s8 in bny_policy_pie.c), n=128
            static float qx[128];
            static int8_t qq[128];
            for (int i = 0; i < 128; ++i)
                qx[i] = obs_seq[i * 7 % (kIters * 45)] * 2.0f;
            float sink = 0.0f;
            constexpr int kQIters = 2000;
            const long long t0 = esp_timer_get_time();
            const uint64_t c0 = esp_cpu_get_cycle_count();
            for (int it = 0; it < kQIters; ++it) {
                float amax = 0.0f;
                for (int i = 0; i < 128; ++i) {
                    const float v = fabsf(qx[i]);
                    if (v > amax) amax = v;
                }
                const float inv = 127.0f / amax;
                for (int i = 0; i < 128; ++i) {
                    const float f = qx[i] * inv + 12582912.0f;
                    uint32_t bits;
                    memcpy(&bits, &f, sizeof(bits));
                    qq[i] = (int8_t)((int32_t)(bits & 0x7FFFFFu) - 4194304);
                }
                sink += (float)qq[it % 128];
            }
            report("quantize-magic n=128", kQIters, t0, c0, (double)sink);
        }
    }
    { // face render per expression into a PSRAM fb (as in face_service)
        CapsPtr<uint16_t> fb(static_cast<uint16_t*>(
            heap_caps_malloc((size_t)bny::kFaceW * bny::kFaceH * 2, MALLOC_CAP_SPIRAM | MALLOC_CAP_DMA)));
        if (fb) {
            const bny::Expr exprs[6] = {bny::Expr::Idle,
                                        bny::Expr::Happy,
                                        bny::Expr::Sleep,
                                        bny::Expr::Focus,
                                        bny::Expr::Error,
                                        bny::Expr::LowBatt};
            const char* names[6] = {
                "face idle", "face happy", "face sleep", "face focus", "face error", "face lowbatt"};
            uint32_t sink = 0;
            for (int e = 0; e < 6; ++e) {
                bny::FaceParams p;
                p.expr = exprs[e];
                constexpr int kFaceIters = 100;
                const long long t0 = esp_timer_get_time();
                const uint64_t c0 = esp_cpu_get_cycle_count();
                for (int i = 0; i < kFaceIters; ++i) {
                    bny::render_face({fb.get(), (size_t)bny::kFaceW * bny::kFaceH}, bny::kFaceW, bny::kFaceH, p);
                    sink += fb[i * 977 % (bny::kFaceW * bny::kFaceH)];
                }
                report(names[e], kFaceIters, t0, c0, (double)sink);
            }
            { // diagnostics: sequential PSRAM fill + head memcpy alone, and Idle into an internal-SRAM fb
                constexpr int kDiagIters = 100;
                long long t0 = esp_timer_get_time();
                uint64_t c0 = esp_cpu_get_cycle_count();
                for (int i = 0; i < kDiagIters; ++i)
                    memset(fb.get(), 0x82, (size_t)bny::kFaceW * bny::kFaceH * 2);
                report("face-fb-fill", kDiagIters, t0, c0, (double)sink);
                const int ox = (bny::kFaceW - bny::kHeadW) / 2, oy = (bny::kFaceH - bny::kHeadH) / 2;
                t0 = esp_timer_get_time();
                c0 = esp_cpu_get_cycle_count();
                for (int i = 0; i < kDiagIters; ++i)
                    for (int y = 0; y < bny::kHeadH; ++y)
                        memcpy(fb.get() + (size_t)(oy + y) * bny::kFaceW + ox,
                               bny::kHead.data() + (size_t)y * bny::kHeadW,
                               (size_t)bny::kHeadW * 2);
                report("face-head-memcpy", kDiagIters, t0, c0, (double)sink);
                CapsPtr<uint16_t> ifb(static_cast<uint16_t*>(
                    heap_caps_malloc((size_t)bny::kFaceW * bny::kFaceH * 2, MALLOC_CAP_INTERNAL | MALLOC_CAP_DMA)));
                if (ifb) {
                    bny::FaceParams p;
                    t0 = esp_timer_get_time();
                    c0 = esp_cpu_get_cycle_count();
                    for (int i = 0; i < kDiagIters; ++i)
                        bny::render_face({ifb.get(), (size_t)bny::kFaceW * bny::kFaceH}, bny::kFaceW, bny::kFaceH, p);
                    report("face idle intfb", kDiagIters, t0, c0, (double)sink);
                } else {
                    BNY_LOGI(TAG, "bench face idle intfb: internal fb alloc failed");
                }
            }
        }
    }
    { // estimator + obs assemble + obs stack push (control-path per-step costs)
        bny::Estimator est;
        const bny::Acceleration acc{std::array<float, 3>{0.3f, -0.2f, 9.7f}};
        const bny::AngularVelocity gyro{std::array<float, 3>{0.1f, -0.05f, 0.03f}};
        bny::est_init(est, acc);
        float sink = 0.0f;
        constexpr int kEstIters = 10000;
        long long t0 = esp_timer_get_time();
        uint64_t c0 = esp_cpu_get_cycle_count();
        for (int i = 0; i < kEstIters; ++i) {
            bny::est_update(est, acc, gyro, bny::Seconds{0.001f});
            sink += est.gravity_direction[0];
        }
        report("est_update", kEstIters, t0, c0, (double)sink);
        bny::ObsInputs in;
        in.gravity_direction[0] = 0.1f;
        in.angular_velocity[1] = -0.05f;
        in.joint_position[0] = bny::Radians{0.4f};
        in.joint_velocity[3] = bny::RadiansPerSecond{0.2f};
        in.gait_phase = bny::Radians{1.0f};
        float obs45[45] = {};
        t0 = esp_timer_get_time();
        c0 = esp_cpu_get_cycle_count();
        for (int i = 0; i < kEstIters; ++i) {
            bny::assemble_obs(in, obs45);
            sink += obs45[39];
        }
        report("assemble_obs", kEstIters, t0, c0, (double)sink);
        bny_obs_stack_t st;
        bny_obs_stack_init(&st, 3);
        t0 = esp_timer_get_time();
        c0 = esp_cpu_get_cycle_count();
        for (int i = 0; i < kEstIters; ++i)
            sink += bny_obs_stack_push(&st, obs_seq.get())[0];
        report("obs_stack_push", kEstIters, t0, c0, (double)sink);
    }
#ifdef CONFIG_FREERTOS_GENERATE_RUN_TIME_STATS
    { // Per-task CPU % over a steady-state 20 s window (bench task blocked in the delay).
        // SMP TaskStatus_t has no xCoreID, so tasks are bucketed by name via the pinning
        // table in pins.hpp; per-core busy comes from the IDLE task deltas.
        const UBaseType_t n = uxTaskGetNumberOfTasks();
        CapsPtr<TaskStatus_t> st1(
            static_cast<TaskStatus_t*>(heap_caps_malloc(n * sizeof(TaskStatus_t), MALLOC_CAP_INTERNAL)));
        CapsPtr<TaskStatus_t> st2(
            static_cast<TaskStatus_t*>(heap_caps_malloc(n * sizeof(TaskStatus_t), MALLOC_CAP_INTERNAL)));
        if (st1 && st2) {
            uint32_t tot = 0;
            uxTaskGetSystemState(st1.get(), n, &tot);
            const long long w0 = esp_timer_get_time();
            vTaskDelay(pdMS_TO_TICKS(20000));
            uxTaskGetSystemState(st2.get(), n, &tot);
            const double window_us = (double)(esp_timer_get_time() - w0); // stats clock is esp_timer (1 MHz)
            auto delta_of = [&](const TaskStatus_t& t2) -> double {       // match by handle (order may shift)
                for (UBaseType_t i = 0; i < n; ++i)
                    if (st1[i].xHandle == t2.xHandle)
                        return (double)(uint32_t)(t2.ulRunTimeCounter - st1[i].ulRunTimeCounter);
                return 0.0;
            };
            auto core_of = [](const char* nm) -> int {
                if (strncmp(nm, "IDLE", 4) == 0 && nm[4] >= '0' && nm[4] <= '1') return nm[4] - '0';
                if (!strcmp(nm, "face") || !strcmp(nm, "ina") || !strcmp(nm, "bus")) return 0;
                if (!strcmp(nm, "imu") || !strcmp(nm, "ctrl") || !strcmp(nm, "bench")) return 1;
                return 2; // system/unpinned: printed for identification, not in core totals
            };
            const char* core_name[3] = {"core0", "core1", "any"};
            double idle_us[2] = {0.0, 0.0};
            for (UBaseType_t i = 0; i < n; ++i) {
                const int c = core_of(st2[i].pcTaskName);
                const double d = delta_of(st2[i]);
                if (c < 2 && strncmp(st2[i].pcTaskName, "IDLE", 4) == 0) idle_us[c] = d;
                const double pct = 100.0 * d / window_us;
                if (pct >= 0.05) BNY_LOGI(TAG, "bench cpu %s %s %.2f%%", core_name[c], st2[i].pcTaskName, pct);
            }
            for (int c = 0; c < 2; ++c)
                BNY_LOGI(TAG,
                         "bench cpu %s: busy %.2f%% (idle %.2f%%, 20 s window)",
                         core_name[c],
                         100.0 - 100.0 * idle_us[c] / window_us,
                         100.0 * idle_us[c] / window_us);
        }
    }
#endif
    BNY_LOGI(TAG, "done");
}

void bny_bench_start() {
    static BenchTask bench; // namespace-scope lifetime: the task outlives app_main
    bench.start();
}

} // namespace bnyfw
