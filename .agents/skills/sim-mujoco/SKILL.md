---
name: sim-mujoco
description: Covers Pebble-Walker simulation and learning (track B) - MJCF generation (gen_mjcf.py), stand and squat tests, the 50 Hz velocity-tracking env (pebble_env.py), reward and observation changes, domain randomization, PPO training, ONNX export and the stedgeai STM32N6 check. Use for any sim or policy change on this robot; actuator fitting from bench logs is servo-sysid. Read robot-base first.
---

# Simulation and policy (track B)

Read `robot-base`. Files in `track-b-sim/`. Venv: `.venv` at the repo root (Python 3.12; MuJoCo, onnx, onnxruntime).
On macOS the viewer needs `mjpython stand_test.py --view`; everything else runs headless with `python`.

## Pipeline
1. `python gen_mjcf.py` -> `pebble_walker.xml` (generated from config, never hand-edited).
2. `python stand_test.py` -> `RESULT: PASS`, model mass, tilt, peak torque per joint vs stall.
3. `python pebble_env.py` -> survives 10 s with zero action.
4. Train (trainer not in repo yet; stack decision O13, report `docs/research/2026-12-03-sim-rl.md`): phase 1 on the Mac =
   C MuJoCo + `vec_env.py` (8-10 processes) + RSL-RL PPO on CPU; phase 2 after sysID = mjlab on a rented GPU with the
   same MJCF. Not Mujoco-mlx (toy-level, slow). Logs to `runs/` (ignored).
5. `python export_onnx.py` -> ONNX IR 8 / opset 13; then `stedgeai generate -m <model>.onnx --target stm32n6 --st-neural-art`.

## Rules
- Observation and action layout are an interface with firmware: 45 obs / 10 act from `requirements_v13.json`
  `policy`. Changing order, scale or size is a decision; keep the 4 spare obs so ONNX input size stays fixed.
- Rates: physics 2 ms, policy 50 Hz (decimation 10), matching `rates_hz`; firmware runs the same decimation (review).
- Actions are offsets from the neutral pose times `ACTION_SCALE`, sent to position actuators like the real STS3215.
- Joint limits and ranges in the MJCF come from config `joint_limits_deg`; joint order is the spec joint index 0-9.
- Actuator model (kp, damping, armature, latency, torque limit) is UNVERIFIED until fitted (`servo-sysid`); after
  fitting it lives in config, not as defaults in `gen_mjcf.py`.
- Domain randomization ranges cover the fitted values with margin: friction, payload, kp, latency, IMU noise (DR hooks).
- Torque margin: peak actuator torque in `stand_test.py` against `stall_torque_nm`; hip roll carries ~0.93 N m static,
  so log it per experiment (spec section 2).
- A policy is accepted with numbers: command tracking error, falls per minute under DR, peak torque, ONNX size
  < `policy.onnx_max_kb`, stedgeai RAM/flash and inference time on the N6 fitting the 20 ms budget.
- Actor stays small (45-128-128-64-10, ~123 KB fp32) for the N6 budget; the critic may be large (never exported).
- Latency is modelled in 2 ms physics substeps, not 20 ms control steps.
- Keep training reproducible: seed, config revision, git hash, DR ranges and reward weights saved with each run.
- Change of geometry or mass = regenerate MJCF and rerun steps 2-3 before training on it (gate).

## Checks
| Check | Command |
|---|---|
| stands and squats | `stand_test.py` RESULT: PASS |
| env sanity | `pebble_env.py` 10 s |
| model mass vs budget | `python3 -I tools/calc/stack_check.py` (reads the MJCF) |
| ONNX size + load | `export_onnx.py` then onnxruntime load |
| on-target fit | `stedgeai generate ...` report (engineer's toolchain) |

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| Viewer fails on macOS | plain `python` with `launch_passive` | use `mjpython` |
| Policy works in sim, jitters on hardware | latency / kp not modelled | sysID fit, add latency DR, lower action scale |
| ONNX rejected by stedgeai | op or opset unsupported | stay at opset 13, plain Gemm/Relu MLP; check the stedgeai op list |
| Sim and CAD disagree on a length | one side edited by hand | change config, regenerate both |
