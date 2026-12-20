#include "esp_buses.hpp"

#include "esp_err.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <cstdint>

namespace bnyfw {
namespace {

constexpr int kI2cTimeoutMs = 100;
constexpr int kStsBaud = 1000000;
// Buffering: uart_driver_install in IDF6 has no DMA mode (the DMA UHCI
// controller is a separate driver with its own packet API, built for bulk
// streams). The standard driver gives interrupt-driven HW FIFO + RX/TX ring
// buffers, which is plenty for 6-byte ping replies and <64-byte sync packets
// at 1 Mbaud, so we install 256 B ring buffers each way.
constexpr int kUartRxBuf = 256;
constexpr int kUartTxBuf = 256;

// ESP-IDF APIs speak uint8_t*; std::byte has the same object representation.
constexpr const std::uint8_t* bytes_of(std::span<const std::byte> s) {
    return reinterpret_cast<const std::uint8_t*>(s.data());
}
constexpr std::uint8_t* bytes_of(std::span<std::byte> s) {
    return reinterpret_cast<std::uint8_t*>(s.data());
}

} // namespace

bny::BusResult<void> EspSpiBus::transfer(std::span<const std::byte> tx, std::span<std::byte> rx) {
    if (!dev_ || tx.empty() || tx.size() != rx.size()) {
        return std::unexpected(bny::bus_failure(bny::BusError::InvalidArgument));
    }
    spi_transaction_t t{};
    t.length = static_cast<int>(tx.size() * 8);
    t.tx_buffer = bytes_of(tx);
    t.rx_buffer = bytes_of(rx);
    const esp_err_t rc = spi_device_polling_transmit(dev_, &t); // short frames: cheaper than the interrupt round trip
    if (rc != ESP_OK) return std::unexpected(failure_from(rc));
    return {};
}

bny::BusResult<void> EspI2cBus::transfer(bny::I2cAddress addr, std::span<const std::byte> tx, std::span<std::byte> rx) {
    if (!dev_ || tx.empty()) return std::unexpected(bny::bus_failure(bny::BusError::InvalidArgument));
    if (addr != address_) return std::unexpected(bny::bus_failure(bny::BusError::BadAddress));
    esp_err_t rc;
    if (rx.empty()) {
        rc = i2c_master_transmit(dev_, bytes_of(tx), tx.size(), kI2cTimeoutMs);
    } else {
        rc = i2c_master_transmit_receive(dev_, bytes_of(tx), tx.size(), bytes_of(rx), rx.size(), kI2cTimeoutMs);
    }
    if (rc != ESP_OK) return std::unexpected(failure_from(rc));
    return {};
}

bny::BusResult<EspUartBus>
EspUartBus::open(uart_port_t uart, gpio_num_t tx_pin, gpio_num_t rx_pin, gpio_num_t tx_en_n) {
    if (tx_en_n == GPIO_NUM_NC) return std::unexpected(bny::bus_failure(bny::BusError::InvalidArgument));

    gpio_config_t en{};
    en.pin_bit_mask = 1ULL << static_cast<int>(tx_en_n);
    en.mode = GPIO_MODE_OUTPUT;
    en.pull_up_en = GPIO_PULLUP_DISABLE;
    en.pull_down_en = GPIO_PULLDOWN_DISABLE;
    en.intr_type = GPIO_INTR_DISABLE;
    if (gpio_config(&en) != ESP_OK) return std::unexpected(bny::bus_failure(bny::BusError::DriverInit));
    gpio_set_level(tx_en_n, 1); // RX, TX buffer Hi-Z

    uart_config_t cfg{};
    cfg.baud_rate = kStsBaud;
    cfg.data_bits = UART_DATA_8_BITS;
    cfg.parity = UART_PARITY_DISABLE;
    cfg.stop_bits = UART_STOP_BITS_1;
    cfg.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
    cfg.rx_flow_ctrl_thresh = 0;
    cfg.rx_glitch_filt_thresh = 0;
    cfg.source_clk = UART_SCLK_DEFAULT;
    if (uart_param_config(uart, &cfg) != ESP_OK) return std::unexpected(bny::bus_failure(bny::BusError::DriverInit));
    if (uart_driver_install(uart, kUartRxBuf, kUartTxBuf, 0, nullptr, 0) != ESP_OK) {
        return std::unexpected(bny::bus_failure(bny::BusError::DriverInit));
    }
    if (uart_set_pin(
            uart, static_cast<int>(tx_pin), static_cast<int>(rx_pin), UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE) !=
        ESP_OK) {
        return std::unexpected(bny::bus_failure(bny::BusError::DriverInit));
    }
    return EspUartBus(uart, tx_en_n);
}

void EspUartBus::discard_input() {
    uart_flush_input(uart_);
}

bny::BusResult<void> EspUartBus::write(std::span<const std::byte> data) {
    if (data.empty()) return std::unexpected(bny::bus_failure(bny::BusError::ShortTransfer));
    gpio_set_level(tx_en_n_, 0); // TX enabled (1OE# low)
    const int written = uart_write_bytes(uart_, bytes_of(data), data.size());
    TickType_t wait_ticks = pdMS_TO_TICKS(10); // >> longest packet at 1 Mbaud
    if (wait_ticks == 0) wait_ticks = 1;
    const esp_err_t tx_rc = uart_wait_tx_done(uart_, wait_ticks);
    gpio_set_level(tx_en_n_, 1); // back to RX before any reply can arrive
    if (written != static_cast<int>(data.size()) || tx_rc != ESP_OK) {
        return std::unexpected(bny::bus_failure(bny::BusError::ShortTransfer));
    }
    return {};
}

bny::BusResult<std::size_t> EspUartBus::read(std::span<std::byte> data, bny::Microseconds timeout) {
    const std::int64_t deadline_us = esp_timer_get_time() + timeout.value;
    std::size_t filled = 0;
    while (filled < data.size()) {
        const std::int64_t remaining_us = deadline_us - esp_timer_get_time();
        if (remaining_us <= 0) break;
        // Round up to whole ticks (at least one); a wake with no bytes loops until the deadline.
        std::uint32_t ticks = static_cast<std::uint32_t>(
            ((static_cast<std::uint64_t>(remaining_us) * configTICK_RATE_HZ) + 999999u) / 1000000u);
        if (ticks == 0) ticks = 1;
        const int got =
            uart_read_bytes(uart_, bytes_of(data) + filled, static_cast<std::uint32_t>(data.size() - filled), ticks);
        if (got < 0) break;
        filled += static_cast<std::size_t>(got);
    }
    return filled; // short count is data for the driver, not a failure here
}

} // namespace bnyfw
