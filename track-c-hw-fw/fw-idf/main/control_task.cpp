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
                         TelemetrySink& telemetry,
                         DiagnosticsTask& diagnostics)
    : command_(cmd), shared_(shared), telemetry_(telemetry), diagnostics_(diagnostics),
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
    auto previous = now_microseconds();
    TickType_t last_wake = xTaskGetTickCount();
    for (;;) {
        const auto start = now_microseconds();
        const bny::Seconds dt{static_cast<float>((start - previous).value) / 1.0e6f};
        previous = start;

        const auto report = timing.begin(start);
        const bool publish = ++tick == kTicksPerTelemetry;
        // q_target is never sent.
        const auto estimate = shared_.estimate();
        const auto result = controller_.tick(estimate,
                                             command_.snapshot_with_clock(now_milliseconds),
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
            telemetry_.request_telemetry();
        }
        timing.finish(now_microseconds());
        if (xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(kControlPeriodMs)) == pdFALSE) {
            ++overruns;
            shared_.increment_loop_overrun();
        }
    }
}

} // namespace bnyfw
