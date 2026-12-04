#!/usr/bin/env python3
"""Battery candidates vs the pelvis bay, mass budget, stall current and runtime.

Reads config/pebble_walker_v13.json (pelvis.battery_bay, deck.height_above_pelvis, mass_items_g),
config/requirements_v13.json (mass_g.total + model_tolerance) and config/battery_candidates.json (packs + load).

Per pack, one row each:
  fit      footprint l x w inside the bay (pack may lie on its side: w and h swap), height under the deck
  mass     robot total with this pack instead of the listed battery, vs requirement total + tolerance
  stall    10 x stall current vs pack C x Ah (continuous rating; WARN below 1.5x)
  runtime  minutes at each average battery current: usable_fraction x Ah / I x 60
Runtime inputs are estimates until a bench log exists; the rows say so.
Rows: OK | WARN (this candidate is rejected on that check; candidates are options, so WARN never fails the script).
A missing config key raises an error. Last line: battery_check: OK. Exit 1 on FAIL (none emitted today).
Usage: python3 -I tools/calc/battery_check.py [--selftest]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mass_budget import derive  # noqa: E402

STRAP_CLEARANCE_MM = 3.0  # strap + foam above the pack under the deck underside (assumption)


def fits(pack, bay):
    """True if the footprint fits the bay lying flat or on its side."""
    for w, h in ((pack["w"], pack["h"]), (pack["h"], pack["w"])):
        if pack["l"] <= bay[0] and w <= bay[1]:
            return True, w, h
    return False, pack["w"], pack["h"]


def runtime_min(mah, usable, i_a):
    return usable * mah / 1000.0 / i_a * 60.0


def main():
    cfg = json.loads((ROOT / "config/pebble_walker_v13.json").read_text())
    req = json.loads((ROOT / "config/requirements_v13.json").read_text())
    cand = json.loads((ROOT / "config/battery_candidates.json").read_text())
    load, packs = cand["load"], cand["packs"]
    bay = cfg["pelvis"]["battery_bay"]
    h_max = cfg["deck"]["height_above_pelvis"] - STRAP_CLEARANCE_MM
    items = cfg["mass_items_g"]["items"]
    base_total = derive(items)["total"]
    listed = next(i for i in items if i["item"].startswith("3S 2200"))
    limit = req["mass_g"]["total"] + req["mass_g"]["model_tolerance"]
    stall_total = load["servo_count"] * load["servo_stall_a"] + load["logic_a_at_12v"]
    print(f"INFO    bay {bay[0]} x {bay[1]} mm, height under deck {h_max} mm; listed battery {listed['each_g']} g;"
          f" robot {base_total} g; limit {limit} g; stall {stall_total:.1f} A (10 x {load['servo_stall_a']} + logic)")
    fails = 0  # a rejected candidate is a WARN row, not a failed check
    for p in packs:
        ok, w, h = fits(p, bay)
        row = "OK" if ok and h <= h_max else "WARN"
        fails += row == "FAIL"
        print(f"{row:7s} {p['id']:22s} fit     {p['l']} x {p['w']} x {p['h']} vs bay {bay[0]} x {bay[1]}"
              f"{'' if ok else '  too long/wide'} ({'flat' if (w, h) == (p['w'], p['h']) else 'on side'})")
        total = base_total - listed["qty"] * listed["each_g"] + p["mass_g"]
        row = "OK" if total <= limit else "WARN"
        fails += row == "FAIL"
        print(f"{row:7s} {p['id']:22s} mass    {p['mass_g']:.0f} g -> robot {total:.1f} g ({total - base_total:+.1f} g)")
        cont = p["c"] * p["mah"] / 1000.0
        ratio = cont / stall_total
        row = "OK" if ratio >= 1.5 else "WARN"
        fails += row == "FAIL"
        print(f"{row:7s} {p['id']:22s} stall   {p['c']}C x {p['mah']/1000:.1f} Ah = {cont:.0f} A vs {stall_total:.1f} A ({ratio:.2f}x)")
        rt = "  ".join(f"{i:g} A {runtime_min(p['mah'], load['usable_fraction'], i):.0f} min" for i in load["avg_a_scenarios"])
        print(f"INFO    {p['id']:22s} runtime {rt}  (estimate inputs)")
    print("battery_check: " + ("FAILED" if fails else "OK"))
    return 1 if fails else 0


def selftest():
    assert fits({"l": 105, "w": 34, "h": 25}, [108, 36])[0]
    assert not fits({"l": 109, "w": 35, "h": 25}, [108, 36])[0]
    assert fits({"l": 107, "w": 24, "h": 34}, [108, 36])[0]
    assert abs(runtime_min(2200, 0.8, 4.0) - 26.4) < 1e-9  # 0.8 x 2.2 Ah / 4 A = 0.44 h
    print("battery_check selftest: OK")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    sys.exit(main())
