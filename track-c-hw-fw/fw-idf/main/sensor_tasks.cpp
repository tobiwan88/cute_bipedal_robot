#include "sensor_tasks.hpp"

#include "driver/i2c_master.h"
#include "driver/spi_master.h"
#include "esp_err.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include <cstdint>

static const char* TAG = "bunny";

namespace bnyfw {

ImuTask::ImuTask(SharedState& shared) : shared_(shared) {}

void ImuTask::task_entry(void* arg) {
    auto* self = static_cast<ImuTask*>(arg);
    if (self) self->run();
}

// Period note: pdMS_TO_TICKS(1) is 0 at the configured 100 Hz tick, so the
// period is clamped to 1 tick (10 ms actual) until the tick rate is raised.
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

    TickType_t period = pdMS_TO_TICKS(1);
    if (period == 0) period = 1; // 100 Hz tick: 1 ms is below one tick
    TickType_t last_wake = xTaskGetTickCount();
    for (;;) {
        lsm_state_t s{};
        if (lsm_read(&hal_, &s) == 0 && s.ok) {
            shared_.publish_imu(s);
        }
        (void)xTaskDelayUntil(&last_wake, period);
    }
}

InaTask::InaTask(SharedState& shared) : shared_(shared) {}

void InaTask::task_entry(void* arg) {
    auto* self = static_cast<InaTask*>(arg);
    if (self) self->run();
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

    TickType_t last_wake = xTaskGetTickCount();
    for (;;) {
        ina_state_t s{};
        if (ina_read(&hal_, &ina_cfg, &s) == 0 && s.ok) {
            shared_.publish_ina(s);
        }
        (void)xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(100));
    }
}

} // namespace bnyfw
