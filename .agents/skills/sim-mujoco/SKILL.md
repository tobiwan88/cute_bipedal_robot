---
name: sim-mujoco
description: Simulation and RL for Pebble-Walker on a Mac - MJCF generation (gen_mjcf.py), stand and squat test, the 50 Hz velocity-tracking env (pebble_env.py), reward and observation changes, domain randomization, PPO training, ONNX export; actuator fitting from bench logs. Use for any sim or policy change. Read robot-base first.
---

# Simulation and RL

Files in `track-b-sim/`. Venv `.venv` at the repo root (Python 3.12; MuJoCo, onnx, onnxruntime). On macOS the viewer needs `mjpython stand_test.py --view`.

## Pipeline
1. `python gen_mjcf.py` -> `pebble_walker.xml` (generated from config).
2. `python stand_test.py` -> `RESULT: PASS`, model mass, tilt, peak torque per joint vs stall.
3. `python pebble_env.py` -> survives 10 s with zero action.
4. Train on the Mac (CPU): MuJoCo + vec env + RSL-RL PPO (open decision O13; trainer not in the repo yet). Logs in `runs/` (ignored).
5. `python export_onnx.py` -> ONNX IR 8 / opset 13. The deployment runtime on the ESP32-S31 is open (O37).

## Rules
- Observation and action layout are an interface with firmware: 45 obs / 10 act from `requirements.json` `policy`. Changing order, scale or size is a decision.
- Rates: physics 2 ms, policy 50 Hz (decimation 10), as `rates_hz`.
- Actions are offsets from the neutral pose times `ACTION_SCALE`, sent to position actuators like the real STS3215.
- Joint limits and ranges come from config `joint_limits_deg`; joint order = spec joint index 0-9.
- Actuator model (kp, damping, armature, latency, torque limit) is UNVERIFIED until fitted from `sts_bench.py` step and chirp logs;
  after fitting it lives in config, not as defaults in `gen_mjcf.py`.
- Domain randomization covers the fitted values with margin: friction, payload, kp, latency, IMU noise.
- Accept a policy with numbers: command tracking error, falls per minute under DR, peak torque, ONNX size < `policy.onnx_max_kb`.
- Actor stays small (45-128-128-64-10); the critic may be large and is never exported.
- Reproducible runs: save seed, config revision, git hash, DR ranges and reward weights with each run.
- A geometry or mass change means: regenerate the MJCF and rerun steps 2-3 before training on it.

## Commands
- `cd track-b-sim && python gen_mjcf.py && python stand_test.py`
- `python3 -I tools/calc/stack_check.py` (model mass vs budget, reads the MJCF)

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| Viewer fails on macOS | plain `python` with `launch_passive` | use `mjpython` |
| Policy works in sim, jitters on hardware | latency or kp not modelled | sysID fit, latency DR, lower action scale |
| Sim and CAD disagree on a length | one side edited by hand | change config, regenerate both |
