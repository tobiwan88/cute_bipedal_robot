#include "board.hpp"

#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_check.h"
#include "esp_err.h"
#include "esp_ipc.h"
#include "esp_log.h"
#include "pins.hpp"
#include "tasks.hpp"
#include <utility>

namespace bnyfw {
namespace {

constexpr const char* kTag = "board";
constexpr int kImuSpiClockHz = 4'000'000;
constexpr int kInaI2cClockHz = 100'000;
constexpr int kInaProbeTimeoutMs = 100;
constexpr std::uint32_t kInaGlitchFilterCycles = 7;
constexpr std::uint32_t kEarPwmHz = 50;

} // namespace
esp_err_t Board::init_servo_en() {
    gpio_config_t en{};
    en.pin_bit_mask = pins::pin_mask(pins::kServoEn);
    en.mode = GPIO_MODE_OUTPUT;
    en.pull_up_en = GPIO_PULLUP_DISABLE;
    en.pull_down_en = GPIO_PULLDOWN_DISABLE;
    en.intr_type = GPIO_INTR_DISABLE;
    ESP_RETURN_ON_ERROR(gpio_config(&en), kTag, "servo enable pin");
    return gpio_set_level(pins::kServoEn, 0);
}

esp_err_t Board::init_gpio_isr_service() {
    esp_err_t result = ESP_FAIL;
    ESP_RETURN_ON_ERROR(esp_ipc_call_blocking(
                            tasks::kCoreControl,
                            [](void* out) { *static_cast<esp_err_t*>(out) = gpio_install_isr_service(0); },
                            &result),
                        kTag,
                        "isr service ipc");
    return result;
}

esp_err_t Board::init_ears() {
    ledc_timer_config_t timer{};
    timer.speed_mode = LEDC_LOW_SPEED_MODE;
    timer.duty_resolution = LEDC_TIMER_10_BIT;
    timer.timer_num = LEDC_TIMER_0;
    timer.freq_hz = kEarPwmHz;
    timer.clk_cfg = LEDC_AUTO_CLK;
    ESP_RETURN_ON_ERROR(ledc_timer_config(&timer), kTag, "ear timer");
    constexpr std::array ear_pins{pins::kEarLPwm, pins::kEarRPwm};
    constexpr std::array channels{LEDC_CHANNEL_0, LEDC_CHANNEL_1};
    for (std::size_t i = 0; i < ear_pins.size(); ++i) {
        ledc_channel_config_t ch{};
        ch.gpio_num = static_cast<int>(ear_pins[i]);
        ch.speed_mode = LEDC_LOW_SPEED_MODE;
        ch.channel = channels[i];
        ch.timer_sel = LEDC_TIMER_0;
        ch.duty = 0;
        ch.hpoint = 0;
        ESP_RETURN_ON_ERROR(ledc_channel_config(&ch), kTag, "ear channel");
    }
    ESP_LOGI(kTag, "ears idle (duty 0)");
    return ESP_OK;
}

bny::BusResult<void> Board::init_imu() {
    spi_bus_config_t bus{};
    bus.mosi_io_num = pins::kImuMosi;
    bus.miso_io_num = pins::kImuMiso;
    bus.sclk_io_num = pins::kImuSck;
    bus.quadwp_io_num = GPIO_NUM_NC;
    bus.quadhd_io_num = GPIO_NUM_NC;
    if (const esp_err_t rc = spi_bus_initialize(SPI3_HOST, &bus, SPI_DMA_CH_AUTO); rc != ESP_OK) {
        return std::unexpected(failure_from(rc));
    }
    spi_device_interface_config_t dev{};
    dev.clock_speed_hz = kImuSpiClockHz;
    dev.mode = 3; // LSM6DSV16X: CPOL=1, CPHA=1
    dev.spics_io_num = pins::pin_number(pins::kImuCs);
    dev.queue_size = 1;
    if (const esp_err_t rc = spi_bus_add_device(SPI3_HOST, &dev, &imu_dev_); rc != ESP_OK) {
        spi_bus_free(SPI3_HOST);
        return std::unexpected(failure_from(rc));
    }
    imu_bus_.emplace(imu_dev_);
    imu_.emplace(*imu_bus_);
    return {};
}

bny::BusResult<void> Board::init_ina() {
    i2c_master_bus_config_t cfg{};
    cfg.i2c_port = pins::kInaI2cPort;
    cfg.sda_io_num = pins::kI2cSda;
    cfg.scl_io_num = pins::kI2cScl;
    cfg.clk_source = I2C_CLK_SRC_DEFAULT;
    cfg.glitch_ignore_cnt = kInaGlitchFilterCycles;
    cfg.flags.enable_internal_pullup = true; // fallback if board pull-ups are unpowered
    if (const esp_err_t rc = i2c_new_master_bus(&cfg, &ina_i2c_bus_); rc != ESP_OK) {
        return std::unexpected(failure_from(rc));
    }
    const esp_err_t ack = i2c_master_probe(ina_i2c_bus_, bny::kInaAddress.value, kInaProbeTimeoutMs);
    ESP_LOGI(kTag, "ina226: addr 0x%02X %s", bny::kInaAddress.value, ack == ESP_OK ? "ACK" : "no ACK");

    i2c_device_config_t dev{};
    dev.dev_addr_length = I2C_ADDR_BIT_LEN_7;
    dev.device_address = bny::kInaAddress.value;
    dev.scl_speed_hz = kInaI2cClockHz;
    if (const esp_err_t rc = i2c_master_bus_add_device(ina_i2c_bus_, &dev, &ina_dev_); rc != ESP_OK) {
        return std::unexpected(failure_from(rc));
    }
    ina_bus_.emplace(ina_dev_, bny::kInaAddress);
    ina_.emplace(*ina_bus_, bny::InaConfig{});
    return {};
}

bny::BusResult<void> Board::init_servo_buses() {
    std::array<EspUartBus, 2> buses;
    for (std::size_t i = 0; i < pins::kServoBuses.size(); ++i) {
        const auto& bus_pins = pins::kServoBuses[i];
        auto opened = EspUartBus::open(bus_pins.uart, bus_pins.tx, bus_pins.rx, bus_pins.tx_en_n);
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
