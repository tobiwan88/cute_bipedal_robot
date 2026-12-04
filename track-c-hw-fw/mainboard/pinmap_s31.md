# S31 pin map proposal - ESP32-S31-DevKitC-3 (N16R16) on the main board

Proposal for the engineer (O36); pin assignment is the engineer's decision. Nets as in `netlist.csv`.

## Sources and what could not be reached
| Source | Status |
| :--- | :--- |
| ESP32-S31 Series Datasheet, pre-release v0.6 (espressif.com, `esp32-s31_datasheet_en.pdf`) | read: pin overview Table 2-1, IO restrictions 2.3.4, peripheral assignment 2.3.5, strapping Tables 3-1 to 3-3 |
| ESP32-S31-WROOM-3 / WROOM-3U Datasheet, pre-release v0.7 (`esp32-s31-wroom-3_datasheet_en.pdf`) | read: Table 3-1 module pins |
| ESP32-S31-DevKitC-3 user guide, header table, schematic | **not reachable**: no DevKitC-3 page in esp-dev-kits docs or in the espressif/esp-dev-kits repo (only Function-CoreBoard-1, Korvo-1, Mosaico); searched 2026-12-04 |

So the table below is in **module GPIO numbers**. Header positions (J_DEVKIT_A / J_DEVKIT_B, pin number) are UNVERIFIED and are filled
from the DevKitC-3 silkscreen or schematic when the board is in hand. That the DevKitC-3 carries a WROOM-3 module is from the BOM
listing (S31-WROOM-3 N16R16), UNVERIFIED against an Espressif page.

## Chip and module facts used (datasheets above)
- Strapping: GPIO36, GPIO37 (floating default), GPIO60, GPIO61 (weak pull-up, boot mode). IO36 has a pull-up inside the module. Avoid all four.
- GPIO26-GPIO32: SPI0/1 flash; not on the WROOM-3 pins. PSRAM is in-package.
- GPIO33 / GPIO34: USB Serial/JTAG by default, USB pull-up at reset. GPIO54-57: JTAG. GPIO58 / GPIO59: UART0 TX / RX (module pins TX0 / RX0).
  On the DevKit these are probably wired to USB and the USB-UART bridge: UNVERIFIED. Avoid all.
- Reset state: GPIO0-7 and GPIO48-51 have no pull and no input enable; GPIO8-19, 20-25, 35, 38-47, 52-59 have input enable only; no GPIO has a
  pull-down at reset. So every output that must be low through reset needs an external pull-down.
- IO MUX (P1) pins: SPI2 recommended set GPIO9-14 (HOLD, CS, D, CK, Q, WP); alternatives GPIO20-25 and GPIO52-57. UART1-3 and SPI3
  have no fixed pins: any GPIO through the GPIO matrix.
- ADC1/ADC2 sit on GPIO42-57; GPIO0/1 are the 32 kHz crystal pins; GPIO4/5 carry the DAC; GPIO6-19 touch. None of these analog uses is needed.
- 5 V tolerance: not stated for the IO pins; treated as 3.3 V only (bus RX dividers).

## Proposed assignment (25 GPIOs, none strapping, USB, JTAG, UART0, flash or ADC)
| Function | Net | GPIO | Peripheral | Why |
| :--- | :--- | :--- | :--- | :--- |
| Display SCK | DISP_SCK | 12 | SPI2 IO MUX (SPI2_CK) | fastest path for the display clock |
| Display MOSI | DISP_MOSI | 11 | SPI2 IO MUX (SPI2_D) | |
| Display CS | DISP_CS | 10 | SPI2 IO MUX (SPI2_CS) | |
| Display DC | DISP_DC | 9 | GPIO | SPI2_HOLD not needed |
| Display RST | DISP_RST | 14 | GPIO | |
| Display BL | DISP_BL | 15 | LEDC PWM | |
| IMU SCK | IMU_SCK | 16 | SPI3 via matrix | separate host: IMU 1 kHz reads never wait for a display DMA |
| IMU MOSI | IMU_MOSI | 17 | SPI3 via matrix | |
| IMU MISO | IMU_MISO | 18 | SPI3 via matrix | |
| IMU CS | IMU_CS | 19 | GPIO | 10 k pull-up |
| IMU INT1 | IMU_INT1 | 8 | GPIO interrupt | |
| I2C SDA (INA226) | I2C_SDA | 6 | I2C via matrix | 4.7 k pull-up; note 1 |
| I2C SCL (INA226) | I2C_SCL | 7 | I2C via matrix | |
| SERVO_EN | SERVO_EN | 2 | GPIO out | no pull, no input enable at reset; 100 k external pull-down holds it low (D26) |
| INA226 ALERT | INA_ALERT | 3 | GPIO interrupt | 10 k pull-up |
| Left bus TX | BUS_L_TX | 38 | UART1 via matrix | |
| Left bus RX | BUS_L_RX | 39 | UART1 via matrix | 10 k / 20 k divider |
| Left bus DIR | BUS_L_DIR | 40 | GPIO out | 10 k pull-down |
| Right bus TX | BUS_R_TX | 20 | UART2 via matrix | |
| Right bus RX | BUS_R_RX | 21 | UART2 via matrix | 10 k / 20 k divider |
| Right bus DIR | BUS_R_DIR | 35 | GPIO out | 10 k pull-down |
| Buzzer | BUZ_PWM | 4 | LEDC PWM | |
| Status LED data | LED_DIN_3V3 | 5 | RMT | to HCT gate 3 (5 V level) |
| Ear PWM L | EAR_L_PWM | 22 | LEDC 50 Hz | |
| Ear PWM R | EAR_R_PWM | 23 | LEDC 50 Hz | |
Spare: GPIO0, 1, 13, 24, 25, 42-53. Note 1: GPIO6/7 are LP_I2C pins; normal I2C through the matrix is the plan.

## Electrical requirements the final pins must keep
- SERVO_EN: not a strapping pin, no internal pull-up at reset, external pull-down; the rail stays off through reset, boot and flashing.
- DIR pins low through reset (bus in RX); UART TX idles high only after firmware init: check with a scope on bring-up (O37).
- Bus UARTs at 1 Mbps through the GPIO matrix: matrix speed limit UNVERIFIED for S31 (TRM not read).
- Avoid USB, UART0, JTAG and strapping pins so flashing and the console keep working with the board plugged in.

## UNVERIFIED
DevKitC-3 header pinout, on-board RGB LED GPIO, boot/reset button pins, which pins the DevKit wires to USB / UART bridge, 32 kHz crystal
fitted or not, 3V3 LDO spare current, 5 V pin back-feed path; S31 silicon and ESP-IDF driver status (D13, D24).
