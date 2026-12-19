# B.U.N.N.Y. RL Training, Video Rating & ESP32-S31 Guide

This guide explains how to render & compare videos, run automated Loop 2 + Loop 1 self-improvement, tune rewards, and export an INT8 policy for the ESP32-S31 HP core.

## 1. Watch, Telemetry-Score & Compare Policy Videos

All rendered demos, 6x5 visual contact sheets, and per-skill telemetry JSONs live in `track-b-sim/runs/videos/` (gitignored):

```bash
open track-b-sim/runs/videos/*.mp4
```

Render an 18 s showcase `.mp4`, `_sheet.png`, and `_telemetry.json` for any ONNX policy (`record_policy.py` uses `.venv/bin/python` + `ffmpeg`, no `mjpython` needed):

```bash
.venv/bin/python track-b-sim/record_policy.py track-b-sim/runs/bunny/policy.onnx \
  --out-dir track-b-sim/runs/videos --label my_experiment --also-demo-dir track-b-sim/runs/bunny
```

Create a synchronized blind side-by-side comparison MP4 and score two policies against [skill_rubric.json](skill_rubric.json):

```bash
.venv/bin/python track-b-sim/vlm_critic.py \
  track-b-sim/runs/videos/baseline.mp4 \
  --media-b track-b-sim/runs/videos/my_experiment.mp4 \
  --compare-video track-b-sim/runs/videos/compare_base_vs_new.mp4 \
  --blind --backend heuristic
```

Generate a fresh-context subagent prompt (instructing native video `read_file` on the side-by-side MP4) or run a local M4 VLM:

```bash
.venv/bin/python track-b-sim/vlm_critic.py \
  track-b-sim/runs/videos/baseline.mp4 \
  --media-b track-b-sim/runs/videos/my_experiment.mp4 \
  --compare-video track-b-sim/runs/videos/compare_base_vs_new.mp4 \
  --blind --backend prompt
```

## 2. Automated Rating & Loop 2 Physics Probe

Run the full 0-10 scorecard (`dr=0.0`, `dr=1.0`, per-axis `dr_probe.py`) and compare directly against a saved baseline report (`PROMOTE` / `KEEP_BASELINE`):

```bash
.venv/bin/python track-b-sim/auto_improve.py track-b-sim/runs/bunny/policy.onnx \
  --label my_experiment --episodes 10 \
  --compare track-b-sim/runs/videos/exp_splus_r2_report.json
```

Run **Loop 2 (DrEureka Physics Probe)** alone to isolate individual uncertainty axes (`latency`, `imu_mount`, `actuator_pd`, `com_offset`, etc.):

```bash
.venv/bin/python track-b-sim/dr_probe.py track-b-sim/runs/bunny/policy.onnx --task all --episodes 10
```

## 3. Recommended Training Curriculum (`history=3`, `167.7 KB` ONNX)

Always train cleanly first (`dr_scale=0.0`), ramp full DR (`0.5 -> 1.0`), then apply Loop 2 targeted `--dr-mask` hardening on weak axes. Do not change `ACTION_SCALE` or `--history` when using `--resume`.

```bash
# Stage A: clean walking + backward/lateral recovery
.venv/bin/python track-b-sim/train_ppo.py --task walk --history 3 --total-steps 1500000 --num-envs 8 --dr-scale 0.0 --out track-b-sim/runs/bunny

# Stage B: unify all 6 skills cleanly
.venv/bin/python track-b-sim/train_ppo.py --task all --history 3 --total-steps 1500000 --num-envs 8 --dr-scale 0.0 --resume track-b-sim/runs/bunny/checkpoint.pt --out track-b-sim/runs/bunny

# Stage C & D: DR ramp (0.5 -> 1.0)
.venv/bin/python track-b-sim/train_ppo.py --task all --history 3 --total-steps 1000000 --num-envs 8 --dr-scale 0.5 --resume track-b-sim/runs/bunny/checkpoint.pt --out track-b-sim/runs/bunny
.venv/bin/python track-b-sim/train_ppo.py --task all --history 3 --total-steps 1500000 --num-envs 8 --dr-scale 1.0 --resume track-b-sim/runs/bunny/checkpoint.pt --out track-b-sim/runs/bunny

# Stage E: Loop 2 bottleneck hardening + final full-DR polish
.venv/bin/python track-b-sim/train_ppo.py --task all --history 3 --total-steps 800000 --num-envs 8 --dr-scale 1.0 --dr-mask latency,imu_mount,actuator_pd --lr 2e-4 --resume track-b-sim/runs/bunny/checkpoint.pt --out track-b-sim/runs/bunny
.venv/bin/python track-b-sim/train_ppo.py --task all --history 3 --total-steps 1200000 --num-envs 8 --dr-scale 1.0 --lr 1.5e-4 --resume track-b-sim/runs/bunny/checkpoint.pt --out track-b-sim/runs/bunny
```

## 4. ESP32-S31 Core Export & C11 Parity

The runtime in `track-c-hw-fw/fw-common/` (`bny_policy.h`, `bny_policy.c`) targets the ESP32-S31's 320 MHz RISC-V HP core (runtime-confirmed on rev v0.0 silicon via cpu_start log; 512 KB internal HP SRAM, SP FPU, 128-bit SIMD) with zero `malloc`:
- Column-factored per-row INT8 quantization (`BNY_IN_SCALE_F32` + `int8_t` weights + per-row scales/biases) compresses the `135-128-128-64-10` actor (`42,826` params, `42,496` MACs) from `167.3 KB` (FP32) to **`44.6 KB` (`+ 1.4 KB` stack scratch)** inside internal HP SRAM, avoiding PSRAM cache misses.
- Worst-case scalar inference budget is `~1.33 ms` (estimate, cycle model at the runtime-confirmed 320 MHz; on-target measurement pending, gate O37) inside the `20.0 ms` (50 Hz) control period.

Export weights and verify MuJoCo closed-loop INT8 parity + host C11 unit tests:

```bash
.venv/bin/python track-b-sim/export_esp32.py track-b-sim/runs/bunny/policy.onnx \
  --out track-b-sim/runs/bunny/bny_policy_weights.h
.agents/skills/esp32-firmware/scripts/host_test.sh track-c-hw-fw/fw-common
```

## 5. Plain-English Reward Tuning (`bunny_env.py`)

Never let a per-step penalty go deeply negative (if standing costs `-10/step`, PPO falls early for `-25` over surviving 1000 steps).

| Symptom | Where in `bunny_env.py` | What to adjust |
|---|---|---|
| Robot freezes on `walk`/`run` | `progress_r`, `alive_r` | Keep `alive_r <= 0.8` in locomotion and `progress_r` (`+4.5`) + not-moving penalty (`-1.5`). |
| Robot drifts or twists during `stand`/`squat` | `stand_r`, `sym_r`, `heading_r` | Penalize `hip_yaw` (`q[0]^2 + q[5]^2`), `heading_err^2`, `drift_sq`, and `v_body[:2]^2`. |
| `squat` or `bounce` is damped/shallow | `height_r`, `energy_pwr_coef`, `contact_r` | Decouple `energy_pwr_coef` (`0.008`) for `squat`/`bounce`, lock two-foot symmetry (`-8*(z_l-z_r)^2`), and keep `depth_bonus` / `osc_r` high. |
| `turn` walks forward instead of pivoting | `turn_only`, `vx_dir` | Gate `vx_dir = 0.0` whenever `abs(cmd[2]) > 0.30 and cmd_speed < 0.08`, and raise `drift_sq` penalty (`-8.0`). |
| `run` shuffles or veers off heading | `air_thresh`, `heading_r`, `straight_r` | Keep `run` `air_thresh <= 0.08 s` (2.5 Hz half-period is 0.20 s) and raise `heading_r` / `straight_r`. |
| Policy breaks under `latency`/`imu_mount` | `ObsStack`, `dr_probe.py` | Use `--history 3` + `0.75/0.25` EMA + Loop 2 `--dr-mask latency,imu_mount,actuator_pd`. |

## 6. Hardware Arrival Checklist

1. Weigh printed parts and servos, update `config/bunny.json`, run `python3 -I tools/calc/mass_budget.py`.
2. Measure real servo `kp`, `kv`, deadband, and bus latency with `track-c-hw-fw/bench/sts_bench.py` (with engineer's go) and update `config/bunny.json` / `gen_mjcf.py`.
3. Measure actual IMU mounting offset & static gyro noise on the ESP32-S31 mainboard; adjust DR ranges in `bunny_env.py`.
4. Retrain, promote via `auto_improve.py --compare`, re-export `bny_policy_weights.h` via `export_esp32.py`, and run `scripts/check.sh`.
