#!/usr/bin/env python3
"""Current distribution in the servo copper of the mainboard: resistance, heat, via load and current density.

Resistor grid over the filled zones, tracks and pads of one net on all copper layers, solved per path; the servo load
is split over the wire pads by servo count (config/power.json). One row per path: OK | FAIL. Limits: IPC-2221 width for
the trace rise at the carry current gives the allowed A/mm (1 oz, external layer), averaged over 2 mm and at least 2 mm away from the pads; 1.5 A per 0.3 mm via.
Copper only, no heat spreading, so it is a layout check and not a thermal simulation.
Usage: .venv/bin/python tools/calc/board_current.py [--selftest]
"""

import itertools
import json
import math
import re
import sys

import numpy as np
from power_harness import PCB, ROOT, trace_width_mm
from scipy import ndimage, sparse
from scipy.sparse.linalg import spsolve

STEP = 0.2  # mm
RHO = 1.72e-5 * (1 + 0.00393 * 40)  # ohm mm at 60 C
THICK = {"F.Cu": 0.035, "In1.Cu": 0.0152, "In2.Cu": 0.0152, "B.Cu": 0.035}  # mm
DEPTH = {"F.Cu": 0.0, "In1.Cu": 0.23, "In2.Cu": 1.31, "B.Cu": 1.55}  # mm
PLATING = 0.018  # mm
VIA_A = 1.5
END = (
    2.0  # mm around the terminals, where the part lead is narrower than any trace rule
)


def parse(text):
    stack = [[]]
    for quoted, token in re.findall(r'"((?:[^"\\]|\\.)*)"|([()]|[^\s()"]+)', text):
        if token == "(":
            stack.append([])
        elif token == ")":
            stack[-2].append(stack.pop())
        else:
            stack[-1].append(token or quoted)
    return stack[0][0]


def kids(node, name):
    return [k for k in node[1:] if isinstance(k, list) and k and k[0] == name]


def nums(node, name):
    return [float(v) for v in kids(node, name)[0][1:] if re.match(r"-?[\d.]+$", v)]


class Net:
    """Copper of one net as cells; the board corner (100, 100) is the origin."""

    def __init__(self, board, name):
        self.shape = (round(90 / STEP), round(60 / STEP))
        self.cells = {layer: np.zeros(self.shape, bool) for layer in THICK}
        self.pads, self.holes = {}, []
        named = lambda n: [k[-1] for k in kids(n, "net")] == [name]
        for zone in filter(named, kids(board, "zone")):
            for fill in kids(zone, "filled_polygon"):
                pts = [[float(v) for v in p[1:]] for p in kids(fill, "pts")[0][1:]]
                self.fill(kids(fill, "layer")[0][1], np.array(pts) - 100)
        for seg in filter(named, kids(board, "segment")):
            a, b = (np.array(nums(seg, k)) - 100 for k in ("start", "end"))
            w = nums(seg, "width")[0] / 2
            u = (b - a) / max(np.hypot(*(b - a)), 1e-9) * w
            n = np.array([-u[1], u[0]])
            self.fill(
                kids(seg, "layer")[0][1],
                np.array([a - u + n, b + u + n, b + u - n, a - u - n]),
            )
        for fp in kids(board, "footprint"):
            self.add_pads(fp, named)
        for via in filter(named, kids(board, "via")):
            self.holes.append(
                (*(np.array(nums(via, "at")) - 100), nums(via, "drill")[0])
            )

    def add_pads(self, fp, named):
        ref = next(p[2] for p in kids(fp, "property") if p[1] == "Reference")
        x, y, *rot = nums(fp, "at")
        a = math.radians(rot[0] if rot else 0)
        for pad in filter(named, kids(fp, "pad")):
            px, py, *prot = nums(pad, "at")
            b = math.radians(prot[0] if prot else 0)
            w, h = (v / 2 for v in nums(pad, "size"))
            corners = np.array([(-w, -h), (w, -h), (w, h), (-w, h)])
            turn = lambda p, t: (
                p @ np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
            )
            centre = turn(np.array([px, py]), a) + (x - 100, y - 100)
            poly = turn(corners, b) + centre
            through = pad[2] == "thru_hole"
            for layer in THICK if through else ["F.Cu"]:
                self.fill(layer, poly)
            self.pads[f"{ref}.{pad[1]}"] = self.mask(poly)
            if through:
                self.holes.append((*centre, nums(pad, "drill")[0]))

    def mask(self, poly):
        out = np.zeros(self.shape, bool)
        ys = (np.arange(self.shape[0]) + 0.5) * STEP
        xs = (np.arange(self.shape[1]) + 0.5) * STEP
        a, b = poly, np.roll(poly, -1, axis=0)
        for j, y in enumerate(ys):
            hit = (a[:, 1] > y) != (b[:, 1] > y)
            if hit.any():
                p, q = a[hit], b[hit]
                cross = p[:, 0] + (y - p[:, 1]) * (q[:, 0] - p[:, 0]) / (
                    q[:, 1] - p[:, 1]
                )
                out[j] = (xs[:, None] < cross[None]).sum(1) % 2 == 1
        return out

    def fill(self, layer, poly):
        if layer in self.cells:
            self.cells[layer] |= self.mask(poly)

    def solve(self, source, loads):
        """Current flows from the source pads to {pad: ampere}. Returns ohm, watt, worst via A, worst A/mm of 1 oz."""
        names, total = list(THICK), sum(loads.values())
        index = np.full((len(names), *self.shape), -1)
        solid = np.stack([self.cells[n] for n in names])
        index[solid] = np.arange(solid.sum())
        rows, cols, g = [], [], []

        def link(i, j, value):
            ok = (i >= 0) & (j >= 0)
            rows.append(i[ok])
            cols.append(j[ok])
            g.append(np.broadcast_to(value, i.shape)[ok])

        for k, n in enumerate(names):
            sheet = THICK[n] / RHO
            link(index[k, :, :-1], index[k, :, 1:], sheet)
            link(index[k, :-1], index[k, 1:], sheet)
        planar = sum(map(len, g))
        for x, y, drill in self.holes:
            j, i = int(y / STEP), int(x / STEP)
            on = [k for k in range(len(names)) if index[k, j, i] >= 0]
            for p, q in itertools.pairwise(on):
                length = DEPTH[names[q]] - DEPTH[names[p]]
                link(
                    index[p, j, i][None],
                    index[q, j, i][None],
                    math.pi * drill * PLATING / RHO / length,
                )
        i, j, g = map(np.concatenate, (rows, cols, g))
        size = solid.sum()
        lap = sparse.coo_matrix(
            (np.r_[-g, -g, g, g], (np.r_[i, j, i, j], np.r_[j, i, i, j])), (size, size)
        ).tocsr()
        amps = np.zeros(size)
        for pad, a in loads.items():
            nodes = index[0][self.pads[pad]]
            amps[nodes] -= a / len(nodes)
        ground = index[0][np.logical_or.reduce([self.pads[p] for p in source])]
        _, part = sparse.csgraph.connected_components(lap)
        live = np.flatnonzero(np.isin(part, part[ground]))
        assert set(np.flatnonzero(amps)) <= set(live), "net is not connected"
        free = np.setdiff1d(live, ground)
        volt = np.zeros(size)
        volt[free] = spsolve(lap[free][:, free].tocsc(), amps[free])
        flow = g * (volt[i] - volt[j])
        # current through a cell on one layer, scaled to 1 oz, averaged over 2 mm of copper
        load = np.zeros(size)
        for end in (i, j):
            np.add.at(load, end[:planar], flow[:planar] ** 2 / 2)
        density = np.zeros(index.shape)
        density[solid] = np.sqrt(load) / STEP
        ends = np.logical_or.reduce([self.pads[p] for p in (*source, *loads)])
        away = ndimage.distance_transform_edt(~ends) * STEP > END
        worst = (0.0, "")
        n = round(2 / STEP)
        for k, name in enumerate(names):
            area = np.maximum(ndimage.uniform_filter(solid[k].astype(float), n), 1e-9)
            mean = ndimage.uniform_filter(density[k], n) / area
            mean *= solid[k] * away * 0.035 / THICK[name]
            y, x = np.unravel_index(mean.argmax(), mean.shape)
            worst = max(
                worst, (float(mean[y, x]), f"{name} {x * STEP:.1f},{y * STEP:.1f}")
            )
        heat = float((g * (volt[i] - volt[j]) ** 2).sum())
        via = float(np.abs(flow[planar:]).max(initial=0.0))
        return heat / total**2, heat, via, worst


def main():
    c = json.loads((ROOT / "config/power.json").read_text())
    tr, share = c["trace"], c["feeds"]
    allowed = tr["carry_a"] / trace_width_mm(
        tr["carry_a"], tr["rise_k"], tr["copper_oz"]
    )
    total = tr["carry_a"]
    pads = {
        f"PAD_{s}_{j}": total / 2 * share[f"{j.lower()}_servos"] / 5
        for s in "LR"
        for j in ("HIP", "KNEE")
    }
    board, fails = parse(PCB.read_text()), 0
    for net, source, loads in (
        ("/VBAT_SRV_IN", ["PAD_SRV_IN.1"], {"R_SHUNT.1": total}),
        ("/VBAT_SHUNT_LO", ["R_SHUNT.2"], {"Q_LOAD.3": total}),
        ("/VSERVO", ["Q_LOAD.2"], {f"{p}.1": a for p, a in pads.items()}),
        ("GND", ["PAD_SRV_IN.2"], {f"{p}.2": a for p, a in pads.items()}),
    ):
        ohm, watt, via, worst = Net(board, net).solve(source, loads)
        ok = via <= VIA_A and worst[0] <= allowed
        fails += not ok
        print(
            f"{'OK' if ok else 'FAIL':5s}{net:15s} {ohm * 1e3:.2f} mOhm, {watt:.2f} W at {total:.0f} A; "
            f"worst via {via:.2f} A of {VIA_A} A; worst {worst[0]:.2f} A/mm of {allowed:.2f} A/mm (1 oz) at {worst[1]}"
        )
    print("board_current: " + ("FAILED" if fails else "OK"))
    return 1 if fails else 0


def selftest():
    bar = """(b (zone (net "A") (filled_polygon (layer "F.Cu") (pts (xy 110 110) (xy 130 110) (xy 130 114) (xy 110 114))))
      (footprint (at 0 0) (property "Reference" "P") (pad "1" smd rect (at 110.5 112) (size 1 4) (net "A"))
      (pad "2" smd rect (at 129.5 112) (size 1 4) (net "A"))))"""
    ohm, watt, _, worst = Net(parse(bar), "A").solve(["P.1"], {"P.2": 10.0})
    assert abs(ohm / (RHO * 18.5 / (4 * 0.035)) - 1) < 0.05
    assert abs(watt - 100 * ohm) < 1e-9 and abs(worst[0] - 2.5) < 0.2
    print("board_current selftest: OK")


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else main())
