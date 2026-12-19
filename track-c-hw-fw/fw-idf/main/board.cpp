#include "board.hpp"

#include "bny_log.hpp"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_err.h"
#include "pins.hpp"
#include <utility>

static const char* TAG = "board"; // log module tag

namespace bnyfw {
namespace {

bny::BusFailure failure_from(esp_err_t rc) {
    return bny::bus_failure(rc == ESP_ERR_TIMEOUT ? bny::BusError::Timeout : bny::BusError::Nack);
}

} // namespace

void Board::init_servo_en() {
    gpio_config_t en{};
    en.pin_bit_mask = 1ULL << (int)bny_pins::PIN_SERVO_EN;
    en.mode = GPIO_MODE_OUTPUT;
    en.pull_up_en = GPIO_PULLUP_DISABLE;
    en.pull_down_en = GPIO_PULLDOWN_DISABLE;
    en.intr_type = GPIO_INTR_DISABLE;
    ESP_ERROR_CHECK(gpio_config(&en));
    gpio_set_level(bny_pins::PIN_SERVO_EN, 0);
}

void Board::init_ears() {
    ledc_timer_config_t timer{};
    timer.speed_mode = LEDC_LOW_SPEED_MODE;
    timer.duty_resolution = LEDC_TIMER_10_BIT;
    timer.timer_num = LEDC_TIMER_0;
    timer.freq_hz = 50;
    timer.clk_cfg = LEDC_AUTO_CLK;
    ESP_ERROR_CHECK(ledc_timer_config(&timer));
    const gpio_num_t pins[2] = {bny_pins::PIN_EAR_L_PWM, bny_pins::PIN_EAR_R_PWM};
    const ledc_channel_t chans[2] = {LEDC_CHANNEL_0, LEDC_CHANNEL_1};
    for (int i = 0; i < 2; ++i) {
        ledc_channel_config_t ch{};
        ch.gpio_num = (int)pins[i];
        ch.speed_mode = LEDC_LOW_SPEED_MODE;
        ch.channel = chans[i];
        ch.timer_sel = LEDC_TIMER_0;
        ch.duty = 0;
        ch.hpoint = 0;
        ESP_ERROR_CHECK(ledc_channel_config(&ch));
    }
    BNY_LOGI(TAG, "ears idle (duty 0)");
}

bny::BusResult<void> Board::init_imu() {
    spi_bus_config_t bus{};
    bus.mosi_io_num = bny_pins::PIN_IMU_MOSI;
    bus.miso_io_num = bny_pins::PIN_IMU_MISO;
    bus.sclk_io_num = bny_pins::PIN_IMU_SCK;
    bus.quadwp_io_num = GPIO_NUM_NC;
    bus.quadhd_io_num = GPIO_NUM_NC;
    if (const esp_err_t rc =
            spi_bus_initialize(static_cast<spi_host_device_t>(bny_pins::kImuSpiHost), &bus, SPI_DMA_CH_AUTO);
        rc != ESP_OK) {
        return std::unexpected(failure_from(rc));
    }
    spi_device_interface_config_t dev{};
    dev.clock_speed_hz = 1000000;
    dev.mode = 3; // LSM6DSV16X: CPOL=1, CPHA=1
    dev.spics_io_num = (int)bny_pins::PIN_IMU_CS;
    dev.queue_size = 1;
    if (const esp_err_t rc = spi_bus_add_device(static_cast<spi_host_device_t>(bny_pins::kImuSpiHost), &dev, &imu_dev_);
        rc != ESP_OK) {
        return std::unexpected(failure_from(rc));
    }
    imu_bus_.emplace(imu_dev_);
    imu_.emplace(*imu_bus_);
    return {};
}

bny::BusResult<void> Board::init_ina() {
    i2c_master_bus_config_t cfg{};
    cfg.i2c_port = static_cast<i2c_port_t>(bny_pins::kInaI2cPort);
    cfg.sda_io_num = bny_pins::PIN_I2C_SDA;
    cfg.scl_io_num = bny_pins::PIN_I2C_SCL;
    cfg.clk_source = I2C_CLK_SRC_DEFAULT;
    cfg.glitch_ignore_cnt = 7;
    cfg.flags.enable_internal_pullup = true; // fallback if board pull-ups are unpowered
    if (const esp_err_t rc = i2c_new_master_bus(&cfg, &ina_i2c_bus_); rc != ESP_OK) {
        return std::unexpected(failure_from(rc));
    }
    const esp_err_t ack = i2c_master_probe(ina_i2c_bus_, bny::kInaAddress.value, 100);
    BNY_LOGI(TAG, "ina226: addr 0x%02X %s", bny::kInaAddress.value, ack == ESP_OK ? "ACK" : "no ACK");

    i2c_device_config_t dev{};
    dev.dev_addr_length = I2C_ADDR_BIT_LEN_7;
    dev.device_address = bny::kInaAddress.value;
    dev.scl_speed_hz = 100000;
    if (const esp_err_t rc = i2c_master_bus_add_device(ina_i2c_bus_, &dev, &ina_dev_); rc != ESP_OK) {
        return std::unexpected(failure_from(rc));
    }
    ina_bus_.emplace(ina_dev_, bny::kInaAddress);
    // Mainboard shunt 2 mOhm, full-scale 16 A.
    ina_.emplace(*ina_bus_,
                 bny::InaConfig{.address = bny::kInaAddress,
                                .full_scale_current = bny::Amps{16.0f},
                                .shunt_resistance = bny::Ohms{0.002f}});
    return {};
}

bny::BusResult<void> Board::init_servo_buses() {
    std::array<EspUartBus, 2> buses;
    for (std::size_t i = 0; i < bny_pins::kServoBuses.size(); ++i) {
        const auto& pins = bny_pins::kServoBuses[i];
        auto opened = EspUartBus::open(static_cast<uart_port_t>(pins.uart), pins.tx, pins.rx, pins.tx_en_n);
        if (!opened) return std::unexpected(opened.error());
        buses[i] = std::move(*opened);
    }
    servo_bus_objs_.emplace(std::move(buses));
    auto& objs = *servo_bus_objs_;
    sts_.emplace(
        std::array<bny::StsBus<EspUartBus>, 2>{bny::StsBus<EspUartBus>(objs[0]), bny::StsBus<EspUartBus>(objs[1])});
    return {};
}

} // namespace bnyfw
