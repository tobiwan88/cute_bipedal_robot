# Track B: simulation and RL (MuJoCo)

Skill: `.agents/skills/mujoco-rl`. Obs/action layout, rates, DR axes: `bunny_env.py` + `config/bunny.json`. Stage sequence (flags per script `--help`):

1. `python gen_mjcf.py`, `python stand_test.py` -> PASS.
2. Clean: `train_ppo.py --task walk --history 3 --total-steps 1500000 --dr-scale 0.0 --out runs/bunny`, then `--task all` with `--resume runs/bunny/checkpoint.pt`.
3. DR ramp: `--dr-scale 0.5 --total-steps 1000000`, then `--dr-scale 1.0 --total-steps 1500000`.
4. Polish: `--dr-mask latency,imu_mount,actuator_pd --lr 2e-4 --total-steps 800000`, then full-DR `--lr 1.5e-4 --total-steps 1200000`.
5. Score: `auto_improve.py runs/bunny/policy.onnx --label <name> --episodes 10 --compare runs/videos/<base>_report.json` (PROMOTE/KEEP_BASELINE); per-axis: `dr_probe.py`.
6. Videos + export: `record_policy.py`, `vlm_critic.py --blind --backend heuristic`, then `export_esp32.py`.
