# B.U.N.N.Y.

Bipedal Unit with Native Neural Yield: small bipedal robot (~370 mm, 10 leg DoF, STS3215 servos, ESP32-S31). Every size comes from `config/bunny.json`;
CAD and MuJoCo model are generated from it.

| Path | Content |
|---|---|
| `config/` | single source of truth (mm, deg, g) and requirement targets |
| `track-a-cad/` | SolidCraft recipes and generators; build with `.agents/skills/solidcraft-cad/scripts/sc_build.py` ([README](track-a-cad/README.md)) |
| `track-b-sim/` | MuJoCo model generator, stand test, RL env |
| `track-c-hw-fw/` | firmware libraries, servo bench tool, main board (KiCad) |
| `tools/` | CAD build and check tools, calc scripts |
| `docs/` | spec, decisions |
| `.agents/skills/` | agent skills per area (`.claude/skills` links to them) |

## Setup (macOS)
```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
scripts/check.sh            # quick gate; --full adds the SolidCraft build and the assembly view
```

## Run
| Area | Command |
|---|---|
| CAD | `.venv/bin/python .agents/skills/solidcraft-cad/scripts/sc_build.py` (needs SolidCraft) |
| CAD assembly | `.venv/bin/python tools/cad/assembly_view.py` (`mjpython ... --view` for the viewer) |
| Sim | `cd track-b-sim && python gen_mjcf.py && python stand_test.py` |
| Firmware | `cd track-c-hw-fw/fw-common && make test` |
| Servo bench | `python track-c-hw-fw/bench/sts_bench.py --selftest` |
| PCB review | `python3 .agents/skills/kicad-review/scripts/review.py --doctor` |

Generated files (`track-a-cad/out`, `track-a-cad/sc`, MJCF, renders) are not in git; the commands above create them.
