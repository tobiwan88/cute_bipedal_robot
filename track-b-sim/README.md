# Track B: simulation and RL (MuJoCo)

Skill: `.agents/skills/mujoco-rl`. Venv `.venv` at the repo root (Python 3.12; `mujoco`, `torch`, `onnx`, `onnxruntime`).
Full training & tuning playbook: [GUIDE.md](GUIDE.md).

1. `python gen_mjcf.py` -> `bunny.xml` (generated from `config/bunny.json`, not in git).
2. `python stand_test.py` -> `RESULT: PASS`, model mass, tilt, peak torque per joint vs stall.
3. `python bunny_env.py` -> survives 10 s with zero action (includes mass/CoM, IMU mount/noise, joint offset, latency, push, and torque-speed DR).
4. Training (`--history 3`, `167.7 KB` ONNX, outputs in `runs/bunny/`, ignored by git):
   - Stage A: `python train_ppo.py --task walk --history 3 --total-steps 1500000 --dr-scale 0.0 --out runs/bunny`
   - Stage B: `python train_ppo.py --task all --history 3 --total-steps 1500000 --dr-scale 0.0 --resume runs/bunny/checkpoint.pt --out runs/bunny`
   - Stage C & D: `--dr-scale 0.5 --total-steps 1000000`, then `--dr-scale 1.0 --total-steps 1500000`
   - Stage E (Loop 2 polish): `--dr-mask latency,imu_mount,actuator_pd --lr 2e-4 --total-steps 800000`, then full-DR `--lr 1.5e-4 --total-steps 1200000`.
5. `python auto_improve.py runs/bunny/policy.onnx --label <name> --episodes 10 --compare runs/videos/<base>_report.json` -> 0-10 scorecard across all 6 skills (`dr=0.0` & `dr=1.0`), per-axis `dr_probe.py`, and baseline delta (`PROMOTE`/`KEEP_BASELINE`).
6. `python dr_probe.py runs/bunny/policy.onnx --task all --episodes 10` -> isolates each DR uncertainty axis individually.
7. `python record_policy.py runs/bunny/policy.onnx --out-dir runs/videos --label <name>` -> renders `<name>.mp4` (using `bunny_assembly.xml` + `ffmpeg`, no `mjpython` needed), `<name>_sheet.png`, and `<name>_telemetry.json`.
8. `python vlm_critic.py runs/videos/<a>.mp4 --media-b runs/videos/<b>.mp4 --compare-video runs/videos/cmp.mp4 --blind --backend heuristic` -> synchronized side-by-side MP4 + 1-10 video-telemetry comparison (`--backend prompt` / `mlx` for VLM review).
9. `python export_esp32.py runs/bunny/policy.onnx --out runs/bunny/bny_policy_weights.h` -> ESP32-S31 column-factored INT8 header (`44.6 KB` SRAM weights, `100%` closed-loop MuJoCo parity check) paired with C11 runner `track-c-hw-fw/fw-common/include/bny_policy.h`.
10. `python export_onnx.py` -> ONNX IR 8 / opset 13 (`167.7 KB` FP32).

## Crab dance (simulation only)

Run `python gen_mjcf.py`, then `python crab_dance.py` from this directory.
The dance steps left, closes, mirrors the steps and ends with two knee bends.
Leg IK sets the pitch joints. Hip roll shifts the weight before each lift.
The script checks open-loop playback in `BunnyEnv` and writes `runs/crab/targets.csv`.
Leg columns are absolute targets in radians before action filtering. Ear columns are
degrees outward from rest. The ears and face are visual cues only.

- Add `--trials N` to check for falls with full randomization and seeds 0 through N−1.
- Add `--video` to render `runs/crab/crab_dance.mp4` with ffmpeg. This needs the CAD
  STLs and `bunny_assembly.xml` from `python ../tools/cad/assembly_view.py --no-png --no-glb`.

## Interface (shared with the firmware)
- Base obs = 45 dims (`OBS_DIM`), action = 10 dims (`ACT_DIM`), stacked newest-first over `H = 3` steps (`135` ONNX input dims, auto-detected by `eval_policy.py` / `dr_probe.py` / `record_policy.py`); joint order = spec joint index 0-9.
- Base observation indices: `0..2` gravity, `3..5` gyro, `6..8` vel cmd `(vx, vy, wz)`, `9..18` `q - q0`, `19..28` `qd`, `29..38` `last_act`, `39..40` gait `sin/cos`, `41` `cmd_dh` (squat offset m, `-0.052..0.0`), `42` `cmd_bounce` (bounce amplitude m), `43..44` spare zeros.
- Per-joint `ACTION_SCALE = [0.25, 0.25, 0.72, 1.12, 0.62] * 2` rad (`hip_yaw`, `hip_roll`, `hip_pitch`, `knee`, `ankle`, `bunny_env.py:38`, same values in `fw-common/bny_policy.c`) with `0.75 new / 0.25 old` EMA action smoothing.
- Rates: physics 2 ms, policy 50 Hz (decimation 10), from `rates_hz`. Joint limits from `joint_limits_deg`.
- Actor `135-128-128-64-10` (critic `148-256-256-128-1`, asymmetric); ONNX size `167.7 KB` < `policy.onnx_max_kb` (`200 KB`).
- Model mass vs budget: `python3 -I tools/calc/stack_check.py`.
