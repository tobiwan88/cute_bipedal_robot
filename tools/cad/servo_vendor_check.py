#!/usr/bin/env python3
"""Compare the ST3215 vendor 2D drawing (DXF) and 3D model (STEP) with config servo_sts3215. Read-only.

    .venv/bin/python tools/cad/servo_vendor_check.py --dxf ST3215.dxf --step ST3215.step [--tol 0.05] [--selftest]

The vendor files are not in the repo (copyright, public repo): pass the paths. They are vendor CAD, not a measurement of
the part in hand, so a MATCH only means "config equals the vendor drawing"; the keys stay UNVERIFIED until servo #1 is
measured (servo_sts3215._verify). Needs ezdxf (DXF) and cadquery (STEP); a missing library skips that source and says so.
Per check: config value, DXF value, STEP value, verdict MATCH / DIFF / n/a. Nothing is written, no config key changes.
Frame of the drawing: horn axis = the Ø19.2 horn disc; "end" = the nearer end of the 45.22 mm body.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "config" / "pebble_walker.json"


def dxf_values(path):
    import ezdxf
    msp = ezdxf.readfile(str(path)).modelspace()
    dims = [round(e.get_measurement(), 2) for e in msp if e.dxftype() == "DIMENSION"]
    circles = [(round(e.dxf.center.x, 2), round(e.dxf.center.y, 2), round(e.dxf.radius * 2, 2)) for e in msp if e.dxftype() == "CIRCLE"]
    # horn axis x: centre of the Ø19.2 disc (positive-x views only: the file mirrors some circles to negative x)
    horn = sorted({(x, y) for x, y, d in circles if abs(d - 19.2) < 0.01 and x > 0})
    out = {"dims": sorted(set(dims)), "horn_centres": horn}
    # mounting holes = Ø1.6 pilot circles; one view per grid, rows share y
    holes = sorted({(x, y) for x, y, d in circles if abs(d - 1.6) < 0.01})
    out["holes"] = holes
    return out


def step_values(path):
    import cadquery as cq
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    shape = cq.importers.importStep(str(path))
    solids = sorted(shape.solids().vals(), key=lambda s: -s.Volume())[:3]          # the three case parts
    xs = [b for s in solids for b in (s.BoundingBox().xmin, s.BoundingBox().xmax)]
    zs = [b for s in solids for b in (s.BoundingBox().zmin, s.BoundingBox().zmax)]
    bb = shape.val().BoundingBox()
    cyl = []
    for f in shape.faces().vals():
        if f.geomType() != "CYLINDER":
            continue
        c = BRepAdaptor_Surface(f.wrapped).Cylinder()
        ax = c.Axis()
        if abs(ax.Direction().Y()) < 0.99:
            continue
        fb = f.BoundingBox()
        cyl.append((round(c.Radius() * 2, 2), round(ax.Location().X(), 2), round(ax.Location().Z(), 2), round(fb.ymin, 2), round(fb.ymax, 2)))
    horn = sorted({(x, z) for d, x, z, _, _ in cyl if abs(d - 19.2) < 0.01})
    out = {"x_min": min(xs), "x_max": max(xs), "len": max(xs) - min(xs), "width_z": max(zs) - min(zs),
           "bbox_y": (bb.ymin, bb.ymax), "cyl": cyl, "horn_centres": horn}
    return out


def verdict(cfg, other, tol):
    if other is None:
        return "n/a"
    return "MATCH" if abs(cfg - other) <= tol else f"DIFF {other - cfg:+.2f}"


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dxf")
    ap.add_argument("--step")
    ap.add_argument("--tol", type=float, default=0.05)
    a = ap.parse_args(argv)
    S = json.loads(CFG.read_text())["servo_sts3215"]
    d = s = None
    for name, fn, path in (("DXF", dxf_values, a.dxf), ("STEP", step_values, a.step)):
        if not path:
            print(f"{name}: no path given, skipped")
            continue
        try:
            v = fn(path)
        except ImportError as e:
            print(f"{name}: {e.name} not installed, skipped")
            continue
        if name == "DXF":
            d = v
        else:
            s = v
    rows = []

    def add(label, cfg, dv, sv, unit="mm"):
        rows.append((label, cfg, dv, sv, verdict(cfg, dv, a.tol) if dv is not None else verdict(cfg, sv, a.tol),
                     "" if dv is None or sv is None else ("DXF=STEP" if abs(dv - sv) <= a.tol else f"DXF/STEP differ {sv - dv:+.2f}")))

    dims = set(d["dims"]) if d else set()
    pick = lambda v: v if v in dims else None  # noqa: E731
    add("body length", S["body"][0], pick(45.22) if d else None, s and round(s["len"], 2))
    add("body width", S["body"][1], pick(24.72) if d else None, s and round(s["width_z"], 2))
    add("body height", S["body"][2], pick(35.0) if d else None, None)
    add("main body height", S["main_body_height"], pick(32.0) if d else None, None)
    if s and s["horn_centres"]:
        hx = min(x for x, _ in s["horn_centres"])
        add("horn axis to nearer end", S["axis_from_shaft_end"], pick(10.11) if d else None, round(hx - s["x_min"], 2))
        axis_other = max(x for x, _ in s["horn_centres"])
    else:
        add("horn axis to nearer end", S["axis_from_shaft_end"], pick(10.11) if d else None, None)
    add("horn bolt circle", S["horn_bolt_circle"], pick(14.0) if d else None, None)
    add("horn diameter", S["horn_diameter"], 19.2 if d and 19.2 in dims else None, 19.2 if s and any(abs(c[0] - 19.2) < .01 for c in s["cyl"]) else None)
    if d and d["holes"]:
        bands = {}
        for x, y in d["holes"]:
            bands.setdefault(int(y // 100), set()).add(x)         # one drawing view per y band
        gx = [round(b - a_, 2) for xs_ in bands.values() for a_, b in zip(sorted(xs_), sorted(xs_)[1:])]
        add("mount grid, wide view (x)", S["mount_grid_bottom"][0], 24.45 if 24.45 in gx else None, None)
        add("mount grid, narrow view (x)", S["mount_grid_top"][0], 20.7 if 20.7 in gx else None, None)
        add("mount grid (z)", S["mount_grid_top"][1], pick(20.5), None)
        offs = [round(min(abs(x - hx) for x in bands[int(hy // 100)]), 2) for hx, hy in d["horn_centres"] if int(hy // 100) in bands]
        add("mount grid to horn axis", S["mount_grid_axis_offset"], offs[0] if offs else None, None)
    hub = sorted({c[0] for c in s["cyl"] if 10.0 <= c[0] <= 10.7}) if s else []
    add("horn hub / spline boss", S["spline_boss_d"], None, hub[-1] if hub else None)
    print(f"{'check':30s} {'config':>8s} {'DXF':>8s} {'STEP':>8s}  verdict")
    for label, cfgv, dv, sv, vd, note in rows:
        print(f"{label:30s} {cfgv:8.2f} {'' if dv is None else f'{dv:8.2f}':>8s} {'' if sv is None else f'{sv:8.2f}':>8s}  {vd} {note}")
    n_diff = sum(r[4].startswith("DIFF") for r in rows)
    print(f"servo_vendor_check: {len(rows)} checks, {n_diff} DIFF (vendor CAD, not a measurement of the part in hand; servo #1 still decides)")
    return 0


def selftest():
    assert verdict(10.11, 10.11, 0.05) == "MATCH" and verdict(19.95, 19.2, 0.05).startswith("DIFF -0.75") and verdict(1, None, .05) == "n/a"
    print("servo_vendor_check selftest: OK")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    sys.exit(main(sys.argv[1:]))
