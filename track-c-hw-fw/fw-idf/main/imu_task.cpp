#include "imu_task.hpp"

#include "bny_timing.hpp"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "sensor_isr.hpp"
#include "task_util.hpp"

static const char* TAG = "imu";

namespace bnyfw {
namespace {

constexpr TickType_t kPollTimeoutTicks = pdMS_TO_TICKS(1000 / bny::cfg::kImuHz);
static_assert(kPollTimeoutTicks >= 1, "FreeRTOS tick (CONFIG_FREERTOS_HZ) is too slow for the IMU rate");

} // namespace

ImuTask::ImuTask(SharedState& shared, Board& board) : shared_(shared), board_(board) {}

void ImuTask::start() {
    if (!detail::start_pinned_task("imu", &detail::task_trampoline<ImuTask>, this, 4096, 6, bny_pins::kCoreControl))
        ESP_LOGE(TAG, "task create failed");
}

void ImuTask::int1_isr(void* arg) {
    auto* self = static_cast<ImuTask*>(arg);
    if (!self || !self->task_handle_) return;
    BaseType_t woken = pdFALSE;
    vTaskNotifyGiveFromISR(self->task_handle_, &woken);
    if (woken == pdTRUE) portYIELD_FROM_ISR();
}

bool ImuTask::install_int1_isr() {
    task_handle_ = xTaskGetCurrentTaskHandle();
    return detail::install_gpio_event_isr(bny_pins::PIN_IMU_INT1, GPIO_INTR_POSEDGE, &ImuTask::int1_isr, this, false);
}

void ImuTask::run() {
    if (auto rc = board_.init_imu(); !rc) {
        ESP_LOGE(TAG, "SPI3 init failed (kind %d)", (int)rc.error().kind);
        vTaskDelete(nullptr);
        return;
    }
    auto& imu = board_.imu();
    if (auto id = imu.who_am_i()) {
        ESP_LOGI(TAG, "WHO_AM_I=0x%02X (expect 0x70 LSM6DSV16X)", *id);
    } else {
        ESP_LOGW(TAG, "WHO_AM_I read failed (expected while mainboard unpowered)");
    }
    if (auto init = imu.init(); !init) {
        ESP_LOGE(TAG, "imu init failed kind=%d, reboot after checking power", (int)init.error().kind);
        vTaskDelete(nullptr);
        return;
    }

    // A latched data-ready line raises no new edge while still high, so the wait also polls at the IMU rate.
    if (install_int1_isr()) {
        ESP_LOGI(TAG, "INT1 GPIO8 ISR installed (event wake, poll fallback)");
    } else {
        ESP_LOGW(TAG, "INT1 GPIO8 ISR install failed, polling fallback");
    }

    bny::LoopTiming timing(1'000'000 / bny::cfg::kImuHz);
    bny::ImuCounts counts;
    uint32_t notifications = 0;
    bny::SampleClock clock;
    for (;;) {
        const auto now_us = esp_timer_get_time();
        const auto report = timing.begin(now_us);
        const auto sample = imu.read();
        if (sample) {
            if (const auto interval = clock.accept(now_us)) {
                bny::est_update(estimator_, sample->acceleration, sample->angular_velocity, interval->dt);
                shared_.publish_estimate(bny::EstSnapshot{.gravity_direction = estimator_.gravity_direction,
                                                          .angular_velocity = sample->angular_velocity,
                                                          .initialized = estimator_.initialized,
                                                          .sampled_at = interval->earliest});
            } else {
                estimator_ = {};
                shared_.publish_estimate({});
            }
        }
        if (report) {
            ESP_LOGI(TAG,
                     "read attempts %u, samples %u, not ready %u, max loop period jitter %lld us, bus errors %u, "
                     "coalesced INT1 "
                     "notifications %u",
                     (unsigned)report->count,
                     (unsigned)counts.samples,
                     (unsigned)counts.not_ready,
                     (long long)report->max_jitter_us,
                     (unsigned)counts.read_failures,
                     (unsigned)counts.coalesced_notifications);
            counts = {};
        }
        counts.record(bny::imu_read_status(sample), notifications);
        notifications = ulTaskNotifyTake(pdTRUE, kPollTimeoutTicks);
    }
}

} // namespace bnyfw
