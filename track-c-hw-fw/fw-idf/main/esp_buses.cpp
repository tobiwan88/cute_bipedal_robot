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

bny::BusFailure failure_from(esp_err_t rc) {
    return bny::bus_failure(rc == ESP_ERR_TIMEOUT ? bny::BusError::Timeout : bny::BusError::Nack);
}

// ESP-IDF APIs speak uint8_t*; std::byte has the same object representation.
constexpr const uint8_t* bytes_of(std::span<const std::byte> s) {
    return reinterpret_cast<const uint8_t*>(s.data());
}
constexpr uint8_t* bytes_of(std::span<std::byte> s) {
    return reinterpret_cast<uint8_t*>(s.data());
}

} // namespace

bny::BusResult<void> EspSpiBus::transfer(std::span<const std::byte> tx, std::span<std::byte> rx) {
    if (!dev_ || tx.empty() || tx.size() != rx.size()) {
        return std::unexpected(bny::bus_failure(bny::BusError::ShortTransfer));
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
    if (!dev_ || tx.empty()) return std::unexpected(bny::bus_failure(bny::BusError::ShortTransfer));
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
    en.pin_bit_mask = 1ULL << (int)tx_en_n;
    en.mode = GPIO_MODE_OUTPUT;
    en.pull_up_en = GPIO_PULLUP_DISABLE;
    en.pull_down_en = GPIO_PULLDOWN_DISABLE;
    en.intr_type = GPIO_INTR_DISABLE;
    if (gpio_config(&en) != ESP_OK) return std::unexpected(bny::bus_failure(bny::BusError::Nack));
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
    if (uart_param_config(uart, &cfg) != ESP_OK) return std::unexpected(bny::bus_failure(bny::BusError::Nack));
    if (uart_driver_install(uart, kUartRxBuf, kUartTxBuf, 0, nullptr, 0) != ESP_OK) {
        return std::unexpected(bny::bus_failure(bny::BusError::Nack));
    }
    if (uart_set_pin(uart, (int)tx_pin, (int)rx_pin, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE) != ESP_OK) {
        return std::unexpected(bny::bus_failure(bny::BusError::Nack));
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
    if (written != (int)data.size() || tx_rc != ESP_OK) {
        return std::unexpected(bny::bus_failure(bny::BusError::ShortTransfer));
    }
    return {};
}

bny::BusResult<std::size_t> EspUartBus::read(std::span<std::byte> data, bny::Microseconds timeout) {
    const int64_t deadline_us = esp_timer_get_time() + timeout.value;
    std::size_t filled = 0;
    while (filled < data.size()) {
        const int64_t remaining_us = deadline_us - esp_timer_get_time();
        if (remaining_us <= 0) break;
        // timeout_us -> ticks, rounded up, at least 1 tick (the STS driver
        // asks 600 us; at the 1 kHz tick that is 1 tick = 1 ms).
        uint32_t ticks = static_cast<uint32_t>((((uint64_t)remaining_us * configTICK_RATE_HZ) + 999999u) / 1000000u);
        if (ticks == 0) ticks = 1;
        const int got = uart_read_bytes(uart_, bytes_of(data) + filled, (uint32_t)(data.size() - filled), ticks);
        if (got < 0) break;
        filled += (std::size_t)got;
    }
    return filled; // short count is data for the driver, not a failure here
}

} // namespace bnyfw
