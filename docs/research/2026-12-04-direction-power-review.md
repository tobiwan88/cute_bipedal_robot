# Direction and power review, 2026-12-04

Four reviews of the same question ("is the direction right, can it be smaller or cheaper, is the power map sound"):
three read-only opus advisors (power map, scale/direction, Microduck-class path) and one external agent (Antigravity).
Brief given to all: `2026-12-04-microduck-brief.md`. Engineer's constraints: own design only inspired by Microduck,
ESP32-S31 as the only controller at first. Result: decisions D23-D27 and open items O36-O38 in `docs/DECISIONS.md`.
Evidence: `page` = page read, `snippet` = search text, `estimate` = reviewer estimate; the Microduck licence claims
(code Apache-2.0, meshes CC BY-NC-SA 4.0) are advisor statements, not verified here.

## 1. Where the reviews agree
- Do not adopt Microduck hardware or meshes; keep the own design. Microduck's published pages show no ears and no screen
  face (beak), so it is not the cute reference it was assumed to be.
- Run prototype 1 on the ESP32-S31 alone, on perfboard, with the Nucleo path kept as fall-back (S31 is new silicon,
  ESP-IDF only, no hands-on review found: UNVERIFIED).
- Do not shrink the airframe: mass scales about s^3, torque about s^4, electronics do not shrink, small servos are not
  cheaper.

## 2. Where they disagree
| Topic | Opus reviews | Antigravity | Decision |
|---|---|---|---|
| Servo voltage | 12 V / 3S, torque margin 3.2x | 10 x STS3215 at 7.4 V on 2S, margin 2.1x (marginal) | D23: 12 V / 3S |
| Total | 593.42 EUR (S31-Zero) | 427.36 EUR (DE), 335.56 EUR (low) | not like-for-like, see 3 |
| Charger | SkyRC B6neo 39.95 | ToolkitRC C3 17.95 (snippet) | D27: B6neo, C3 after a check |
2S doubles the servo currents, which doubles I2R in the 5264 contacts and the XT30 and saturates the INA226 at about half
the torque (power review).

## 3. BOM reconciliation (script output, EUR)
| Group | Ours (S31-Zero) | Antigravity B-DE |
|---|---|---|
| Servos | 275.00 (11) | 243.50 (10) |
| Ears | 13.19 | 13.19 |
| Face | 33.78 | 33.78 |
| IMU, bus, bucks, perfboard, passives | 38.78 | 41.94 |
| Battery + charger | 66.04 | 35.95 |
| Mechanical + print | 106.12 | 45.00 |
| Power safety + harness | 60.51 | 14.00 |
| **Total** | **593.42** | **427.36** |
Antigravity's total omits the fuse, loop key and LiPo bag, has one servo fewer, a cheaper unverified charger and lower print
and fastener estimates. Swaps that are real and independent of voltage: ToolkitRC C3 saves 22.00 (unverified price), no
spare servo saves 25.00 (not taken, D14/D25).

Adopted first-build BOM (D24): `order_list_proposed.csv` = **600.22 EUR** (560.27 without the charger), with the
ESP32-S31-DevKitC-3 (+6.80 over the Zero) because the Zero's 15 GPIO do not cover about 23 needed pins (O36). Old
Nucleo + shield BOM was 727.66 EUR; those lines stay at qty 0 as the fall-back.

## 4. Power-map review findings (opus, read-only; numbers from the reviewer's script, datasheets read: TPS62933, INA226, UM3417)
STS3215 electrical figures, XT30/5264 ratings, ATM fuse curve, SQJQ141EL and DM-S0020 data were not reachable: UNVERIFIED.
| # | Finding | Default fix | Decision |
|---|---|---|---|
| A1 | P-FET Vgs reaches 24.4 V at the TVS clamp (FAIL) | N-FET gate drive on SERVO_EN, 100 k pull-down, 10 k pull-up, 10 k series, 12 V zener (about 0.10) | P1 |
| A2 | reverse polarity reaches bucks and servos | SS54 / ideal diode on the F2 branch, meter check on adapters | P3 |
| A3 | DM-S0020 voltage rating unknown | buck #2 at 4.0 V until verified | P4 |
| A4 | 470 uF before the FET gives an insertion spark | bulk cap after the FET, small ceramic upstream | D26 |
| B1 | INA226 ALERT has one function; VBUS after F1 | ALERT = over-current, UV polled with >= 16 averaging, VBUS from the logic tap | P6 |
| B2 | 5 mOhm shunt 3.65 W at stall, INA226 saturates at 16.4 A | 2 mOhm: 1.46 W, 40.96 A full scale | P2 |
| B3 | 5264 contacts up to 2.7x rating at stall | L2 stall rule (200 ms); optional servo protection-current register (EEPROM write, needs the engineer's go) | D26 |
| B4 | soft-start SOA unknown, SQJQ141EL oversized | measure servo input capacitance on servo #1, then pick | O38 (P7) |
| B5 | USB back-feed into the face board | Schottky buck to face 5 V | D26 |
| C1 | WS2812 data 3.3 V vs 5 V VDD | spare 74HCT126 gate | D26 |
| C2 | buzzer on a boot-UART pin | accept | |
| C3 | `netlist.csv` stale (tap after F1, E5V, ICM breakout, CN8) | netlist v2 for the S31-only build | pending |
P5: an N6 / S31 reset leaves the robot limp (SERVO_EN pull-down). Loop key pulled while walking kills everything including
logging (accepted in D18). Charge the pack out of the robot.

S31-only specifics: SERVO_EN needs a non-strapping GPIO that stays low through reset; BLE and motion share one chip, so the
task watchdog must drop SERVO_EN; bus RX dividers stay mandatory (3.3 V IO); IMU and INA226 run from the board's 3V3
(rating UNVERIFIED); S31 pin list UNVERIFIED (O36).

## 5. Not yet done (next steps)
- Netlist v2 and S31 pin map (`pinmap_s31.md`, O36); `pinmap.md` and the old netlist stay as the Nucleo fall-back.
- `tools/calc/power_harness.py` (O12): rows = stand/walk/peak/stall current, pack sag, XT60/XT30, wire drop, F1 ratio and
  short-circuit current, F2, shunt power, INA226 full scale and LSB, 5264 per feed, FET conduction and soft-start energy,
  Vgs at clamp, TVS vs buck/INA226/servo limits, buck loss and Tj, 5 V and ear budgets, regen vs cap, ground shift,
  low-battery threshold vs sag.
- Config placeholders (controller board, shield) and `assembly_view.py` placeholders follow D24 when the geometry is touched (O28).
- Servo gate (D25) and S31 bring-up (O37): the engineer's go is needed before anything moves a servo or opens a serial port.
