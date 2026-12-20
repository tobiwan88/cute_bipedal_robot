#include "control_task.hpp"

#include "bny_timing.hpp"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "task_util.hpp"
#include "weights.hpp"
#include <cstdint>

static const char* TAG = "ctrl";

namespace bnyfw {
namespace {

constexpr uint32_t kControlPeriodMs = 1000u / (uint32_t)bny::cfg::kPolicyHz;
constexpr uint32_t kTelemetryHz = 10;
static_assert(bny::cfg::kPolicyHz >= kTelemetryHz && bny::cfg::kPolicyHz % kTelemetryHz == 0);
constexpr uint32_t kTicksPerTelemetry = bny::cfg::kPolicyHz / kTelemetryHz;

bny::JointAngles initial_pose() {
    const float* trained = bny_weights_q0();
    if (!trained) return bny::cfg::kNeutralPose;
    bny::JointAngles pose;
    for (std::size_t i = 0; i < pose.size(); ++i)
        pose[i] = bny::Radians{trained[i]};
    return pose;
}

} // namespace

CtrlTask::CtrlTask(bny::CmdState& cmd, SharedState& shared, TelemetrySink& telem)
    : cmd_(cmd), shared_(shared), telem_(telem), controller_(bny_weights_i8(), initial_pose()) {}

void CtrlTask::start() {
    if (!detail::start_pinned_task("ctrl", &detail::task_trampoline<CtrlTask>, this, 8192, 5, bny_pins::kCoreControl))
        ESP_LOGE(TAG, "task create failed");
}

void CtrlTask::run() {
    if (!bny_weights_i8()) ESP_LOGW(TAG, "no generated weights, holding the neutral pose");

    uint32_t tick = 0;
    bny::LoopTiming timing(kControlPeriodMs * 1000);
    unsigned overruns = 0;
    unsigned notify_failures = 0;
    int64_t prev_us = esp_timer_get_time();
    TickType_t last_wake = xTaskGetTickCount();
    for (;;) {
        const int64_t start_us = esp_timer_get_time();
        const bny::Seconds dt{static_cast<float>(start_us - prev_us) / 1.0e6f};
        prev_us = start_us;

        const auto report = timing.begin(start_us);
        const bool publish = ++tick == kTicksPerTelemetry;
        // q_target is never sent.
        const auto estimate = shared_.estimate();
        const auto result =
            controller_.tick(estimate, cmd_.snapshot_with_clock(now_milliseconds), dt, nullptr, publish);
        if (report) {
            ESP_LOGI(TAG,
                     "busy avg/max %lld/%lld us, max period jitter %lld us, overruns %u, notify failures %u, policy "
                     "%s, blocked %s",
                     (long long)report->avg_busy_us(),
                     (long long)report->max_busy_us,
                     (long long)report->max_jitter_us,
                     overruns,
                     notify_failures,
                     result.policy_ran ? "ran" : "idle",
                     bny::block_name(result.blocked_by));
            overruns = notify_failures = 0;
        }
        if (publish) {
            tick = 0;
            shared_.publish_control_telemetry(result.telemetry);
            if (!telem_.notify_telem()) ++notify_failures;
        }
        timing.finish(esp_timer_get_time());
        if (xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(kControlPeriodMs)) == pdFALSE) {
            ++overruns;
            shared_.inc_loop_overrun();
        }
    }
}

} // namespace bnyfw
