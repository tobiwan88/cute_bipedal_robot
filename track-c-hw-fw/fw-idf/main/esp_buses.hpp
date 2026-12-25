#pragma once
// ESP-IDF adapters for the fw-common bus concepts (bny_bus.hpp): SPI device (IMU), I2C device (INA226), and UART
// with the active-low TX_EN_N direction pin (STS half-duplex buses). Handles are borrowed; Board owns them.
#include "bny_bus.hpp"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/spi_master.h"
#include "driver/uart.h"
#include "esp_err.h"
#include <cstddef>
#include <span>

namespace bnyfw {

[[nodiscard]] inline bny::BusFailure failure_from(esp_err_t rc) {
    switch (rc) {
    case ESP_ERR_TIMEOUT:
        return bny::bus_failure(bny::BusError::Timeout);
    case ESP_ERR_INVALID_ARG:
    case ESP_ERR_INVALID_SIZE:
        return bny::bus_failure(bny::BusError::InvalidArgument);
    default:
        return bny::bus_failure(bny::BusError::Nack);
    }
}

class EspSpiBus {
   public:
    explicit EspSpiBus(spi_device_handle_t dev) : dev_(dev) {}

    [[nodiscard]] bny::BusResult<void> transfer(std::span<const std::byte> tx, std::span<std::byte> rx);

   private:
    spi_device_handle_t dev_;
};

class EspI2cBus {
   public:
    EspI2cBus(i2c_master_dev_handle_t dev, bny::I2cAddress address) : dev_(dev), address_(address) {}

    [[nodiscard]] bny::BusResult<void>
    transfer(bny::I2cAddress addr, std::span<const std::byte> tx, std::span<std::byte> rx);

   private:
    i2c_master_dev_handle_t dev_;
    bny::I2cAddress address_;
};

class EspUartBus {
   public:
    EspUartBus() = default;
    EspUartBus(uart_port_t uart, gpio_num_t tx_en_n) : uart_(uart), tx_en_n_(tx_en_n) {}

    // Install the UART driver (1 Mbaud 8N1, matrix pins) and switch TX_EN_N
    // to RX (high) before the UART takes the pins, so the bus stays in RX
    // through install whatever the TX line does meanwhile.
    [[nodiscard]] static bny::BusResult<EspUartBus>
    open(uart_port_t uart, gpio_num_t tx_pin, gpio_num_t rx_pin, gpio_num_t tx_en_n);

    [[nodiscard]] bny::BusResult<void> write(std::span<const std::byte> data);
    [[nodiscard]] bny::BusResult<std::size_t> read(std::span<std::byte> data, bny::Microseconds timeout);
    void discard_input();

   private:
    uart_port_t uart_ = UART_NUM_0;
    gpio_num_t tx_en_n_ = GPIO_NUM_NC;
};

static_assert(bny::SpiBus<EspSpiBus>);
static_assert(bny::I2cBus<EspI2cBus>);
static_assert(bny::UartBus<EspUartBus>);

} // namespace bnyfw
