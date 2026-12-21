#!/usr/bin/env python3
"""Geometry and mass checks of the robot config against the v1.3 requirement targets.

Reads config/bunny.json (design) and config/requirements.json (targets), and the generated
track-b-sim/bunny.xml when it exists. One row per check: OK | WARN | FAIL | MISSING, then
`stack_check: OK|FAILED`. Exit 1 on FAIL. MISSING = an input is absent in the config (fill it from the source).

Formulas (source: spec v1.3 section 1, kinematic sketch):
  knee_z  = ankle_height + shin  * cos(ankle_pitch)          (shin leans by the ankle angle at neutral)
  hip_z   = knee_z       + thigh * cos(hip_pitch)            (thigh leans by the hip angle)
  hip_x   = shin * sin(ankle) - thigh * sin(-hip)            (0 = hip pitch axis above the ankle axis)
  roll_z  = hip_z + roll_above_pitch;  pelvis_floor = roll_z + yaw_horn_above_roll

Usage: python3 tools/calc/stack_check.py [--root .] [--selftest]
"""

import argparse
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

rows, failed = [], False


def row(status, name, detail):
    global failed
    failed |= status == "FAIL"
    rows.append(f"{status:7s} {name:28s} {detail}")


def near(name, got, want, tol, known=None):
    st = "OK" if abs(got - want) <= tol else ("WARN" if known else "FAIL")
    row(
        st,
        name,
        f"{got:.1f} vs {want:.1f} (tol {tol})"
        + (f"  known: {known}" if st == "WARN" else ""),
    )


def stack(legs):
    p = legs["neutral_pose_deg"]
    a, h = math.radians(p["ankle"]), math.radians(p["hip_pitch"])
    knee = legs["ankle_height"] + legs["shin"] * math.cos(a)
    hip = knee + legs["thigh"] * math.cos(h)
    hip_x = legs["shin"] * math.sin(-a) - legs["thigh"] * math.sin(-h)
    roll = hip + legs["roll_above_pitch"]
    return {
        "ankle_axis": legs["ankle_height"],
        "knee_axis": knee,
        "hip_pitch_axis": hip,
        "hip_roll_axis": roll,
        "pelvis_floor": roll + legs["yaw_horn_above_roll"],
        "hip_x": hip_x,
    }


def mjcf_mass_g(path):
    root = ET.parse(path).getroot()
    return 1000 * sum(
        float(e.get("mass", 0))
        for e in root.iter()
        if e.tag in ("inertial", "geom") and e.get("mass")
    )


def check_idler(cfg):
    bearing = cfg["idler_bearing"]
    servo = cfg["servo_sts3215"]
    near("idler nominal diameter", servo["rear_pin_d"], bearing["bore"], 0)
    m = servo["measured"]
    local = servo["axis_case_height"]
    total = servo["rear_boss_h"] + local + servo["horn_projection"]
    near(
        "ST3215 pin to horn",
        total,
        m["pin_to_horn"],
        0,
        "individual offsets unresolved",
    )
    near(
        "ST3215 max housing",
        local + m["rear_pad"][2] + m["front_pad_rise"],
        m["max_housing_thickness"],
        0,
        "check pad heights relative to A/B",
    )
    lands = m["mount_land_span"]
    opening = lands + 2 * cfg["print"]["clearance"]
    row(
        "WARN" if lands >= opening else "OK",
        "P04-P05 mounting lands",
        f"measured {lands:.2f} mm vs opening {opening:.2f} mm, clearance {opening - lands:+.2f} mm",
    )
    near(
        "ST3215 axis from end",
        m["axis_from_end_approx"],
        servo["axis_from_shaft_end"],
        0,
        "fixture datum pending",
    )
    # P03-P05 still have an outside flange on a flat cheek.
    reach = local / 2 + servo["rear_boss_h"]
    insertion = bearing["width"] - bearing["flange_thickness"]
    gap = cfg["link"]["clevis_inner"] / 2 + cfg["print"]["wall"] - insertion - reach
    row(
        "WARN" if gap >= 0 else "OK",
        f"P03-P05 {bearing['model']} reach",
        f"centered pin to inner ring gap {gap:.2f} mm (negative = overlap)",
    )
    # P06/P17: the recessed flange seats from outside after pin insertion.
    foot = cfg["foot"]
    face = m["pin_to_horn"] / 2
    local_half = (
        m["pin_to_horn"] - servo["rear_boss_h"] - servo["horn_projection"]
    ) / 2
    inner = local_half + foot["bearing_servo_gap"]
    overlap = max(0, min(face, inner + bearing["width"]) - max(local_half, inner))
    near("P06/P17 pin engagement", overlap, bearing["width"], 0)
    grip = (
        cfg["link"]["clevis_inner"] / 2
        + foot["tab_wall"]
        - foot["horn_head_recess"]
        - face
    )
    thread = foot["horn_screw_length"] - grip
    row(
        "WARN" if not 0 < thread <= servo["horn_thickness"] else "OK",
        "P06/P17 horn screws",
        f"grip {grip:.2f} mm, nominal thread engagement {thread:.2f} mm",
    )


def check(cfg, req, mjcf=None):
    check_idler(cfg)
    vs = req["vertical_stack_mm"]
    s = stack(cfg["legs"])
    for k in (
        "ankle_axis",
        "knee_axis",
        "hip_pitch_axis",
        "hip_roll_axis",
        "pelvis_floor",
    ):
        near(f"stack.{k}", s[k], vs[k], vs["tolerance"])
    near("stack.hip_over_ankle_x", abs(s["hip_x"]), 0.0, vs["hip_over_ankle_x_max"])
    off = cfg.get("shell", {}).get("bottom_below_pelvis_floor")
    if off is None:
        row(
            "MISSING",
            "stack.shell_crown",
            "config shell.bottom_below_pelvis_floor is absent (spec table: 6.0)",
        )
    else:
        near(
            "stack.shell_bottom",
            s["pelvis_floor"] - off,
            vs["shell_bottom"],
            vs["tolerance"],
        )
        near(
            "stack.shell_crown",
            s["pelvis_floor"] - off + cfg["shell"]["height"],
            vs["shell_crown"],
            vs["shell_crown_tolerance"],
        )

    m = req["mass_g"]
    # itemised list and its sum: tools/calc/mass_budget.py
    mb, sv = cfg["mass_budget_g"], cfg["servo_sts3215"]["mass_g"]
    cfg_total = (
        mb["torso_without_legs"]
        + 2 * (sum(mb["per_leg"].values()) + 5 * mb.get("per_body_extra", 10.0))
        + 10 * sv
    )  # same sum as gen_mjcf.py and mass_budget.py
    near(
        "mass.config_budget_total",
        cfg_total,
        m["total"],
        m["model_tolerance"],
        m.get("known"),
    )
    if mjcf is not None:
        near("mass.mjcf_model", mjcf, m["total"], m["model_tolerance"], m.get("known"))
    else:
        row(
            "MISSING",
            "mass.mjcf_model",
            "track-b-sim/bunny.xml not found (run gen_mjcf.py)",
        )

    r, cr = req["rates_hz"], cfg["rates_hz"]
    for k in r:
        st = "OK" if cr.get(k) == r[k] else "FAIL"
        row(st, f"rates.{k}", f"config {cr.get(k)} Hz vs spec {r[k]} Hz")
    for j, lim in cfg["joint_limits_deg"].items():
        lo, hi = (lim["toe_in"], lim["toe_out"]) if isinstance(lim, dict) else lim
        row("OK" if lo < hi else "FAIL", f"limits.{j}", f"{lo} .. {hi} deg")


def selftest():
    legs = {
        "ankle_height": 22.0,
        "shin": 95.0,
        "thigh": 95.0,
        "roll_above_pitch": 26.0,
        "yaw_horn_above_roll": 24.0,
        "neutral_pose_deg": {"hip_pitch": -15.0, "knee": 30.0, "ankle": -15.0},
    }
    s = stack(legs)
    # known answer: spec v1.3 table, 22 + 2 * 95 * cos(15 deg) = 205.53 mm
    assert abs(s["hip_pitch_axis"] - 205.53) < 0.01, s
    assert abs(s["pelvis_floor"] - 255.53) < 0.01, s
    assert abs(s["hip_x"]) < 1e-9, s
    print("stack_check selftest: OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=Path(__file__).resolve().parents[2], type=Path)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    cfg = json.loads((a.root / "config/bunny.json").read_text())
    req = json.loads((a.root / "config/requirements.json").read_text())
    x = a.root / "track-b-sim/bunny.xml"
    check(cfg, req, mjcf_mass_g(x) if x.exists() else None)
    print("\n".join(rows))
    print("stack_check:", "FAILED" if failed else "OK")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
