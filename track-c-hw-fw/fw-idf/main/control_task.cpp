#include "control_task.hpp"

#include "bny_timing.hpp"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "task_util.hpp"
#include "weights.hpp"
#include <algorithm>
#include <cstdint>

namespace bnyfw {
namespace {

constexpr const char* kTag = "ctrl";

constexpr std::uint32_t kControlPeriodMs = 1000u / static_cast<std::uint32_t>(bny::cfg::kPolicyHz);
constexpr std::uint32_t kTelemetryHz = 10;
static_assert(bny::cfg::kPolicyHz >= kTelemetryHz && bny::cfg::kPolicyHz % kTelemetryHz == 0);
constexpr std::uint32_t kTicksPerTelemetry = bny::cfg::kPolicyHz / kTelemetryHz;

bny::JointAngles initial_pose() {
    const auto trained = neutral_pose_radians();
    if (!trained) return bny::cfg::kNeutralPose;
    bny::JointAngles pose;
    std::ranges::transform(*trained, pose.begin(), [](float radians) { return bny::Radians{radians}; });
    return pose;
}

} // namespace

ControlTask::ControlTask(bny::CommandState& cmd,
                         SharedState& shared,
                         TelemetrySink& telem,
                         DiagnosticsTask& diagnostics)
    : cmd_(cmd), shared_(shared), telem_(telem), diagnostics_(diagnostics),
      controller_(policy_network(), initial_pose()) {}

void ControlTask::start() {
    if (!detail::start_task(tasks::kControl, *this)) ESP_LOGE(kTag, "task create failed");
}

void ControlTask::run() {
    if (!controller_.policy_available())
        ESP_LOGW(
            kTag,
            "policy unavailable (no valid weights or neutral pose outside the joint limits), holding the neutral pose");

    std::uint32_t tick = 0;
    bny::LoopTiming timing(bny::Microseconds{kControlPeriodMs * 1000});
    unsigned overruns = 0;
    std::int64_t prev_us = esp_timer_get_time();
    TickType_t last_wake = xTaskGetTickCount();
    for (;;) {
        const std::int64_t start_us = esp_timer_get_time();
        const bny::Seconds dt{static_cast<float>(start_us - prev_us) / 1.0e6f};
        prev_us = start_us;

        const auto report = timing.begin(bny::MonotonicMicroseconds{start_us});
        const bool publish = ++tick == kTicksPerTelemetry;
        // q_target is never sent.
        const auto estimate = shared_.estimate();
        const auto result = controller_.tick(estimate,
                                             cmd_.snapshot_with_clock(now_milliseconds),
                                             dt,
                                             std::nullopt,
                                             publish ? bny::TelemetryUse::Publish : bny::TelemetryUse::Skip);
        if (report) {
            diagnostics_.post(ControlReport{*report, overruns, result.policy_ran, result.blocked_by});
            overruns = 0;
        }
        if (publish) {
            tick = 0;
            shared_.publish_control_telemetry(result.telemetry);
            telem_.request_telemetry();
        }
        timing.finish(bny::MonotonicMicroseconds{esp_timer_get_time()});
        if (xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(kControlPeriodMs)) == pdFALSE) {
            ++overruns;
            shared_.inc_loop_overrun();
        }
    }
}

} // namespace bnyfw
