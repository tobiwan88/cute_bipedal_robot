#!/usr/bin/env python3
"""STL gate for the SolidCraft parts: every track-a-cad/out/<part>.stl of a recipe must be watertight, a single body,
and its mesh volume within 1 % of the SolidCraft volume (out/parts_summary.json).

Rows OK | FAIL, last line `stl_check: OK|FAILED`. Needs trimesh (repo .venv); prints SKIP without it.
Usage: .venv/bin/python tools/cad/stl_check.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "track-a-cad/out"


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
        failed |= not ok
        print(f"{'OK' if ok else 'FAIL':7s} {part:22s} watertight {m.is_watertight}, bodies {bodies}, "
              f"mesh {m.volume / 1000:.2f} cm3 vs SolidCraft {v_sc / 1000 if v_sc else float('nan'):.2f} cm3 ({dv:.2f} %)")
    print("stl_check:", "FAILED" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
