# Track B: simulation and RL (MuJoCo)

Skill: `.agents/skills/mujoco-rl`. Venv `.venv` at the repo root. Obs/action layout, rates and DR axes: `bunny_env.py` + `config/bunny.json` (`rates_hz`).

1. `python gen_mjcf.py` -> `bunny.xml` (generated, not in git); `python stand_test.py` -> `RESULT: PASS`.
2. Stage A clean: `python train_ppo.py --task walk --history 3 --total-steps 1500000 --dr-scale 0.0 --out runs/bunny`
3. Stage B clean: `python train_ppo.py --task all --history 3 --total-steps 1500000 --dr-scale 0.0 --resume runs/bunny/checkpoint.pt --out runs/bunny`
4. Stages C/D DR ramp: `--dr-scale 0.5 --total-steps 1000000`, then `--dr-scale 1.0 --total-steps 1500000` (same other flags).
5. Stage E polish: `--dr-mask latency,imu_mount,actuator_pd --lr 2e-4 --total-steps 800000`, then full-DR `--lr 1.5e-4 --total-steps 1200000`.
6. Score: `python auto_improve.py runs/bunny/policy.onnx --label <name> --episodes 10 --compare runs/videos/<base>_report.json` -> PROMOTE/KEEP_BASELINE.
   Per-axis faults: `python dr_probe.py runs/bunny/policy.onnx --task all --episodes 10`.
7. Videos: `python record_policy.py runs/bunny/policy.onnx --out-dir runs/videos --label <name>`, then blind compare with `vlm_critic.py ... --blind --backend heuristic`.
   Simulation only: `crab_dance.py` (flags in its argparse).
8. Export: `python export_esp32.py runs/bunny/policy.onnx --out runs/bunny/bny_policy_weights.h`; `python export_onnx.py`.
