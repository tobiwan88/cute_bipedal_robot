#!/usr/bin/env python3
"""Evaluate a trained ONNX policy in MuJoCo under domain randomization."""
import argparse
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort

from bunny_env import OBS_DIM, TASKS, BunnyEnv, ObsStack

HERE = Path(__file__).resolve().parent
SKILLS = ("stand", "squat", "walk", "turn", "bounce", "run")


def evaluate(policy_path, task="all", episodes=20, dr_scale=1.0, seed=100, view=False, sess=None):
    policy = Path(policy_path)
    if sess is None:
        sess = ort.InferenceSession(str(policy), providers=["CPUExecutionProvider"])
    size_kb = policy.stat().st_size / 1024.0
    history = max(1, int(sess.get_inputs()[0].shape[1]) // OBS_DIM)
    stack = ObsStack(history, OBS_DIM)

    env = BunnyEnv(xml=HERE / "bunny.xml", seed=seed, max_s=20.0, randomize=dr_scale > 0, task=task, dr_scale=dr_scale)
    viewer = None
    if view:
        import importlib
        viewer = importlib.import_module("mujoco.viewer").launch_passive(env.m, env.d)

    rets, steps_list, falls, dists = [], [], 0, []
    v_errs, yaw_errs, hdg_errs, h_errs, powers, sq_torques, peak_torque = [], [], [], [], [], [], 0.0

    for _ in range(episodes):
        obs = stack.reset(env.reset())
        x0, y0 = float(env.d.qpos[0]), float(env.d.qpos[1])
        ep_ret, ep_steps = 0.0, 0
        while True:
            act = sess.run(["action"], {"obs": obs[None, :]})[0][0]
            raw, rew, done, info = env.step(act)
            obs = stack.push(raw)
            ep_ret += rew
            ep_steps += 1
            v_errs.append(info["lin_vel_err"])
            yaw_errs.append(abs(float(env.d.qvel[5] - env.cmd[2])))
            hdg_errs.append(info["heading_err_deg"])
            h_errs.append(info["height_err"])
            powers.append(info["power_w"])
            sq_torques.append(info["torque_rms"] ** 2)
            peak_torque = max(peak_torque, info["torque_peak"])
            if viewer:
                viewer.sync()
                time.sleep(0.02)
            if done:
                if info.get("terminated", False):
                    falls += 1
                break
        dx, dy = float(env.d.qpos[0]) - x0, float(env.d.qpos[1]) - y0
        dists.append(float(np.hypot(dx, dy)))
        rets.append(ep_ret)
        steps_list.append(ep_steps)

    total_min = (sum(steps_list) * 0.02) / 60.0
    falls_per_min = falls / max(1e-6, total_min)
    surv_rate = 100.0 * (episodes - falls) / episodes
    rms_torque = float(np.sqrt(np.mean(sq_torques)))
    return dict(
        policy=str(policy),
        size_kb=size_kb,
        task=task,
        dr_scale=dr_scale,
        episodes=episodes,
        ret_mean=float(np.mean(rets)),
        ret_std=float(np.std(rets)),
        surv_pct=surv_rate,
        falls=falls,
        falls_per_min=falls_per_min,
        dist_m=float(np.mean(dists)),
        v_err=float(np.mean(v_errs)),
        yaw_err=float(np.mean(yaw_errs)),
        hdg_deg=float(np.mean(hdg_errs)),
        h_err_mm=float(np.mean(h_errs) * 1000.0),
        power_w=float(np.mean(powers)),
        tau_rms=rms_torque,
        tau_peak=peak_torque,
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("policy", type=str)
    p.add_argument("--task", choices=TASKS, default="all")
    p.add_argument("--eval-all", action="store_true", help="evaluate each of the 6 skills separately")
    p.add_argument("--episodes", type=int, default=20)
    p.add_argument("--dr-scale", type=float, default=1.0)
    p.add_argument("--seed", type=int, default=100)
    p.add_argument("--view", action="store_true")
    args = p.parse_args()

    sess = ort.InferenceSession(str(args.policy), providers=["CPUExecutionProvider"])
    if args.eval_all:
        size_kb = Path(args.policy).stat().st_size / 1024.0
        print(f"policy: {args.policy} ({size_kb:.1f} KB) | dr_scale={args.dr_scale:.2f} | episodes/skill={args.episodes}")
        print(f"{'skill':7s} {'ret':>7s} {'surv%':>6s} {'falls/m':>7s} {'dist_m':>7s} {'v_err':>7s} {'hdg_d':>6s} {'h_mm':>6s} {'pwr_W':>6s} {'rms':>6s} {'peak':>6s}")
        for idx, sk in enumerate(SKILLS):
            r = evaluate(args.policy, task=sk, episodes=args.episodes, dr_scale=args.dr_scale, seed=args.seed + idx * 31, sess=sess)
            print(
                f"{sk:7s} {r['ret_mean']:7.1f} {r['surv_pct']:5.1f}% {r['falls_per_min']:7.2f} {r['dist_m']:7.2f} "
                f"{r['v_err']:7.3f} {r['hdg_deg']:6.1f} {r['h_err_mm']:6.1f} {r['power_w']:6.2f} {r['tau_rms']:6.3f} {r['tau_peak']:6.3f}"
            )
    else:
        r = evaluate(args.policy, task=args.task, episodes=args.episodes, dr_scale=args.dr_scale, seed=args.seed, view=args.view, sess=sess)
        print(f"policy          : {r['policy']} ({r['size_kb']:.1f} KB)")
        print(f"task / dr_scale : {r['task']} / {r['dr_scale']:.2f} ({r['episodes']} episodes)")
        print(f"mean return     : {r['ret_mean']:.1f} +- {r['ret_std']:.1f}")
        print(f"survival        : {r['surv_pct']:.1f}% ({r['episodes'] - r['falls']}/{r['episodes']}), falls/min {r['falls_per_min']:.2f}")
        print(f"distance        : {r['dist_m']:.2f} m mean displacement per episode")
        print(f"tracking error  : lin_vel {r['v_err']:.4f} m/s, yaw {r['yaw_err']:.3f} rad/s, hdg {r['hdg_deg']:.1f} deg, height {r['h_err_mm']:.1f} mm")
        print(f"power / torque  : power {r['power_w']:.2f} W, RMS {r['tau_rms']:.3f} N·m, peak {r['tau_peak']:.3f} N·m (stall 2.94)")


if __name__ == "__main__":
    main()
