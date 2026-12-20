#pragma once
// Pinmap (U6/U8 headers on DevKitC-3); pin intent in mainboard/kicad/bunny_mainboard.expected.json.
#include "driver/gpio.h" // plus the HAL type headers: includable from components without bus drivers
#include "hal/i2c_types.h"
#include "hal/uart_types.h"
#include <array>
#include <cstddef>
#include <cstdint>

namespace bnyfw::pins {

inline constexpr gpio_num_t kServoEn = GPIO_NUM_2;  // rail off through reset (ext. pull-down)
inline constexpr gpio_num_t kDispSck = GPIO_NUM_12; // SPI2 IO MUX
inline constexpr gpio_num_t kDispMosi = GPIO_NUM_11;
inline constexpr gpio_num_t kDispCs = GPIO_NUM_10;
inline constexpr gpio_num_t kDispDc = GPIO_NUM_9;
inline constexpr gpio_num_t kDispRst = GPIO_NUM_14;
inline constexpr gpio_num_t kDispBl = GPIO_NUM_15;
inline constexpr gpio_num_t kImuSck = GPIO_NUM_16; // SPI3 via matrix (own host)
inline constexpr gpio_num_t kImuMosi = GPIO_NUM_17;
inline constexpr gpio_num_t kImuMiso = GPIO_NUM_18;
inline constexpr gpio_num_t kImuCs = GPIO_NUM_19;
inline constexpr gpio_num_t kImuInt1 = GPIO_NUM_8; // LSM6DSV16X data-ready interrupt input
inline constexpr gpio_num_t kI2cSda = GPIO_NUM_6;  // INA226 (addr 0x40, A0/A1=GND on board)
inline constexpr gpio_num_t kI2cScl = GPIO_NUM_7;
inline constexpr gpio_num_t kInaAlert = GPIO_NUM_3;   // INA226 ALERT, active-low, board pull-up
inline constexpr gpio_num_t kBusLTx = GPIO_NUM_38;    // UART1 via matrix, to SN74LV4T125 @ 5 V
inline constexpr gpio_num_t kBusLRx = GPIO_NUM_39;    // UART1 via matrix
inline constexpr gpio_num_t kBusLTxEnN = GPIO_NUM_40; // active-low 1OE#, 10 k pull-up on board
inline constexpr gpio_num_t kBusRTx = GPIO_NUM_42;    // UART2 via matrix
inline constexpr gpio_num_t kBusRRx = GPIO_NUM_43;    // UART2 via matrix
inline constexpr gpio_num_t kBusRTxEnN = GPIO_NUM_35; // active-low 2OE#, 10 k pull-up on board
inline constexpr gpio_num_t kEarLPwm = GPIO_NUM_44;   // LEDC 50 Hz
inline constexpr gpio_num_t kEarRPwm = GPIO_NUM_45;   // LEDC 50 Hz

[[nodiscard]] constexpr std::uint64_t pin_mask(gpio_num_t pin) {
    return 1ULL << static_cast<unsigned>(pin);
}
[[nodiscard]] constexpr int pin_number(gpio_num_t pin) {
    return static_cast<int>(pin);
}

struct ServoBusPins {
    uart_port_t uart;
    gpio_num_t tx;
    gpio_num_t rx;
    gpio_num_t tx_en_n; // active-low OE#
};

inline constexpr std::size_t kServosPerBus = 5;
inline constexpr std::size_t kServoCount = 2 * kServosPerBus;

// Bus L first (servo ids 1..5), then bus R (ids 1..5 mapped to fault bits 5..9).
inline constexpr std::array<ServoBusPins, 2> kServoBuses{{
    {UART_NUM_1, kBusLTx, kBusLRx, kBusLTxEnN},
    {UART_NUM_2, kBusRTx, kBusRRx, kBusRTxEnN},
}};

inline constexpr i2c_port_t kInaI2cPort = I2C_NUM_0;

consteval bool all_pins_unique() {
    constexpr std::array<gpio_num_t, 23> pins = {kServoEn, kDispSck, kDispMosi,  kDispCs,  kDispDc, kDispRst,
                                                 kDispBl,  kImuSck,  kImuMosi,   kImuMiso, kImuCs,  kImuInt1,
                                                 kI2cSda,  kI2cScl,  kInaAlert,  kBusLTx,  kBusLRx, kBusLTxEnN,
                                                 kBusRTx,  kBusRRx,  kBusRTxEnN, kEarLPwm, kEarRPwm};
    for (std::size_t i = 0; i < pins.size(); ++i)
        for (std::size_t j = i + 1; j < pins.size(); ++j)
            if (pins[i] == pins[j]) return false;
    return true;
}
static_assert(all_pins_unique());

} // namespace bnyfw::pins
