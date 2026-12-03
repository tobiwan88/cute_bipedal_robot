#!/usr/bin/env python3
"""LEGACY (2026-12-04): the track A generator is now SolidCraft (track-a-cad/README.md, tools/cad/sc_build.py).
Kept as a cross-check of the v1.3 CadQuery geometry; it does NOT contain the DFM fixes and writes to legacy_out/.

Parametric CadQuery parts for Pebble-Walker v1.3. All numbers come from config/pebble_walker_v13.json.

    pip install cadquery
    python pw_parts.py              # writes legacy_out/*.step and legacy_out/*.stl
    python pw_parts.py P05 P06      # only some parts

Parts: P11a desk clamp, P11b bench leg mount, P04 thigh / P05 shin (same template), P06 foot, P01 pelvis base.
P02/P03 hip brackets and P08-P10 shell are left for Onshape (they depend on the measured servo).

Link frame (P04/P05): lower axis at origin, link runs +Z to the upper axis at Z = link length, servo shafts along Y.
Print P04-P06 lying on their side (Y down) so the clevis plates print flat.
"""
import json
import math
import sys
from pathlib import Path

import cadquery as cq

HERE = Path(__file__).resolve().parent
C = json.loads((HERE.parent / "config" / "pebble_walker_v13.json").read_text())
SV, PR, LK, FT, PV = C["servo_sts3215"], C["print"], C["link"], C["foot"], C["pelvis"]
OUT = HERE / "legacy_out"

CL = PR["clearance"]
SL, SW, ST = SV["body"]                     # 45.23 length, 24.73 width, 35 thickness (shaft axis)
AXE = SV["axis_from_shaft_end"]             # axis from shaft-end face
PL = PR["wall"]
GAP = LK["clevis_inner"]                    # 42
PY0, PY1 = GAP / 2, GAP / 2 + PL            # clevis plate |y| range
HW = SW / 2 + CL                            # pocket half-width (x)
HT = ST / 2 + CL                            # pocket half-thickness (y)
SWEEP = math.hypot(AXE, SW / 2)             # radius swept by a servo end around its own axis (~16.1)


# ------------------------------------------------------------------ helpers
def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane().add(cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, cq.Vector(x0, y0, z0)))


def cyl(r, p, d, h):
    return cq.Workplane().add(cq.Solid.makeCylinder(r, h, cq.Vector(*p), cq.Vector(*d)))


def horn_holes(part, p, ydir):
    """4x M3 on the horn bolt circle + centre relief, drilled along Y through a plate centred at p."""
    x, y, z = p
    r = SV["horn_bolt_circle"] / 2
    for k in range(4):
        a = math.radians(45 + 90 * k)
        part = part.cut(cyl(PR["m3_clear"] / 2, (x + r * math.cos(a), y - 5 * ydir, z + r * math.sin(a)), (0, ydir, 0), 10))
    return part.cut(cyl(SV["horn_relief_diameter"] / 2, (x, y - 5 * ydir, z), (0, ydir, 0), 10))


def idler_hole(part, p, ydir, d=10.1):
    x, y, z = p
    return part.cut(cyl(d / 2, (x, y - 5 * ydir, z), (0, ydir, 0), 10))


def clevis(z_axis, x_half=15.0, below=None):
    """double-shear clevis around an axis at height z_axis; plates at |y| in [PY0, PY1]."""
    below = below if below is not None else SWEEP + 2.0     # bridge sits outside the parent servo's sweep
    zb = z_axis - below
    c = box(-x_half, x_half, -PY1, PY1, zb - PL, zb)        # bridge
    for s in (-1, 1):
        y0, y1 = sorted((s * PY0, s * PY1))
        c = c.union(box(-x_half, x_half, y0, y1, zb - PL, z_axis))
        c = c.union(cyl(x_half, (0, y0, z_axis), (0, 1, 0), y1 - y0))
    c = horn_holes(c, (0, PY0 + PL / 2, z_axis), +1)
    c = idler_hole(c, (0, -PY0 - PL / 2, z_axis), -1)
    return c


# ------------------------------------------------------------------ P04 / P05
def link(length):
    xo = LK["spine_depth_x"] / 2                            # 15.9
    yo = LK["spine_width_y"] / 2                            # 19
    z_lo, z_hi = -AXE - CL, SL - AXE + CL                   # servo pocket along link
    # cradle side walls (front/back) + floor stop
    p = box(-xo, -HW, -yo, yo, z_lo - 3.5, z_hi + 3)
    p = p.union(box(HW, xo, -yo, yo, z_lo - 3.5, z_hi + 3))
    p = p.union(box(-xo, xo, -9, 9, z_lo - 3.5, z_lo))
    # cheek walls on the shaft faces, kept clear of the child clevis (> SWEEP from the axis)
    cz0 = SWEEP
    for s in (-1, 1):
        y0, y1 = sorted((s * HT, s * (HT + 3.0)))
        cheek = box(-xo, xo, y0, y1, cz0, z_hi + 3)
        for dz in (SV["mount_grid_top"][0],):
            for dx in (-SV["mount_grid_top"][1] / 2, SV["mount_grid_top"][1] / 2):
                zc = 8.3 + dz
                cheek = cheek.cut(cyl(PR["m2_clear"] / 2, (dx, y0 - 1, zc), (0, 1, 0), 6))
        p = p.union(cheek)
    # box-section spine, open at the back (-X) for the bus wire
    zs0, zs1 = z_hi + 3, length - (SWEEP + 2.0) - PL
    sp = box(-xo, xo, -yo, yo, zs0, zs1).cut(box(-xo - 1, xo - PL, -yo + PL, yo - PL, zs0 + PL, zs1 - PL))
    p = p.union(sp)
    # clevis on the parent servo at the top
    p = p.union(clevis(length))
    # zip-tie slots in the spine side walls
    for zc in (zs0 + 10, zs1 - 10):
        p = p.cut(box(-6, -2, -yo - 1, yo + 1, zc - 1.5, zc + 1.5))
    return p


# ------------------------------------------------------------------ P06 foot
def foot():
    Lf, Wf, Tf = FT["length"], FT["width"], FT["thickness"]
    x0 = -(Lf / 2 - FT["ankle_aft_of_centre"])               # heel at -45, toe at +65, ankle at x = 0
    x1 = x0 + Lf
    az = C["legs"]["ankle_height"]
    p = box(x0, x1, -Wf / 2, Wf / 2, 0, Tf).edges("|Z").fillet(5)
    # toe chamfer: remove a wedge under the front 20 mm
    ch = FT["toe_chamfer_len"]; rise = ch * math.tan(math.radians(FT["toe_chamfer_deg"]))
    wedge = (cq.Workplane("XZ").polyline([(x1 - ch, 0), (x1 + 1, 0), (x1 + 1, rise + 0.3)]).close()
             .extrude(Wf / 2 + 1, both=True))
    p = p.cut(wedge)
    # pad pocket on the sole
    ins = FT["pad_inset"]
    p = p.cut(box(x0 + ins, x1 - ch - 2, -Wf / 2 + ins, Wf / 2 - ins, -1, FT["pad_pocket_depth"]))
    # ankle clevis tabs (inner gap = clevis gap) rising to a rounded top around the ankle axis
    for s in (-1, 1):
        y0, y1 = sorted((s * PY0, s * PY1))
        p = p.union(box(-15, 15, y0, y1, Tf - 1, az)).union(cyl(15, (0, y0, az), (0, 1, 0), y1 - y0))
    p = horn_holes(p, (0, PY0 + PL / 2, az), +1)
    p = idler_hole(p, (0, -PY0 - PL / 2, az), -1)
    # relief for the ankle servo end sweeping +/-45 deg around the axis
    p = p.cut(cyl(SWEEP + 1.0, (0, -HT - 0.5, az), (0, 1, 0), 2 * HT + 1))
    return p


# ------------------------------------------------------------------ P01 pelvis base
def yaw_pocket(part, y0, base_z, h=20.0, w=3.0):
    """raised walls around a vertical yaw servo (shaft down at x=0,y=y0), horn hole and M2 holes through the plate."""
    xa, xb = -(SL - AXE) - CL, AXE + CL
    outer = box(xa - w, xb + w, y0 - HW - w, y0 + HW + w, base_z, base_z + h)
    inner = box(xa, xb, y0 - HW, y0 + HW, base_z - 1, base_z + h + 1)
    part = part.union(outer.cut(inner))
    part = part.cut(cyl(PV["horn_hole_d"] / 2, (0, y0, -20), (0, 0, 1), 40))
    gx, gy = SV["mount_grid_top"]
    for dx in (-8.3, -8.3 - gx):
        for dy in (-gy / 2, gy / 2):
            part = part.cut(cyl(PR["m2_clear"] / 2, (dx, y0 + dy, -20), (0, 0, 1), 40))
    return part


def pelvis():
    W, D, T, R = PV["width_y"], PV["depth_x"], PV["thickness"], PV["corner_r"]
    p = cq.Workplane("XY").rect(D, W).extrude(T).edges("|Z").fillet(R)
    hs = C["legs"]["hip_spacing"] / 2
    for s in (-1, 1):
        p = yaw_pocket(p, s * hs, T)
        p = p.cut(box(16, 28, s * hs - 5, s * hs + 5, -1, T + 1))           # cable pass-through
    bl, bw = PV["battery_bay"]
    rails = box(-bl / 2, bl / 2, -bw / 2 - 3, -bw / 2, T, T + 8).union(box(-bl / 2, bl / 2, bw / 2, bw / 2 + 3, T, T + 8))
    p = p.union(rails)
    for xs in (-30, 30):                                                     # strap slots
        p = p.cut(box(xs - 10, xs + 10, -bw / 2 - 9, -bw / 2 - 5, -1, T + 1)).cut(box(xs - 10, xs + 10, bw / 2 + 5, bw / 2 + 9, -1, T + 1))
    for (x, y) in PV["inserts"]:
        p = p.union(cyl(4.5, (x, y, T), (0, 0, 1), 8)).cut(cyl(PR["insert_hole_m3"] / 2, (x, y, T), (0, 0, 1), 9))
    return p


# ------------------------------------------------------------------ P11 bench stand
def bench_clamp():
    """P11a: desk-edge clamp (desk up to 40 mm) with a vertical socket for a 2020 extrusion post."""
    p = box(0, 70, -17, 17, 0, 12)                       # lower jaw
    p = p.union(box(0, 14, -17, 17, 12, 54))             # spine
    p = p.union(box(0, 70, -17, 17, 54, 66))             # upper jaw (sits on the desk)
    p = p.union(box(-34, 0, -17, 17, 30, 66))            # post socket block
    p = p.cut(box(-27.2, -6.8, -10.2, 10.2, 36, 70))     # 20.4 mm socket
    p = p.cut(cyl(4.3, (45, 0, -1), (0, 0, 1), 14))      # M8 clamp screw
    p = p.cut(cq.Workplane("XY").polygon(6, 15.2).extrude(6.5).translate((45, 0, -0.1)))   # M8 nut trap
    p = p.cut(cyl(2.6, (-17, -20, 48), (0, 1, 0), 40))   # M5 grub screw across the socket
    return p


def bench_mount():
    """P11b: caps the 2020 post and holds one yaw servo so a single leg hangs free."""
    p = box(-50, 30, -30, 30, 0, 6)
    p = yaw_pocket(p, 0, 6)
    # post socket block beside the servo, so the leg hangs clear of the post
    p = p.union(box(-25, 5, 30, 60, -32, 6))
    p = p.cut(box(-20.2, 0.2, 34.8, 55.2, -33, 0))       # 20.4 mm socket, opens downward
    p = p.cut(cyl(2.6, (-10, 25, -16), (0, 1, 0), 40))   # M5 through block and post
    return p


PARTS = {
    "P11a_bench_clamp": bench_clamp,
    "P11b_bench_leg_mount": bench_mount,
    "P04_thigh": lambda: link(C["legs"]["thigh"]),
    "P05_shin": lambda: link(C["legs"]["shin"]),
    "P06_foot": foot,
    "P01_pelvis_base": pelvis,
}


def main(sel):
    OUT.mkdir(exist_ok=True)
    for name, fn in PARTS.items():
        if sel and not any(name.startswith(s) for s in sel):
            continue
        shape = fn()
        cq.exporters.export(shape, str(OUT / f"{name}.step"))
        cq.exporters.export(shape, str(OUT / f"{name}.stl"), tolerance=0.05, angularTolerance=0.2)
        bb = shape.val().BoundingBox()
        vol = shape.val().Volume()
        print(f"{name:22s} bbox {bb.xlen:6.1f} x {bb.ylen:6.1f} x {bb.zlen:6.1f} mm   vol {vol/1000:6.1f} cm3   "
              f"~{vol/1000*1.07*0.55:5.1f} g ASA @ 4 walls/35% infill")


if __name__ == "__main__":
    main(sys.argv[1:])
