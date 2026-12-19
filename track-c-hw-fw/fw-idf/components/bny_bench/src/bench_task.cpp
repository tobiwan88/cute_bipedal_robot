#include "bench_task.hpp"

#include "bny_bench.hpp"
#include "bny_policy_iface.hpp"
#include "bny_weights.hpp"
#include "esp_cpu.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include <cstddef>
#include <cstdint>
#include <cstring>

static const char* TAG = "bunny";

namespace bnyfw {

void BenchTask::start() {
    // Boot one-shot: pin to the control core at prio 6 so core0 BLE/face/INA work
    // cannot preempt the timed loops (R2's core0/prio3 placement inflated the
    // TFLM row to 1493 us/call from preemption, target-verified). Prio 6 also
    // sits above the 50 Hz control task (prio 5), so the bench is not waited on;
    // it self-deletes after one pass and nothing depends on its timing.
    if (xTaskCreatePinnedToCore(&BenchTask::task_entry, "bench", 16384, this, 6, nullptr, bny_pins::kCoreControl) !=
        pdPASS)
        ESP_LOGE(TAG, "bench: task create failed");
}

void BenchTask::task_entry(void* arg) {
    auto* self = static_cast<BenchTask*>(arg);
    if (self) self->run();
}

// Policy bench (D66/O37, R3): C INT8 runner vs PIE INT8 vs TFLite Micro on the real S31, compute-only.
// Backend blocks run when the corresponding bny_weights accessor is non-null
// (generated header present at build time); log format unchanged from main/.
void BenchTask::run() {
    constexpr int kIters = 300;
    constexpr int kWarm = 20;
    constexpr size_t kArenaBytes = 64 * 1024;
    float* obs_seq = (float*)heap_caps_malloc(sizeof(float) * kIters * 45, MALLOC_CAP_SPIRAM);
    float* out_i8 = (float*)heap_caps_malloc(sizeof(float) * kIters * 10, MALLOC_CAP_SPIRAM);
    if (!obs_seq || !out_i8) {
        ESP_LOGE(TAG, "bench: alloc failed");
        vTaskDelete(nullptr);
        return;
    }
    uint32_t rng = 42;
    for (int i = 0; i < kIters * 45; ++i) { // deterministic pseudo-random obs, both backends see the same sequence
        rng = rng * 1664525u + 1013904223u;
        obs_seq[i] = ((float)(rng >> 8) / 16777216.0f * 2.0f - 1.0f) * 0.8f;
    }
    const bny_policy_i8_t* net = bny_weights_i8();
    const float* gen_q0 = bny_weights_q0();
    static const float q0_zero[10] = {};
    const float* q0 = gen_q0 ? gen_q0 : q0_zero;
    auto run_timed = [&](bny::Policy& p, float* store, uint64_t& cycles_out, float& sink_out) -> long long {
        float qt[10] = {};
        float sink = 0.0f; // anti-elision: forces every step to actually compute
        int ok = 0;
        for (int i = 0; i < kWarm; ++i)
            (void)p.step(p.ctx, obs_seq + (size_t)(i % kIters) * 45, q0, qt);
        const long long t0 = esp_timer_get_time();
        const uint64_t c0 = esp_cpu_get_cycle_count();
        for (int i = 0; i < kIters; ++i) {
            if (p.step(p.ctx, obs_seq + (size_t)i * 45, q0, qt)) {
                ++ok;
                sink += qt[0];
                if (store) {
                    for (int j = 0; j < 10; ++j)
                        store[(size_t)i * 10 + (size_t)j] = qt[j];
                }
            }
        }
        cycles_out = esp_cpu_get_cycle_count() - c0;
        sink_out = sink;
        ESP_LOGI(TAG, "bench run: ok=%d/%d sink=%.4f", ok, kIters, (double)sink);
        return esp_timer_get_time() - t0;
    };
    bool i8_ran = false;
    if (net) {
        static bny::I8Ctx ictx;
        bny::Policy ip;
        if (bny::make_i8_policy(ip, ictx, net, 3, obs_seq)) {
            i8_ran = true;
            uint64_t cyc = 0;
            float sink = 0.0f;
            const long long us = run_timed(ip, out_i8, cyc, sink);
            ESP_LOGI(TAG,
                     "bench i8: %lld us/call, %llu cycles/call (sink %.4f, scratch %u B)",
                     us / kIters,
                     (unsigned long long)(cyc / (uint64_t)kIters),
                     (double)sink,
                     ip.scratch_bytes);
        } else {
            ESP_LOGE(TAG, "bench i8: make failed");
            memset(out_i8, 0, sizeof(float) * kIters * 10);
        }
    }
    if (net) {
        static bny::PieCtx pctx;
        bny::Policy pp;
        float* out_p = (float*)heap_caps_malloc(sizeof(float) * kIters * 10, MALLOC_CAP_SPIRAM);
        if (out_p && bny::make_i8_pie_policy(pp, pctx, net, 3, obs_seq)) {
            uint64_t cyc = 0;
            float sink = 0.0f;
            const long long us = run_timed(pp, out_p, cyc, sink);
            ESP_LOGI(TAG,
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
                ESP_LOGI(
                    TAG, "bench parity pie-vs-i8: max |q_pie - q_i8| = %.4f rad over %d steps", (double)md, kIters);
            }
        } else {
            ESP_LOGE(TAG, "bench i8-pie: make failed (out=%p)", out_p);
        }
    }
    size_t model_len = 0;
    const uint8_t* model = bny_weights_tflm(&model_len);
    if (model) {
        void* ctxs = heap_caps_malloc(bny::tflm_ctx_bytes(), MALLOC_CAP_INTERNAL);
        uint8_t* arena = (uint8_t*)heap_caps_malloc(kArenaBytes, MALLOC_CAP_INTERNAL);
        bny::Policy tp;
        if (ctxs && arena && model &&
            bny::make_tflm_policy(tp, ctxs, bny::tflm_ctx_bytes(), model, model_len, arena, kArenaBytes, 3, obs_seq)) {
            float* out_t = (float*)heap_caps_malloc(sizeof(float) * kIters * 10, MALLOC_CAP_SPIRAM);
            uint64_t cyc = 0;
            float sink = 0.0f;
            const long long us = run_timed(tp, out_t, cyc, sink);
            ESP_LOGI(TAG,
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
                ESP_LOGI(TAG, "bench parity: max |q_tflm - q_i8| = %.4f rad over %d steps", (double)md, kIters);
            }
        } else {
            ESP_LOGE(TAG, "bench tflm: make failed (ctx=%p arena=%p)", ctxs, arena);
        }
    }
    ESP_LOGI(TAG, "bench: done");
    vTaskDelete(nullptr);
}

void bny_bench_start() {
    static BenchTask bench; // namespace-scope lifetime: the task outlives app_main
    bench.start();
}

} // namespace bnyfw
