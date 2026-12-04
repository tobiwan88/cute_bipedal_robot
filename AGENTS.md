# Pebble-Walker: engineering agent instructions

Small bipedal robot, spec v1.3 (locked 2026-12-03): ~370 mm, ~1.6 kg, 10 leg DoF on Feetech STS3215 (12 V) + 2 ear
servos, NUCLEO-N657X0-Q for motion (IMU 1 kHz, servo bus 250 Hz, policy 50 Hz), Waveshare ESP32-S3-LCD-2 face, 3S LiPo,
Bambu P1S printed parts. Three tracks: A CAD (SolidCraft recipes + `tools/cad/sc_build.py`; CadQuery `pw_parts.py` legacy), B MuJoCo sim + RL policy -> ONNX -> stedgeai, C firmware,
servo bench and KiCad adapter shield. Status per gate: `docs/GATES.md`; open decisions: `docs/DECISIONS.md`.

## Start here
- Read `.agents/skills/robot-base/SKILL.md` first; then the relevant skill: cad-parts, sim-mujoco, servo-sysid, fw-common, pcb-shield, robot-review (project); kicad-review, review-delegation (generic, reusable in other projects).
- Skills follow the Agent Skills format in `.agents/skills/<name>/` (Codex and OpenCode discover them there); `.claude/skills/<name>` are symlinks for Claude Code (on Windows enable `core.symlinks`). Conventions: robot-base "Writing skills"; `python3 -I tools/skills_check.py` checks them. Optional Claude role presets: `.claude/agents/`.
- Delegate by role, capability and task scope, not provider. Research reports: `docs/research/`.
- Single source of truth: `config/pebble_walker_v13.json`; spec targets as data: `config/requirements_v13.json`.
  Never hand-edit generated files (`pebble_walker.xml`, `track-a-cad/out/*`, `*.onnx`); change config or the generator.

## Commands
- Venv: `uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt` (Python 3.14 is too new; includes trimesh for the STL gate).
- Gate: `scripts/check.sh` (stack check, fw tests, bench selftest, stand test, privacy); `--full` adds the SolidCraft build, STL watertight check, assembly view and MJCF regen, and fails on a skipped step (`--allow-skip`).
- ECAD: skill kicad-review; `python3 .agents/skills/kicad-review/scripts/review.py --doctor | --qualify | <root>.kicad_sch [--layout] [--expect intent.json]`. Shield plan: `docs/pcb-tooling-evaluation.md`.
- Numbers: `python3 -I tools/calc/stack_check.py`; rule: every number in a reply comes from a script run.
- macOS: `make test` falls back to an older SDK when the default Command Line Tools SDK fails to link (`check.sh` does it).
- Viewer on macOS: `mjpython stand_test.py --view`. Full assembly (CAD parts on the sim tree): `mjpython tools/cad/assembly_view.py --view`; no flag writes PNGs + GLB.

## Working rules
- The engineer decides geometry, parts, servo, pins, packet and obs/action layouts, cost; agents find, build and report.
- No version in file names (`_v13`, `_v2`, `_final`, `_new`, `_old`): git holds the history, a file's version is its `revision` field or
  header. Change the file in place; never keep a copy next to it. Legacy names `config/pebble_walker_v13.json`,
  `config/requirements_v13.json` and the `Prototype_1_Design_Spec v1.3.md` stay until one dedicated step renames them with every reference.
- Hardware safety: nothing moves a servo, writes servo EEPROM or opens a serial port without the engineer's go.
- Work on a branch, commit per finished step after `scripts/check.sh` OK. Update applicable canonical docs, `docs/GATES.md` and
  `docs/DECISIONS.md` in the same step as a decision.
- Public personal repo: do not use company designs, documents, credentials or other internal data here; never commit serial port names, Wi-Fi data, tokens, MACs, host names, LAN IPs, home paths, order or
  account data, photos of people or the home. Personal notes in `CLAUDE.local.md` (ignored). `scripts/privacy-check.sh`
  before every push.
