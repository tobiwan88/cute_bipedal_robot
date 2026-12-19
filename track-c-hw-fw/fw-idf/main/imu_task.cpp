#include "imu_task.hpp"

#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "sensor_isr.hpp"
#include "task_util.hpp"

static const char* TAG = "bunny";

namespace bnyfw {

ImuTask::ImuTask(SharedState& shared, Board& board) : shared_(shared), board_(board) {}

void ImuTask::start() {
    if (!detail::start_pinned_task("imu", &detail::task_trampoline<ImuTask>, this, 4096, 6, bny_pins::kCoreControl))
        ESP_LOGE(TAG, "imu: task create failed");
}

void ImuTask::int1_isr(void* arg) {
    auto* self = static_cast<ImuTask*>(arg);
    if (!self || !self->task_handle_) return;
    BaseType_t woken = pdFALSE;
    xTaskNotifyFromISR(self->task_handle_, 0, eNoAction, &woken);
    if (woken == pdTRUE) portYIELD_FROM_ISR();
}

bool ImuTask::install_int1_isr() {
    task_handle_ = xTaskGetCurrentTaskHandle();
    // INT1 data-ready routing in the LSM registers is still UNVERIFIED (R2 adds
    // no register writes): if the pin never pulses, the loop below times out
    // and polls exactly as before.
    return detail::install_gpio_event_isr(bny_pins::PIN_IMU_INT1, GPIO_INTR_POSEDGE, &ImuTask::int1_isr, this, false);
}

void ImuTask::run() {
    if (auto rc = board_.init_imu(); !rc) {
        ESP_LOGE(TAG, "imu: SPI3 init failed (kind %d)", (int)rc.error().kind);
        vTaskDelete(nullptr);
        return;
    }
    auto& imu = board_.imu();
    if (auto id = imu.who_am_i()) {
        ESP_LOGI(TAG, "imu: WHO_AM_I=0x%02X (expect 0x70 LSM6DSV16X)", *id);
    } else {
        ESP_LOGW(TAG, "imu: WHO_AM_I read failed (expected while mainboard unpowered)");
    }
    if (auto rc = imu.init()) {
        ESP_LOGI(TAG, "imu: lsm_init ok");
    } else {
        ESP_LOGW(
            TAG, "imu: lsm_init failed kind=%d (expected while mainboard unpowered, continuing)", (int)rc.error().kind);
    }

    // Estimator snapshot starts at the seq=0 placeholder; it only advances on
    // consumed samples (CtrlTask substitutes the same placeholder while seq==0).
    shared_.init_est_snapshot();
    if (install_int1_isr()) {
        ESP_LOGI(TAG, "imu: INT1 GPIO8 ISR installed (event wake, poll fallback)");
    } else {
        ESP_LOGW(TAG, "imu: INT1 GPIO8 ISR install failed, polling fallback");
    }

    // Wait timeout: pdMS_TO_TICKS(1) is 0 at the configured 100 Hz tick, so clamp
    // to 1 tick (10 ms actual) — identical polling to the pre-R2 DelayUntil loop
    // when INT1 never fires. The estimator dt below uses esp_timer instead, so it
    // is the real sample interval, not the clamped tick.
    TickType_t timeout = pdMS_TO_TICKS(1);
    if (timeout == 0) timeout = 1;
    int64_t prev_sample_us = esp_timer_get_time();
    for (;;) {
        if (auto sample = imu.read()) {
            const int64_t now_us = esp_timer_get_time();
            bny::Seconds dt_s{static_cast<float>(now_us - prev_sample_us) / 1.0e6f};
            prev_sample_us = now_us;
            if (!(dt_s.value > 0.0f)) dt_s = bny::Seconds{0.001f}; // first sample / clock hiccup: nominal 1 ms step
            bny::est_update(est_, sample->acceleration, sample->angular_velocity, dt_s);
            shared_.publish_est_snapshot(EstSnapshot{.gravity_direction = est_.gravity_direction,
                                                     .angular_velocity = sample->angular_velocity,
                                                     .acceleration = sample->acceleration,
                                                     .initialized = est_.initialized});
        }
        (void)ulTaskNotifyTake(pdTRUE, timeout); // INT1 wake, or timeout poll (unchanged cadence)
    }
}

} // namespace bnyfw
