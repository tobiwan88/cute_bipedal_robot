#pragma once
// Pinmap (U6/U8 headers on DevKitC-3), from track-c-hw-fw/mainboard/pinmap_s31.md (D30).
#include "driver/gpio.h"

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

// Task core pinning (R2): core0 already hosts main + NimBLE; control-critical
// tasks (estimator/IMU + policy control) run pinned on core1.
inline constexpr int kCoreIo = 0;
inline constexpr int kCoreControl = 1;

} // namespace bny_pins
