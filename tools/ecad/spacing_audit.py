"""Spacing audit over tools/cad/board_data.py parts(): courtyard gaps, board edge, hole keepouts.

python3 tools/ecad/spacing_audit.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cad"))
import board_data

WIDTH, HEIGHT = 70, 96
LIMIT = 1.0  # mm courtyard gap below which pairs are listed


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
    close = [(d, k, o) for d, k, o in pairs if d < LIMIT]
    print(f"== courtyard gaps < {LIMIT} mm: {len(close)}")
    for d, k, o in close:
        print(f"  {d:5.2f}  {k:12s} {o}")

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

    if not close and not blocked:
        print("PASS: no pair under the limit")
    return 1 if close or blocked else 0


if __name__ == "__main__":
    sys.exit(main())
