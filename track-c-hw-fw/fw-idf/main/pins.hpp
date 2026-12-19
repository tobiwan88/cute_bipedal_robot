#pragma once
// Pinmap (U6/U8 headers on DevKitC-3): D30, pin intent in mainboard/kicad/bunny_mainboard.expected.json.
// Individual pins plus the grouped bus configs the Board builds from, so a
// bus's host+channels+pins live in exactly one place.
#include "driver/gpio.h" // the only ESP header: keeps this includable from components without bus drivers
#include <array>
#include <cstddef>

namespace bny_pins {

inline constexpr gpio_num_t PIN_SERVO_EN = GPIO_NUM_2;  // rail off through reset (ext. pull-down)
inline constexpr gpio_num_t PIN_DISP_SCK = GPIO_NUM_12; // SPI2 IO MUX
inline constexpr gpio_num_t PIN_DISP_MOSI = GPIO_NUM_11;
inline constexpr gpio_num_t PIN_DISP_CS = GPIO_NUM_10;
inline constexpr gpio_num_t PIN_DISP_DC = GPIO_NUM_9;
inline constexpr gpio_num_t PIN_DISP_RST = GPIO_NUM_14;
inline constexpr gpio_num_t PIN_DISP_BL = GPIO_NUM_15;
inline constexpr gpio_num_t PIN_IMU_SCK = GPIO_NUM_16; // SPI3 via matrix (own host)
inline constexpr gpio_num_t PIN_IMU_MOSI = GPIO_NUM_17;
inline constexpr gpio_num_t PIN_IMU_MISO = GPIO_NUM_18;
inline constexpr gpio_num_t PIN_IMU_CS = GPIO_NUM_19;
inline constexpr gpio_num_t PIN_IMU_INT1 = GPIO_NUM_8; // LSM6DSV16X data-ready interrupt input (R2)
inline constexpr gpio_num_t PIN_I2C_SDA = GPIO_NUM_6;  // INA226 (addr 0x40, A0/A1=GND on board)
inline constexpr gpio_num_t PIN_I2C_SCL = GPIO_NUM_7;
inline constexpr gpio_num_t PIN_INA_ALERT = GPIO_NUM_3;      // INA226 ALERT, active-low, board pull-up (R2)
inline constexpr gpio_num_t PIN_BUS_L_TX = GPIO_NUM_38;      // UART1 via matrix, to SN74LV4T125 @ 5 V
inline constexpr gpio_num_t PIN_BUS_L_RX = GPIO_NUM_39;      // UART1 via matrix
inline constexpr gpio_num_t PIN_BUS_L_TX_EN_N = GPIO_NUM_40; // active-low 1OE#, 10 k pull-up on board
inline constexpr gpio_num_t PIN_BUS_R_TX = GPIO_NUM_42;      // UART2 via matrix
inline constexpr gpio_num_t PIN_BUS_R_RX = GPIO_NUM_43;      // UART2 via matrix
inline constexpr gpio_num_t PIN_BUS_R_TX_EN_N = GPIO_NUM_35; // active-low 2OE#, 10 k pull-up on board
inline constexpr gpio_num_t PIN_EAR_L_PWM = GPIO_NUM_44;     // LEDC 50 Hz
inline constexpr gpio_num_t PIN_EAR_R_PWM = GPIO_NUM_45;     // LEDC 50 Hz

struct ServoBusPins {
    int uart; // uart_port_t value, cast by Board
    gpio_num_t tx;
    gpio_num_t rx;
    gpio_num_t tx_en_n; // active-low OE#
};

// Bus L first (servo ids 1..5), then bus R (ids 1..5 mapped to fault bits 5..9).
inline constexpr std::array<ServoBusPins, 2> kServoBuses{{
    {1, PIN_BUS_L_TX, PIN_BUS_L_RX, PIN_BUS_L_TX_EN_N}, // UART_NUM_1
    {2, PIN_BUS_R_TX, PIN_BUS_R_RX, PIN_BUS_R_TX_EN_N}, // UART_NUM_2
}};

inline constexpr int kImuSpiHost = 3; // SPI3_HOST, cast by Board
inline constexpr int kInaI2cPort = 0; // I2C_NUM_0, cast by Board

// Task core pinning (R2): core0 already hosts main + NimBLE; control-critical
// tasks (estimator/IMU + policy control) run pinned on core1.
inline constexpr int kCoreIo = 0;
inline constexpr int kCoreControl = 1;

// R4: every assigned GPIO exactly once (incl. IMU_INT1=8, INA_ALERT=3).
consteval bool all_pins_unique() {
    constexpr std::array<gpio_num_t, 23> pins = {
        PIN_SERVO_EN, PIN_DISP_SCK, PIN_DISP_MOSI,     PIN_DISP_CS,   PIN_DISP_DC,  PIN_DISP_RST,
        PIN_DISP_BL,  PIN_IMU_SCK,  PIN_IMU_MOSI,      PIN_IMU_MISO,  PIN_IMU_CS,   PIN_IMU_INT1,
        PIN_I2C_SDA,  PIN_I2C_SCL,  PIN_INA_ALERT,     PIN_BUS_L_TX,  PIN_BUS_L_RX, PIN_BUS_L_TX_EN_N,
        PIN_BUS_R_TX, PIN_BUS_R_RX, PIN_BUS_R_TX_EN_N, PIN_EAR_L_PWM, PIN_EAR_R_PWM};
    for (size_t i = 0; i < pins.size(); ++i)
        for (size_t j = i + 1; j < pins.size(); ++j)
            if (pins[i] == pins[j]) return false;
    return true;
}
static_assert(all_pins_unique());

} // namespace bny_pins
