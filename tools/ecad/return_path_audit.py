"""Measure ground return under every routed track on the filled copper (run with the Python inside KiCad 10).

python3 tools/ecad/return_path_audit.py [board.kicad_pcb] [--nets] [--check]

L1 refers to In1, L4 to In2, In2 to In1. A sample counts as referenced when solid GND lies under the trace centre and
both edges. Antipads of the vias or pads the track itself ends on are reported apart, as "launch". --check fails when a signal or
3V3 crosses a gap outside its launches, a layer change has no GND via within reach, or a GND plane is in pieces.
"""

import argparse
import math
import sys
from collections import defaultdict
from pathlib import Path

import pcbnew
from pcbnew import B_Cu, F_Cu, In1_Cu, In2_Cu

ROOT = Path(__file__).resolve().parents[2]
PCB = ROOT / "track-c-hw-fw/mainboard/kicad/bunny_mainboard.kicad_pcb"
REFERENCE = {F_Cu: In1_Cu, B_Cu: In2_Cu, In2_Cu: In1_Cu}
NAMES = {F_Cu: "L1", In1_Cu: "L2", In2_Cu: "L3", B_Cu: "L4"}
STEP = 0.1  # mm between samples
LAUNCH = 0.35  # mm around the copper of the via or pin a track ends on: plane clearance plus half a trace
REACH = 2.0  # mm from a signal via to the nearest GND via or plated GND pin
POWER = {
    "/VBAT_SRV_IN", "/VBAT_SHUNT_LO", "/VSERVO", "/VBAT_LOGIC", "/VBAT_TAP", "/VBAT_PTC", "/V5_BUCK", "/V5_SYS", "/V5_EXT",
    "/V_EAR", "/ESP_3V3", "Net-(D_REV-A)",
}  # fmt: skip


def mm(v):
    return (pcbnew.ToMM(v.x), pcbnew.ToMM(v.y))


def kind(net):
    if net == "/3V3_BRD":
        return "3v3"
    return "power" if net in POWER or "-SW)" in net or "BOOT" in net else "signal"


class Fill:
    """Filled copper of one zone with its edges indexed by row, for fast point tests."""

    ROW = 0.2

    def __init__(self, poly):
        self.rows = defaultdict(list)
        for i in range(poly.OutlineCount()):
            for line in [
                poly.Outline(i),
                *(poly.Hole(i, h) for h in range(poly.HoleCount(i))),
            ]:
                points = [mm(line.CPoint(k)) for k in range(line.PointCount())]
                for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
                    if ay != by:
                        for row in range(
                            int(min(ay, by) / self.ROW), int(max(ay, by) / self.ROW) + 1
                        ):
                            self.rows[row].append((ax, ay, bx, by))

    def contains(self, x, y):
        inside = False
        for ax, ay, bx, by in self.rows.get(int(y / self.ROW), ()):
            if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
                inside = not inside
        return inside


class Audit:
    def __init__(self, path):
        self.board = b = pcbnew.LoadBoard(str(path))
        self.fill = {
            layer: [
                (z.GetNetname(), z.GetFilledPolysList(layer))
                for z in b.Zones()
                if z.IsOnLayer(layer) and not z.GetIsRuleArea()
            ]
            for layer in NAMES
        }
        self.ground_fill = {
            layer: [Fill(poly) for net, poly in self.fill[layer] if net == "GND"]
            for layer in (In1_Cu, In2_Cu)
        }
        self.vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
        self.tracks = [
            t
            for t in b.GetTracks()
            if t.GetClass() == "PCB_TRACK" and t.GetNetname() != "GND"
        ]
        holes = [p for p in b.GetPads() if p.HasHole()]
        self.ground = [
            mm(i.GetPosition()) for i in [*self.vias, *holes] if i.GetNetname() == "GND"
        ]
        self.drops = defaultdict(list)
        for i in [*self.vias, *holes]:
            self.drops[i.GetNetname()].append(
                (mm(i.GetPosition()), i.GetEffectiveShape(F_Cu))
            )

    def on(self, layer, x, y):
        return any(fill.contains(x, y) for fill in self.ground_fill[layer])

    def samples(self, t):
        a, b = mm(t.GetStart()), mm(t.GetEnd())
        length = math.dist(a, b)
        if not length:
            return
        n = max(1, math.ceil(length / STEP))
        half = pcbnew.ToMM(t.GetWidth()) / 2
        nx, ny = (a[1] - b[1]) / length * half, (b[0] - a[0]) / length * half
        for i in range(n):
            f = (i + 0.5) / n
            x, y = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
            yield length / n, x, y, nx, ny

    def run(self):
        nets = defaultdict(lambda: defaultdict(float))
        gaps = []
        for t in self.tracks:
            net, layer = t.GetNetname(), t.GetLayer()
            row = nets[net]
            for d, x, y, nx, ny in self.samples(t):
                row[NAMES[layer]] += d
                ref = REFERENCE.get(layer)
                if ref and all(
                    self.on(ref, x + k * nx, y + k * ny) for k in (-1, 0, 1)
                ):
                    continue
                spot = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
                if any(
                    shape.Collide(spot, pcbnew.FromMM(LAUNCH))
                    for _, shape in self.drops[net]
                ):
                    row["launch"] += d
                else:
                    row["gap"] += d
                    row["gap" + NAMES[layer]] += d
                    gaps.append((net, NAMES[layer], x - 100, y - 100))
        hops = []
        ends = defaultdict(list)
        for t in self.tracks:
            ends[t.GetNetname()] += [
                (t.GetStart(), t.GetLayer()),
                (t.GetEnd(), t.GetLayer()),
            ]
        for net, spots in self.drops.items():
            for spot, shape in spots if net not in ("GND", "") else ():
                if len({layer for p, layer in ends[net] if shape.Collide(p, 0)}) > 1:
                    near = min(math.dist(spot, g) for g in self.ground)
                    hops.append((net, near, *(c - 100 for c in spot)))
        return nets, gaps, hops

    def plane(self, layer):
        polys = [p for n, p in self.fill[layer] if n == "GND"]
        areas = sorted(
            (
                p.Outline(i).Area()
                - sum(p.Hole(i, h).Area() for h in range(p.HoleCount(i)))
                for p in polys
                for i in range(p.OutlineCount())
            ),
            reverse=True,
        )
        return [a / 1e12 for a in areas]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("board", nargs="?", default=PCB)
    parser.add_argument("--nets", action="store_true")
    parser.add_argument("--gaps", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    audit = Audit(args.board)
    nets, gaps, hops = audit.run()
    fail = []
    for layer, name in NAMES.items():
        areas = audit.plane(layer)
        print(
            f"{name} GND {sum(areas):7.1f} mm2 in {len(areas)} piece(s), largest {areas[0]:.1f}"
        )
        if layer in (In1_Cu, In2_Cu) and len(areas) != 1:
            fail.append(f"{name} GND in {len(areas)} pieces")
    for group in ("signal", "3v3", "power"):
        rows = [r for n, r in nets.items() if kind(n) == group]
        keys = ("L1", "L2", "L3", "L4", "launch", "gap", "gapL1", "gapL3", "gapL4")
        print(
            f"{group:7}",
            " ".join(f"{k} {sum(r[k] for r in rows):.1f}" for k in keys),
            "mm",
        )
        reach = [h for h in hops if kind(h[0]) == group]
        far = [h for h in reach if h[1] > REACH]
        worst = max((h[1] for h in reach), default=0)
        print(
            f"        {len(reach)} layer changes, GND via worst {worst:.2f} mm, {len(far)} beyond {REACH} mm"
        )
        if group != "power":
            fail += [
                f"{n}: {r['gap']:.2f} mm without GND reference"
                for n, r in nets.items()
                if kind(n) == group and r["gap"] > 0
            ]
            fail += [
                f"{n}: GND via {d:.2f} mm away at ({x:.2f}, {y:.2f})"
                for n, d, x, y in far
            ]
    if args.nets:
        for n, r in sorted(nets.items(), key=lambda i: -i[1]["gap"]):
            print(f"{n:22}", " ".join(f"{k} {v:.1f}" for k, v in r.items()))
    if args.gaps:
        for h in hops:
            print("hop {} {:.2f} {:.2f} {:.2f}".format(*h))
        for g in gaps:
            print("gap {} {} {:.2f} {:.2f}".format(*g))
    if args.check:
        print("\n".join(f"FAIL {f}" for f in fail) or "return paths PASS")
        sys.exit(bool(fail))


main()
