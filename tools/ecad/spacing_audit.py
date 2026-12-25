"""Spacing audit over tools/cad/board_data.py parts(): courtyard gaps, board edge, hole keepouts.

python3 tools/ecad/spacing_audit.py
"""

import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cad"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "parts"))
import board_data
import bom

WIDTH, HEIGHT = 70, 96
# https://jlcpcb.com/help/article/minimum-spacing-for-smd-components
# Applicable package families on Rev 3. Courtyard boxes provide lower bounds
# when the footprint encloses the complete package, including its leads.
# Matrix order
# 0603/0805, 1206, SOT, SOP
MINIMUM = (
    (0.18, 0.25, 0.20, 0.40),
    (0.25, 0.35, 0.20, 0.40),
    (0.20, 0.20, 0.40, 0.40),
    (0.40, 0.40, 0.40, 0.50),
)


def family(name):
    if re.match(r"(?:R|C|LED|Fuse)_(?:0603|0805)_", name):
        return 0
    if re.match(r"(?:R|C|Fuse)_1206_", name):
        return 1
    if name.startswith("SOT-"):
        return 2
    if name.startswith(("MSOP-", "TSSOP-", "SOIC-")):
        return 3
    return None


def gap(a, b):
    dx = max(a.x0 - b.x1, b.x0 - a.x1, 0)
    dy = max(a.y0 - b.y1, b.y0 - a.y1, 0)
    return (dx * dx + dy * dy) ** 0.5


def main():
    parts = board_data.parts()
    blocked = False
    boxes = {k: p.courtyard for k, p in parts.items() if p.courtyard}
    holes = {k: boxes.pop(k) for k in [f"H{i}" for i in range(1, 5)] if k in boxes}

    if len(holes) != 4 or not boxes:
        raise ValueError("Incomplete board or mounting hole geometry")
    pairs = sorted(
        (gap(a, b), k, o) for k, a in boxes.items() for o, b in boxes.items() if k < o
    )
    fitted = {
        ref
        for row in bom.jlc_rows(bom.Bom.load())
        for ref in row["Designator"].split(", ")
    }
    footprints = {
        re.findall(r'"Reference" "([^"]*)"', block)[0]: block.split('"')[1].split(":")[
            -1
        ]
        for block in board_data.PCB.read_text().split(board_data.SPLIT)[1:]
    }
    missing = fitted - boxes.keys()
    if missing:
        raise ValueError(f"Missing courtyards: {sorted(missing)}")
    groups = {r: family(footprints[r]) for r in fitted}
    print(
        "Outside table (including THT):",
        sorted({footprints[r] for r, g in groups.items() if g is None}),
    )
    counts = Counter()
    margins = []
    for d, k, o in pairs:
        if d == 0:
            blocked = True
            print("Touching courtyards:", k, o)
        if k not in fitted or o not in fitted:
            counts["not both JLC-fitted"] += d < 1
            continue
        i, j = groups[k], groups[o]
        if i is None or j is None:
            if d < 1:
                print(f"Review {k} / {o}: {d:.3f} mm")
                counts["outside matrix"] += 1
            continue
        limit = MINIMUM[i][j]
        margins.append((d - limit, k, o, d, limit))
        counts["covered"] += d < 1
        if d < limit:
            blocked = True
            print(f"Measure leads: {k} / {o} below {limit} mm courtyard screen")
    print("Pairs below 1 mm:", dict(counts))
    if not margins:
        raise ValueError("No supported package pairs")
    margin, k, o, d, limit = min(margins)
    print(
        f"{len(margins)} covered pairs. Least margin {margin:.3f} mm: {k} / {o}, {d:.3f} vs {limit:.2f} mm"
    )

    print("== courtyard over board edge")
    for k, b in boxes.items():
        if b.x0 < 0 or b.y0 < 0 or b.x1 > WIDTH or b.y1 > HEIGHT:
            blocked = True
            print(f"  {k}: {b}")

    print("== courtyard over mounting-hole keepout (H1..H4 6.0 mm)")
    for k, b in boxes.items():
        for h, hb in holes.items():
            if b.overlaps(hb):
                blocked = True
                print(f"  {k} over {h}: gap {gap(b, hb):.2f} (0 = overlap)")

    print("== 10 closest pairs overall")
    for d, k, o in pairs[:10]:
        print(f"  {d:5.2f}  {k:12s} {o}")

    return 1 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
