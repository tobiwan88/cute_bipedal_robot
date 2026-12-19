#!/usr/bin/env python3
"""Mass budget from the itemised list in config (mass_items_g) -> derived values used by gen_mjcf.py.

Derived (config mass_budget_g):
  torso_without_legs  = sum of group 'torso'      (hip-yaw servos are added by gen_mjcf.py as 2 x servo mass)
  per_leg.<key>       = sum of group 'leg' items mapped to that key
  per_body_extra      = sum of group 'leg' items mapped to per_body_extra / 5 bodies per leg
Total = torso + 2 x (sum per_leg + 5 x per_body_extra) + n_servo x servo mass.

Rows: OK | WARN | FAIL. FAIL when the stored derived values differ from the list by more than 0.5 g
(run with --write to update them) or the total exceeds requirements mass_g.total + model_tolerance.
Usage: python3 tools/calc/mass_budget.py [--write] [--selftest]
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "config/bunny.json"
REQ = ROOT / "config/requirements.json"
BODIES_PER_LEG = 5  # hip yaw, hip roll, thigh, shin, foot bodies in gen_mjcf.py


def derive(items):
    torso, legs, extra, servo_n, servo_g = 0.0, {}, 0.0, 0, 0.0
    for it in items:
        m = it["qty"] * it["each_g"]
        if it["group"] == "servo":
            servo_n, servo_g = it["qty"], it["each_g"]
        elif it["group"] == "torso":
            torso += m
        elif it.get("maps_to") == "per_body_extra":
            extra += m
        else:
            legs[it["maps_to"]] = legs.get(it["maps_to"], 0.0) + m
    total = torso + 2 * (sum(legs.values()) + extra) + servo_n * servo_g
    return {
        "torso_without_legs": round(torso, 1),
        "per_leg": {k: round(v, 1) for k, v in legs.items()},
        "per_body_extra": round(extra / BODIES_PER_LEG, 2),
        "servo_n": servo_n,
        "servo_g": servo_g,
        "total": round(total, 1),
    }


def write(d):
    """Update only the derived numbers in place, keeping the file's compact formatting."""
    s = CFG.read_text()
    blk_start = s.index('"mass_budget_g"')
    blk_end = s.index("\n  }", blk_start)
    blk = s[blk_start:blk_end]
    blk = re.sub(
        r'("torso_without_legs":\s*)[0-9.]+', rf"\g<1>{d['torso_without_legs']}", blk
    )
    for k, v in d["per_leg"].items():
        blk = re.sub(rf'("{k}":\s*)[0-9.]+', rf"\g<1>{v}", blk)
    if '"per_body_extra"' in blk:
        blk = re.sub(
            r'("per_body_extra":\s*)[0-9.]+', rf"\g<1>{d['per_body_extra']}", blk
        )
    else:
        blk = blk.replace(
            '"torso_without_legs"',
            f'"per_body_extra": {d["per_body_extra"]},\n    "torso_without_legs"',
            1,
        )
    s = s[:blk_start] + blk + s[blk_end:]
    json.loads(s)
    CFG.write_text(s)


def selftest():
    items = [
        {"group": "servo", "qty": 10, "each_g": 55},
        {"group": "torso", "qty": 2, "each_g": 10},
        {"group": "leg", "qty": 1, "each_g": 30, "maps_to": "foot_P06"},
        {"group": "leg", "qty": 1, "each_g": 5, "maps_to": "per_body_extra"},
    ]
    d = derive(items)
    # known answer: 20 + 2 * (30 + 5) + 550 = 640 g
    assert d["total"] == 640 and d["per_body_extra"] == 1.0, d
    print("mass_budget selftest: OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    cfg, req = json.loads(CFG.read_text()), json.loads(REQ.read_text())
    items = cfg["mass_items_g"]["items"]
    d = derive(items)
    if a.write:
        write(d)
        cfg = json.loads(CFG.read_text())
    print(f"{'item':48s} {'grp':6s} {'qty':>3s} {'each':>7s} {'sum':>7s}  source")
    for it in items:
        print(
            f"{it['item'][:48]:48s} {it['group']:6s} {it['qty']:3d} {it['each_g']:7.1f} {it['qty'] * it['each_g']:7.1f}  {it['source']}"
        )
    est = sum(
        i["qty"] * i["each_g"] * (2 if i["group"] == "leg" else 1)
        for i in items
        if i["source"].startswith("estimate")
    )
    print(
        f"\ntotal {d['total']:.1f} g; of which estimate-sourced {est:.1f} g ({100 * est / d['total']:.0f} %)"
    )
    failed = False
    mb = cfg["mass_budget_g"]
    stored = {
        "torso_without_legs": mb["torso_without_legs"],
        "per_body_extra": mb.get("per_body_extra"),
        **mb["per_leg"],
    }
    want = {
        "torso_without_legs": d["torso_without_legs"],
        "per_body_extra": d["per_body_extra"],
        **d["per_leg"],
    }
    for k, v in want.items():
        ok = stored.get(k) is not None and abs(stored[k] - v) <= 0.5
        failed |= not ok
        print(
            f"{'OK' if ok else 'FAIL':7s} derived.{k:24s} list {v} vs config {stored.get(k)}"
            + ("" if ok else "  (run --write)")
        )
    if abs(cfg["servo_sts3215"]["mass_g"] - d["servo_g"]) > 0.5:
        failed = True
        print(
            f"FAIL    servo mass list {d['servo_g']} vs servo_sts3215.mass_g {cfg['servo_sts3215']['mass_g']}"
        )
    m = req["mass_g"]
    lim = m["total"] + m["model_tolerance"]
    st = "OK" if d["total"] <= m["total"] else ("WARN" if d["total"] <= lim else "FAIL")
    failed |= st == "FAIL"
    print(
        f"{st:7s} total vs requirement      {d['total']} g vs {m['total']} g (+{m['model_tolerance']} tolerance)"
    )
    print("mass_budget:", "FAILED" if failed else "OK")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
