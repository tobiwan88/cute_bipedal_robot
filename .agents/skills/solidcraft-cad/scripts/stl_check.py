#!/usr/bin/env python3
"""STL check: each <cad_dir>/out/<part>.stl is watertight, one body, mesh volume within 1 % of SolidCraft (parts_summary.json).
Rows OK | WARN | FAIL; WARN = a known mesh defect within its threshold (WARN_MESH). Needs trimesh (.venv).
Usage: python3 stl_check.py (needs trimesh)"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sc_params  # noqa: E402

OUT, RECIPES = sc_params.OUT, sc_params.RECIPES

# known tessellation defects: WARN while within the thresholds, FAIL above
WARN_MESH = {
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
    for rp in sorted(RECIPES.glob("*.json")):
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
        known = WARN_MESH.get(part)
        tag, note = ("OK" if ok else "FAIL"), ""
        if not ok and known and bodies <= known["max_bodies"] and dv <= known["max_dv_pct"]:
            tag, ok = "WARN", True
            note = f"  {known['decision']}: bodies <= {known['max_bodies']}, volume <= {known['max_dv_pct']} %; {known['why']}"
        failed |= not ok
        print(f"{tag:7s} {part:22s} watertight {m.is_watertight}, bodies {bodies}, "
              f"mesh {m.volume / 1000:.2f} cm3 vs SolidCraft {v_sc / 1000 if v_sc else float('nan'):.2f} cm3 ({dv:.2f} %){note}")
    print("stl_check:", "FAILED" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
