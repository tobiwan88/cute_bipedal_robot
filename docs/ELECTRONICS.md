# Electronics & Mainboard (`track-c-hw-fw/mainboard/`)

B.U.N.N.Y. runs on a single `60 x 90 mm` 4-layer JLCPCB PCBA carrying an `ESP32-S31-DevKitC-3` (`35.52 x 78.74 mm`). For BOM, netlist, and pin-level review details, see [track-c-hw-fw/mainboard/README.md](../track-c-hw-fw/mainboard/README.md) and [pinmap_s31.md](../track-c-hw-fw/mainboard/pinmap_s31.md).

## 1. 4-Layer EMI Stackup
- **`F.Cu` (1 oz)**: Components, signals, and local power.
- **`In1.Cu` & `In2.Cu`**: Two **100% solid unbroken `GND` planes** (`0.21 mm` under outer layers, zero traces) so every signal sits directly over a ground reference.
- **`B.Cu` (1 oz)**: Secondary routing plus a heavy rear `VSERVO` copper pour (`Y = 162..189.5 mm`) feeding the left/right leg servo buses.

## 2. Power Tree & Servo Protection
- **3S LiPo input (`~11.1–12.6 V`)**: Enters through a rear XT60 loop key, `SMBJ15A` TVS (`D_TVS`), and reverse-polarity diode (`D_REV`).
- **Protected servo switch (`Q_LOAD`)**: `IPD50P04P4L-11` P-FET load switch with `12 V` gate zener, `100 nF` soft-start (`C_SS`), `100 kΩ` pull-down on `SERVO_EN` (reset leaves the robot limp), optional `0 Ω` hardware over-current cut (`JP_OC`), and `470 µF 25 V` bulk capacitor.
- **Current & voltage telemetry (`U_INA226`)**: `2 mΩ` 2512 Kelvin shunt + `INA226` (`0x40`) with `ALERT` routed to the `ESP32-S31`.
- **Logic & ear rails**:
  - `2 A` PTC + `SS54` -> `TPS62933` `5 V` logic buck (`U_BUCK5`) -> `SS54` OR-ing into `V5_SYS` -> dedicated `AP2112K-3.3` `3.3 V` LDO (`3V3_BRD`), keeping IMU and display alive on both battery and USB-only bench power.
  - Second `TPS62933` (`U_BUCK4`) supplies `4.0 V` for the `DM-S0020` ear servos (with optional `JP_EAR5V` `0 Ω` jumper).

## 3. Dual 1 Mbps Servo Bus & Sensors
- **Level-shifted 1 Mbps buses (`U_TX_BUF`, `U_RX_BUF`)**: Two `SN74LV4T125PWR` quad 3-state buffers (`3.3 V <-> 5 V`) with `Ioff` partial power-down protection—no resistor dividers and no back-feed onto data lines when servo power is off.
- **IMU (`U_IMU`)**: `LSM6DSV16X` 6-axis IMU on SPI3 with `1 kHz` `INT1`.
- **Display & expansion**: Waveshare 2.0" `ST7789V` IPS LCD (`8-pin PH2.0`), Qwiic/STEMMA QT I2C (`J_QWIIC`), buzzer (`BZ1`), user button (`SW_USR`), 2 status LEDs, and `2x8` stackable `J_EXT` header (`500 mA` PTC `V5_EXT`, `3V3_BRD`, I2C, SPI3 + `EXT_CS`, 4x ADC/GPIO).

## 4. Verification
```bash
python3 .agents/skills/kicad-review/scripts/review.py \
  track-c-hw-fw/mainboard/kicad/bunny_mainboard.kicad_sch \
  --expect track-c-hw-fw/mainboard/kicad/bunny_mainboard.expected.json
python3 -I tools/calc/power_harness.py
```
