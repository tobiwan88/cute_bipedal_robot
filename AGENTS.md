# B.U.N.N.Y.: agent instructions

Bipedal Unit with Native Neural Yield: small bipedal robot, ~370 mm, ~1.6 kg, 10 leg DoF on Feetech STS3215 (12 V) + 2 ear servos,
ESP32-S31 controller, 3S LiPo, parts printed on a Bambu P1S. Goals: CAD in SolidCraft, PCB(A) in KiCad (+ KiCad Monkey),
firmware on ESP32, RL that runs on a Mac.

## Start
- Skills are generic and hold their own scripts: `solidcraft-cad`, `kicad-review`, `esp32-firmware`, `mujoco-rl` (git submodule `.agents/skills` = `github.com/tobiwan88/skills`; `.claude/skills/<name>` is a symlink; after a clone run `git submodule update --init`). Project facts live in config/code and the short `track-*/README.md` entry points.
- Prefer the existing tool (SolidCraft MCP and CLI, kicad-cli, KiCad Monkey `kcr`, Bambu Studio CLI, `idf.py`) over our own wrapper.
- Single source of truth: `config/bunny.json` (targets: `config/requirements.json`). CAD and MJCF are generated from it.
- Generated output (`track-a-cad/out`, `sc`, MJCF, ONNX, renders) is never hand-edited and not in git.
  Vendor files and datasheets (`references/`, `docs/ST3125/`) stay local.
- The KiCad files are the electrical design source. The structs in `fw-common/include/bny_link.h` are the wire format.

## Commands
- Venv: `uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt`
- Gate: `scripts/check.sh` (quick) or `scripts/check.sh --full` (adds the SolidCraft build, STL check, assembly view, stand test).
- CAD: `.venv/bin/python .agents/skills/solidcraft-cad/scripts/sc_build.py [part]`. ECAD: `python3 .agents/skills/kicad-review/scripts/review.py --doctor`.
- Numbers: every number in a reply (size, mass, torque, timing, cost) comes from a script run in this turn (`tools/calc/`, `stand_test.py`, `make test`).

## Open (not in code/config)
- Servo #1 unmeasured: STS3215 body, axes, M2 grids, spline, rear boss (idler MF105ZZ vs printed hub); DM-S0020 ear servo
  size and 5 V rating (runs 4.0 V until verified). Fit print P13 first.
- Bench gates before motion: actuator kp/kv/deadband/latency, load-switch P-FET pick (measure servo input capacitance),
  mainboard power path verified before IMU/servo readback.
- S31 gate (O37): IMU 1 kHz, dual bus 1 Mbps, display + BLE, policy 50 Hz pass criteria before ordering more servos.
- Later phases, not now: mjlab GPU training, foot FSR/ToF/camera, hardware over-current cut.

## Rules
- The engineer decides geometry, parts, pins, layouts and cost. Agents research, build and report with numbers and a default.
- Hardware safety: nothing moves a servo, writes servo EEPROM or opens a serial port without the engineer's go.
- A check fails or warns; a known deviation is a WARN with a decision id. No pins, no stale-note failures. Keep checks few.
- Decisions are git commits (D-ids in messages and code comments); open items live in `## Open`.
  When a decision changes, grep the old value and fix every copy.
- Documentation is not a deliverable: create no new `.md` files (docs, reports, notes) unless the engineer asks,
  and keep only what is not obvious from source files. Facts go to config/code; stale prose docs are deleted (git keeps history).
- Keep it small: one place per fact; a skill holds rules and commands, not status or facts that live in config/code.
- Text: simplified technical English, compact. Code needs no extra prose. No version in file names; git holds the history.
- Work on a branch; commit per finished step after `scripts/check.sh` is OK.
- Public repo: no company data, credentials, serial ports, Wi-Fi data, tokens, MACs, host names, LAN IPs, home paths,
  order or account data, photos of people or the home. Run `scripts/privacy-check.sh` before every push.
