---
name: robot-base
description: Ground rules for all Pebble-Walker work - single source of truth, numbers from scripts, decisions, gate, public-repo limits. Read first for any task (CAD, PCB, firmware, RL, decisions). Area skills - cad-parts, kicad-review, fw-common, sim-mujoco.
---

# Robot base

## Source of truth
- Geometry, masses, limits, rates: `config/pebble_walker.json`; spec targets as data: `config/requirements.json`.
- CAD (`tools/cad/sc_build.py`) and MJCF (`track-b-sim/gen_mjcf.py`) are generated from the config. Change a number there, regenerate both.
- Generated files are never hand-edited and never committed: `track-a-cad/out`, `sc`, MJCF, ONNX, renders.
- KiCad files are the electrical design source. The C structs in `fw-common/include/pw_link.h` are the wire format.

## Numbers
- A number in a reply (size, mass, torque, timing, cost) comes from a script run in this turn: `tools/calc/*.py`, `stand_test.py`, `make test`.
- A check script reads config + requirements, prints `OK|WARN|FAIL` rows and ends with `<name>: OK|FAILED`. Add `--selftest` only for non-trivial formulas.

## Gate
- `scripts/check.sh` (quick) and `--full` (adds SolidCraft build, STL check, assembly view, stand test).
- A check fails or warns. A known deviation is a WARN with a decision id in the check text. No pins, no stale-note failures.
- Keep checks few: add one only when a real fault would have been caught by it.

## Decisions
- `docs/DECISIONS.md`: Open (engineer decides, agent gives a default) and Taken (one line each). One place per fact.
- When a decision changes, grep the old value and fix every copy (config, generators, firmware constants, pin map).
- Research and review reports are throw-away: write the result into DECISIONS or config, then delete the report.

## Working
- The engineer decides geometry, parts, pins, cost. Agents research, build, check, report with numbers and a default.
- Hardware safety: no servo motion, EEPROM write or serial port without the engineer's go.
- Text in simplified technical English, compact; code needs no extra prose. No version in file names.
- Public repo: never commit company data, credentials, ports, Wi-Fi data, tokens, MACs, hosts, LAN IPs, home paths, order data,
  photos of people or the home, or vendor files and datasheets. Run `scripts/privacy-check.sh` before a push.

## Skills
- One folder per area in `.agents/skills/<name>/SKILL.md` (< 80 lines); `.claude/skills/<name>` is a symlink.
- A skill holds rules and commands, not status or facts that live in config or DECISIONS.
