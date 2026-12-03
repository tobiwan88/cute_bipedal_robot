# Gates

Status per gate (definitions in `.claude/skills/robot-base`). Evidence = a command and its result, or a note with date.
Gate command: `scripts/check.sh` (quick) / `scripts/check.sh --full` (adds CAD export and MJCF regeneration).

| Track | Gate | Status | Evidence / open items |
|---|---|---|---|
| all | starter runs on the MacBook | passed 2026-12-03 | `check.sh --full` OK: stand_test PASS (1615 g, peak knee 0.36 N m, tilt 1.63 deg), env 10 s, ONNX 122.7 KB, fw tests passed, 6 parts exported |
| A | servo #1 measured, config updated | open | body, `axis_from_shaft_end`, M2 grids, rear boss (O3) |
| A | fit print P05 + P06 | open | after servo #1; ankle clearance (O5); foot mass (O2) |
| A | full part set P01-P11 | open | P02/P03, P07, P08-P10 not generated yet |
| B | stand / squat | passed 2026-12-03 | `stand_test.py` RESULT: PASS |
| B | sysID-fitted actuators | open | needs bench logs (`servo-sysid`) |
| B | walking policy | open | trainer not in repo; `stedgeai` not run |
| C | fw-common host libs | passed 2026-12-03 | `make test`: link 110 + 190 us / 50 Hz cycle; bus 1160 us budget per leg |
| C | shield pin map + schematic | open | `pinmap.md` STM32 ports empty (O4) |
| C | shield layout + order | open | |
| all | bench bring-up, one leg on P11 | open | STS register table UNVERIFIED |
