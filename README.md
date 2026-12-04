# cute_bipedal_robot — Pebble-Walker v1.3

A small bipedal robot. Starter monorepo

Prepared 3 Dec 2026. Every geometry number comes from **`config/pebble_walker_v13.json`**. The MJCF and the CAD
are both generated from it, so change a value there and re-run, and sim and CAD stay in sync.

```
config/pebble_walker_v13.json      single source of truth (mm, deg, g)
docs/                               design spec v1.3
track-a-cad/solidcraft/             SolidCraft recipes from config (tools/cad/sc_build.py): P01/P01c, P04/P05, P06, P08 shell, P11
track-a-cad/pw_parts.py             legacy CadQuery generator (cross-check)
track-a-cad/out/                    STEP + STL already exported
track-b-sim/gen_mjcf.py             -> pebble_walker.xml
track-b-sim/stand_test.py           stand + squat check (headless or --view)
track-b-sim/pebble_env.py           50 Hz velocity-tracking env with domain-randomization hooks
track-b-sim/export_onnx.py          MLP -> ONNX (IR 8, opset 13) + dummy_policy.onnx for stedgeai
track-c-hw-fw/fw-common/            C99 libs shared by STM32N6 + ESP32-S3: pw_link (COBS+CRC16), sts_bus (STS3215)
track-c-hw-fw/bench/sts_bench.py    USB-adapter tool: scan, set ID, return delay 0, step/chirp logs for sysID
track-c-hw-fw/pcb-shield/           draft netlist.csv, proposed pinmap.md, order lists; native KiCad pending
```

## Setup on the MacBook

```bash
uv venv --python 3.12 .venv && source .venv/bin/activate   # Python 3.14 is too new for cadquery/mujoco
uv pip install -r requirements.txt
scripts/check.sh            # gate; --full adds CAD export + MJCF regen
```

## Working with engineering agents

`AGENTS.md` is canonical; shared skills live in `.agents/skills/`. `.claude/skills/` symlinks to them for Claude Code; `GEMINI.md` imports `AGENTS.md`; Claude role presets are optional. Gates and decisions: `docs/GATES.md` and `docs/DECISIONS.md`.

## Run order

| Track | Command | What you should see |
| :--- | :--- | :--- |
| B | `cd track-b-sim && python gen_mjcf.py && python stand_test.py` | `RESULT: PASS`, peak knee ≈ 0.36 N·m in the squat |
| B | `mjpython stand_test.py --view` | the viewer (on macOS the viewer needs `mjpython`) |
| B | `python pebble_env.py` | survives 10 s with zero action |
| B/C | `python export_onnx.py` then `stedgeai generate -m dummy_policy.onnx --target stm32n6 --st-neural-art` | 123 KB model; checks the ST toolchain end to end |
| A | `.venv/bin/python tools/cad/sc_build.py` | SolidCraft parts, clearance checks, STEP/STL/URDF in `track-a-cad/out/`; masses via `tools/cad/slice_mass.py` |
| A | `.venv/bin/python tools/cad/assembly_view.py` (`mjpython ... --view` for the viewer) | full-assembly MJCF `track-b-sim/pebble_walker_assembly.xml`, front/side/iso PNGs in `docs/research/renders/`, `track-a-cad/out/assembly.glb` (browser glTF viewer, Blender); placement vs joint anchors and interpenetration; `--pose zero|crouch`, `--mirror-right-leg` |
| A | `.venv/bin/python tools/cad/sc_drawings.py` then `tools/cad/print_analysis.py` | A3 print-review drawings and thickness / overhang maps in `docs/drawings/` (table in its README) |
| C | `cd track-c-hw-fw/fw-common && make test` | `test_link: all passed`, `test_sts: all passed` |
| C | `python track-c-hw-fw/bench/sts_bench.py --selftest` | `selftest passed`; with a servo: `--port ... scan` |

## Historical starter results from the run here (Linux, MuJoCo 4.1, CadQuery 2.8, gcc 13)

- MJCF: 1615 g model (budget 1575 g; spare 10 g per body for screws). Stands and squats with < 2° tilt.
- Env: 45-dim obs, 10-dim action, 50 Hz, holds the standing pose for 10 s with zero action.
- ONNX: 45 → 128 → 128 → 64 → 10 MLP, 31 k params, 123 KB (target < 200 KB); loads in onnxruntime.
- CAD: all six STLs are watertight single bodies.
  - P04/P05 links: 31.8 × 49 × 124 mm, ≈ 28 g each.
  - P06 foot: ≈ 49 g, which is 19 g over budget. Add infill cut-outs in Onshape.
  - P01 pelvis: ≈ 55 g.
- Firmware:
  - Link frames: CmdPacket 22 bytes and TelemPacket 38 bytes on the wire, about 300 µs per 50 Hz cycle at 2 Mbps.
  - STS bus budget: 1.16 ms per leg cycle at 1 Mbps, against a 4 ms cycle at 250 Hz.
  - A servo that doesn't answer doesn't desync the others.

## Things to verify before trusting them (marked in code)

1. **Servo #1 measurements.** Update `servo_sts3215` in the config: body size, `axis_from_shaft_end`, M2 grid, and the rear boss diameter (it decides the bearing: MF105ZZ, F684ZZ or a printed hub). Then regenerate and print P05 + P06 as the fit check.
2. **STS register table.** The addresses follow Feetech's SMS/STS table. Check them against your servo firmware before writing EEPROM (ID, return delay).
3. **Ankle clearance.** The ankle servo end sweeps a ≈ 16 mm radius, so P06 has a relief cut that leaves ≈ 3 mm of floor under the servo. If it flexes, raise the ankle height from 22 to 26 mm in the config (v1.4).
4. **Pin map and power.** `pinmap.md` is a researched proposal. O4 and O6 remain open; `netlist.csv` predates the proposal and is not approved for schematic generation. See [ECAD tooling](docs/pcb-tooling-evaluation.md).
5. **Sim-to-real.** Replace the actuator defaults in `gen_mjcf.py` (kp, damping, armature, latency) with values fitted from the `sts_bench.py` step and chirp logs.

## Historical starter gaps (see GATES for current status)

- P02/P03 hip brackets and the P08–P10 shell. These depend on the measured servo, so they're best done in Onshape.
- The PPO trainer itself. Plug `PebbleWalkerEnv` into Mujoco-mlx or your MLX PPO.
- The STM32/ESP32 project scaffolds. Add `fw-common/src/*.c` to the CubeIDE and ESP-IDF projects.

## ECAD tools (P0 experiment)

See [setup and review commands](docs/pcb-tooling-evaluation.md). Run `python3 .agents/skills/kicad-review/scripts/review.py --doctor` and `--qualify`; review once a native schematic exists. The CSV is not a KiCad project.
