#!/usr/bin/env python3
"""Render an 18 s 6-skill showcase MP4 and a 6x5 visual review contact sheet for a B.U.N.N.Y. ONNX policy."""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any, cast

import mujoco as _mujoco_mod
import numpy as np
import onnxruntime as ort
from bunny_env import (
    CONTROL_DT,
    CONTROL_HZ,
    NOMINAL_Z,
    OBS_DIM,
    BunnyEnv,
    ObsStack,
    _wrap_angle,
)
from PIL import Image, ImageDraw
from terrain import TERRAIN_MODES
from walk_gen import (
    BOUNCE_FREQ_HZ,
    Z_RUN,
    Z_TURN,
    Z_WALK,
    run_reference,
    squat_reference,
    turn_reference,
    walk_reference,
)

mujoco: Any = _mujoco_mod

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
        return ("BOUNCE_SIDE" if t < 4.0 else "BOUNCE_FRONT"), (
            0.0,
            0.0,
            0.0,
            0.0,
            0.032,
        )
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


def _euler_to_quat(roll, pitch, yaw):
    cr, sr = math.cos(0.5 * roll), math.sin(0.5 * roll)
    cp, sp = math.cos(0.5 * pitch), math.sin(0.5 * pitch)
    cy, sy = math.cos(0.5 * yaw), math.sin(0.5 * yaw)
    return np.array(
        [
            cr * cp * cy + sr * sp * sy,
            sr * cp * cy - cr * sp * sy,
            cr * sp * cy + sr * cp * sy,
            cr * cp * sy - sr * sp * cy,
        ],
        dtype=np.float64,
    )


def _init_seg_stats(segments):
    return {
        s: {
            "v_errs": [],
            "h_errs": [],
            "hdg": [],
            "pwr": [],
            "z_mm": [],
            "step_fl": [],
            "step_fl_legs": [[], []],
            "peak_z_legs": [[], []],
            "q_hp_legs": [[], []],
            "q_kn_legs": [[], []],
            "falls": 0,
            "dist": 0.0,
            "dist_accum": 0.0,
            "start_xy": None,
        }
        for s in segments
    }


def _write_outputs(
    out,
    stem,
    policy_label,
    dr_scale,
    segments,
    seg_frames,
    seg_stats,
    video_frames,
    also_demo_dir,
):
    mp4_path = out / f"{stem}.mp4"
    proc = subprocess.Popen(
        [
            "ffmpeg",
            "-y",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "640x480",
            "-r",
            "25",
            "-i",
            "-",
            "-an",
            "-vcodec",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "22",
            str(mp4_path),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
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

    sheet_name = f"{stem}_sheet.png" if stem != "demo" else "review_sheet.png"
    sheet_path = out / sheet_name
    sheet.save(sheet_path)

    telem = {
        "label": stem,
        "policy": policy_label,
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
            "h_err_mm": round(
                (float(np.mean(st["h_errs"])) * 1000.0) if st["h_errs"] else 0.0, 2
            ),
            "min_z_mm": round(min_z, 2),
            "max_z_mm": round(max_z, 2),
            "crouch_depth_mm": round(max(0.0, nominal_mm - min_z), 2),
            "bounce_pp_mm": round(max(0.0, max_z - min_z), 2),
            "mean_step_fl": round(
                float(np.mean(st["step_fl"])) if st["step_fl"] else 0.0, 2
            ),
            "mean_peak_z_mm": round(float(np.mean(all_pz)) if all_pz else 0.0, 2),
            "l_step_fl": round(l_fl, 2),
            "r_step_fl": round(r_fl, 2),
            "l_peak_z_mm": round(l_pz, 2),
            "r_peak_z_mm": round(r_pz, 2),
            "lr_sym_pct": round(100.0 * float(np.mean(ratios)) if ratios else 0.0, 1),
            "step_count": len(st["step_fl"]),
            "falls": int(st["falls"]),
        }
    telem_name = f"{stem}_telemetry.json" if stem != "demo" else "telemetry.json"
    telem_path = out / telem_name
    telem_path.write_text(json.dumps(telem, indent=2) + "\n")

    if also_demo_dir:
        d_dir = Path(also_demo_dir)
        d_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(mp4_path, d_dir / "demo.mp4")
        shutil.copy2(sheet_path, d_dir / "review_sheet.png")
        shutil.copy2(telem_path, d_dir / "telemetry.json")
    print(
        f"wrote {mp4_path} ({mp4_path.stat().st_size / 1024:.0f} KB), {sheet_path}, and {telem_path}"
    )


def record_goal(out_dir, label=None, also_demo_dir=None, mode="all"):
    """Render kinematic golden-reference video/sheet/telemetry from walk_gen.py."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    xml = HERE / "bunny_assembly.xml"
    if not xml.exists():
        xml = HERE / "bunny.xml"

    env = BunnyEnv(
        xml=xml, seed=7, max_s=20.0, randomize=False, task="stand", dr_scale=0.0
    )
    env.reset()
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
    seg_stats = _init_seg_stats(segments)
    video_frames = []
    prev_label = None

    x, y, yaw, phase = 0.0, 0.0, 0.0, 0.0
    total_s = 12.0 if mode == "walk" else (18.0 if mode == "all" else 8.0)
    total_steps = int(total_s * CONTROL_HZ)
    for step_idx in range(total_steps):
        t = step_idx * CONTROL_DT
        seg, cmd = _schedule(t, mode=mode)
        if seg != prev_label:
            seg_stats[seg]["start_xy"] = (x, y)
            prev_label = seg
        if mode != "all":
            cam.azimuth = 175.0 if seg.endswith("_FRONT") else 120.0

        base = seg.split("_")[0]
        roll, pitch = 0.0, 0.0
        if base == "STAND":
            q_ref = env.q0.copy()
            z_torso = NOMINAL_Z
        elif base == "SQUAT":
            q_ref = squat_reference(cmd[3])["q_ref"]
            z_torso = NOMINAL_Z + cmd[3]
            pitch = 0.14 * min(1.0, abs(cmd[3]) / 0.064)
        elif base == "WALK":
            ref = walk_reference(phase, cmd[0], cmd[1], cmd[2])
            q_ref = ref["q_ref"]
            phase = (phase + 2.0 * math.pi * ref["freq"] * CONTROL_DT) % (2.0 * math.pi)
            z_torso = Z_WALK
            roll = ref["roll_ref"]
        elif base == "TURN":
            ref = turn_reference(phase, cmd[2])
            q_ref = ref["q_ref"]
            phase = (phase + 2.0 * math.pi * ref["freq"] * CONTROL_DT) % (2.0 * math.pi)
            z_torso = Z_TURN
            roll = ref["roll_ref"]
        elif base == "BOUNCE":
            phase = (phase + 2.0 * math.pi * BOUNCE_FREQ_HZ * CONTROL_DT) % (
                2.0 * math.pi
            )
            dz = -0.024 + min(cmd[4], 0.029) * math.sin(phase)
            q_ref = squat_reference(dz, lean_scale=0.0)["q_ref"]
            z_torso = NOMINAL_Z + dz
        else:  # RUN
            ref = run_reference(phase, cmd[0], cmd[1], cmd[2])
            q_ref = ref["q_ref"]
            phase = (phase + 2.0 * math.pi * ref["freq"] * CONTROL_DT) % (2.0 * math.pi)
            z_torso = Z_RUN
            roll = ref["roll_ref"]
            pitch = 0.11

        yaw = _wrap_angle(yaw + cmd[2] * CONTROL_DT)
        x += (cmd[0] * math.cos(yaw) - cmd[1] * math.sin(yaw)) * CONTROL_DT
        y += (cmd[0] * math.sin(yaw) + cmd[1] * math.cos(yaw)) * CONTROL_DT

        env.d.qpos[0:3] = [x, y, z_torso]
        env.d.qpos[3:7] = _euler_to_quat(roll, pitch, yaw)
        env.d.qpos[7:] = q_ref
        mujoco.mj_forward(env.m, env.d)

        st = seg_stats[seg]
        st["v_errs"].append(0.0)
        st["h_errs"].append(0.0)
        st["hdg"].append(0.0)
        st["pwr"].append(0.0)
        st["z_mm"].append(z_torso * 1000.0)
        st["q_hp_legs"][0].append(float(q_ref[2]))
        st["q_hp_legs"][1].append(float(q_ref[7]))
        st["q_kn_legs"][0].append(float(q_ref[3]))
        st["q_kn_legs"][1].append(float(q_ref[8]))
        sx, sy = st["start_xy"]
        st["dist"] = math.hypot(x - sx, y - sy)

        if step_idx % 2 == 0:
            cam.lookat[0] = 0.85 * cam.lookat[0] + 0.15 * x
            cam.lookat[1] = 0.85 * cam.lookat[1] + 0.15 * y
            cam.lookat[2] = 0.22
            renderer.update_scene(env.d, camera=cam, scene_option=vopt)
            rgb = renderer.render()
            tag = f"[{label or 'GOAL'}] "
            hud = (
                f"{tag}{seg} t={t:4.1f}s | vx={cmd[0]:+.2f}/{cmd[0]:+.2f} "
                f"d={st['dist']:.2f}m hdg= 0deg P= 0.0W z={z_torso * 1000:3.0f}mm"
            )
            frame = _annotate(rgb, hud)
            video_frames.append(frame)
            seg_frames[seg].append(frame)

    renderer.close()
    stem = label if label else "goal_18s"
    _write_outputs(
        out,
        stem,
        "kinematic_goal",
        0.0,
        segments,
        seg_frames,
        seg_stats,
        video_frames,
        also_demo_dir,
    )


def record(
    policy_path,
    out_dir,
    label=None,
    dr_scale=0.0,
    seed=7,
    also_demo_dir=None,
    mode="all",
    terrain="flat",
    terrain_level=1.0,
):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    xml = HERE / "bunny_assembly.xml"
    if not xml.exists():
        xml = HERE / "bunny.xml"

    sess = ort.InferenceSession(str(policy_path), providers=["CPUExecutionProvider"])
    history = max(1, int(sess.get_inputs()[0].shape[1]) // OBS_DIM)
    stack = ObsStack(history, OBS_DIM)
    init_task = (
        mode if mode in ("walk", "stand", "squat", "bounce", "turn", "run") else "stand"
    )
    env = BunnyEnv(
        xml=xml,
        seed=seed,
        max_s=20.0,
        randomize=dr_scale > 0,
        task=init_task,
        dr_scale=dr_scale,
        terrain=terrain,
        terrain_level=terrain_level,
    )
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
    seg_stats = _init_seg_stats(segments)
    video_frames = []
    prev_label = None

    total_s = 12.0 if mode == "walk" else (18.0 if mode == "all" else 8.0)
    total_steps = int(total_s * CONTROL_HZ)
    for step_idx in range(total_steps):
        t = step_idx * CONTROL_DT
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
        outputs = cast("list[np.ndarray]", sess.run(["action"], {"obs": obs[None, :]}))
        act = outputs[0][0]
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
        st["dist"] = st["dist_accum"] + math.hypot(ex - sx, ey - sy)
        if info.get("terminated", False):
            st["falls"] += 1

        if step_idx % 2 == 0:
            cam.lookat[0] = 0.85 * cam.lookat[0] + 0.15 * float(env.d.qpos[0])
            cam.lookat[1] = 0.85 * cam.lookat[1] + 0.15 * float(env.d.qpos[1])
            cam.lookat[2] = 0.85 * cam.lookat[2] + 0.15 * (float(env.d.qpos[2]) - 0.03)
            renderer.update_scene(env.d, camera=cam, scene_option=vopt)
            rgb = renderer.render()
            v_body = env._rot().T @ env.d.qvel[0:3]
            tag = f"[{label}] " if label else ""
            hud = (
                f"{tag}{seg} t={t:4.1f}s | vx={v_body[0]:+.2f}/{cmd[0]:+.2f} "
                f"d={st['dist']:.2f}m hdg={info['heading_err_deg']:2.0f}deg P={info['power_w']:4.1f}W z={env.d.qpos[2] * 1000:3.0f}mm"
            )
            if info.get("terminated", False):
                hud += " [FALLEN]"
            frame = _annotate(rgb, hud)
            video_frames.append(frame)
            seg_frames[seg].append(frame)

        if done:
            st["dist_accum"] = st["dist"]
            obs = stack.reset(env.reset())
            if terrain != "flat":
                renderer.close()
                renderer = mujoco.Renderer(env.m, height=480, width=640)
            seg_stats[seg]["start_xy"] = (float(env.d.qpos[0]), float(env.d.qpos[1]))

    renderer.close()

    stem = label if label else "demo"
    _write_outputs(
        out,
        stem,
        str(policy_path),
        dr_scale,
        segments,
        seg_frames,
        seg_stats,
        video_frames,
        also_demo_dir,
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("policy", nargs="?", type=str, default=None)
    p.add_argument(
        "--goal",
        action="store_true",
        help="Render kinematic golden-reference video from walk_gen.py",
    )
    p.add_argument("--out-dir", type=str, default=str(HERE / "runs" / "videos"))
    p.add_argument("--label", type=str, default=None)
    p.add_argument("--also-demo-dir", type=str, default=None)
    p.add_argument(
        "--mode",
        choices=("all", "walk", "stand", "squat", "bounce", "turn", "run"),
        default="all",
    )
    p.add_argument("--dr-scale", type=float, default=0.0)
    p.add_argument("--terrain", choices=TERRAIN_MODES, default="flat")
    p.add_argument("--terrain-level", type=float, default=1.0)
    p.add_argument("--seed", type=int, default=7)
    args = p.parse_args()
    if args.goal:
        record_goal(
            args.out_dir,
            label=args.label,
            also_demo_dir=args.also_demo_dir,
            mode=args.mode,
        )
    else:
        if not args.policy:
            p.error("policy is required unless --goal is set")
        record(
            args.policy,
            args.out_dir,
            label=args.label,
            dr_scale=args.dr_scale,
            seed=args.seed,
            also_demo_dir=args.also_demo_dir,
            mode=args.mode,
            terrain=args.terrain,
            terrain_level=args.terrain_level,
        )


if __name__ == "__main__":
    main()
