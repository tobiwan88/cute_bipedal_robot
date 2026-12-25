#!/usr/bin/env python3
"""Analytical 2-link sagittal IK + phase-leading LIPM lateral sway walk generator for B.U.N.N.Y."""

import json
import math
from pathlib import Path

import numpy as np

CFG = json.loads(
    (Path(__file__).resolve().parents[1] / "config" / "bunny.json").read_text()
)
POLICY = CFG["policy"]
GAIT = POLICY["gait"]
ACTION_SCALE = np.tile(np.array(POLICY["action_scale_rad"], dtype=np.float64), 2)
ACTION_FILTER_NEW = float(POLICY["action_filter_new"])
TURN_FREQ_HZ = float(GAIT["turn_freq_hz"])
BOUNCE_FREQ_HZ = float(GAIT["bounce_freq_hz"])
# Speed thresholds that pick the schedule: at most MOVING_ABOVE no walk (turn in place or stand), above RUN_ABOVE run.
MOVING_ABOVE_M_S = float(GAIT["moving_above_m_s"])
RUN_ABOVE_M_S = float(GAIT["run_above_m_s"])
FOOT_LEN = CFG["foot"]["length"] / 1000.0  # m
THIGH = 0.095  # m
SHIN = 0.095  # m
# m, torso origin to hip pitch axis plus ankle axis to sole
FIXED_STACK = (
    sum(
        CFG["legs"][k]
        for k in ("yaw_horn_above_roll", "roll_above_pitch", "ankle_height")
    )
    / 1000.0
)
NOMINAL_Z = FIXED_STACK + 0.179  # m
DZ_WALK = 0.166  # m (bent-knee stance avoids knee=0 singularity & caps swing speed)
Z_WALK = FIXED_STACK + DZ_WALK
DS_RATIO = 0.06  # double-support fraction per cycle
Z_CLEAR = 0.032  # m swing peak clearance (physical 4.9 rad/s speed envelope)
DZ_TURN = 0.168  # m
Z_TURN = FIXED_STACK + DZ_TURN  # nominal pelvis height during in-place pivot turn
DZ_RUN = 0.168  # m
Z_RUN = FIXED_STACK + DZ_RUN  # nominal pelvis height during run


def _schedule(gait, vx, vy):
    """(step_len_m, gait_freq_hz) coupled by v = 2 * f * step_len."""
    v_mag = math.hypot(float(vx), float(vy))
    base = gait["step_len_base_m"]
    step_len = float(
        np.clip(
            base + gait["step_len_gain"] * (v_mag - gait["speed_ref_m_s"]),
            base,
            gait["step_len_max_m"],
        )
    )
    f_lo, f_hi = gait["freq_hz"]
    return step_len, float(np.clip(v_mag / max(2.0 * step_len, 1e-6), f_lo, f_hi))


def walk_schedule(vx, vy=0.0):
    return _schedule(GAIT["walk"], vx, vy)


def run_schedule(vx, vy=0.0):
    return _schedule(GAIT["run"], vx, vy)


def _leg_foot_xz(p, step_len, z_clear=Z_CLEAR):
    """Smooth C1-friendly stance/swing trajectory in cycle fraction p in [0, 1)."""
    sw_start = 0.25 * DS_RATIO
    sw_end = 0.5 - 0.25 * DS_RATIO
    sw_dur = sw_end - sw_start
    st_dur = 1.0 - sw_dur
    if sw_start <= p < sw_end:
        s = (p - sw_start) / sw_dur
        x = -0.5 * step_len + 0.5 * step_len * (1.0 - math.cos(math.pi * s))
        z = z_clear * (math.sin(math.pi * s) ** 1.3)
        return x, z, True, s
    s = ((p - sw_end) % 1.0) / st_dur
    x = 0.5 * step_len - step_len * s
    return x, 0.0, False, s


def _leg_ik(x, z, yaw, roll, dz0=DZ_WALK):
    dz = dz0 - z
    r = min(math.hypot(x, dz), THIGH + SHIN - 0.004)
    knee = 2.0 * math.acos(min(1.0, max(-1.0, r / (2.0 * THIGH))))
    hip_pitch = -math.atan2(x, dz) - 0.5 * knee
    ankle = float(np.clip(-(hip_pitch + knee), -0.75, 0.75))
    return yaw, roll, hip_pitch, knee, ankle


def walk_reference(phase, vx, vy=0.0, wz=0.0, z_clear=Z_CLEAR):
    """Generate (q_ref[10], z_ref[2], x_ref[2], contact_ref[2], roll_ref, step_len, freq) for left=0, right=1."""
    step_len, freq = walk_schedule(vx, vy)
    v_mag = math.hypot(float(vx), float(vy))
    dir_x = (float(vx) / v_mag) if v_mag > 1e-4 else 1.0
    roll_ref = 0.045 * math.sin(
        phase + 0.30
    )  # gentle +17 deg roll lead without tipping 5-DoF sole edge
    p_l = (phase % (2.0 * math.pi)) / (2.0 * math.pi)
    p_r = ((phase + math.pi) % (2.0 * math.pi)) / (2.0 * math.pi)

    xl, zl, sw_l, sl = _leg_foot_xz(p_l, step_len, z_clear=z_clear)
    xr, zr, sw_r, sr = _leg_foot_xz(p_r, step_len, z_clear=z_clear)

    half_step_t = 0.5 / freq
    yaw_l = 0.5 * float(wz) * half_step_t * (xl / max(step_len, 0.05))
    yaw_r = 0.5 * float(wz) * half_step_t * (xr / max(step_len, 0.05))

    ql = list(_leg_ik(xl * dir_x, zl, yaw_l, roll_ref))
    qr = list(_leg_ik(xr * dir_x, zr, yaw_r, roll_ref))
    # Negative ankle pitch lifts the +X toe up (dorsiflexion) around +Y axis to clear the floor
    if sw_l:
        ql[4] = float(
            np.clip(ql[4] - 0.12 * (math.sin(math.pi * sl) ** 1.3), -0.75, 0.75)
        )
    if sw_r:
        qr[4] = float(
            np.clip(qr[4] - 0.12 * (math.sin(math.pi * sr) ** 1.3), -0.75, 0.75)
        )

    return {
        "q_ref": np.array(ql + qr, dtype=np.float64),
        "z_ref": np.array([zl, zr], dtype=np.float64),
        "x_ref": np.array([xl * dir_x, xr * dir_x], dtype=np.float64),
        "contact_ref": np.array([not sw_l, not sw_r], dtype=bool),
        "roll_ref": roll_ref,
        "step_len": step_len,
        "freq": freq,
    }


def squat_reference(cmd_dh, lean_scale=0.14):
    """Generate symmetric flat-sole 2-link IK target for squatting at height offset cmd_dh."""
    dz = float(np.clip(NOMINAL_Z + float(cmd_dh) - FIXED_STACK, 0.112, 0.184))
    r = min(dz, THIGH + SHIN - 0.004)
    knee = 2.0 * math.acos(min(1.0, max(-1.0, r / (2.0 * THIGH))))
    lean = float(lean_scale) * float(np.clip(abs(cmd_dh) / 0.064, 0.0, 1.0))
    hip_pitch = -0.5 * knee - lean
    ankle = float(np.clip(-(hip_pitch + knee), -0.75, 0.75))
    q_leg = [0.0, 0.0, hip_pitch, knee, ankle]
    return {
        "q_ref": np.array(q_leg + q_leg, dtype=np.float64),
        "z_ref": np.zeros(2, dtype=np.float64),
    }


def turn_reference(phase, wz):
    """Generate alternating in-place pivot stepping reference with exact L/R mirror symmetry."""
    freq = TURN_FREQ_HZ
    roll_ref = 0.05 * math.sin(phase + 0.30)
    p_l = (phase % (2.0 * math.pi)) / (2.0 * math.pi)
    p_r = ((phase + math.pi) % (2.0 * math.pi)) / (2.0 * math.pi)
    _, zl, sw_l, sl = _leg_foot_xz(p_l, 0.0, z_clear=0.034)
    _, zr, sw_r, sr = _leg_foot_xz(p_r, 0.0, z_clear=0.034)
    yaw_amp = 0.35 * float(wz) * (0.5 / freq) * math.cos(phase)
    ql = list(_leg_ik(0.0, zl, -yaw_amp, roll_ref, dz0=DZ_TURN))
    qr = list(_leg_ik(0.0, zr, yaw_amp, roll_ref, dz0=DZ_TURN))
    if sw_l:
        ql[4] = float(
            np.clip(ql[4] - 0.11 * (math.sin(math.pi * sl) ** 1.3), -0.75, 0.75)
        )
    if sw_r:
        qr[4] = float(
            np.clip(qr[4] - 0.11 * (math.sin(math.pi * sr) ** 1.3), -0.75, 0.75)
        )
    return {
        "q_ref": np.array(ql + qr, dtype=np.float64),
        "z_ref": np.array([zl, zr], dtype=np.float64),
        "contact_ref": np.array([not sw_l, not sw_r], dtype=bool),
        "roll_ref": roll_ref,
        "freq": freq,
    }


def _run_foot_xz(p, step_len):
    sw_dur = 0.56  # > 0.50 provides brief double-flight phase
    if p < sw_dur:
        s = p / sw_dur
        x = -0.5 * step_len + 0.5 * step_len * (1.0 - math.cos(math.pi * s))
        z = 0.036 * (math.sin(math.pi * s) ** 1.2)
        return x, z, True, s
    s = (p - sw_dur) / (1.0 - sw_dur)
    return 0.5 * step_len - step_len * s, 0.0, False, s


def run_reference(phase, vx, vy=0.0, wz=0.0):
    """Generate dynamic running reference with brief flight overlap & exact L/R mirror symmetry."""
    step_len, freq = run_schedule(vx, vy)
    v_mag = math.hypot(float(vx), float(vy))
    dir_x = (float(vx) / v_mag) if v_mag > 1e-4 else 1.0
    roll_ref = 0.045 * math.sin(phase + 0.30)
    p_l = (phase % (2.0 * math.pi)) / (2.0 * math.pi)
    p_r = ((phase + math.pi) % (2.0 * math.pi)) / (2.0 * math.pi)
    xl, zl, sw_l, sl = _run_foot_xz(p_l, step_len)
    xr, zr, sw_r, sr = _run_foot_xz(p_r, step_len)
    half_step_t = 0.5 / freq
    yaw_l = 0.5 * float(wz) * half_step_t * (xl / max(step_len, 0.05))
    yaw_r = 0.5 * float(wz) * half_step_t * (xr / max(step_len, 0.05))
    ql = list(_leg_ik(xl * dir_x, zl, yaw_l, roll_ref, dz0=DZ_RUN))
    qr = list(_leg_ik(xr * dir_x, zr, yaw_r, roll_ref, dz0=DZ_RUN))
    lean_run = (
        0.11  # ~6.3 deg forward torso lean while keeping soles flat in world frame
    )
    ql[2] = float(np.clip(ql[2] - lean_run, -0.96, 0.96))
    qr[2] = float(np.clip(qr[2] - lean_run, -0.96, 0.96))
    if sw_l:
        ql[4] = float(
            np.clip(ql[4] - 0.11 * (math.sin(math.pi * sl) ** 1.2), -0.75, 0.75)
        )
    if sw_r:
        qr[4] = float(
            np.clip(qr[4] - 0.11 * (math.sin(math.pi * sr) ** 1.2), -0.75, 0.75)
        )
    return {
        "q_ref": np.array(ql + qr, dtype=np.float64),
        "z_ref": np.array([zl, zr], dtype=np.float64),
        "x_ref": np.array([xl * dir_x, xr * dir_x], dtype=np.float64),
        "contact_ref": np.array([not sw_l, not sw_r], dtype=bool),
        "roll_ref": roll_ref,
        "step_len": step_len,
        "freq": freq,
    }


def selftest():
    lim = CFG["joint_limits_deg"]
    bounds = [
        (
            math.radians(lim["hip_yaw"]["toe_in"]),
            math.radians(lim["hip_yaw"]["toe_out"]),
        ),
        (math.radians(lim["hip_roll"][0]), math.radians(lim["hip_roll"][1])),
        (math.radians(lim["hip_pitch"][0]), math.radians(lim["hip_pitch"][1])),
        (math.radians(lim["knee"][0]), math.radians(lim["knee"][1])),
        (math.radians(lim["ankle"][0]), math.radians(lim["ankle"][1])),
    ] * 2
    pose = CFG["legs"]["neutral_pose_deg"]
    q0 = np.radians([0.0, 0.0, pose["hip_pitch"], pose["knee"], pose["ankle"]] * 2)

    dt = 0.02
    for vx in (0.16, 0.20, 0.22, 0.24):
        step_len, freq = walk_schedule(vx, 0.0)
        qs = []
        n = round(1.0 / (freq * dt)) + 1
        for i in range(n):
            ph = (2.0 * math.pi * freq * i * dt) % (2.0 * math.pi)
            ref = walk_reference(ph, vx, 0.0, 0.25)
            q = ref["q_ref"]
            qs.append(q)
            for j, (lo, hi) in enumerate(bounds):
                assert lo <= q[j] <= hi, (
                    f"joint {j} out of limit at vx={vx}: {q[j]:.3f} not in [{lo:.3f}, {hi:.3f}]"
                )
            ratio = np.max(np.abs(q - q0) / ACTION_SCALE)
            assert ratio < 0.97, (
                f"ACTION_SCALE headroom exceeded at vx={vx}: ratio={ratio:.3f}"
            )
            ref_mir = walk_reference((ph + math.pi) % (2.0 * math.pi), vx, 0.0, -0.25)[
                "q_ref"
            ]
            s_lr = np.array([-1.0, -1.0, 1.0, 1.0, 1.0])
            expected_mir = np.concatenate([s_lr * q[5:], s_lr * q[:5]])
            assert np.max(np.abs(ref_mir - expected_mir)) < 1e-9, (
                "L/R mirror symmetry mismatch in walk_reference"
            )
        qs = np.array(qs)
        max_qd = float(np.max(np.abs(np.diff(qs, axis=0)) / dt))
        max_ratio = float(np.max(np.abs(qs - q0) / ACTION_SCALE))
        assert max_qd < 4.95, f"joint speed {max_qd:.2f} >= 4.95 rad/s at vx={vx}"
        print(
            f"walk_gen vx={vx:.2f} m/s -> step={step_len * 1000:.1f} mm ({step_len / FOOT_LEN:.2f} FL), "
            f"freq={freq:.2f} Hz, max_qd={max_qd:.2f} rad/s, max_act_ratio={max_ratio:.2f}"
        )

    s_lr = np.array([-1.0, -1.0, 1.0, 1.0, 1.0])
    for dh in (-0.020, -0.035, -0.045):
        q = squat_reference(dh)["q_ref"]
        for j, (lo, hi) in enumerate(bounds):
            assert lo <= q[j] <= hi
        assert np.max(np.abs(q - q0) / ACTION_SCALE) <= 0.98
        assert np.max(np.abs(q - np.concatenate([s_lr * q[5:], s_lr * q[:5]]))) < 1e-9

    for wz in (-1.0, 0.75, 1.0):
        for i in range(42):
            ph = (2.0 * math.pi * 1.25 * i * dt) % (2.0 * math.pi)
            q = turn_reference(ph, wz)["q_ref"]
            for j, (lo, hi) in enumerate(bounds):
                assert lo <= q[j] <= hi
            assert np.max(np.abs(q - q0) / ACTION_SCALE) <= 0.98
            q_mir = turn_reference((ph + math.pi) % (2.0 * math.pi), -wz)["q_ref"]
            assert (
                np.max(np.abs(q_mir - np.concatenate([s_lr * q[5:], s_lr * q[:5]])))
                < 1e-9
            )

    for vx in (0.32, 0.40, 0.50):
        step_len, freq = run_schedule(vx, 0.0)
        max_ratio = 0.0
        n = round(1.0 / (freq * dt)) + 1
        for i in range(n):
            ph = (2.0 * math.pi * freq * i * dt) % (2.0 * math.pi)
            q = run_reference(ph, vx, 0.0, 0.20)["q_ref"]
            for j, (lo, hi) in enumerate(bounds):
                assert lo <= q[j] <= hi
            max_ratio = max(max_ratio, float(np.max(np.abs(q - q0) / ACTION_SCALE)))
            q_mir = run_reference((ph + math.pi) % (2.0 * math.pi), vx, 0.0, -0.20)[
                "q_ref"
            ]
            assert (
                np.max(np.abs(q_mir - np.concatenate([s_lr * q[5:], s_lr * q[:5]])))
                < 1e-9
            )
        assert max_ratio <= 0.98, (
            f"run ACTION_SCALE exceeded at vx={vx}: {max_ratio:.3f}"
        )
    print("walk_gen selftest: PASS (walk, squat, turn, run)")


if __name__ == "__main__":
    selftest()
