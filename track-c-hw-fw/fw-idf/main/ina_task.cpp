#include "ina_task.hpp"

#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "esp_attr.h"
#include "esp_err.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "sensor_isr.hpp"

static const char* TAG = "bunny";

namespace bnyfw {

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
    return detail::install_gpio_event_isr(bny_pins::PIN_INA_ALERT, GPIO_INTR_NEGEDGE, &InaTask::alert_isr, this, true);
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
