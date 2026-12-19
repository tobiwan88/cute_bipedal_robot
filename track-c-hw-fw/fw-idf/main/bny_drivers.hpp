#pragma once
// IDF HAL adapters for the fw-common drivers: bind handles, translate return
// codes to the fw-common contracts, nothing else (no logic, no logging).
//   lsm_hal_t.xfer:      bytes transferred, or <0 (cs/mode/clock = SPI device cfg)
//   ina_hal_t.reg_*:     0 = ok, <0 = bus error
//   sts_hal_t.write:     bytes written, or <0
//   sts_hal_t.read:      bytes read (0 on driver error/timeout)
// Each wrapper owns its ctx and the fw-common hal struct side by side;
// hal.ctx always points at the wrapper's own ctx member. Wrappers are
// non-copyable/non-movable (the self-pointer would dangle after a move) and
// are bound in place by the init functions: pass a member of the long-lived
// task object, never a temporary.
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/spi_master.h"
#include "driver/uart.h"
#include "esp_err.h"
#include "ina226.h"
#include "lsm6dsv16x.h"
#include "sts_bus.h"
#include <cstddef>
#include <cstdint>

namespace bnyhw {

struct LsmSpiCtx {
    spi_device_handle_t dev = nullptr;
};

struct InaI2cCtx {
    i2c_master_dev_handle_t dev = nullptr;
    uint8_t addr = INA_ADDR_DEFAULT; // bound at i2c_master_bus_add_device time
};

struct StsUartCtx {
    uart_port_t uart = UART_NUM_0;
    gpio_num_t tx_en_n = GPIO_NUM_NC; // active-low 1OE#: low = TX enabled, high = RX
};

struct LsmHal {
    LsmSpiCtx ctx{};
    lsm_hal_t hal{};
    LsmHal() = default;
    LsmHal(const LsmHal&) = delete;
    LsmHal(LsmHal&&) = delete;
    LsmHal& operator=(const LsmHal&) = delete;
    LsmHal& operator=(LsmHal&&) = delete;
};

struct InaHal {
    InaI2cCtx ctx{};
    ina_hal_t hal{};
    InaHal() = default;
    InaHal(const InaHal&) = delete;
    InaHal(InaHal&&) = delete;
    InaHal& operator=(const InaHal&) = delete;
    InaHal& operator=(InaHal&&) = delete;
};

struct StsHal {
    StsUartCtx ctx{};
    sts_hal_t hal{};
    StsHal() = default;
    StsHal(const StsHal&) = delete;
    StsHal(StsHal&&) = delete;
    StsHal& operator=(const StsHal&) = delete;
    StsHal& operator=(StsHal&&) = delete;
};

// Bind an already-added SPI3 device (1 MHz, mode 3, CS GPIO19) in place.
[[nodiscard]] bool lsm_spi_hal_init(LsmHal& out, spi_device_handle_t dev);

// Bind an already-added I2C device (addr 0x40, 100 kHz) in place. addr must
// match the address the device handle was created with.
[[nodiscard]] bool ina_i2c_hal_init(InaHal& out, i2c_master_dev_handle_t dev, uint8_t addr);

// Install the UART driver (1 Mbaud 8N1, matrix pins tx/rx, TX_EN_N output) and
// bind in place. write() drives tx_en_n low for the transfer, high (RX) after.
[[nodiscard]] bool
sts_uart_init(StsHal& out, uart_port_t uart, gpio_num_t tx_pin, gpio_num_t rx_pin, gpio_num_t tx_en_n);

} // namespace bnyhw
