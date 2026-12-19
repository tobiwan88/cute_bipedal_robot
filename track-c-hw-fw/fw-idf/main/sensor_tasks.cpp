#include "sensor_tasks.hpp"

#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/spi_master.h"
#include "esp_attr.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include <cstdint>

static const char* TAG = "bunny";

namespace bnyfw {
namespace {

// Configure one interrupt-input GPIO and attach its ISR. The ISR service is
// installed once per process: a second install reports ESP_ERR_INVALID_STATE,
// which here means "already installed by the other sensor task" and is fine.
// Any failure returns false; callers log once and keep polling (never blocks boot).
bool install_gpio_event_isr(gpio_num_t pin, gpio_int_type_t intr_type, gpio_isr_t handler, void* arg, bool pull_up) {
    gpio_config_t cfg{};
    cfg.pin_bit_mask = 1ULL << (unsigned)pin;
    cfg.mode = GPIO_MODE_INPUT;
    cfg.pull_up_en = pull_up ? GPIO_PULLUP_ENABLE : GPIO_PULLUP_DISABLE;
    cfg.pull_down_en = GPIO_PULLDOWN_DISABLE;
    cfg.intr_type = intr_type;
    if (gpio_config(&cfg) != ESP_OK) return false;
    const esp_err_t rc = gpio_install_isr_service(0);
    if (rc != ESP_OK && rc != ESP_ERR_INVALID_STATE) return false;
    return gpio_isr_handler_add(pin, handler, arg) == ESP_OK;
}

} // namespace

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
    return install_gpio_event_isr(bny_pins::PIN_IMU_INT1, GPIO_INTR_POSEDGE, &ImuTask::int1_isr, this, false);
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

InaTask::InaTask(SharedState& shared) : shared_(shared) {}

void InaTask::start() {
    if (xTaskCreatePinnedToCore(&InaTask::task_entry, "ina", 4096, this, 3, nullptr, bny_pins::kCoreIo) != pdPASS)
        ESP_LOGE(TAG, "ina226: task create failed");
}

void InaTask::task_entry(void* arg) {
    auto* self = static_cast<InaTask*>(arg);
    if (self) self->run();
}

void InaTask::alert_isr(void* arg) {
    auto* self = static_cast<InaTask*>(arg);
    if (!self || !self->task_handle_) return;
    BaseType_t woken = pdFALSE;
    xTaskNotifyFromISR(self->task_handle_, 0, eNoAction, &woken);
    if (woken == pdTRUE) portYIELD_FROM_ISR();
}

bool InaTask::install_alert_isr() {
    task_handle_ = xTaskGetCurrentTaskHandle();
    // ALERT is active-low (board pull-up on the net; internal pull-up enabled too
    // so the line idles high while the board is unpowered). No register writes.
    return install_gpio_event_isr(bny_pins::PIN_INA_ALERT, GPIO_INTR_NEGEDGE, &InaTask::alert_isr, this, true);
}

void InaTask::run() {
    i2c_master_bus_config_t cfg{};
    cfg.i2c_port = I2C_NUM_0;
    cfg.sda_io_num = bny_pins::PIN_I2C_SDA;
    cfg.scl_io_num = bny_pins::PIN_I2C_SCL;
    cfg.clk_source = I2C_CLK_SRC_DEFAULT;
    cfg.glitch_ignore_cnt = 7;
    cfg.flags.enable_internal_pullup = true; // fallback if board pull-ups are unpowered
    i2c_master_bus_handle_t bus = nullptr;
    if (i2c_new_master_bus(&cfg, &bus) != ESP_OK) {
        ESP_LOGE(TAG, "ina226: I2C bus init failed");
        vTaskDelete(nullptr);
        return;
    }
    const esp_err_t ack = i2c_master_probe(bus, INA_ADDR_DEFAULT, 100);
    ESP_LOGI(TAG, "ina226: addr 0x40 %s", ack == ESP_OK ? "ACK" : "no ACK");
    i2c_device_config_t dev{};
    dev.dev_addr_length = I2C_ADDR_BIT_LEN_7;
    dev.device_address = INA_ADDR_DEFAULT;
    dev.scl_speed_hz = 100000;
    i2c_master_dev_handle_t h = nullptr;
    if (i2c_master_bus_add_device(bus, &dev, &h) != ESP_OK) {
        ESP_LOGE(TAG, "ina226: add device failed");
        vTaskDelete(nullptr);
        return;
    }
    if (bnyhw::ina_i2c_hal_init(&hal_, &ctx_, h, INA_ADDR_DEFAULT) != 0) {
        ESP_LOGE(TAG, "ina226: hal bind failed");
        vTaskDelete(nullptr);
        return;
    }
    // Mainboard shunt 2 mOhm, full-scale 16 A (cfg values as in fw-common test).
    static const ina_cfg_t ina_cfg = {INA_ADDR_DEFAULT, 16.0f, 0.002f, 0.0f};
    const int rc = ina_init(&hal_, &ina_cfg); // checks mfr/die IDs, writes cal + config
    if (rc != 0) {
        ESP_LOGW(TAG, "ina226: ina_init rc=%d (expected until mainboard powered, continuing)", rc);
    } else {
        ESP_LOGI(TAG, "ina226: ina_init ok");
    }

    if (install_alert_isr()) {
        ESP_LOGI(TAG, "ina226: ALERT GPIO3 ISR installed (event wake, 100 ms poll fallback)");
    } else {
        ESP_LOGW(TAG, "ina226: ALERT GPIO3 ISR install failed, polling fallback");
    }

    for (;;) {
        ina_state_t s{};
        if (ina_read(&hal_, &ina_cfg, &s) == 0 && s.ok) {
            shared_.publish_ina(s);
        }
        (void)ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(100)); // ALERT wake, or 100 ms poll (unchanged cadence)
    }
}

} // namespace bnyfw
