#!/usr/bin/env python3
"""STL gate for the SolidCraft parts: every track-a-cad/out/<part>.stl of a recipe must be watertight, a single body,
and its mesh volume within 1 % of the SolidCraft volume (out/parts_summary.json).

Rows OK | KNOWN | FAIL, last line `stl_check: OK|FAILED`; KNOWN = a defect owned by an open decision inside its band (see KNOWN).
Needs trimesh (repo .venv); prints SKIP without it.
Usage: .venv/bin/python tools/cad/stl_check.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "track-a-cad/out"

# An open decision may own a mesh defect as a BAND, not an exact value: the defect may stay as small as it is (or shrink) and
# the gate stays green with a KNOWN row; it fails only when the part gets clearly worse. A fixed part prints a note, never a FAIL.
KNOWN = {
    "P08_shell": {"decision": "O62", "max_bodies": 10, "max_dv_pct": 0.1,
                  "why": "SolidCraft tessellation leaves a few non-manifold edges / zero-area triangles at the crown cap and the arm "
                         "pads (B-rep closed); check in the slicer before the print"},
}


def main():
    try:
        import trimesh
    except ImportError:
        print("SKIP stl_check (no trimesh; uv pip install --python .venv/bin/python -r requirements.txt)")
        return 0
    summ = json.loads((OUT / "parts_summary.json").read_text())
    failed = False
    for rp in sorted((ROOT / "track-a-cad/solidcraft").glob("*.json")):
        if rp.name.startswith("_"):
            continue
        part = json.loads(rp.read_text())["part"]
        stl = OUT / f"{part}.stl"
        if not stl.exists():
            print(f"FAIL    {part:22s} no STL")
            failed = True
            continue
        m = trimesh.load(stl, force="mesh")
        bodies = len(m.split(only_watertight=False, repair=False))   # no hole filling (needs networkx; a count only)
        v_sc = summ.get(part, {}).get("volume_mm3")
        dv = abs(m.volume / v_sc - 1) * 100 if v_sc else float("nan")
        ok = m.is_watertight and bodies == 1 and dv <= 1.0
        known = KNOWN.get(part)
        tag, note = ("OK" if ok else "FAIL"), ""
        if known and ok:
            note = f"  (note: {known['decision']} no longer needed here, remove the KNOWN entry)"
        elif known and bodies <= known["max_bodies"] and dv <= known["max_dv_pct"]:
            tag, ok = "KNOWN", True
            note = f"  {known['decision']}: within band (bodies <= {known['max_bodies']}, volume <= {known['max_dv_pct']} %); {known['why']}"
        failed |= not ok
        print(f"{tag:7s} {part:22s} watertight {m.is_watertight}, bodies {bodies}, "
              f"mesh {m.volume / 1000:.2f} cm3 vs SolidCraft {v_sc / 1000 if v_sc else float('nan'):.2f} cm3 ({dv:.2f} %){note}")
    print("stl_check:", "FAILED" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
