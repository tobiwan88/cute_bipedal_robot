# Track B: simulation and RL (MuJoCo)

Skill: `.agents/skills/mujoco-rl`. Venv `.venv` at the repo root.

1. `python gen_mjcf.py` -> `bunny.xml` (generated from `config/bunny.json`, not in git).
2. `python stand_test.py` -> `RESULT: PASS`, model mass, tilt, peak torque per joint vs stall.
3. `python bunny_env.py` -> survives 10 s with zero action.
4. Training: open decision O13 (trainer not in the repo yet); logs in `runs/` (ignored).
5. `python export_onnx.py` -> ONNX IR 8 / opset 13; the runtime on the ESP32-S31 is open (O37).

## Interface (shared with the firmware)
- 45 observations, 10 actions from `config/requirements.json` `policy`; joint order = spec joint index 0-9.
- Rates: physics 2 ms, policy 50 Hz (decimation 10), from `rates_hz`. Joint limits from `joint_limits_deg`.
- Firmware builds observations and scales actions exactly as `bunny_env.py`; test with a recorded sim pair.
- Actor 45-128-128-64-10; ONNX size < `policy.onnx_max_kb`.
- Model mass vs budget: `python3 -I tools/calc/stack_check.py`.
