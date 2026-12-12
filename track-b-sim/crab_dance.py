"""Simulation only. Generate a crab dance and replay it through BunnyEnv."""

import argparse
import math
from pathlib import Path

import numpy as np
from bunny_env import ACTION_SCALE, DECIM, BunnyEnv, mujoco
from gen_mjcf import CFG, SV, L, mm

HERE = Path(__file__).resolve().parent
OUT = HERE / "runs" / "crab"
BEAT = 0.84
START = 0.60
STEPS = (1, -1, -1, 1)  # left out, right in, right out, left in
TAP = 0.50
FINISH = START + len(STEPS) * BEAT
DURATION = FINISH + 1.64


def rise(u):
    return 0.5 - 0.5 * math.cos(math.pi * min(max(u, 0), 1))


def pulse(u):
    return math.sin(math.pi * u) ** 2 if 0 < u < 1 else 0.0


def leg_ik(shorten, roll, trim, lean):
    """Shorten the hip-to-ankle line in the leg plane, in metres."""
    a, b = mm(L["thigh"]), mm(L["shin"])
    k0 = math.radians(L["neutral_pose_deg"]["knee"])
    length = math.hypot(a + b * math.cos(k0), b * math.sin(k0)) - shorten
    knee = math.acos((length**2 - a * a - b * b) / (2 * a * b))
    hip = trim - math.atan2(b * math.sin(knee), a + b * math.cos(knee))
    return [0, roll, hip, knee, -hip - knee - lean]


def reference(t):
    """Leg targets in radians and outward ear offsets in degrees, left first."""
    times = [t - START - i * BEAT for i in range(len(STEPS))]
    ready = rise((t - 0.08) / 0.52) - rise((t - FINISH + 0.16) / 0.40)
    bob = pulse((t - FINISH - 0.12) / 0.48) + 0.8 * pulse((t - FINISH - 0.60) / 0.44)
    # Lead the knee lift to load the opposite foot. Reverse the spread on each close.
    sway = 0.18 * sum(s * pulse((u + 0.15) / 0.47) for s, u in zip(STEPS, times))
    spread = 0.036 * sum(
        (-1) ** i * rise((u - 0.16) / 0.20) for i, u in enumerate(times)
    )
    q, ears = [], []
    for side in (1, -1):
        tap = sum(pulse(u / TAP) for s, u in zip(STEPS, times) if side == s)
        dip = 0.007 * ready + 0.013 * tap + 0.018 * bob
        q.extend(leg_ik(dip, sway + side * spread, 0.09 * tap, 0.02 * ready))
        flick = sum(pulse((u - 0.06) / 0.54) for s, u in zip(STEPS, times) if side == s)
        ears.append(-5 * ready + 24 * flick + 17 * bob)
    return np.array(q), np.array(ears)


def probe(actions, count):
    """Replay the same open-loop targets with the environment's full randomization."""
    falls, drift = [], []
    for seed in range(count):
        env = BunnyEnv(task="stand", seed=seed, dr_scale=1.0)
        env.reset()
        for action in actions:
            _, _, done, _ = env.step(action, auto_cmd=False)
            if done:
                falls.append(seed)
                break
        else:
            drift.append(np.linalg.norm(env.d.qpos[:2]))
    print(f"Full DR: {len(falls)}/{count} falls, seeds {falls}")
    if drift:
        print(f"Median final drift without falls: {1000 * np.median(drift):.1f} mm")
    if falls:
        raise RuntimeError("Fall during randomized replay")


def simulate(trials=0):
    env = BunnyEnv(task="stand", randomize=False)
    env.reset()
    m, d = env.m, env.d
    dt = m.opt.timestep * DECIM
    times = np.arange(round(DURATION / dt)) * dt
    targets, ears = map(np.array, zip(*(reference(t) for t in times)))
    actions = (targets - env.q0) / ACTION_SCALE
    bounds = m.jnt_range[m.actuator_trnid[:, 0]]
    lo, hi = CFG["ears"]["range_deg"]
    if not (np.max(abs(actions)) <= 1 and np.all((ears >= lo) & (ears <= hi))):
        raise ValueError("Action or ear target outside range")
    if not np.allclose(targets[[0, -1]], env.q0, atol=1e-5):
        raise ValueError("Dance must start and finish in stand")
    poses, clearances, feet_y = [], [], []
    peak = speed = tilt = 0.0
    for t, action in zip(times, actions):
        poses.append(d.qpos.copy())
        _, _, done, info = env.step(action, auto_cmd=False)
        if done:
            raise RuntimeError(f"Dance stopped at {t + dt:.2f} s")
        mujoco.mj_forward(m, d)
        # Lowest corner of each sole box, including pitch and roll.
        feet = env.feet
        extent = (abs(d.geom_xmat[feet, 6:]) * m.geom_size[feet]).sum(axis=1)
        clearances.append(d.geom_xpos[feet, 2] - extent)
        feet_y.append(d.site_xpos[env.foot_sites, 1].mean())
        tilt = max(tilt, math.degrees(math.acos(np.clip(d.xmat[env.torso, 8], -1, 1))))
        speed = max(speed, abs(d.qvel[6:]).max())
        peak = max(peak, info["torque_peak"])
    poses = np.array(poses)
    clearances = np.array(clearances)
    angles = np.vstack([targets, poses[:, 7:], d.qpos[7:]])
    rate = np.max(abs(np.diff(targets, axis=0))) / dt
    drift = np.linalg.norm(d.qpos[:2])
    mid = feet_y[round((START + 2 * BEAT) / dt) - 1]
    lifts = []
    for i, side in enumerate(STEPS):
        u = times - (START + i * BEAT)
        lifts.append(clearances[(u >= 0) & (u < TAP), int(side < 0)].max())
    print(
        f"{DURATION:.2f} s at {1 / dt:g} Hz | tilt {tilt:.2f} deg | torque {peak:.2f} Nm"
    )
    print(f"Peak target / measured speed {rate:.2f} / {speed:.2f} rad/s")
    print(
        f"Foot midpoint at reversal {mid * 1000:.1f} mm left | final pelvis drift {drift * 1000:.1f} mm"
    )
    print("Sole lift per beat (mm):", np.round(np.array(lifts) * 1000, 1))
    ok = (
        np.all((angles >= bounds[:, 0]) & (angles <= bounds[:, 1]))
        and max(rate, speed) < SV["max_speed_rad_s"]
        and peak < SV["stall_torque_nm"]
        and tilt < 10
        and drift < 0.010
        and mid > 0.015
        and min(lifts) > 0.003
        and all(env._foot_contacts())
        and np.linalg.norm(d.qvel[:3]) < 0.01
    )
    if not ok:
        raise RuntimeError("Dance outside nominal motion limits")
    if trials:
        probe(actions, trials)
    OUT.mkdir(exist_ok=True, parents=True)
    names = [m.actuator(i).name + "_rad" for i in range(m.nu)]
    np.savetxt(
        OUT / "targets.csv",
        np.column_stack((times, targets, ears)),
        fmt="%.7f",
        header="time_s," + ",".join(names) + ",l_ear_out_deg,r_ear_out_deg",
        delimiter=",",
        comments="",
    )
    print("RESULT: PASS")
    return poses, ears, dt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--trials",
        type=int,
        default=0,
        help="Extra randomized replays starting at seed 0",
    )
    parser.add_argument(
        "--video", action="store_true", help="Render with the CAD assembly and ffmpeg"
    )
    args = parser.parse_args()
    poses, ears, dt = simulate(args.trials)
    if args.video:
        from render_crab import render

        render(poses, ears, dt, OUT / "crab_dance.mp4")
