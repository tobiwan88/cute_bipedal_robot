#!/usr/bin/env python3
"""Automatic leg-movement extractor, 0-10 gait rubric scorer, and diagnostic plotter."""

import os

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl")

import argparse
import json
import math
import subprocess
import tempfile
from pathlib import Path
from typing import cast

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import onnxruntime as ort
from bunny_env import ACT_DIM, CONTROL_DT, CONTROL_HZ, OBS_DIM, BunnyEnv, ObsStack
from record_policy import _schedule
from walk_gen import FOOT_LEN

HERE = Path(__file__).resolve().parent


def _clip01(x):
    return float(np.clip(x, 0.0, 1.0))


def _band_score(val, lo, hi, margin):
    if lo <= val <= hi:
        return 1.0
    d = (lo - val) if val < lo else (val - hi)
    return _clip01(1.0 - d / max(margin, 1e-6))


def _upper_score(val, target, margin):
    return 1.0 if val >= target else _clip01(1.0 - (target - val) / max(margin, 1e-6))


def _lower_score(val, target, margin):
    return 1.0 if val <= target else _clip01(1.0 - (val - target) / max(margin, 1e-6))


def _pearson(a, b):
    a0 = a - np.mean(a)
    b0 = b - np.mean(b)
    den = float(np.sqrt(np.sum(a0 * a0) * np.sum(b0 * b0)))
    if den < 1e-9:
        return 0.0
    return float(np.sum(a0 * b0) / den)


def _norm_sym(a, b):
    rng = max(float(np.ptp(a)), float(np.ptp(b)), 1e-6)
    rmse = float(np.sqrt(np.mean((a - b) ** 2)))
    return float(np.clip(100.0 * (1.0 - rmse / rng), 0.0, 100.0))


def _segment_swings(contact_k, z_k, min_samples=4):
    """Extract contiguous swing segments where contact_k == False."""
    swings = []
    n = len(contact_k)
    i = 0
    while i < n:
        if not contact_k[i]:
            j = i
            while j < n and not contact_k[j]:
                j += 1
            if (j - i) >= min_samples:
                swings.append((i, j, z_k[i:j]))
            i = j
        else:
            i += 1
    return swings


def _is_unimodal(z_mm):
    """True when 20%-80% of swing has no internal vertical dip > 3.0 mm followed by recovery."""
    n = len(z_mm)
    i0 = max(1, round(0.20 * n))
    i1 = min(n - 1, round(0.80 * n))
    if i1 <= i0 + 1:
        return True
    sub = z_mm[i0 : i1 + 1]
    peak_so_far = sub[0]
    for idx in range(1, len(sub) - 1):
        if sub[idx] > peak_so_far:
            peak_so_far = sub[idx]
        else:
            dip = peak_so_far - sub[idx]
            rebound = float(np.max(sub[idx + 1 :]) - sub[idx])
            if dip > 3.0 and rebound > 3.0:
                return False
    return True


def _extract_segment_metrics(ts_rows, mode):
    """Compute leg kinematics, symmetry, smoothness, and rubric scores for one rollout segment."""
    # Skip first 0.5 s transient (25 samples at 50 Hz) when long enough.
    rows = ts_rows[25:] if len(ts_rows) > 50 else ts_rows
    n = len(rows)
    np.array([r["t"] for r in rows])
    freq = float(np.mean([r["freq"] for r in rows])) if rows else 0.90
    cmd = np.array([r["cmd"] for r in rows])
    vb = np.array([r["v_body"] for r in rows])
    xy = np.array([r["pos_xy"] for r in rows])
    wz = np.array([r["wz"] for r in rows])
    pitch = np.array([r["pitch_deg"] for r in rows])
    roll = np.array([r["roll_deg"] for r in rows])
    hdg = np.array([r["hdg_err_deg"] for r in rows])
    fz = np.array([r["foot_z"] for r in rows])  # (N, 2)
    fx = np.array([r["foot_x"] for r in rows])  # (N, 2)
    contacts = np.array([r["contact"] for r in rows], dtype=bool)
    q = np.array([r["q"] for r in rows])  # (N, 10)
    pwr = np.array([r["power_w"] for r in rows])
    falls = int(sum(int(r["fallen"]) for r in ts_rows))

    # Swing arc, unimodality & geometric touchdown step length
    peaks_mm = []
    unimodal_flags = []
    geom_step_fls = []
    scrape_frames = 0
    mid_frames = 0
    for k in range(2):
        for i, j, z_sw in _segment_swings(contacts[:, k], fz[:, k]):
            z_mm = z_sw * 1000.0
            peaks_mm.append(float(np.max(z_mm)))
            unimodal_flags.append(_is_unimodal(z_mm))
            if j < len(contacts) and contacts[j, k]:
                step_m = float(fx[j, k] - fx[j, 1 - k])
                if step_m > 0.02:
                    geom_step_fls.append(step_m / FOOT_LEN)
            m0 = max(0, round(0.20 * len(z_mm)))
            m1 = min(len(z_mm), round(0.80 * len(z_mm)))
            if m1 > m0:
                mid = z_mm[m0:m1]
                mid_frames += len(mid)
                scrape_frames += int(np.sum(mid < 8.0))

    z_peak_mm = float(np.mean(peaks_mm)) if peaks_mm else 0.0
    unimodal_pct = 100.0 * float(np.mean(unimodal_flags)) if unimodal_flags else 0.0
    scrape_pct = (100.0 * scrape_frames / mid_frames) if mid_frames > 0 else 100.0

    # Stride & duty cycle
    step_fls = geom_step_fls or [
        float(r["step_fl"]) for r in rows if r["step_fl"] is not None
    ]
    step_fl = float(np.mean(step_fls)) if step_fls else 0.0
    step_cv = (
        float(np.std(step_fls) / max(step_fl, 1e-4)) if len(step_fls) >= 2 else 0.0
    )
    stance_l = 100.0 * float(np.mean(contacts[:, 0]))
    stance_r = 100.0 * float(np.mean(contacts[:, 1]))
    ds_pct = 100.0 * float(np.mean(contacts[:, 0] & contacts[:, 1]))
    flight_pct = 100.0 * float(np.mean((~contacts[:, 0]) & (~contacts[:, 1])))

    # Half-cycle phase-shifted L/R symmetry
    shift = max(1, round(0.5 / max(freq, 0.5) / CONTROL_DT))
    if n > shift + 10:
        corrs = []
        syms = []
        for a_sig, b_sig in (
            (fz[:-shift, 0], fz[shift:, 1]),
            (q[:-shift, 2], q[shift:, 7]),  # hip_pitch
            (q[:-shift, 3], q[shift:, 8]),  # knee
        ):
            corrs.append(_pearson(a_sig, b_sig))
            syms.append(_norm_sym(a_sig, b_sig))
        lr_phase_corr = float(np.mean(corrs))
        lr_phase_sym_pct = float(np.mean(syms))
    else:
        lr_phase_corr = 0.0
        lr_phase_sym_pct = 0.0

    # Velocity / pivot smoothness
    vx = vb[:, 0]
    surge_index = float(np.std(vx) / max(abs(float(np.mean(vx))), 0.05))
    ax_rms = float(np.sqrt(np.mean((np.diff(vx) / CONTROL_DT) ** 2))) if n > 2 else 0.0
    xy0 = xy[0]
    max_drift_m = (
        float(np.max(np.hypot(xy[:, 0] - xy0[0], xy[:, 1] - xy0[1]))) if n > 0 else 0.0
    )
    wz_track_err = float(np.mean(np.abs(wz - cmd[:, 2])))

    # Posture & heading
    pitch_mean = float(np.mean(pitch))
    pitch_std = float(np.std(pitch))
    roll_std = float(np.std(roll))
    hdg_mean = float(np.mean(hdg))
    hdg_max = float(np.max(hdg))
    power_w = float(np.mean(pwr))
    vx_mean = float(np.mean(vx))
    cmd_vx_mean = float(np.mean(cmd[:, 0]))
    vx_track_err = float(np.mean(np.abs(vx - cmd[:, 0])))

    # Sub-scores (0-10 each) & failure tags
    tags = []
    if falls > 0:
        tags.append("FALL")
    if z_peak_mm < (24.0 if mode == "turn" else (30.0 if mode == "run" else 26.0)):
        tags.append("LOW_LIFT")
    if scrape_pct > 15.0:
        tags.append("SCRAPE")
    if unimodal_pct < 80.0:
        tags.append("DOUBLE_TAP")
    if lr_phase_corr < 0.78:
        tags.append("ASYM_PHASE")
    if hdg_mean > (5.0 if mode == "turn" else 4.0):
        tags.append("YAW_DRIFT")

    if mode == "walk":
        if surge_index > 0.18:
            tags.append("SURGE_HIGH")
        s_swing = 10.0 * (
            0.50 * _upper_score(z_peak_mm, 30.0, 14.0)
            + 0.30 * _upper_score(unimodal_pct, 90.0, 40.0)
            + 0.20 * _lower_score(scrape_pct, 5.0, 20.0)
        )
        s_stride = 10.0 * (
            0.55 * _band_score(step_fl, 1.0, 1.45, 0.45)
            + 0.25 * _lower_score(step_cv, 0.12, 0.25)
            + 0.20 * _band_score(ds_pct, 4.0, 20.0, 15.0)
        )
        s_sym = 10.0 * (
            0.65 * _upper_score(lr_phase_corr, 0.88, 0.35)
            + 0.35 * _upper_score(lr_phase_sym_pct, 82.0, 35.0)
        )
        s_smooth = 10.0 * (
            0.60 * _lower_score(surge_index, 0.14, 0.22)
            + 0.40 * _lower_score(vx_track_err, 0.025, 0.06)
        )
        s_posture = 10.0 * (
            0.45 * _band_score(pitch_mean, 0.0, 5.0, 5.0)
            + 0.30 * _lower_score(pitch_std, 2.5, 4.0)
            + 0.25 * _lower_score(roll_std, 3.5, 4.5)
        )
        s_track = 10.0 * (
            0.75 * _lower_score(hdg_mean, 3.0, 6.0)
            + 0.25 * _lower_score(hdg_max, 6.0, 12.0)
        )
    elif mode == "turn":
        if max_drift_m > 0.09:
            tags.append("TURN_DRIFT")
        if wz_track_err > 0.16:
            tags.append("WZ_LAG")
        s_swing = 10.0 * (
            0.50 * _upper_score(z_peak_mm, 28.0, 14.0)
            + 0.30 * _upper_score(unimodal_pct, 90.0, 40.0)
            + 0.20 * _lower_score(scrape_pct, 5.0, 20.0)
        )
        s_stride = 10.0 * (
            0.65 * _lower_score(max_drift_m, 0.06, 0.14)
            + 0.35 * _band_score(ds_pct, 4.0, 22.0, 18.0)
        )
        s_sym = 10.0 * (
            0.65 * _upper_score(lr_phase_corr, 0.85, 0.35)
            + 0.35 * _upper_score(lr_phase_sym_pct, 80.0, 35.0)
        )
        s_smooth = 10.0 * (
            0.70 * _lower_score(wz_track_err, 0.12, 0.28)
            + 0.30 * _lower_score(ax_rms, 0.8, 1.5)
        )
        s_posture = 10.0 * (
            0.50 * _band_score(pitch_mean, -2.0, 4.0, 5.0)
            + 0.50 * _lower_score(roll_std, 4.5, 5.0)
        )
        s_track = 10.0 * (
            0.75 * _lower_score(hdg_mean, 4.0, 8.0)
            + 0.25 * _lower_score(hdg_max, 8.0, 14.0)
        )
    else:  # run
        if surge_index > 0.22:
            tags.append("SURGE_HIGH")
        if pitch_mean < 3.0:
            tags.append("RUN_UPRIGHT")
        if flight_pct < 6.0:
            tags.append("NO_FLIGHT")
        s_swing = 10.0 * (
            0.50 * _upper_score(z_peak_mm, 35.0, 15.0)
            + 0.30 * _upper_score(unimodal_pct, 90.0, 40.0)
            + 0.20 * _lower_score(scrape_pct, 5.0, 20.0)
        )
        s_stride = 10.0 * (
            0.55 * _band_score(flight_pct, 8.0, 30.0, 10.0)
            + 0.45 * _band_score(step_fl, 1.25, 1.75, 0.50)
        )
        s_sym = 10.0 * (
            0.65 * _upper_score(lr_phase_corr, 0.85, 0.35)
            + 0.35 * _upper_score(lr_phase_sym_pct, 80.0, 35.0)
        )
        s_smooth = 10.0 * (
            0.60 * _lower_score(surge_index, 0.18, 0.25)
            + 0.40 * _lower_score(vx_track_err, 0.05, 0.12)
        )
        s_posture = 10.0 * (
            0.60 * _band_score(pitch_mean, 4.0, 11.0, 5.0)
            + 0.40 * _lower_score(pitch_std, 3.5, 5.0)
        )
        s_track = 10.0 * (
            0.75 * _lower_score(hdg_mean, 3.5, 7.0)
            + 0.25 * _lower_score(hdg_max, 7.0, 14.0)
        )

    sub_scores = {
        "swing_arc": round(s_swing, 2),
        "stride_duty": round(s_stride, 2),
        "lr_sym": round(s_sym, 2),
        "smoothness": round(s_smooth, 2),
        "posture": round(s_posture, 2),
        "heading": round(s_track, 2),
    }
    total = float(np.mean(list(sub_scores.values())))
    if falls > 0:
        total *= 0.2

    return {
        "metrics": {
            "z_peak_mm": round(z_peak_mm, 2),
            "unimodal_pct": round(unimodal_pct, 1),
            "scrape_pct": round(scrape_pct, 1),
            "step_fl": round(step_fl, 3),
            "step_cv": round(step_cv, 3),
            "stance_l_pct": round(stance_l, 1),
            "stance_r_pct": round(stance_r, 1),
            "ds_pct": round(ds_pct, 1),
            "flight_pct": round(flight_pct, 1),
            "lr_phase_corr": round(lr_phase_corr, 3),
            "lr_phase_sym_pct": round(lr_phase_sym_pct, 1),
            "surge_index": round(surge_index, 3),
            "ax_rms": round(ax_rms, 3),
            "max_drift_m": round(max_drift_m, 3),
            "wz_track_err": round(wz_track_err, 3),
            "vx_mean": round(vx_mean, 3),
            "cmd_vx_mean": round(cmd_vx_mean, 3),
            "pitch_mean_deg": round(pitch_mean, 2),
            "pitch_std_deg": round(pitch_std, 2),
            "roll_std_deg": round(roll_std, 2),
            "hdg_mean_deg": round(hdg_mean, 2),
            "hdg_max_deg": round(hdg_max, 2),
            "power_w": round(power_w, 2),
            "falls": falls,
        },
        "sub_scores": sub_scores,
        "score_total": round(total, 2),
        "tags": sorted(set(tags)),
    }


def _plot_diagnostic(ts, summary, mode, out_png, label):
    fig, axes = plt.subplots(2, 3, figsize=(12.0, 7.2), dpi=100)
    t = np.array([r["t"] for r in ts])
    fx = np.array([r["foot_x"] for r in ts]) * 1000.0
    fz = np.array([r["foot_z"] for r in ts]) * 1000.0
    contacts = np.array([r["contact"] for r in ts], dtype=bool)
    q = np.array([r["q"] for r in ts])
    vb = np.array([r["v_body"] for r in ts])
    cmd = np.array([r["cmd"] for r in ts])
    wz = np.array([r["wz"] for r in ts])
    xy = np.array([r["pos_xy"] for r in ts])
    pitch = np.array([r["pitch_deg"] for r in ts])
    roll = np.array([r["roll_deg"] for r in ts])
    hdg = np.array([r["hdg_err_deg"] for r in ts])

    # 1. Foot x vs z swing loops
    ax = axes[0, 0]
    ax.plot(fx[:, 0], fz[:, 0], color="tab:blue", lw=1.2, alpha=0.85, label="L")
    ax.plot(fx[:, 1], fz[:, 1], color="tab:orange", lw=1.2, alpha=0.85, label="R")
    ax.set_title("Swing Loop (Foot x_body vs z)")
    ax.set_xlabel("x_body (mm)")
    ax.set_ylabel("z_world (mm)")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)

    # 2. Foot z(t) with contact shading
    ax = axes[0, 1]
    ax.plot(t, fz[:, 0], color="tab:blue", lw=1.2, label="z_L")
    ax.plot(t, fz[:, 1], color="tab:orange", lw=1.2, label="z_R")
    ax.fill_between(
        t, -2, 0, where=contacts[:, 0], color="tab:blue", alpha=0.25, label="L stance"
    )
    ax.fill_between(
        t,
        -4,
        -2,
        where=contacts[:, 1],
        color="tab:orange",
        alpha=0.25,
        label="R stance",
    )
    ax.set_title("Foot Height & Stance Timing")
    ax.set_xlabel("t (s)")
    ax.set_ylabel("z (mm)")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8, ncol=2)

    # 3. Half-cycle-shifted L vs R knee & hip_pitch
    ax = axes[0, 2]
    freq = (
        float(np.mean([r["freq"] for r in ts if r["freq"] > 0]))
        if any(r["freq"] > 0 for r in ts)
        else 0.90
    )
    shift = max(1, round(0.5 / freq / CONTROL_DT))
    if len(t) > shift + 5:
        t_s = t[:-shift]
        ax.plot(
            t_s, np.degrees(q[:-shift, 3]), color="tab:blue", lw=1.2, label="L knee"
        )
        ax.plot(
            t_s,
            np.degrees(q[shift:, 8]),
            color="tab:orange",
            ls="--",
            lw=1.2,
            label="R knee (shifted)",
        )
        ax.plot(
            t_s,
            np.degrees(q[:-shift, 2]),
            color="tab:cyan",
            lw=1.0,
            alpha=0.8,
            label="L hip_p",
        )
        ax.plot(
            t_s,
            np.degrees(q[shift:, 7]),
            color="tab:red",
            ls="--",
            lw=1.0,
            alpha=0.8,
            label="R hip_p (shifted)",
        )
    ax.set_title("Half-Cycle Shifted L vs R Joints")
    ax.set_xlabel("t (s)")
    ax.set_ylabel("deg")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=7, ncol=2)

    # 4. vx(t) vs cmd_vx (walk/run) or wz(t) + XY pivot (turn)
    ax = axes[1, 0]
    if mode == "turn":
        ax.plot(t, wz, color="tab:purple", lw=1.3, label="wz")
        ax.plot(t, cmd[:, 2], color="black", ls="--", lw=1.0, label="cmd_wz")
        ax.set_title("Yaw Rate Tracking & Pivot")
        ax.set_xlabel("t (s)")
        ax.set_ylabel("rad/s")
        ax.grid(True, alpha=0.3)
        ax.legend(loc="upper left", fontsize=8)
        ax_in = ax.inset_axes([0.62, 0.56, 0.34, 0.38])
        ax_in.plot(xy[:, 0] * 100.0, xy[:, 1] * 100.0, lw=1.0, color="tab:red")
        ax_in.set_title("XY (cm)", fontsize=7)
        ax_in.tick_params(labelsize=6)
        ax_in.axis("equal")
    else:
        ax.plot(t, vb[:, 0], color="tab:green", lw=1.3, label="vx")
        ax.plot(t, cmd[:, 0], color="black", ls="--", lw=1.0, label="cmd_vx")
        ax.set_title("Forward Velocity Tracking")
        ax.set_xlabel("t (s)")
        ax.set_ylabel("m/s")
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)

    # 5. Posture & heading
    ax = axes[1, 1]
    ax.plot(t, pitch, color="tab:blue", lw=1.1, label="pitch")
    ax.plot(t, roll, color="tab:orange", lw=1.1, label="roll")
    ax.plot(t, hdg, color="tab:red", lw=1.1, label="|hdg err|")
    ax.set_title("Torso Posture & Heading Error")
    ax.set_xlabel("t (s)")
    ax.set_ylabel("deg")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)

    # 6. Sub-scores & tags
    ax = axes[1, 2]
    subs = summary["overall"]["sub_scores"]
    names = list(subs.keys())
    vals = [subs[k] for k in names]
    colors = [
        "tab:green" if v >= 8.5 else ("tab:orange" if v >= 6.5 else "tab:red")
        for v in vals
    ]
    y_pos = np.arange(len(names))
    ax.barh(y_pos, vals, color=colors, alpha=0.85)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(names, fontsize=8)
    ax.set_xlim(0, 10.5)
    ax.invert_yaxis()
    for i, v in enumerate(vals):
        ax.text(v + 0.15, i, f"{v:.1f}", va="center", fontsize=8)
    tags_str = (
        ", ".join(summary["overall"]["tags"]) if summary["overall"]["tags"] else "NONE"
    )
    ax.set_title(
        f"{label} [{mode.upper()}] Score: {summary['overall']['score_total']:.2f}/10\nTags: {tags_str}",
        fontsize=9,
    )
    ax.grid(True, axis="x", alpha=0.3)

    fig.tight_layout()
    fig.savefig(out_png)
    plt.close(fig)


def audit_policy(policy_path, mode, out_dir, label=None, seed=7, dr_scale=0.0):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stem = label or f"{mode}_audit"
    xml = HERE / "bunny_assembly.xml"
    if not xml.exists():
        xml = HERE / "bunny.xml"

    sess = ort.InferenceSession(str(policy_path), providers=["CPUExecutionProvider"])
    history = max(1, int(sess.get_inputs()[0].shape[1]) // OBS_DIM)
    stack = ObsStack(history, OBS_DIM)
    init_task = mode if mode in ("walk", "turn", "run") else "walk"
    env = BunnyEnv(
        xml=xml,
        seed=seed,
        max_s=20.0,
        randomize=dr_scale > 0,
        task=init_task,
        dr_scale=dr_scale,
    )
    obs = stack.reset(env.reset())

    total_s = 12.0 if mode == "walk" else 8.0
    total_steps = int(total_s * CONTROL_HZ)
    ts = []
    seg_rows = {}
    prev_seg = None

    for step_idx in range(total_steps):
        t = step_idx * CONTROL_DT
        seg, cmd = _schedule(t, mode=mode)
        changed = seg != prev_seg
        if changed:
            prev_seg = seg
            seg_rows.setdefault(seg, [])
        env.set_command(*cmd, reset_heading=changed)
        obs[6:9] = cmd[:3]
        obs[39] = math.sin(env.phase)
        obs[40] = math.cos(env.phase)
        obs[41] = cmd[3]
        obs[42] = cmd[4]
        outputs = cast(list[np.ndarray], sess.run(["action"], {"obs": obs[None, :]}))
        act = outputs[0][0]
        raw, _, done, info = env.step(act, auto_cmd=False)
        obs = stack.push(raw)

        g = env._gravity_body()
        pitch_deg = math.degrees(math.atan2(float(g[0]), float(-g[2])))
        roll_deg = math.degrees(math.atan2(float(g[1]), float(-g[2])))
        zs, _, _, _, xs_body = env._foot_site_state()
        contacts = env._foot_contacts()
        v_body = env._rot().T @ env.d.qvel[0:3]
        row = {
            "t": round(t, 3),
            "seg": seg,
            "freq": float(env.gait_freq),
            "cmd": [float(x) for x in cmd[:3]],
            "v_body": [float(x) for x in v_body],
            "pos_xy": [float(env.d.qpos[0]), float(env.d.qpos[1])],
            "torso_z": float(env.d.qpos[2]),
            "pitch_deg": pitch_deg,
            "roll_deg": roll_deg,
            "yaw_deg": math.degrees(env._torso_yaw()),
            "wz": float(env.d.qvel[5]),
            "hdg_err_deg": float(info["heading_err_deg"]),
            "foot_x": [float(xs_body[0]), float(xs_body[1])],
            "foot_z": [float(zs[0]), float(zs[1])],
            "contact": [bool(contacts[0]), bool(contacts[1])],
            "q": [float(x) for x in env.d.qpos[7:]],
            "power_w": float(info["power_w"]),
            "step_fl": float(info["step_fl"])
            if info.get("step_fl") is not None
            else None,
            "fallen": bool(info.get("terminated", False)),
        }
        ts.append(row)
        seg_rows[seg].append(row)
        if done:
            obs = stack.reset(env.reset())

    per_seg = {
        seg: _extract_segment_metrics(rows, mode) for seg, rows in seg_rows.items()
    }
    # Aggregate overall metrics across segments
    all_tags = sorted({tag for s in per_seg.values() for tag in s["tags"]})
    avg_subs = {
        k: round(float(np.mean([s["sub_scores"][k] for s in per_seg.values()])), 2)
        for k in next(iter(per_seg.values()))["sub_scores"]
    }
    avg_score = round(float(np.mean([s["score_total"] for s in per_seg.values()])), 2)
    avg_metrics = {
        k: round(float(np.mean([s["metrics"][k] for s in per_seg.values()])), 3)
        for k in next(iter(per_seg.values()))["metrics"]
    }
    avg_metrics["falls"] = int(sum(s["metrics"]["falls"] for s in per_seg.values()))
    summary = {
        "label": stem,
        "mode": mode,
        "policy": str(policy_path),
        "dr_scale": float(dr_scale),
        "overall": {
            "score_total": avg_score,
            "sub_scores": avg_subs,
            "metrics": avg_metrics,
            "tags": all_tags,
        },
        "segments": per_seg,
    }

    json_path = out / f"{stem}_gait.json"
    png_path = out / f"{stem}_gait_plot.png"
    json_path.write_text(json.dumps(summary, indent=2) + "\n")
    _plot_diagnostic(ts, summary, mode, png_path, stem)
    print(
        f"[gait_audit] {stem} ({mode}): score={avg_score:.2f}/10 "
        f"z_pk={avg_metrics['z_peak_mm']:.1f}mm unimod={avg_metrics['unimodal_pct']:.0f}% "
        f"sym_r={avg_metrics['lr_phase_corr']:.2f} surge={avg_metrics['surge_index']:.2f} "
        f"drift={avg_metrics['max_drift_m']:.3f}m hdg={avg_metrics['hdg_mean_deg']:.1f}deg "
        f"pitch={avg_metrics['pitch_mean_deg']:.1f}deg flight={avg_metrics['flight_pct']:.0f}% "
        f"tags={all_tags or ['OK']} -> {png_path}"
    )
    return summary


def audit_video(video_path, out_dir):
    """Extract lower-leg pixel motion energy, dominant cadence, and cyclic symmetry directly from .mp4."""
    vp = Path(video_path)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,r_frame_rate",
            "-of",
            "json",
            str(vp),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(probe.stdout)["streams"][0]
    w, h = int(info["width"]), int(info["height"])
    num, den = info["r_frame_rate"].split("/")
    fps = float(num) / max(float(den), 1.0)

    proc = subprocess.Popen(
        ["ffmpeg", "-i", str(vp), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    assert proc.stdout is not None
    raw = proc.stdout.read()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed reading {vp}")
    frame_bytes = w * h * 3
    n_frames = len(raw) // frame_bytes
    frames = np.frombuffer(raw[: n_frames * frame_bytes], dtype=np.uint8).reshape(
        n_frames, h, w, 3
    )
    # Grayscale excluding top 28 px HUD bar
    gray = frames[:, 28:, :, :].mean(axis=3).astype(np.float32)
    diff = np.abs(np.diff(gray, axis=0))

    # Locate overall vertical active motion bbox and isolate bottom 45% leg ROI
    row_energy = diff.mean(axis=(0, 2))
    active_rows = np.where(row_energy > 0.25 * float(np.max(row_energy)))[0]
    if len(active_rows) > 4:
        r0, r1 = int(active_rows[0]), int(active_rows[-1])
        leg_r0 = r0 + int(0.55 * (r1 - r0))
        leg_roi = diff[:, leg_r0 : r1 + 1, :]
    else:
        leg_roi = diff[:, int(0.55 * diff.shape[1]) :, :]

    lh, lw = leg_roi.shape[1], leg_roi.shape[2]
    ys = np.arange(lh, dtype=np.float32)[:, None]
    xs = np.arange(lw, dtype=np.float32)[None, :]
    mass = leg_roi.sum(axis=(1, 2)) + 1e-6
    y_cent = (leg_roi * ys[None, :, :]).sum(axis=(1, 2)) / mass
    x_cent = (leg_roi * xs[None, :, :]).sum(axis=(1, 2)) / mass
    x_spread = np.sqrt(
        ((leg_roi * ((xs[None, :, :] - x_cent[:, None, None]) ** 2)).sum(axis=(1, 2)))
        / mass
    )

    sig_y = y_cent - np.mean(y_cent)
    freqs = np.fft.rfftfreq(len(sig_y), d=1.0 / fps)
    psd = np.abs(np.fft.rfft(sig_y * np.hanning(len(sig_y)))) ** 2
    band = (freqs >= 0.4) & (freqs <= 4.0)
    if np.any(band):
        b_freqs = freqs[band]
        b_psd = psd[band]
        idx = int(np.argmax(b_psd))
        dom_freq_hz = float(b_freqs[idx])
        cadence_regularity = float(b_psd[idx] / max(float(np.median(b_psd)), 1e-9))
    else:
        dom_freq_hz = 0.0
        cadence_regularity = 0.0

    # Half-cycle autocorrelation symmetry of leg vertical motion centroid
    half_lag = max(1, round(0.5 * fps / max(dom_freq_hz, 0.5)))
    if len(sig_y) > half_lag + 6:
        half_cycle_sym = _pearson(sig_y[:-half_lag], sig_y[half_lag:])
    else:
        half_cycle_sym = 0.0

    res = {
        "video": str(vp),
        "frames": int(n_frames),
        "fps": round(fps, 2),
        "dom_freq_hz": round(dom_freq_hz, 3),
        "cadence_regularity": round(cadence_regularity, 2),
        "half_cycle_sym": round(half_cycle_sym, 3),
        "leg_spread_px_std": round(float(np.std(x_spread)), 2),
        "leg_vert_px_std": round(float(np.std(y_cent)), 2),
    }
    out_json = out / f"{vp.stem}_video_gait.json"
    out_json.write_text(json.dumps(res, indent=2) + "\n")
    print(
        f"[video_gait] {vp.name}: f={dom_freq_hz:.2f}Hz reg={cadence_regularity:.1f} "
        f"half_sym={half_cycle_sym:.2f} spread_std={res['leg_spread_px_std']:.1f}px -> {out_json}"
    )
    return res


def selftest():
    """Verify 50 Hz leg-kinematics extraction, rubric scoring, JSON, and PNG plot."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        env = BunnyEnv(seed=1, task="walk", randomize=False, dr_scale=0.0)
        env.reset()
        env.set_command(0.20, 0.0, 0.0, reset_heading=True)
        ts = []
        for i in range(100):
            _, _, _, info = env.step(np.zeros(ACT_DIM), auto_cmd=False)
            g = env._gravity_body()
            zs, _, _, _, xs_body = env._foot_site_state()
            contacts = env._foot_contacts()
            v_body = env._rot().T @ env.d.qvel[0:3]
            ts.append(
                {
                    "t": i * CONTROL_DT,
                    "seg": "SELFTEST",
                    "freq": float(env.gait_freq),
                    "cmd": [0.20, 0.0, 0.0],
                    "v_body": [float(x) for x in v_body],
                    "pos_xy": [float(env.d.qpos[0]), float(env.d.qpos[1])],
                    "torso_z": float(env.d.qpos[2]),
                    "pitch_deg": math.degrees(math.atan2(float(g[0]), float(-g[2]))),
                    "roll_deg": math.degrees(math.atan2(float(g[1]), float(-g[2]))),
                    "yaw_deg": math.degrees(env._torso_yaw()),
                    "wz": float(env.d.qvel[5]),
                    "hdg_err_deg": float(info["heading_err_deg"]),
                    "foot_x": [float(xs_body[0]), float(xs_body[1])],
                    "foot_z": [float(zs[0]), float(zs[1])],
                    "contact": [bool(contacts[0]), bool(contacts[1])],
                    "q": [float(x) for x in env.d.qpos[7:]],
                    "power_w": float(info["power_w"]),
                    "step_fl": float(info["step_fl"])
                    if info.get("step_fl") is not None
                    else None,
                    "fallen": bool(info.get("terminated", False)),
                }
            )
        seg_res = _extract_segment_metrics(ts, "walk")
        summary = {
            "label": "selftest",
            "mode": "walk",
            "overall": seg_res,
            "segments": {"SELFTEST": seg_res},
        }
        png = out / "selftest_gait_plot.png"
        _plot_diagnostic(ts, summary, "walk", png, "selftest")
        assert png.exists() and png.stat().st_size > 1000
        assert 0.0 <= seg_res["score_total"] <= 10.0
        print(
            f"gait_audit selftest: PASS (score={seg_res['score_total']:.2f}, tags={seg_res['tags']})"
        )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--policy", type=str, default=None)
    p.add_argument("--mode", choices=("walk", "turn", "run"), default="walk")
    p.add_argument("--out", type=str, default="/tmp/gait_audit")
    p.add_argument("--label", type=str, default=None)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--dr-scale", type=float, default=0.0)
    p.add_argument("--video", type=str, default=None)
    p.add_argument("--selftest", action="store_true")
    args = p.parse_args()
    if args.selftest:
        selftest()
    elif args.video:
        audit_video(args.video, args.out)
    elif args.policy:
        audit_policy(
            args.policy,
            args.mode,
            args.out,
            label=args.label,
            seed=args.seed,
            dr_scale=args.dr_scale,
        )
    else:
        p.error("Provide --policy, --video, or --selftest")


if __name__ == "__main__":
    main()
