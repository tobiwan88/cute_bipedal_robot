# Track B: training recipe (flags per script `--help`)

1. Clean: `train_ppo.py --task walk --history 3 --total-steps 1500000 --dr-scale 0.0 --out runs/bunny`, then `--task all` with `--resume runs/bunny/checkpoint.pt`.
2. DR ramp: `--dr-scale 0.5 --total-steps 1000000`, then `--dr-scale 1.0 --total-steps 1500000`.
3. Polish: `--dr-mask latency,imu_mount,actuator_pd --lr 2e-4 --total-steps 800000`, then full-DR `--lr 1.5e-4 --total-steps 1200000`.
4. Score: `auto_improve.py runs/bunny/policy.onnx --label <name> --episodes 10 --compare runs/videos/<base>_report.json` (PROMOTE/KEEP_BASELINE); per-axis: `dr_probe.py`.
5. Videos + export: `record_policy.py`, `vlm_critic.py --blind --backend heuristic`, then `export_esp32.py`.

Policy contract (action scale, action filter, gait schedule): `config/bunny.json` `policy`, read via `walk_gen.py`. `python bunny_env.py` checks it reaches the env.
