#pragma once
// ESP-IDF bus adapters implementing the fw-common bus concepts (bny_bus.hpp):
//   EspSpiBus   — SPI device handle, full-duplex transfer per call
//   EspI2cBus   — I2C master device bound to one address (INA226)
//   EspUartBus  — UART + active-low TX_EN_N for the STS half-duplex buses
// These are plain value objects (handles + pins, no self-referential
// state): freely movable, no void* ctx, no function pointers. The
// device/bus handles are borrowed — Board owns their lifetime.
#include "bny_bus.hpp"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/spi_master.h"
#include "driver/uart.h"
#include <cstddef>
#include <span>

namespace bnyfw {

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

   private:
    uart_port_t uart_ = UART_NUM_0;
    gpio_num_t tx_en_n_ = GPIO_NUM_NC;
};

// The adapters are used as buses by construction (Board); assert it here so a
// signature drift against the fw-common concepts fails at this boundary with
// a readable message instead of a deep template backtrace.
static_assert(bny::SpiBus<EspSpiBus>);
static_assert(bny::I2cBus<EspI2cBus>);
static_assert(bny::UartBus<EspUartBus>);

} // namespace bnyfw
