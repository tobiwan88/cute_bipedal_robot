---
name: mujoco-rl
description: Robot simulation and reinforcement learning on a Mac with MuJoCo - MJCF generated from a config, stand test, velocity-tracking env, domain randomization, PPO training, ONNX export, actuator fitting from bench logs. Use for any sim or policy change.
---

# MuJoCo and RL

Project files, observation layout and rates: `track-b-sim/README.md`. Venv at the repo root (Python 3.12; mujoco, onnx, onnxruntime).

## Tools
- Python `mujoco` API only; no MCP needed. On macOS the viewer needs `mjpython`, not `python`.
- Training on a Mac is CPU or MJX on Apple Silicon (slow for large runs); trainer choice is an open decision.

## Rules
- The MJCF is generated from the config; change the config, regenerate, rerun the stand test before training on it.
- Observation and action layout are an interface with the firmware. Order, scale or size changes are decisions.
- Actions are offsets from the neutral pose times a scale, sent to position actuators like the real servo.
- Actuator model (kp, damping, armature, latency, torque limit) is UNVERIFIED until fitted from bench step and chirp logs; then it lives in config, not as defaults in the generator.
- Domain randomization covers the fitted values with margin: friction, payload, kp, latency, sensor noise.
- Accept a policy with numbers: tracking error, falls per minute under DR, peak torque, ONNX size limit.
- Actor stays small; the critic may be large and is never exported.
- Reproducible runs: save seed, config revision, git hash, DR ranges and reward weights with each run.

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| Viewer fails on macOS | plain `python` with `launch_passive` | use `mjpython` |
| Policy works in sim, jitters on hardware | latency or kp not modelled | sysID fit, latency DR, lower action scale |
| Sim and CAD disagree on a length | one side edited by hand | change config, regenerate both |
