#!/usr/bin/env python3
"""Render an 18 s 6-skill showcase MP4 and a 6x5 visual review contact sheet for a B.U.N.N.Y. ONNX policy."""
import argparse
import json
import math
import shutil
import subprocess
from pathlib import Path

import mujoco
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw

from bunny_env import NOMINAL_Z, OBS_DIM, BunnyEnv, ObsStack

HERE = Path(__file__).resolve().parent


def _schedule(t, mode="all"):
    if mode == "walk":
        if t < 4.0:
            return "WALK_STEADY", (0.20, 0.0, 0.0, 0.0, 0.0)
        if t < 8.0:
            vy = 0.03 if t < 6.0 else -0.03
            wz = 0.18 if t < 6.0 else -0.18
            return "WALK_BRISK", (0.24, vy, wz, 0.0, 0.0)
        return "WALK_FRONT", (0.22, 0.0, 0.0, 0.0, 0.0)
    if mode == "stand":
        return ("STAND_SIDE" if t < 4.0 else "STAND_FRONT"), (0.0, 0.0, 0.0, 0.0, 0.0)
    if mode == "squat":
        dh = -0.052 * 0.5 * (1.0 - math.cos(2.0 * math.pi * t / 2.0))
        return ("SQUAT_SIDE" if t < 4.0 else "SQUAT_FRONT"), (0.0, 0.0, 0.0, dh, 0.0)
    if mode == "bounce":
        return ("BOUNCE_SIDE" if t < 4.0 else "BOUNCE_FRONT"), (0.0, 0.0, 0.0, 0.0, 0.032)
    if mode == "turn":
        if t < 4.0:
            return "TURN_LEFT", (0.0, 0.0, 0.75, 0.0, 0.0)
        return "TURN_RIGHT", (0.0, 0.0, -0.75, 0.0, 0.0)
    if mode == "run":
        if t < 4.0:
            return "RUN_SIDE", (0.40, 0.0, 0.0, 0.0, 0.0)
        return "RUN_FRONT", (0.42, 0.0, 0.0, 0.0, 0.0)
    if t < 2.5:
        return "STAND", (0.0, 0.0, 0.0, 0.0, 0.0)
    if t < 5.5:
        dh = -0.048 * 0.5 * (1.0 - math.cos(2.0 * math.pi * (t - 2.5) / 3.0))
        return "SQUAT", (0.0, 0.0, 0.0, dh, 0.0)
    if t < 9.0:
        vy = 0.04 if t < 7.25 else -0.04
        return "WALK", (0.22, vy, 0.0, 0.0, 0.0)
    if t < 12.0:
        return "TURN", (0.0, 0.0, 0.75, 0.0, 0.0)
    if t < 15.0:
        return "BOUNCE", (0.0, 0.0, 0.0, 0.0, 0.032)
    return "RUN", (0.40, 0.0, 0.0, 0.0, 0.0)


def _annotate(rgb, text):
    img = Image.fromarray(rgb)
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, img.width, 28), fill=(18, 20, 26))
    draw.text((8, 7), text, fill=(240, 244, 248))
    return img


def record(policy_path, out_dir, label=None, dr_scale=0.0, seed=7, also_demo_dir=None, mode="all"):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    xml = HERE / "bunny_assembly.xml"
    if not xml.exists():
        xml = HERE / "bunny.xml"

    sess = ort.InferenceSession(str(policy_path), providers=["CPUExecutionProvider"])
    history = max(1, int(sess.get_inputs()[0].shape[1]) // OBS_DIM)
    stack = ObsStack(history, OBS_DIM)
    init_task = mode if mode in ("walk", "stand", "squat", "bounce", "turn", "run") else "stand"
    env = BunnyEnv(xml=xml, seed=seed, max_s=20.0, randomize=dr_scale > 0, task=init_task, dr_scale=dr_scale)
    obs = stack.reset(env.reset())

    renderer = mujoco.Renderer(env.m, height=480, width=640)
    vopt = mujoco.MjvOption()
    vopt.geomgroup[3] = 0

    cam = mujoco.MjvCamera()
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    cam.distance = 0.88
    cam.elevation = -16.0
    cam.azimuth = 130.0
    cam.lookat[:] = [0.0, 0.0, 0.22]

    mode_segs = {
        "all": ["STAND", "SQUAT", "WALK", "TURN", "BOUNCE", "RUN"],
        "walk": ["WALK_STEADY", "WALK_BRISK", "WALK_FRONT"],
        "stand": ["STAND_SIDE", "STAND_FRONT"],
        "squat": ["SQUAT_SIDE", "SQUAT_FRONT"],
        "bounce": ["BOUNCE_SIDE", "BOUNCE_FRONT"],
        "turn": ["TURN_LEFT", "TURN_RIGHT"],
        "run": ["RUN_SIDE", "RUN_FRONT"],
    }
    segments = mode_segs[mode]
    seg_frames = {s: [] for s in segments}
    seg_stats = {
        s: {
            "v_errs": [], "h_errs": [], "hdg": [], "pwr": [], "z_mm": [],
            "step_fl": [], "step_fl_legs": [[], []], "peak_z_legs": [[], []],
            "q_hp_legs": [[], []], "q_kn_legs": [[], []],
            "falls": 0, "dist": 0.0, "start_xy": None,
        }
        for s in segments
    }
    video_frames = []
    prev_label = None

    total_s = 12.0 if mode == "walk" else (18.0 if mode == "all" else 8.0)
    total_steps = int(total_s * 50)
    for step_idx in range(total_steps):
        t = step_idx * 0.02
        seg, cmd = _schedule(t, mode=mode)
        changed = seg != prev_label
        if changed:
            seg_stats[seg]["start_xy"] = (float(env.d.qpos[0]), float(env.d.qpos[1]))
            prev_label = seg
        if mode != "all":
            cam.azimuth = 175.0 if seg.endswith("_FRONT") else 120.0
        env.set_command(*cmd, reset_heading=changed)
        obs[6:9] = cmd[:3]
        obs[39] = math.sin(env.phase)
        obs[40] = math.cos(env.phase)
        obs[41] = cmd[3]
        obs[42] = cmd[4]
        act = sess.run(["action"], {"obs": obs[None, :]})[0][0]
        raw, _, done, info = env.step(act, auto_cmd=False)
        obs = stack.push(raw)

        st = seg_stats[seg]
        st["v_errs"].append(info["lin_vel_err"])
        st["h_errs"].append(info["height_err"])
        st["hdg"].append(info["heading_err_deg"])
        st["pwr"].append(info["power_w"])
        st["z_mm"].append(float(env.d.qpos[2]) * 1000.0)
        st["q_hp_legs"][0].append(float(env.d.qpos[9]))
        st["q_hp_legs"][1].append(float(env.d.qpos[14]))
        st["q_kn_legs"][0].append(float(env.d.qpos[10]))
        st["q_kn_legs"][1].append(float(env.d.qpos[15]))
        if info.get("step_fl") is not None:
            st["step_fl"].append(float(info["step_fl"]))
            leg = info.get("step_leg")
            if leg in (0, 1):
                st["step_fl_legs"][leg].append(float(info["step_fl"]))
                if info.get("step_peak_z_mm") is not None:
                    st["peak_z_legs"][leg].append(float(info["step_peak_z_mm"]))
        sx, sy = st["start_xy"]
        ex, ey = info["pos_xy"]
        st["dist"] = math.hypot(ex - sx, ey - sy)
        if info.get("terminated", False):
            st["falls"] += 1

        if step_idx % 2 == 0:
            cam.lookat[0] = 0.85 * cam.lookat[0] + 0.15 * float(env.d.qpos[0])
            cam.lookat[1] = 0.85 * cam.lookat[1] + 0.15 * float(env.d.qpos[1])
            cam.lookat[2] = 0.22
            renderer.update_scene(env.d, camera=cam, scene_option=vopt)
            rgb = renderer.render()
            v_body = env._rot().T @ env.d.qvel[0:3]
            tag = f"[{label}] " if label else ""
            hud = (
                f"{tag}{seg} t={t:4.1f}s | vx={v_body[0]:+.2f}/{cmd[0]:+.2f} "
                f"d={st['dist']:.2f}m hdg={info['heading_err_deg']:2.0f}deg P={info['power_w']:4.1f}W z={env.d.qpos[2]*1000:3.0f}mm"
            )
            if info.get("terminated", False):
                hud += " [FALLEN]"
            frame = _annotate(rgb, hud)
            video_frames.append(frame)
            seg_frames[seg].append(frame)

        if done:
            obs = stack.reset(env.reset())
            seg_stats[seg]["start_xy"] = (float(env.d.qpos[0]), float(env.d.qpos[1]))

    renderer.close()

    stem = label if label else "demo"
    mp4_path = out / f"{stem}.mp4"
    proc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24", "-s", "640x480", "-r", "25", "-i", "-",
            "-an", "-vcodec", "libx264", "-pix_fmt", "yuv420p", "-crf", "22",
            str(mp4_path),
        ],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    _, err = proc.communicate(input=b"".join(im.tobytes() for im in video_frames))
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {err.decode(errors='replace')}")

    tw, th = 320, 240
    cols = 5
    sheet = Image.new("RGB", (cols * tw, len(segments) * th), (18, 20, 26))
    draw = ImageDraw.Draw(sheet)
    for row, seg in enumerate(segments):
        frames = seg_frames[seg]
        idxs = np.linspace(0, len(frames) - 1, cols, dtype=int)
        for col, fi in enumerate(idxs):
            thumb = frames[fi].resize((tw, th), Image.Resampling.BILINEAR)
            sheet.paste(thumb, (col * tw, row * th))
        st = seg_stats[seg]
        summary = (
            f"{seg}: d={st['dist']:.2f}m hdg={np.mean(st['hdg']):.0f}deg "
            f"P={np.mean(st['pwr']):.1f}W ve={np.mean(st['v_errs']):.2f} f={st['falls']}"
        )
        draw.rectangle((0, row * th, 319, row * th + 20), fill=(30, 34, 46))
        draw.text((6, row * th + 4), summary, fill=(255, 220, 120))

    sheet_path = out / (f"{label}_sheet.png" if label else "review_sheet.png")
    sheet.save(sheet_path)

    telem = {
        "label": stem,
        "policy": str(policy_path),
        "dr_scale": float(dr_scale),
        "skills": {},
    }
    nominal_mm = NOMINAL_Z * 1000.0
    for seg in segments:
        st = seg_stats[seg]
        min_z = float(min(st["z_mm"])) if st["z_mm"] else nominal_mm
        max_z = float(max(st["z_mm"])) if st["z_mm"] else nominal_mm
        l_fl = float(np.mean(st["step_fl_legs"][0])) if st["step_fl_legs"][0] else 0.0
        r_fl = float(np.mean(st["step_fl_legs"][1])) if st["step_fl_legs"][1] else 0.0
        l_pz = float(np.mean(st["peak_z_legs"][0])) if st["peak_z_legs"][0] else 0.0
        r_pz = float(np.mean(st["peak_z_legs"][1])) if st["peak_z_legs"][1] else 0.0
        all_pz = st["peak_z_legs"][0] + st["peak_z_legs"][1]
        ratios = []
        for a, b in (
            (l_fl, r_fl),
            (l_pz, r_pz),
            (float(np.std(st["q_hp_legs"][0])), float(np.std(st["q_hp_legs"][1]))),
            (float(np.std(st["q_kn_legs"][0])), float(np.std(st["q_kn_legs"][1]))),
        ):
            if max(a, b) > 1e-6:
                ratios.append(min(a, b) / max(a, b))
        telem["skills"][seg.lower()] = {
            "dist_m": round(float(st["dist"]), 3),
            "hdg_deg": round(float(np.mean(st["hdg"])) if st["hdg"] else 0.0, 2),
            "power_w": round(float(np.mean(st["pwr"])) if st["pwr"] else 0.0, 2),
            "v_err": round(float(np.mean(st["v_errs"])) if st["v_errs"] else 0.0, 4),
            "h_err_mm": round((float(np.mean(st["h_errs"])) * 1000.0) if st["h_errs"] else 0.0, 2),
            "min_z_mm": round(min_z, 2),
            "max_z_mm": round(max_z, 2),
            "crouch_depth_mm": round(max(0.0, nominal_mm - min_z), 2),
            "bounce_pp_mm": round(max(0.0, max_z - min_z), 2),
            "mean_step_fl": round(float(np.mean(st["step_fl"])) if st["step_fl"] else 0.0, 2),
            "mean_peak_z_mm": round(float(np.mean(all_pz)) if all_pz else 0.0, 2),
            "l_step_fl": round(l_fl, 2),
            "r_step_fl": round(r_fl, 2),
            "l_peak_z_mm": round(l_pz, 2),
            "r_peak_z_mm": round(r_pz, 2),
            "lr_sym_pct": round(100.0 * float(np.mean(ratios)) if ratios else 0.0, 1),
            "step_count": int(len(st["step_fl"])),
            "falls": int(st["falls"]),
        }
    telem_path = out / (f"{label}_telemetry.json" if label else "telemetry.json")
    telem_path.write_text(json.dumps(telem, indent=2) + "\n")

    if also_demo_dir:
        d_dir = Path(also_demo_dir)
        d_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(mp4_path, d_dir / "demo.mp4")
        shutil.copy2(sheet_path, d_dir / "review_sheet.png")
        shutil.copy2(telem_path, d_dir / "telemetry.json")
    print(f"wrote {mp4_path} ({mp4_path.stat().st_size/1024:.0f} KB), {sheet_path}, and {telem_path}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("policy", type=str)
    p.add_argument("--out-dir", type=str, default=str(HERE / "runs" / "videos"))
    p.add_argument("--label", type=str, default=None)
    p.add_argument("--also-demo-dir", type=str, default=None)
    p.add_argument("--mode", choices=("all", "walk", "stand", "squat", "bounce", "turn", "run"), default="all")
    p.add_argument("--dr-scale", type=float, default=0.0)
    p.add_argument("--seed", type=int, default=7)
    args = p.parse_args()
    record(args.policy, args.out_dir, label=args.label, dr_scale=args.dr_scale, seed=args.seed, also_demo_dir=args.also_demo_dir, mode=args.mode)


if __name__ == "__main__":
    main()
