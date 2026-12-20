#include "diagnostics.hpp"

#include "esp_log.h"
#include "pins.hpp"
#include "task_util.hpp"

static const char* TAG = "diag";

namespace bnyfw {
namespace {

constexpr UBaseType_t kQueueDepth = 4;

void log_report(const CtrlReport& r) {
    ESP_LOGI("ctrl",
             "busy avg/max %lld/%lld us, max period jitter %lld us, overruns %u, policy %s, blocked %s",
             (long long)r.timing.avg_busy_us(),
             (long long)r.timing.max_busy_us,
             (long long)r.timing.max_jitter_us,
             r.overruns,
             r.policy_ran ? "ran" : "idle",
             bny::block_name(r.blocked_by));
}

void log_report(const ImuReport& r) {
    ESP_LOGI("imu",
             "read attempts %u, samples %u, not ready %u, max loop period jitter %lld us, bus errors %u, "
             "coalesced INT1 notifications %u",
             (unsigned)r.timing.count,
             (unsigned)r.counts.samples,
             (unsigned)r.counts.not_ready,
             (long long)r.timing.max_jitter_us,
             (unsigned)r.counts.read_failures,
             (unsigned)r.counts.coalesced_notifications);
}

} // namespace

void Diagnostics::start() {
    queue_ = xQueueCreate(kQueueDepth, sizeof(Report));
    if (!queue_ ||
        !detail::start_pinned_task("diag", &detail::task_trampoline<Diagnostics>, this, 3072, 1, bny_pins::kCoreIo)) {
        ESP_LOGE(TAG, "diagnostics unavailable");
        queue_ = nullptr;
    }
}

void Diagnostics::enqueue(const Report& report) {
    if (queue_) (void)xQueueSend(queue_, &report, 0);
}

void Diagnostics::run() {
    Report report;
    for (;;) {
        if (xQueueReceive(queue_, &report, portMAX_DELAY) == pdTRUE)
            std::visit([](const auto& r) { log_report(r); }, report);
    }
}

} // namespace bnyfw
