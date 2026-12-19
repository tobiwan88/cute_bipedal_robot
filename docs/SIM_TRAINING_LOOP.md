# Sim-to-Real Training Loop (`track-b-sim/`)

B.U.N.N.Y. trains an asymmetric actor-critic PPO policy in MuJoCo (`track-b-sim/`) and exports it to INT8 C11 weights on the `ESP32-S31`. For exact CLI flags and reward-tuning tables, see [track-b-sim/GUIDE.md](../track-b-sim/GUIDE.md) and [track-b-sim/README.md](../track-b-sim/README.md).

## Why a Two-Loop Curriculum?

Training with full domain randomization (DR) from step 0 often causes PPO to collapse into a frozen, overly conservative stance. Conversely, training only in clean physics produces gaits that fall immediately when exposed to real servo latency, IMU mounting tilt, or joint backlash.

To solve both problems, B.U.N.N.Y. separates **skill acquisition** (Stages A–D) from **two automated improvement loops**:

```mermaid
flowchart TD
    A["Stage A-B: Clean Curriculum (walk -> all 6 skills, dr=0.0)"] --> B["Stage C-D: Full DR Ramp (0.5 -> 1.0 across 9 axes)"]
    B --> L1["Loop 1: Policy Critic & Reward Tuning<br/>(record_policy + vlm_critic + auto_improve)"]
    B --> L2["Loop 2: DrEureka Physics Probe<br/>(dr_probe isolates breaking DR axis)"]
    L1 -->|"PROMOTE / tune rewards"| B
    L2 -->|"Stage E: --dr-mask on weak axes"| B
    L1 -->|"Scorecard passes"| E["export_esp32.py -> bny_policy_weights.h (44.6 KB INT8)"]
```

## 1. Staged Curriculum (Stages A–D)
1. **Stage A (`walk`, `dr_scale=0.0`)**: Learn basic forward/backward/lateral locomotion and balance without randomization.
2. **Stage B (`all`, `dr_scale=0.0`)**: Unify all 6 skills (`stand`, `squat`, `walk`, `turn`, `bounce`, `run`) with `--history 3` observation stacking (`45 x 3 = 135` dims).
3. **Stages C–D (`all`, `dr_scale=0.5 -> 1.0`)**: Gradually enable all 9 `DR_AXES` in `bunny_env.py`: `friction`, `mass_inertia`, `com_offset`, `imu_mount`, `imu_noise`, `joint_offset`, `actuator_pd`, `latency`, and `pushes`.

## 2. Loop 1 — Visual & Telemetry Critic (Behavior & Rewards)
Loop 1 answers: *"Does the robot look natural, track commands, and avoid reward hacking?"*
- **`record_policy.py`**: Renders an 18 s showcase MP4 across all 6 skills using `bunny_assembly.xml`, plus a contact sheet and per-skill telemetry JSON.
- **`vlm_critic.py`**: Creates a synchronized blind side-by-side comparison MP4 against the baseline and scores both policies against `skill_rubric.json` (heuristic or VLM backend).
- **`auto_improve.py`**: Computes a 0–10 scorecard per skill under both `dr=0.0` and `dr=1.0`, compares against the baseline report, and outputs `PROMOTE` or `KEEP_BASELINE`.
- If a skill freezes, twists, or shuffles, adjust the corresponding reward term in `bunny_env.py` (mapped in `track-b-sim/GUIDE.md`).

## 3. Loop 2 — DrEureka Physics Probe (Sim-to-Real Robustness)
Loop 2 answers: *"Which specific physical uncertainty breaks the policy?"*
- **`dr_probe.py`**: Evaluates the policy while enabling each of the 9 `DR_AXES` **one at a time**, reporting survival %, falls/min, tracking error, and power/RMS torque per axis.
- **Stage E (`--dr-mask`)**: Instead of blindly training longer on all axes, `train_ppo.py` targets the exact bottleneck axes (typically `latency,imu_mount,actuator_pd`) before a final full-DR polish pass.

## 4. Export & Closed-Loop C11 Parity
Once promoted, `export_esp32.py` quantizes the `135-128-128-64-10` actor (`167.7 KB` FP32 ONNX) into column-factored INT8 weights (`44.6 KB` in `bny_policy_weights.h`) and verifies closed-loop MuJoCo parity against the C11 runtime (`track-c-hw-fw/fw-common/include/bny_policy.h`).
