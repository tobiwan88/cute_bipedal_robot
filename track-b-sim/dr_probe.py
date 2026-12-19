#!/usr/bin/env python3
"""DrEureka Physics Probe (Loop 2): isolate which DR uncertainty axis breaks a policy."""

import argparse
from pathlib import Path

import numpy as np
import onnxruntime as ort
from bunny_env import CONTROL_DT, DR_AXES, OBS_DIM, TASKS, BunnyEnv, ObsStack

HERE = Path(__file__).resolve().parent


def probe_axis(sess, axis_name, dr_mask, dr_scale, task, episodes, seed):
    history = max(1, int(sess.get_inputs()[0].shape[1]) // OBS_DIM)
    stack = ObsStack(history, OBS_DIM)
    env = BunnyEnv(
        xml=HERE / "bunny.xml",
        seed=seed,
        max_s=20.0,
        randomize=dr_scale > 0 and bool(dr_mask),
        task=task,
        dr_scale=dr_scale,
        dr_mask=dr_mask,
    )
    falls, steps_list, dists = 0, [], []
    v_errs, hdg_errs, h_errs, powers, sq_torques = [], [], [], [], []
    for _ in range(episodes):
        obs = stack.reset(env.reset())
        x0, y0 = float(env.d.qpos[0]), float(env.d.qpos[1])
        ep_steps = 0
        while True:
            act = sess.run(["action"], {"obs": obs[None, :]})[0][0]
            raw, _, done, info = env.step(act)
            obs = stack.push(raw)
            ep_steps += 1
            v_errs.append(info["lin_vel_err"])
            hdg_errs.append(info["heading_err_deg"])
            h_errs.append(info["height_err"])
            powers.append(info["power_w"])
            sq_torques.append(info["torque_rms"] ** 2)
            if done:
                if info.get("terminated", False):
                    falls += 1
                break
        dists.append(
            float(np.hypot(float(env.d.qpos[0]) - x0, float(env.d.qpos[1]) - y0))
        )
        steps_list.append(ep_steps)

    total_min = (sum(steps_list) * CONTROL_DT) / 60.0
    return {
        "axis": axis_name,
        "surv_pct": 100.0 * (episodes - falls) / episodes,
        "falls_per_min": falls / max(1e-6, total_min),
        "dist_m": float(np.mean(dists)),
        "v_err": float(np.mean(v_errs)),
        "hdg_deg": float(np.mean(hdg_errs)),
        "h_mm": float(np.mean(h_errs) * 1000.0),
        "power_w": float(np.mean(powers)),
        "rms": float(np.sqrt(np.mean(sq_torques))),
    }


def run_probe(policy_path, task="all", episodes=10, dr_scale=1.0, seed=200):
    sess = ort.InferenceSession(str(policy_path), providers=["CPUExecutionProvider"])
    clean = probe_axis(sess, "clean", set(), 0.0, task, episodes, seed)
    rows = [
        probe_axis(sess, ax, {ax}, dr_scale, task, episodes, seed) for ax in DR_AXES
    ]
    rows.sort(key=lambda r: (r["surv_pct"], -r["falls_per_min"]))
    all_dr = probe_axis(sess, "all_dr", set(DR_AXES), dr_scale, task, episodes, seed)

    print(
        f"DR probe: {policy_path} | task={task} | dr_scale={dr_scale:.2f} | episodes={episodes}/axis"
    )
    print(
        f"{'axis':14s} {'surv%':>6s} {'falls/m':>7s} {'dist_m':>7s} {'v_err':>7s} {'hdg_d':>6s} {'h_mm':>6s} {'pwr_W':>6s} {'rms':>6s}"
    )
    for r in [clean] + rows + [all_dr]:
        print(
            f"{r['axis']:14s} {r['surv_pct']:5.1f}% {r['falls_per_min']:7.2f} {r['dist_m']:7.2f} "
            f"{r['v_err']:7.3f} {r['hdg_deg']:6.1f} {r['h_mm']:6.1f} {r['power_w']:6.2f} {r['rms']:6.3f}"
        )
    return [clean] + rows + [all_dr]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("policy", type=str)
    p.add_argument("--task", choices=TASKS, default="all")
    p.add_argument("--episodes", type=int, default=10)
    p.add_argument("--dr-scale", type=float, default=1.0)
    p.add_argument("--seed", type=int, default=200)
    args = p.parse_args()
    run_probe(
        args.policy,
        task=args.task,
        episodes=args.episodes,
        dr_scale=args.dr_scale,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
