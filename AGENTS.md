# B.U.N.N.Y.: agent instructions

Bipedal Unit with Native Neural Yield: small bipedal robot, ~370 mm, ~1.6 kg, 10 leg DoF on Feetech STS3215 (12 V) + 2 ear servos,
ESP32-S31 controller, 3S LiPo, parts printed on a Bambu P1S. Goals: CAD in SolidCraft, PCB(A) in KiCad (+ KiCad Monkey),
firmware on ESP32, RL that runs on a Mac.

## Start
- Skills (submodule `.agents/skills`, symlinked in `.claude/skills`): `solidcraft-cad`, `kicad-review`, `esp32-firmware`, `mujoco-rl`.
  Use the product tools first (SolidCraft MCP/CLI, `kicad-cli`, `kcr`, `idf.py`); scripts only add what they lack. After a clone: `git submodule update --init`.
- Single source of truth: `config/bunny.json` (targets: `config/requirements.json`); CAD and MJCF are generated from it. The policy contract (action scale, action filter, gait schedule) is `bunny.json` `policy`; sim reads it via `track-b-sim/walk_gen.py`.
  Generated output is never hand-edited and not in git. Vendor files (`references/`, `docs/ST3125/`) stay local.
- KiCad files are the electrical design source; structs in `fw-common/include/bny_link.h` are the wire format.

## Commands
- Venv: `uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt`
- Gate: `scripts/check.sh` (`--full` adds SolidCraft build, STL check, assembly view).
- Hooks: `.venv/bin/pre-commit install` once; commit runs ruff, ty, clang-format, codechecker, privacy; push adds fw host tests.
- CAD: `.venv/bin/python .agents/skills/solidcraft-cad/scripts/sc_build.py [part]`; plates: `tools/cad/print_plates.py`.
- ECAD: `python3 .agents/skills/kicad-review/scripts/review.py --doctor`; mainboard check: same script on
  `track-c-hw-fw/mainboard/kicad/bunny_mainboard.kicad_sch --expect track-c-hw-fw/mainboard/kicad/bunny_mainboard.expected.json`.
- Numbers: every number in a reply comes from a script run in this turn (`tools/calc/`, `stand_test.py`, `scripts/check.sh`; firmware tests run as CMake/ctest inside it).

## Open (not in code/config)
- Servo #1 unmeasured: STS3215 body, axes, M2 grids, spline, rear boss (idler MF105ZZ vs printed hub); DM-S0020 ear servo
  size and 5 V rating (runs 4.0 V until verified). Print P13 first, pick fits, set `print.*` keys, then P05+P06 fit print.
- P03 hip roll bracket (photo match): the front horn cheek broke at the tie beam during support removal.
  Check local support release and trial a wider, gusseted RollCheekF–TieBeam joint with servo and horn clearance verified.
- Bench gates before motion: actuator kp/kv/deadband/latency, load-switch P-FET pick (measure servo input capacitance),
  mainboard power path verified before IMU/servo readback. STS register addresses UNVERIFIED; first servo-bus test confirms the driver's TX-echo handling (ping must return OK); servo RX only behind the
  10 k / 20 k divider (pins not 5 V tolerant).
- S31 gate (O37): IMU 1 kHz, dual bus 1 Mbps, display + BLE, policy 50 Hz pass criteria before ordering more servos.
- Later phases, not now: mjlab GPU training, foot FSR/ToF/camera, hardware over-current cut.

## Rules
- The engineer decides geometry, parts, pins, layouts and cost. Agents research, build and report with numbers and a default.
- Hardware safety: nothing moves a servo, writes servo EEPROM or opens a serial port without the engineer's go.
- A check fails or warns; a known deviation is a WARN with a decision id. No pins, no stale-note failures. Keep checks few.
- Decisions are git commits (D-ids in messages and code comments); open items live in `## Open`.
  When a decision changes, grep the old value and fix every copy.
- Documentation is not a deliverable: create no new `.md` files unless the engineer asks, and keep only what is not
  obvious from source files. Facts go to config/code, one place per fact; stale prose docs are deleted (git keeps history).
- Work on a branch; commit per finished step after `scripts/check.sh` is OK. No version in file names.
- Public repo: no company data, credentials, serial ports, Wi-Fi data, tokens, MACs, host names, LAN IPs, home paths,
  order or account data, photos of people or the home. The privacy hook must pass.
