# Main board (4-layer JLCPCB PCBA, D60 / D63)

`60 x 90 mm` 4-layer JLCPCB PCBA (`50 x 80 mm` 4x M3 grid on `P07_stack_carrier`, USB-C facing rear hatch) with sockets for
`ESP32-S31-DevKitC-3` (`35.52 x 78.74 mm`, `33.02 mm` row pitch, verified from `references/esp32-s31-devkitc-3-schematic.pdf`).

## Architecture
- **4-layer EMI stackup (`SIG+PWR / GND / GND / SIG+PWR`):** `F.Cu` (1 oz) components + signals + local power, `In1.Cu` **100% solid unbroken `GND` plane** (`0.21 mm` under `F.Cu`, zero traces), `In2.Cu` **100% solid unbroken `GND` plane** (`0.21 mm` under `B.Cu`, zero traces), `B.Cu` (1 oz) secondary signals + rear `VSERVO` heavy copper pour (`Y = 162..189.5 mm`). Every trace on both outer layers sits directly over an unbroken ground reference plane.
- **Servo power & safety:** `SMBJ15A` TVS, `2 mOhm` 2512 Kelvin shunt + `INA226AIDGSR` (`0x40`), `IPD50P04P4L-11` (`-40 V`, `-50 A`, `13 mOhm`, TO-252) P-FET load switch with `12 V` gate zener, `100 nF` soft-start `C_SS`, `100 k` pull-down on `SERVO_EN` (reset leaves robot limp), optional `0 R` hardware OC cut (`JP_OC`), `470 uF 25 V` bulk cap.
- **Regulators:** `2 A` PTC + `SS54` reverse diode -> `TPS62933DRLR` `5 V` logic buck -> `SS54` OR-ing into `V5_SYS` -> dedicated `AP2112K-3.3TRG1` (`600 mA`, `250 mV` dropout) `3V3_BRD` LDO (clean IMU/LCD rail, alive on both battery and USB-only bench power; `ESP_3V3` left NC). Second `TPS62933DRLR` for `4.0 V` ears (optional `JP_EAR5V` `0 R` jumper to drop if `DM-S0020` accepts `5 V`, `O43`).
- **Dual servo bus (`1 Mbps`):** `2x SN74LV4T125PWR` (`C90755`, quad translating 3-state buffers with `Ioff` partial power-down protection): `U_TX_BUF` @ `5 V` (`3.3 -> 5 V` push-pull, active-low `OE#` pulled up to `3V3_BRD`) + `U_RX_BUF` @ `3.3 V` (`5 V` or `3.3 V` -> `3.3 V` CMOS, zero resistor dividers, zero back-feed).
- **Sensors & Expansion:** `1x LSM6DSV16XTR` (`C5267406`) on SPI3 (`1 kHz INT1`), Waveshare 2.0 in `ST7789V` LCD (`8-pin PH2.0` `C495548`, exact pin order `VCC,GND,DIN,CLK,CS,DC,RST,BL`), Qwiic/STEMMA QT I2C port (`J_QWIIC` JST-SH `C160404`), and `2x8` stackable Extension Header (`J_EXT`: `500 mA` PTC `V5_EXT`, `3V3_BRD`, `GND`, I2C, SPI3+`EXT_CS`, `4x` ADC/GPIO).

## Files
| File | Content |
|---|---|
| `kicad/bunny_mainboard.kicad_pro` | Native KiCad 10 project |
| `kicad/bunny_mainboard.kicad_sch` | Native KiCad 10 schematic (source of truth) |
| `kicad/bunny_mainboard.kicad_sym` | Project-local verified symbol library |
| `kicad/bunny_mainboard.expected.json` | Pin-level intent file for `kicad-review --expect` |
| `jlcpcb_bom.csv` | JLCPCB PCBA BOM with LCSC C-numbers and Basic/Extended class |
| `netlist.csv` | Human-readable netlist summary |
| `pinmap_s31.md` | ESP32-S31-DevKitC-3 GPIO assignment |

## Verification
```bash
python3 .agents/skills/kicad-review/scripts/review.py \
  track-c-hw-fw/mainboard/kicad/bunny_mainboard.kicad_sch \
  --expect track-c-hw-fw/mainboard/kicad/bunny_mainboard.expected.json
python3 -I tools/calc/power_harness.py
```
