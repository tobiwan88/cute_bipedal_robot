# B.U.N.N.Y.: agent instructions

Bipedal Unit with Native Neural Yield: small bipedal robot, ~370 mm, ~1.6 kg, 10 leg DoF on Feetech STS3215 (12 V) + 2 ear servos,
ESP32-S31 controller, 3S LiPo, parts printed on a Bambu P1S. Goals: CAD in SolidCraft, PCB(A) in KiCad (+ KiCad Monkey),
firmware on ESP32, RL that runs on a Mac. Spec: `docs/Prototype_1_Design_Spec.md`. Decisions: `docs/DECISIONS.md`.

## Start
- Skills are generic and hold their own scripts: `solidcraft-cad`, `kicad-review`, `esp32-firmware`, `mujoco-rl` (git submodule `.agents/skills` = `github.com/tobiwan88/skills`; `.claude/skills/<name>` is a symlink; after a clone run `git submodule update --init`). Project facts live here and in `track-*/README.md`.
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

## Rules
- The engineer decides geometry, parts, pins, layouts and cost. Agents research, build and report with numbers and a default.
- Hardware safety: nothing moves a servo, writes servo EEPROM or opens a serial port without the engineer's go.
- A check fails or warns; a known deviation is a WARN with a decision id. No pins, no stale-note failures. Keep checks few.
- Decisions: `docs/DECISIONS.md` (Open / Taken, one line each). When one changes, grep the old value and fix every copy.
  Reports are throw-away: write the result into DECISIONS or config, then delete the report.
- Keep it small: one place per fact; a skill holds rules and commands, not status or facts that live in config or DECISIONS.
- Text: simplified technical English, compact. Code needs no extra prose. No version in file names; git holds the history.
- Work on a branch; commit per finished step after `scripts/check.sh` is OK.
- Public repo: no company data, credentials, serial ports, Wi-Fi data, tokens, MACs, host names, LAN IPs, home paths,
  order or account data, photos of people or the home. Run `scripts/privacy-check.sh` before every push.
