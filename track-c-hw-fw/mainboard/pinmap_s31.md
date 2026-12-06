# S31 pin map - ESP32-S31-DevKitC-3 (ESP32-S31-WROOM-3-N16R16V) on the main board

Accepted by the engineer 2026-12-05 (D30). Nets as in `netlist.csv`.
J_DEVKIT_A = DevKit header U6, J_DEVKIT_B = header U8 (31 pins each, X6511WV-31H-C30D60).

## Sources
| Source | Status |
| :--- | :--- |
| ESP32-S31 Series Datasheet, pre-release v0.6 (espressif.com) | read: Table 2-1, sections 2.3.4, 2.3.5, Tables 3-1 to 3-3 |
| ESP32-S31-WROOM-3 / WROOM-3U Datasheet, pre-release v0.7 (espressif.com) | read: Table 3-1 module pins |
| ESP32-S31-DevKitC-3 manual & schematic | `references/esp32-s31-devkitc-3-schematic.pdf` (Rev 1.0, p2 mechanical `35.52 x 78.74 mm`, `33.02 mm` row pitch; p8 full schematic) |

## DevKit headers (from the schematic transcription)
- U6: 1 3V3, 2 EN, 3 GPIO2, 4 GPIO3, 5 GPIO0, 6 GPIO1, 7-22 GPIO4-GPIO19, 23-28 SD_D0-D3, SD_CLK, SD_CMD, 29 GND, 30 +5V, 31 NC.
- U8: 1 GND, 2 BOOT (IO61), 3 GPIO60, 4 U0RXD, 5 U0TXD, 6-13 GPIO57-GPIO50, 14-21 GPIO49-GPIO42, 22-24 GPIO40-GPIO38, 25 GPIO37,
  26 GPIO36, 27 GPIO35, 28 GPIO34, 29 GPIO33, 30 USB1_DM, 31 USB1_DP. No GPIO41.

## Do not use
| Pin | Why (source) |
| :--- | :--- |
| GPIO60 (U8-3), GPIO61 (U8-2 BOOT) | strapping (datasheet Table 3-1); GPIO60 drives the on-board WS2812B-MINI via LBSS138, GPIO61 is the boot button (schematic) |
| GPIO36 (U8-26), GPIO37 (U8-25) | strapping; module pull-up on IO36 (WROOM-3 Table 3-1) |
| U0RXD / U0TXD (U8-4/5, GPIO59/58) | CP2102N bridge, 470 R series, DTR/RTS auto-reset (schematic) |
| GPIO33 / GPIO34 (U8-29/28) | native USB-C, 33 R series (schematic) |
| GPIO54-57 (U8-9..6) | JTAG (datasheet 2.3.5) |
| SD_D0..SD_CMD (U6-23..28) | SDIO pins, GPIO number not on the header: avoided |
| GPIO26-32 | flash, not on the module pins |

GPIO0/GPIO1 (U6-5/6) are free: 32.768 kHz crystal Y1 not fitted, 0 R R3/R4 fitted (schematic). No GPIO has a pull-down at reset (Table 2-1).

## Proposed assignment (26 GPIOs)
| Function | Net | GPIO | Header pin | Peripheral | Note |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Display SCK | DISP_SCK | 12 | U6-15 | SPI2 IO MUX (SPI2_CK) | |
| Display MOSI | DISP_MOSI | 11 | U6-14 | SPI2 IO MUX (SPI2_D) | |
| Display CS | DISP_CS | 10 | U6-13 | SPI2 IO MUX (SPI2_CS) | |
| Display DC | DISP_DC | 9 | U6-12 | GPIO | |
| Display RST | DISP_RST | 14 | U6-17 | GPIO | |
| Display BL | DISP_BL | 15 | U6-18 | LEDC PWM | |
| IMU SCK | IMU_SCK | 16 | U6-19 | SPI3 via matrix | own host, no wait on display DMA |
| IMU MOSI | IMU_MOSI | 17 | U6-20 | SPI3 via matrix | |
| IMU MISO | IMU_MISO | 18 | U6-21 | SPI3 via matrix | |
| IMU CS | IMU_CS | 19 | U6-22 | GPIO | 10 k pull-up |
| IMU INT1 | IMU_INT1 | 8 | U6-11 | GPIO interrupt | |
| I2C SDA (INA226) | I2C_SDA | 6 | U6-9 | I2C via matrix | 4.7 k pull-up |
| I2C SCL (INA226) | I2C_SCL | 7 | U6-10 | I2C via matrix | 4.7 k pull-up |
| SERVO_EN | SERVO_EN | 2 | U6-3 | GPIO out | no pull at reset; 100 k external pull-down (D26) |
| INA226 ALERT | INA_ALERT | 3 | U6-4 | GPIO interrupt | 10 k pull-up |
| Buzzer | BUZ_PWM | 4 | U6-7 | LEDC PWM | |
| Status LED 1 | LED1_DRV | 5 | U6-8 | GPIO out | 1 k to a plain LED (Basic) |
| Status LED 2 | LED2_DRV | 13 | U6-16 | GPIO out | 1 k to a plain LED (Basic) |
| Left bus TX | BUS_L_TX | 38 | U8-24 | UART1 via matrix | to `U_TX_BUF` (`SN74LV4T125` @ 5 V) |
| Left bus RX | BUS_L_RX | 39 | U8-23 | UART1 via matrix | from `U_RX_BUF` (`SN74LV4T125` @ 3.3 V, 5 V-tolerant w/ `Ioff`) |
| Left bus TX_EN# | BUS_L_TX_EN_N | 40 | U8-22 | GPIO out | active-low `1OE#`; `10 k` pull-up to `3V3` (Hi-Z at reset) |
| Right bus TX | BUS_R_TX | 42 | U8-21 | UART2 via matrix | to `U_TX_BUF` (`SN74LV4T125` @ 5 V) |
| Right bus RX | BUS_R_RX | 43 | U8-20 | UART2 via matrix | from `U_RX_BUF` (`SN74LV4T125` @ 3.3 V) |
| Right bus TX_EN# | BUS_R_TX_EN_N | 35 | U8-27 | GPIO out | active-low `2OE#`; `10 k` pull-up to `3V3` (Hi-Z at reset) |
| Ear PWM L | EAR_L_PWM | 44 | U8-19 | LEDC 50 Hz | `220 R` series |
| Ear PWM R | EAR_R_PWM | 45 | U8-18 | LEDC 50 Hz | `220 R` series |
| User button | USR_BTN | 0 | U6-5 | GPIO in | active-low tactile `SW_USR`, `10 k` pull-up to `3V3` |
| Debug pin | DBG_IO | 1 | U6-6 | GPIO / UART | 3-pin `J_DBG` (`DBG_IO, GND, 3V3`) |
| Extension CS | EXT_CS | 46 | U8-17 | GPIO out | SPI3 CS on `J_EXT` (2x8 header) |
| Extension IO 0..3 | EXT_IO0..3 | 47..50 | U8-16..13 | GPIO / ADC1 | `J_EXT` spare ADC/GPIO/UART/I2S |

GPIO42-53 are ADC pins; no on-board ADC is used. Spare left completely free: GPIO51-53 (U8-12..10).

## Power pins
- +5V (U6-30): two USB-C VBUS are OR-ed by an `LM66200DRLR` ideal diode into `+5V`; the board feeds `V5_BUCK` through `D_5V` (`SS54`, D26) into `V5_SYS` (`U6-30`).
- `3V3_BRD`: dedicated `AP2112K-3.3TRG1` (`600 mA`, `250 mV` dropout) powered from `V5_SYS`, with `EN` sequenced from `ESP_3V3` (`U6-1` via `10 k` + `100 k` pull-down) so `3V3_BRD` never rises before `ESP_3V3` (zero ESD-diode back-feed) and stays alive on both battery and USB-only bench power.
- GND: U6-29 and U8-1.
- USB power alone: V5_SYS (74HCT126, buzzer, bus pull-ups) is live through the LM66200; the servo rail stays off
  (no battery, FET held off). Accepted for bench bring-up; firmware keeps the DIR pins low.

## Electrical requirements the final pins must keep
- SERVO_EN: not a strapping pin, no internal pull-up at reset, external pull-down; rail off through reset, boot and flashing.
- DIR pins low through reset (bus in RX); UART TX idle level after init: scope it at bring-up (O37).
- Bus UARTs at 1 Mbps through the GPIO matrix: matrix speed limit UNVERIFIED for S31 (TRM not read).

## UNVERIFIED
LM66200 and SY8089 ratings, GPIO glitches during boot on the chosen pins, GPIO numbers of the SD_* header pins, S31 silicon and
ESP-IDF driver status (D13, D24). Transcription of the schematic not cross-checked against an Espressif document.
