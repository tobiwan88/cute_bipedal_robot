#include "diagnostics_task.hpp"

#include "esp_log.h"
#include "pins.hpp"
#include "task_util.hpp"

namespace bnyfw {
namespace {

constexpr const char* kTag = "diag";

constexpr UBaseType_t kQueueDepth = 4;

void log_report(const ControlReport& r) {
    ESP_LOGI(tasks::kControl.name,
             "busy avg/max %lld/%lld us, max period jitter %lld us, overruns %u, policy %s, blocked %s",
             static_cast<long long>(r.timing.avg_busy().value),
             static_cast<long long>(r.timing.max_busy.value),
             static_cast<long long>(r.timing.max_jitter.value),
             r.overruns,
             r.policy_ran ? "ran" : "idle",
             bny::to_string(r.blocked_by).data());
}

void log_report(const ImuReport& r) {
    ESP_LOGI(tasks::kImu.name,
             "read attempts %u, samples %u, not ready %u, max loop period jitter %lld us, bus errors %u, "
             "coalesced INT1 notifications %u",
             static_cast<unsigned>(r.timing.count),
             static_cast<unsigned>(r.counts.samples),
             static_cast<unsigned>(r.counts.not_ready),
             static_cast<long long>(r.timing.max_jitter.value),
             static_cast<unsigned>(r.counts.read_failures),
             static_cast<unsigned>(r.counts.coalesced_notifications));
}

} // namespace

void DiagnosticsTask::start() {
    queue_ = xQueueCreate(kQueueDepth, sizeof(Report));
    if (!queue_ || !detail::start_task(tasks::kDiagnostics, *this)) {
        ESP_LOGE(kTag, "diagnostics unavailable");
        queue_ = nullptr;
    }
}

void DiagnosticsTask::enqueue(const Report& report) {
    if (queue_) (void)xQueueSend(queue_, &report, 0);
}

void DiagnosticsTask::run() {
    Report report;
    for (;;) {
        if (xQueueReceive(queue_, &report, portMAX_DELAY) == pdTRUE)
            std::visit([](const auto& r) { log_report(r); }, report);
    }
}

} // namespace bnyfw
