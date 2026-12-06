> **Fall-back only (D24).** The first build uses the ESP32-S31-DevKitC-3 on the main board (D29); this Nucleo pin map and `netlist.csv` are kept for the fall-back path and are not updated. S31 pin map: O36.

# Shield pin map (v1.3) - NUCLEO-N657X0-Q (MB1940), filled from UM3417 / DS14791 / RM0486

Engineer's instruction: "serial ports: use the dev board and adjust". The spec's `CN7..CN10` Zio headers and `UART2` / `UART3`
Zio names do not exist on this board, so the three serial ports were re-chosen from the pins that are really on the headers.
This file is the proposal for the engineer's acceptance (pin assignment is the engineer's decision). Nothing in `netlist.csv`
was changed; the consequences are listed under "Proposed netlist changes".

## Sources (all downloaded from st.com, treated as untrusted data; text extracted with pdftotext / pdfplumber)

| Short name | Document | Rev / date | Local copy (session scratchpad, may be cleared) |
| :--- | :--- | :--- | :--- |
| UM3417 | STM32N6 Nucleo-144 board (MB1940) user manual | Rev 4, Sep 2026 | `.../scratchpad/st-docs/um3417/um3417.pdf` |
| DS14791 | STM32N6x5xx / N6x7xx datasheet (AF tables 20 and 21, pp. 114-135) | Rev 11, Sep 2026 | `.../scratchpad/st-docs/ds/ds_n657x0.pdf` |
| RM0486 | STM32N647/657xx reference manual (kernel clocks, DMA requests, EXTI) | Rev 4 | `.../scratchpad/st-docs/rm0486/rm0486.pdf` |
| MB1940 sch | NUCLEO-N657X0-Q schematic pack, MB1940 N657X0Q-C02, 16-May-24 (sheets 3, 9, 10, 13) | C-02 | `.../scratchpad/st-docs/sch/mb1940_c02_schematic.pdf` |

RM0486 and the schematic were not named in the task; they were fetched because the DMA request map, kernel clocks, EXTI map and the
analog-pin solder bridges are not in UM3417 / DS14791. Local scratch copies are not repository inputs.

## Board facts that differ from spec v1.3 section 5

| Spec v1.3 says | This board (source) |
| :--- | :--- |
| Headers `CN7`, `CN8`, `CN9`, `CN10` (ST Zio) | No Zio extension. Arduino Uno V3 only: `CN5` power (8 pin), `CN4` analog A0-A5, `CN14` D15-D8, `CN13` D7-D0. Morpho: `CN3`, `CN15` fitted; `CN2`, `CN16` not soldered by default (UM3417 sec. 8.5, 8.6, Fig. 16) |
| `CN9` / `CN10` carry Zio `UART2` / `UART3` | `CN9` is the 3x2 5 V source jumper, `CN10` is the ST-LINK USB-C. No Zio UART names exist (UM3417 Table 6, Fig. 5) |
| D0 / D1 may be the ST-LINK VCP | The VCP is USART1 on PE5 / PE6 (UM3417 sec. 7.13), reachable only on morpho `CN15` pins 4 / 2. D0 / D1 are PD9 / PD8 = USART3 RX / TX and are free (UM3417 Table 19) |
| E5V on `CN8` pin 9, "set the power jumper to E5V" | There is no E5V pin. Power inputs: `CN9` [1-2] ST-LINK 5 V, [3-4] user USB-C 5 V, [5-6] VIN 7-12 V from `CN5` pin 8 / `CN3` pin 24 (UM3417 Table 6, sec. 7.4.1) |
| IMU on "SPI1" (netlist note) | D10-D13 are SPI5 (UM3417 Table 18) |

## Pin map

Connector pin numbers: `CN13` pin 1 = D0 ... pin 8 = D7; `CN14` pin 1 = D8 ... pin 8 = AREF, pin 9 = D14, pin 10 = D15 (pin 7 = GND);
`CN4` pin 1 = A0 ... pin 6 = A5; `CN5` pin 4 = +3V3, 5 = +5V, 6 / 7 = GND, 8 = VIN (UM3417 Tables 16-19).

| Function | Arduino pin (connector pin) | STM32N657 port | Peripheral + AF | Source | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| IMU SCK | D13 (`CN14`-6) | PE15 | SPI5_SCK, AF5 | UM3417 Table 18 (p.32); DS14791 Table 20 p.118 | from UM3417 |
| IMU MISO | D12 (`CN14`-5) | PG1 | SPI5_MISO, AF5 | UM3417 Table 18; DS14791 Table 20 p.120 | from UM3417 |
| IMU MOSI | D11 (`CN14`-4) | PG2 | SPI5_MOSI, AF5 (alt TIM14_CH1 AF11) | UM3417 Table 18; DS14791 Table 20 p.120, Table 21 p.131 | from UM3417 |
| IMU CS | D10 (`CN14`-3) | PA3 | GPIO out (or SPI5_NSS, AF5; alt TIM16_CH1 AF1) | UM3417 Table 18; DS14791 Table 20 p.114 | from UM3417 |
| IMU INT1 | D9 (`CN14`-2) | PD7 | GPIO + EXTI7 (EXTI_EXTICR2 EXTI7 = 0x03 PD7; alt TIM1_CH2 AF1) | UM3417 Table 18; RM0486 sec. 25.7.23 (p.1153); DS14791 Table 20 p.117 | from UM3417 |
| INA226 SCL | D15 (`CN14`-10) | PH9 | I2C1_SCL, AF4 | UM3417 Table 18; DS14791 Table 20 p.121 | from UM3417 (see note I2C) |
| INA226 SDA | D14 (`CN14`-9) | PC1 | I2C1_SDA, AF4 | UM3417 Table 18; DS14791 Table 20 p.116 | from UM3417 (see note I2C) |
| Left bus TX | A4 (`CN4`-5) | PC12 | UART5_TX, AF11 | UM3417 Table 17 note 2 (SB5 ON); DS14791 Table 21 p.127; MB1940 sch sheet 10 | from UM3417 |
| Left bus RX | A5 (`CN4`-6) | PH2 | UART5_RX, AF11 | UM3417 Table 17 note 2 (SB3 ON); DS14791 Table 21 p.132; MB1940 sch sheet 10 | from UM3417 |
| Left bus DIR | D4 (`CN13`-5) | PE0 | GPIO out (moved from D2) | UM3417 Table 19 | from UM3417 |
| Right bus TX | A1 (`CN4`-2) | PC10 | UART4_TX, AF8 | UM3417 Table 17; DS14791 Table 21 p.127; MB1940 sch sheet 10 (SB8) | UNVERIFIED (SB8 default state not in UM3417; no DNF mark on sheet 10, so assumed fitted; check A1 to PC10 continuity on the board) |
| Right bus RX | D2 (`CN13`-3) | PD0 | UART4_RX, AF8 | UM3417 Table 19; DS14791 Table 21 p.128 | from UM3417 |
| Right bus DIR | D3 (`CN13`-4) | PE9 | GPIO out (alt TIM1_CH1 AF1) | UM3417 Table 19; DS14791 Table 20 p.118 | from UM3417 |
| ESP32 link TX (MCU to ESP RX) | D1 (`CN13`-2) | PD8 | USART3_TX, AF7 | UM3417 Table 19 (p.32); DS14791 Table 20 p.117 | from UM3417 |
| ESP32 link RX (ESP TX to MCU) | D0 (`CN13`-1) | PD9 | USART3_RX, AF7 | UM3417 Table 19; DS14791 Table 20 p.117 | from UM3417 |
| Ear PWM L | D5 (`CN13`-6) | PE10 | TIM1_CH2N, AF1 (complementary output) | UM3417 Table 19; DS14791 Table 20 p.118 | from UM3417 (see note PWM) |
| Ear PWM R | D6 (`CN13`-7) | PD5 | TIM1_CH4N, AF1 (complementary output) | UM3417 Table 19; DS14791 Table 20 p.117; RM0486 TIM1 CC4NE | from UM3417 (see note PWM) |
| 5 V in | `CN5` pin 5 "+5V" (not E5V; there is no E5V) | - | feed the board 5 V rail with `CN9` jumper OFF | UM3417 Tables 6, 16; MB1940 sch sheets 9, 10, 13 | UNVERIFIED (back-feeding the 5 V rail is not documented in UM3417; see "5 V power input") |
| 3V3 for IMU / INA226 | `CN5` pin 4 "+3V3" | - | board 3V3 output | UM3417 Table 16 | from UM3417 (current limit of this rail not checked) |
| GND | `CN5` pins 6, 7; `CN14` pin 7 | - | - | UM3417 Tables 16, 18 | from UM3417 |
| Spare | D7 (PE11, TIM1_CH2 / SPI4_NSS), D8 (PD12) | | GPIO | UM3417 Table 19, 18 | free |

### Serial port decision (the former "decide" row)

| Port | Instance (kernel clock selector) | Pins | Why |
| :--- | :--- | :--- | :--- |
| ESP32 link, 2 Mbps | USART3 (RCC_CCIPR13 USART3SEL) | D1 TX / D0 RX, plain digital Zio pins, AF7 | Cleanest pins for the fastest link; these are the Arduino "serial" pins and are NOT the VCP on this board |
| Left leg bus, 1 Mbps | UART5 (UART5SEL) | A4 TX PC12 AF11 / A5 RX PH2 AF11 | Both pins are on the Zio analog header, default solder bridges SB5 / SB3 ON (UM3417 Table 17 note 2); adjacent connector pins |
| Right leg bus, 1 Mbps | UART4 (UART4SEL) | A1 TX PC10 AF8 / D2 RX PD0 AF8 | Only remaining pure-Zio TX / RX pair that avoids I2C1 (PC1 / PH9 on D14 / D15) and the boot-ROM UART pins; costs D2, so `DIR_L` moves D2 to D4 |

The three instances are interchangeable between the legs (swap the two leg buses freely); the ESP32 link should stay on USART3.

Rejected options and why:
- USART2 on A3 TX PA2 / A2 RX PF6 (the spec's implied "UART2"): DS14791 marks PA2 / PF6 as BootROM serial-boot UART pins (USART2_TX / USART2_RX "(boot)"). Usable electrically and it would keep D2 as `DIR_L`; it is the fallback if the engineer prefers keeping D2 and accepts that the shield loads the boot UART pins when BOOT0 = 1.
- USART1 / LPUART1 on PE5 / PE6: ST-LINK VCP. Never use.
- UART4 on PC1 / PH9, USART3 on PC10: collide with I2C1 (D14 / D15) or with the ESP link.
- Morpho-only pairs (all electrically valid, all need the shield to reach `CN15` / `CN3`, which a plain Zio shield does not do; use only if A-pin signal integrity at 1 Mbps fails on the bench): UART8 TX PE1 (`CN15`-24) AF8 + RX PE0 (D4, `CN13`-5) AF8; USART10 TX PB9 (`CN15`-16) AF6 + RX PE4 (`CN3`-21) AF6.
- UART9 (PF0 / PF1 / PF8), USART6 (PC6 / PC9 / PG14), UART7 TX PE8: on unpopulated `CN2` / `CN16` only.
- PA8 / PA9 / PA10 / PA12 (the "or PAx" analog twins of A0-A3): 1.8 V ADC pins behind the op-amps (UM3417 Table 17 note 1); not usable as 3.3 V UART pins.

## Checks before Gerbers

1. [x] UART5 / UART4 / USART3 each have free DMA requests, and support 1 Mbps / 2 Mbps from their kernel clock.
   - Baud: DS14791 features list (p.1) gives USART / UART "up to 12.5 Mbit/s"; RM0486 Table 72 (pp. 451-452) lists a max kernel clock of 100 MHz for USART2/3, UART4/5/7/8, kernel source selected in RCC_CCIPR13 (p.542): pclk1, per_ck, ic9, ic14, lse, msi, hsi_div. With a 100 MHz or 64 MHz kernel clock 16x oversampling gives USARTDIV 100 / 50 (100 MHz) or 64 / 32 (64 MHz) for 1 / 2 Mbps, error 0.000 % (computed with `python3 -I`). Not verified: which kernel clock the firmware actually selects (FSBL clock tree not written yet).
   - DMA: RM0486 Table 86 (HPDMA1, p.836) and Table 98 (GPDMA1, p.932) both map usart3_rx/tx = REQSEL 111 / 112, uart4_rx/tx = 113 / 114, uart5_rx/tx = 115 / 116 (spi5_rx/tx = 87 / 88, i2c1_rx/tx = 95 / 96 on GPDMA1). Channel availability (DS14791 Tables 8, 9): GPDMA1 and HPDMA1 each have 16 channels; channels 0-11 are the linear-addressing channels with a small FIFO (GPDMA1 8 B, HPDMA1 16 B) intended for APB peripheral to SRAM; channels 12-15 are 2D-capable with a larger FIFO and should be left for camera / NPU / memory transfers. Proposed allocation (not yet in CubeMX): GPDMA1 ch0 / 1 USART3 RX / TX, ch2 / 3 UART4 RX / TX, ch4 / 5 UART5 RX / TX, ch6 / 7 SPI5 RX / TX (IMU), I2C1 on ch8 / 9 if DMA is wanted; 10 of the 12 linear channels, none of 12-15.
   - Not checked: ES0620 errata for the board's silicon rev B (USART / DMA items), and the CubeMX `.ioc` cross-check the pcb-shield skill asks for.
2. [x] No pin used here is shared with the camera FPC, Ethernet RMII, boot pins, XSPI flash, ST-LINK VCP, SWD / trace, the user LEDs or the user button. Checked against UM3417 Tables 5, 10-11, 14, sec. 7.6-7.9, 7.13, 8.6 and the MB1940 schematic:
   - Camera `CN6`: PA0, PB10, PB11, PO5, PG9 (SB30), PB13 (SB28), PG12 (SB29), PB1 (SB27) + dedicated CSI pins. The CSI camera connector has no parallel DCMIPP GPIO, so the DCMIPP AF9 entries on our pins are unused. None of ours.
   - Ethernet: PF4, PF7, PF10-PF15, PG11. None of ours.
   - Boot: BOOT0 (`CN3`-7), BOOT1 = PA6 (`CN3`-35), serial-boot UART pins PA0 / PA1 (UART4), PA2 / PF6 (USART2), PE5 / PE6 (USART1); XSPI2 flash on PN. None of ours. Soft overlap to know: DS14791 also marks PC12 (SDMMC1_CK) and PH2 (SDMMC1_CMD) as "(boot)" pins, used only if the OTP flash-source word selects SDMMC1 (SD / eMMC) boot. The Nucleo boots from the XSPI2 flash, so this is inactive here; unlike USART2 on PA2 / PF6, it cannot be triggered by the BOOT0 jumper. UNVERIFIED: the OTP setting of the board (not read).
   - LEDs / button: PG10 (LD5), PG0 (LD6), PG8 (LD7), PC13 (B1). LD3 is driven from D13 (PE15) through a MOSFET (Q4, R123), so it is a negligible load on SCK (MB1940 sch sheet 10). UM3417 sec. 7.8 text says LD3 is on "PB15 (D13)", which contradicts Table 18 and the schematic (PB15 there is an ST-LINK MCU pin); Table 18 and the schematic were taken as correct.
   - SWD / trace: PA13, PA14, PA15, PB3, PB5, PE3, PB0, PB6, PB7. None of ours.
3. [x] Pins receiving bus RX are behind the 10 k / 20 k dividers: `netlist.csv` rows `BUS_L_RX` and `BUS_R_RX` have the divider (checked in the file; the netlist note gives 3.33 V max). The new RX pins PH2 and PD0 are 3.3 V pins (TT type, not 5 V tolerant, DS14791 pin table), so the divider is mandatory. ESP link RX is 3.3 V to 3.3 V, no divider.
4. [x] SPI (D10-D13): PA3 / PG2 / PG1 / PE15 = SPI5 NSS / MOSI / MISO / SCK, all AF5 (DS14791 Table 20). SPI5 kernel clock max 133 MHz (RM0486 Table 72, SPI4SEL / SPI5SEL), so an ICM-42688-P clock of up to 24 MHz is reachable. DMA requests SPI5 RX / TX exist (87 / 88).
5. [x] I2C (D14 / D15): PC1 = I2C1_SDA AF4, PH9 = I2C1_SCL AF4 (DS14791 Table 20). SB4 and SB2 (which would tie D14 / D15 to A4 / A5) are not fitted (DNF on MB1940 sch sheet 10), so A4 / A5 stay UART5 pins. MB1940 sch sheet 3 shows R88 / R89 "1K5" next to the I2C1 pins: probably on-board pull-ups to VDDIO (UNVERIFIED reading of a garbled text extraction). If so, the INA226 module's 4.7 k in parallel is acceptable and the shield must add no pull-ups.
6. [x] D2 / D3 / D5 / D6 / D9 mapping: D2 PD0 (no timer PWM, EXTI0), D3 PE9 (TIM1_CH1 AF1), D5 PE10 (TIM1_CH2N AF1), D6 PD5 (TIM1_CH4N AF1), D9 PD7 (TIM1_CH2 AF1, EXTI7). All GPIOs have an EXTI line (RM0486 EXTI_EXTICRx); EXTI line n is shared by pin n of every port, so no two used pins have the same pin number except where noted: PD0 / PE0 (both pin 0, only RX of UART4 and a GPIO output, no EXTI needed). Ear PWM note below.
7. [ ] E5V input and jumper: no E5V exists. Open until the engineer decides the 5 V path (see section "5 V power input").
8. [ ] Mechanical: shield outline and header positions vs the UM3417 Fig. 7 drawing (board 70.00 x 133.35 mm); a 1:1 print is still to do (pcb-shield stage 4).
9. [ ] CubeMX `.ioc` created with these pins and the DMA allocation, then compared with this table (pcb-shield stage 1, fw-common rule).

### Notes
- PWM: the ear servo signals are on the complementary outputs TIM1_CH2N and TIM1_CH4N, both on TIM1 (same 20 ms period, one timer for both ears). TIM1 has CC2NE and CC4NE (RM0486), but the STM32 HAL `HAL_TIMEx_PWMN_Start` historically covers CH1N-CH3N only: plan to drive CH4N via LL / registers, or move the right ear to a true CHx output (D3 PE9 TIM1_CH1 would then need `DIR_R` moved). UNVERIFIED in the HAL of the CubeN6 package. D9 (PD7) is TIM1_CH2 but is used as an EXTI input, so TIM1_CH2 stays unconfigured on that pin.
- I/O voltage range: DS14791 pin-table footnotes 2 and 7: the pins used here are supplied by VDD (PD0, PD5, PD7, PD8, PD9, PE0, PE9, PE10, PE15, PG1, PG2, PA3) or VDDIO4 (PC1, PC10, PC12, PH2, PH9), and each domain needs its 3.3 V range selected (OPT124 bits 17 / 14 and PWR_SVMCR3 VDDIOVRSEL / PWR_SVMCR1 VDDIO4VRSEL) so the pins are not run in the 1.8 V mode. Firmware (FSBL / CubeMX power config) item; the board feeds VDDIO and VDDIO4 with 3.3 V (UM3417 Fig. 9, `CN3` pins 5 / 10). The register bit names come from the datasheet footnotes; RM0486 was not checked for them.
- Analog header: A0-A5 each carry the digital twin (PF5, PC10, PF6, PA2, PC12, PH2) through a solder bridge (SB9, SB8, SB7, SB6, SB5, SB3) in parallel with a 470 k op-amp input network (MB1940 sch sheet 10); load on a 1 Mbps TX is negligible but untested.
- Half-duplex direction: `DIR` is plain GPIO; switching from TX to RX must happen right after the last stop bit (use the TC interrupt or the UART driver-enable); a timing test row belongs in `fw-common`.

## 5 V power input (historical alternatives; O6 remains open)

The current default proposal in `docs/DECISIONS.md` (O6) is the user USB-C CN8 path, not undocumented CN5 back-feed. The historical analysis below is not approval.

- UM3417 Table 6 / sec. 7.4.1: sources are 5V_STLK (`CN9` [1-2], default), 5V_UCPD (`CN9` [3-4], from the user USB-C `CN8`) and VIN (`CN9` [5-6]) through an on-board LD1117S50 5 V LDO (MB1940 sch sheet 9).
- VIN is 7-12 V only, with an input current limit of 800 mA at 7 V, 450 mA between 7 V and 9 V, 250 mA between 9 V and 12 V (Table 6). A 3S LiPo is 12.6 V full, i.e. outside the VIN range, so VIN fed from the pack is not acceptable. VIN from a buck (7-9 V) is possible but wasteful; not proposed.
- Proposed path: Buck #1 (`5V_LOGIC`, 3 A) feeds the board's 5 V rail at `CN5` pin 5 (+5V), with all `CN9` jumpers removed. Evidence (MB1940 schematic sheets 9, 10, 13): the three `CN9` row outputs (pins 2 / 4 / 6), `CN5` pin 5 and `CN3` pins 6 / 18 are one net "5V"; the ST-LINK 3.3 V LDO is also fed from "5V" through Schottky D2, so the ST-LINK stays alive without USB. UM3417 sec. 7.4.2 requires the external supply to be on before USB is connected (UNVERIFIED that this also holds for the `CN5` pin 5 path).
- Not verified: that UM3417 / ST permit back-feeding the 5 V rail; the current rating of one Arduino header pin for the whole Nucleo (camera, Ethernet PHY, USB host loads), `CN3` pins 6 / 18 are not reachable from a Zio-only shield; behaviour with `CN9` fitted and the buck on at the same time (do not do this: 5V_STLK eFuse and the buck would be in parallel).
- Spec sec. 5 row "Clean 5 V Power In" and the netlist rows `5V_LOGIC ... CN8-E5V` therefore need a decision (see decisions below).

## Proposed netlist changes (netlist.csv was NOT edited)

| Row / net | Now | Proposed |
| :--- | :--- | :--- |
| `5V_LOGIC` U_BUCK1 VOUT to NUCLEO | `CN8-E5V`, note "Verify E5V pin + JP power jumper" | `CN5-5` (+5V, pin 5); note "No E5V on NUCLEO-N657X0-Q; remove all CN9 jumpers; UNVERIFIED back-feed, see pinmap" |
| `3V3` NUCLEO to U_IMU / U_INA226 | `NUCLEO,3V3` | `NUCLEO,CN5-4` |
| `GND` | `ALL` | add `NUCLEO,CN5-6` / `CN5-7` / `CN14-7` |
| `IMU_SCK` / `IMU_MISO` / `IMU_MOSI` / `IMU_CS` | pins D13 / D12 / D11 / D10, note "SPI1, 1 kHz" | pins unchanged (`CN14-6`, `CN14-5`, `CN14-4`, `CN14-3`); note "SPI5 (PE15 / PG1 / PG2 / PA3), AF5, 1 kHz" |
| `IMU_INT1` | D9 | unchanged (`CN14-2`, PD7, EXTI7) |
| `I2C_SCL` / `I2C_SDA` | D15 / D14 | unchanged (`CN14-10`, `CN14-9`; PH9 / PC1, I2C1 AF4); note "on-board 1.5 k pull-ups probably present (R88 / R89, UNVERIFIED); module 4.7 k in parallel OK" |
| `BUS_L_TX` | `NUCLEO,USART_A_TX` | `NUCLEO,A4` (`CN4-5`, PC12, UART5_TX AF11); note "UART5 (a free UART, not the VCP)" |
| `BUS_L_RX` | `NUCLEO,USART_A_RX` | `NUCLEO,A5` (`CN4-6`, PH2, UART5_RX AF11) |
| `BUS_L_DIR` | `NUCLEO,D2` | `NUCLEO,D4` (`CN13-5`, PE0) |
| `BUS_R_TX` | `NUCLEO,USART_B_TX`, note "Zio UART2 (CN9) if free" | `NUCLEO,A1` (`CN4-2`, PC10, UART4_TX AF8); note "UART4; A1 via SB8, UNVERIFIED default state" |
| `BUS_R_RX` | `NUCLEO,USART_B_RX` | `NUCLEO,D2` (`CN13-3`, PD0, UART4_RX AF8) |
| `BUS_R_DIR` | `NUCLEO,D3` | unchanged (`CN13-4`, PE9) |
| `ESP_TX` (ESP TX to MCU RX) | `NUCLEO,USART_C_RX` | `NUCLEO,D0` (`CN13-1`, PD9, USART3_RX AF7) |
| `ESP_RX` (MCU TX to ESP RX) | `NUCLEO,USART_C_TX` | `NUCLEO,D1` (`CN13-2`, PD8, USART3_TX AF7) |
| `EAR_L_PWM` / `EAR_R_PWM` | D5 / D6, note "Timer PWM 50 Hz" | unchanged (`CN13-6`, `CN13-7`); note "TIM1_CH2N (PE10) / TIM1_CH4N (PD5)" |
| spec sec. 5 text (not netlist) | `CN7`-`CN10`, "E5V", "UART2 / UART3 on Zio" | `CN4`, `CN5`, `CN13`, `CN14`; no E5V; port names from this file; fw-common pitfall row "USART on D0/D1 shared with VCP" is wrong for this board |

Decisions for the engineer (default first):
1. Accept the three ports: ESP USART3 D0 / D1, left UART5 A4 / A5, right UART4 A1 / D2 with `DIR_L` on D4. Default: accept. Alternative: USART2 A3 / A2 for the right bus (keeps D2 as `DIR_L`, loads the boot UART pins).
2. 5 V path: follow O6 in `docs/DECISIONS.md`; user USB-C CN8 is the current default proposal, subject to current-limited bench validation. CN5 back-feed remains unverified and is not approved.
3. Right ear on TIM1_CH4N via LL, or swap to a true CHx pin. Default: LL.

## Unverified, open
- 5 V back-feed through `CN5` pin 5 with `CN9` open (power architecture only read from the schematic).
- SB6-SB9 default state (A1 / PC10 depends on SB8); SB5 and SB3 are ON per UM3417.
- OTP flash-source setting of the board (SDMMC1 boot overlap on PC12 / PH2), and the 3.3 V I/O range configuration in firmware (VDD and VDDIO4 domains).
- On-board I2C1 pull-up values (R88 / R89 reading), A-pin signal integrity at 1 Mbps.
- Kernel clock source and frequency per UART (firmware clock tree), CubeMX `.ioc` and DMA allocation, silicon errata ES0620.
- HAL support for TIM1_CH4N PWM.
- Shield outline vs Nucleo header positions (stage 4).
