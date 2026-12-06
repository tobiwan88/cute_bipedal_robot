# Pebble-Walker: agent instructions

Small bipedal robot: ~370 mm, ~1.6 kg, 10 leg DoF on Feetech STS3215 (12 V) + 2 ear servos, ESP32-S31 controller, 3S LiPo,
parts printed on a Bambu P1S. Goals: CAD in SolidCraft, PCB(A) in KiCad (+ KiCad Monkey), firmware on ESP32, RL that runs on a Mac.
Spec: `docs/Prototype_1_Design_Spec.md`. Decisions: `docs/DECISIONS.md`.

## Start
- Read `.agents/skills/robot-base/SKILL.md`, then the skill of the area: `cad-parts`, `kicad-review`, `fw-common`, `sim-mujoco`.
- Single source of truth: `config/pebble_walker.json` (targets: `config/requirements.json`). Generated files are never hand-edited.
- Generated output (`track-a-cad/out`, `sc`, MJCF, ONNX, renders) is not in git. Vendor files and datasheets (`references/`, `docs/ST3125/`) stay local.

## Commands
- Venv: `uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt`
- Gate: `scripts/check.sh` (quick) or `scripts/check.sh --full` (adds the SolidCraft build, STL check, assembly view, stand test).
- CAD: `.venv/bin/python tools/cad/sc_build.py [part]`. ECAD: `python3 .agents/skills/kicad-review/scripts/review.py --doctor`.
- Numbers: every number in a reply comes from a script run (`tools/calc/`).

## Rules
- The engineer decides geometry, parts, pins, layouts and cost. Agents research, build and report.
- Hardware safety: nothing moves a servo, writes servo EEPROM or opens a serial port without the engineer's go.
- Keep it small: one place per fact, no copy of a decision in several files, no report that outlives its decision.
- Text: simplified technical English, compact. Code needs no extra prose.
- No version in file names; git holds the history.
- Work on a branch; commit per finished step after `scripts/check.sh` is OK.
- Public repo: no company data, credentials, serial ports, Wi-Fi data, tokens, MACs, host names, LAN IPs, home paths,
  order or account data, photos of people or the home. Run `scripts/privacy-check.sh` before every push.
