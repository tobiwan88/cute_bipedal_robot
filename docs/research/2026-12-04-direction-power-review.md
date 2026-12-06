# Direction, board and power, 2026-12-04

Sources: three read-only opus reviews (power map, scale/direction, Microduck-class path) and Antigravity. Decisions: D23, D24, D26, D29
in `docs/DECISIONS.md`. Evidence: datasheets read (TPS62933, INA226, UM3417); STS3215, XT30/5264, fuse curve and FET SOA UNVERIFIED.

## Direction
- Keep scale 1.0, STS3215 12 V, 3S (D23). 7.4 V / 2S gives 2.1x torque margin vs 3.2x and doubles currents; rejected.
- Microduck is inspiration only (no ears or screen face in its published pages); own design (D24).
- First build on the ESP32-S31-DevKitC-3 alone; Nucleo files are the fall-back. The Zero's 15 GPIO do not cover about 23 pins; pin map D30.
- Antigravity's 427.36 EUR is not like-for-like (no fuse, loop key, LiPo bag; 10 servos; cheaper unverified charger; lower print estimate).

## Motor control
Nothing to add: the STS3215 has its own driver and absolute encoder. Only a half-duplex bus buffer (74HCT126, 2 gates) with RX
dividers per leg chain, 1 Mbps, 250 Hz.

## Main board (D29)
Needed for the power path: P-FET load switch (SMD only), 2512 shunt, TVS, LGA IMU. Everything SMD goes on the PCBA (bucks, buzzer, LEDs,
bulk cap, PTC, connectors too); only the DevKit sockets are hand-soldered. Fuse F1 is an inline harness part.
`tools/calc/board_cost.py`: 96.04 EUR for 2 assembled boards (13 Extended types, one setup fee each; LEDs and feedback resistors are Basic).
Dropping the buzzer would save one type (-4.22 EUR); open items in `docs/REVIEW-2026-12-05.md`.

## Power (`tools/calc/power_harness.py`, inputs `config/power.json`)
Stall 27.7 A; servo sag 8.74 V at 3.5 V/cell; shunt 2 mOhm 1.53 W, INA226 full scale 41.0 A; board copper 6.5 mm at 15 A (1 oz).
Warnings kept on purpose: XT30 1.84x and 5264 contacts 2.7x / 1.8x at stall (stall rule, feed legs at hip and knee), F1 does not
protect against stall (firmware rule), UV trip needs averaging, TVS does not protect the servos. Fixes: D26.

## Open
S31 bring-up gate (O37), FET part (O38), main-board electrical fixes (O42, REVIEW R1-R6). Torque margin here is against stall; rated-torque view in O39.
