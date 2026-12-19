#include "imu_task.hpp"

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_attr.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "sensor_isr.hpp"
#include <cstdint>

static const char* TAG = "bunny";

namespace bnyfw {

ImuTask::ImuTask(SharedState& shared) : shared_(shared) {}

void ImuTask::start() {
    if (xTaskCreatePinnedToCore(&ImuTask::task_entry, "imu", 4096, this, 6, nullptr, bny_pins::kCoreControl) != pdPASS)
        ESP_LOGE(TAG, "imu: task create failed");
}

void ImuTask::task_entry(void* arg) {
    auto* self = static_cast<ImuTask*>(arg);
    if (self) self->run();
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
    spi_bus_config_t bus{};
    bus.mosi_io_num = bny_pins::PIN_IMU_MOSI;
    bus.miso_io_num = bny_pins::PIN_IMU_MISO;
    bus.sclk_io_num = bny_pins::PIN_IMU_SCK;
    bus.quadwp_io_num = GPIO_NUM_NC;
    bus.quadhd_io_num = GPIO_NUM_NC;
    if (spi_bus_initialize(SPI3_HOST, &bus, SPI_DMA_CH_AUTO) != ESP_OK) {
        ESP_LOGE(TAG, "imu: SPI3 init failed");
        vTaskDelete(nullptr);
        return;
    }
    spi_device_interface_config_t dev{};
    dev.clock_speed_hz = 1000000;
    dev.mode = 3; // LSM6DSV16X: CPOL=1, CPHA=1
    dev.spics_io_num = (int)bny_pins::PIN_IMU_CS;
    dev.queue_size = 1;
    spi_device_handle_t h = nullptr;
    if (spi_bus_add_device(SPI3_HOST, &dev, &h) != ESP_OK) {
        ESP_LOGE(TAG, "imu: SPI3 add device failed");
        vTaskDelete(nullptr);
        return;
    }
    if (bnyhw::lsm_spi_hal_init(&hal_, &ctx_, h) != 0) {
        ESP_LOGE(TAG, "imu: hal bind failed");
        vTaskDelete(nullptr);
        return;
    }
    uint8_t id = 0;
    if (lsm_whoami(&hal_, &id) == 0) {
        ESP_LOGI(TAG, "imu: WHO_AM_I=0x%02X (expect 0x70 LSM6DSV16X)", id);
    } else {
        ESP_LOGW(TAG, "imu: WHO_AM_I read failed (expected while mainboard unpowered)");
    }
    const int rc = lsm_init(&hal_);
    if (rc != 0) {
        ESP_LOGW(TAG, "imu: lsm_init rc=%d (expected while mainboard unpowered, continuing)", rc);
    } else {
        ESP_LOGI(TAG, "imu: lsm_init ok");
    }

    // Estimator snapshot starts at the seq=0 placeholder; it only advances on
    // consumed samples (CtrlTask substitutes the same placeholder while seq==0).
    shared_.init_est_snapshot(est_.gravity, est_.initialized);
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
        lsm_state_t s{};
        if (lsm_read(&hal_, &s) == 0 && s.ok) {
            shared_.publish_imu(s);
            const int64_t now_us = esp_timer_get_time();
            float dt_s = (float)(now_us - prev_sample_us) / 1.0e6f;
            prev_sample_us = now_us;
            if (!(dt_s > 0.0f)) dt_s = 0.001f; // first sample / clock hiccup: nominal 1 ms step
            const float acc[3] = {s.acc_m_s2[0], s.acc_m_s2[1], s.acc_m_s2[2]};
            const float gyro[3] = {s.gyro_rad_s[0], s.gyro_rad_s[1], s.gyro_rad_s[2]};
            bny::est_update(est_, acc, gyro, dt_s);
            shared_.publish_est_snapshot(est_.gravity, gyro, acc, est_.initialized);
        }
        (void)ulTaskNotifyTake(pdTRUE, timeout); // INT1 wake, or timeout poll (unchanged cadence)
    }
}

} // namespace bnyfw
