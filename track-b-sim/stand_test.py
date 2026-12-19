#!/usr/bin/env python3
"""Standing / squat sanity test for bunny.xml.

  python stand_test.py            headless: prints a report, exits non-zero on failure
  python stand_test.py --view     opens the MuJoCo viewer (mjpython on macOS)

Phases: 2 s hold neutral -> 2 s squat to crouch (hip -30/knee 60/ankle -30) -> 2 s back -> 2 s hold.
Checks: torso stays up and level, no joint torque saturates, reports peak torque per joint.
"""

import math
import sys
import time
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
XML = HERE / "bunny.xml"
JOINTS = ["hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle"]


def pose(hp, kp, ap):
    q = []
    for _ in "lr":
        q += [0.0, 0.0, math.radians(hp), math.radians(kp), math.radians(ap)]
    return np.array(q)


def target(t):
    stand, crouch = pose(-15, 30, -15), pose(-30, 60, -30)
    if t < 2:
        return stand
    if t < 4:
        a = 0.5 - 0.5 * math.cos(math.pi * (t - 2) / 2)
        return stand + a * (crouch - stand)
    if t < 6:
        a = 0.5 - 0.5 * math.cos(math.pi * (t - 4) / 2)
        return crouch + a * (stand - crouch)
    return stand


def main(view=False):
    m = mujoco.MjModel.from_xml_path(str(XML))
    d = mujoco.MjData(m)
    mujoco.mj_resetDataKeyframe(m, d, 0)
    total = sum(m.body_mass)
    names = [mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_ACTUATOR, i) for i in range(m.nu)]
    peak = np.zeros(m.nu)
    zs, tilts = [], []
    T = 8.0
    viewer = None
    if view:
        import importlib

        viewer = importlib.import_module("mujoco.viewer").launch_passive(m, d)
    while d.time < T:
        d.ctrl[:] = target(d.time)
        mujoco.mj_step(m, d)
        peak = np.maximum(peak, np.abs(d.actuator_force))
        zs.append(d.qpos[2])
        _, x, y, _ = d.qpos[3:7]
        up = 1 - 2 * (x * x + y * y)  # cos(tilt)
        tilts.append(math.degrees(math.acos(max(-1, min(1, up)))))
        if viewer:
            viewer.sync()
            time.sleep(m.opt.timestep)
    print(f"model mass           : {total * 1000:.0f} g")
    print(
        f"pelvis floor height  : start {zs[0] * 1000:.1f} mm, min {min(zs) * 1000:.1f} mm, end {zs[-1] * 1000:.1f} mm"
    )
    print(f"max torso tilt       : {max(tilts):.2f} deg")
    print("peak actuator torque (N·m, stall 2.94):")
    for n, p in zip(names, peak):
        print(f"  {n:12s} {p:5.2f}  {'#' * int(p / 2.94 * 40)}")
    ok = min(zs) > 0.18 and max(tilts) < 10 and peak.max() < 2.9
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main("--view" in sys.argv))
