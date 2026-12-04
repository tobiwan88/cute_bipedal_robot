#!/usr/bin/env python3
"""Hand-calculation checks of the SolidCraft parts that the geometry checks in sc_build.py do not cover.

Rows OK | WARN | FAIL, last line `part_checks: OK|FAILED`. Standard library only.
  link spine torsion: closed thin-walled box (Bredt-Batho), J = 4 A_m^2 t / p_m, twist = T L / (G J),
                      tau = T / (2 A_m t); A_m, p_m on the wall mid-line. Load: servo stall torque (config).
  P01c cap bending:   simply supported between its two screws, M = F L / 4, section = the two ribs
                      (cap_rib width x (cap_thickness + rib height)), plate between them ignored. F = 100 N static
                      (DFM B9: 25 N per M2 screw in single support) and 400 N (4 g, assumed fall factor).
Material values are the DFM round assumptions (docs/research/2026-12-03-dfm.md): ASA E = 1.8 GPa, nu = 0.35,
shear allowable 15 MPa (half the 30 MPa in-layer allowable). UNVERIFIED until checked against a TDS or coupon.
Usage: python3 tools/cad/part_checks.py [--selftest]
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
E_MPA, NU, TAU_ALLOW = 1800.0, 0.35, 15.0
SIGMA_IN_LAYER = 30.0     # MPa, in-layer allowable (DFM assumption)
CAP_LOADS_N = {"static 1 g": 100.0, "fall 4 g": 400.0}
TWIST_WARN_DEG = 0.5      # per spine at stall; the open C of v1.3 twisted 6.1 deg (DFM B6)


def bredt(b, h, t):
    """closed rectangular tube, outer b x h, wall t -> (J mm4, A_m mm2)"""
    bm, hm = b - t, h - t
    am = bm * hm
    return 4 * am * am * t / (2 * (bm + hm)), am


def selftest():
    # known answer: DFM B6, 31.8 x 38 box with 2.5 mm walls -> J = 83,481 mm4 (docs/research/2026-12-03-dfm.md)
    j, _ = bredt(31.8, 38.0, 2.5)
    assert abs(j - 83481) / 83481 < 0.01, j
    print("part_checks selftest: OK")


def main(argv):
    if "--selftest" in argv:
        return selftest()
    c = json.loads((ROOT / "config/pebble_walker_v13.json").read_text())
    sv, lk, pr = c["servo_sts3215"], c["link"], c["print"]
    g = E_MPA / (2 * (1 + NU))
    t_nmm = sv["stall_torque_nm"] * 1000
    j, am = bredt(lk["spine_depth_x"], lk["spine_width_y"], lk["spine_wall"])
    # spine length between the cradle top and the clevis bridge, as in track-a-cad/solidcraft/_link.json
    z_hi = sv["body"][0] - sv["axis_from_shaft_end"] + pr["clearance"]
    sweep = math.hypot(sv["axis_from_shaft_end"], sv["body"][1] / 2)
    failed = False
    for name, length in (("P04_thigh", c["legs"]["thigh"]), ("P05_shin", c["legs"]["shin"])):
        ls = (length - sweep - lk["clevis_bridge_gap"] - pr["wall"]) - (z_hi + lk["cradle_above"])
        twist = math.degrees(t_nmm * ls / (g * j))
        tau = t_nmm / (2 * am * lk["spine_wall"])
        st = "OK" if twist <= TWIST_WARN_DEG and tau <= TAU_ALLOW else ("FAIL" if tau > TAU_ALLOW else "WARN")
        failed |= st == "FAIL"
        print(f"{st:7s} {name} spine torsion at stall   J {j:,.0f} mm4, L {ls:.1f} mm, twist {twist:.2f} deg, "
              f"tau {tau:.2f} MPa (allow {TAU_ALLOW}, margin {TAU_ALLOW / tau:.1f})")
    pv = c["pelvis"]
    hw = sv["body"][1] / 2 + pr["clearance"]
    xa = -(sv["body"][0] - sv["axis_from_shaft_end"]) - pr["clearance"]
    xb = sv["axis_from_shaft_end"] + pr["clearance"]
    span = (xb + pv["yaw_wall"] + pv["cap_boss"][0] / 2 - 1) - (xa - pv["yaw_wall"] - pv["cap_boss"][0] / 2 + 1)
    rw, rh = pv["cap_rib"]
    h = pv["cap_thickness"] + rh
    z = 2 * rw * h * h / 6
    for case, f in CAP_LOADS_N.items():
        sig = f * span / 4 / z
        st = "OK" if sig <= SIGMA_IN_LAYER else ("WARN" if "fall" in case else "FAIL")
        failed |= st == "FAIL"
        print(f"{st:7s} P01c cap bending {case:10s} F {f:.0f} N, span {span:.1f} mm, Z {z:.0f} mm3, sigma {sig:.1f} MPa "
              f"(allow {SIGMA_IN_LAYER}, margin {SIGMA_IN_LAYER / sig:.2f})")
    print("part_checks:", "FAILED" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
