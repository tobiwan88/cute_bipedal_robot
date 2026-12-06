#!/usr/bin/env python3
"""Mesh checks of the head parts (P08 shell with its bosses, P10 ear, P12 arm), run by tools/cad/sc_build.py.

Spec per recipe: "head" block written by the generator (track-a-cad/solidcraft/gen/head_features.py): wall minimum
(expression of config keys), bosses (skin point, outward axis, outer and pad diameter, hole radius, boss length),
pivots for the sweep checks. Every number is read from config or from the recipe's derived values.
Checks (verdicts via tools/cad/verdict.py, fail-closed: a check that cannot run is UNVERIFIED = failure):
  1 wall      wall along the inward normal >= 4 x print.line_width everywhere (mesh_checks.wall; rays that leave
              through the side of an opening or rim are edge samples, counted, not judged) and >= shell.boss_pad on
              the outer skin over each boss pad ring (hole radius + 0.5 .. pad radius - pad fillet)
  2 openings  no opening within 3 mm of a boss: lines parallel to the boss axis at radii hole + 0.3 .. od/2 + 3 must
              all meet material
  8 overhang  faces round each boss (pad radius + 1, outside the hole) facing down more than print.overhang_max_deg
              from vertical in the print orientation (P08 rim down): area <= OVERHANG_AREA_MAX
  4 sweep     arm (P12) and ear (P10) meshes turned about their pivot axis over the config range: distance to the
              P08 skin >= arms.sweep_clear / ears.sweep_clear (the contact faces of the friction pad and hub flange
              are excluded by radius, stated in the row)
Tolerance: TESS_TOL = 0.02 mm on wall readings (STL "fine": chord 5e-5 x part size ~0.009 mm per skin, two skins).
Usage: python3 tools/cad/head_checks.py --selftest   (known answers + fixtures that fail on the old geometry)
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mesh_checks as M  # noqa: E402
import verdict as V  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
TESS_TOL = 0.02
OVERHANG_AREA_MAX = 1.0      # mm2 of down-facing boss faces steeper than the limit (a few facets at a seam)
CAP = 6.0                    # mm, distance cap of the sweep search (readings above it are reported as CAP)
OPENING_ZONE = 3.0           # mm round a boss footprint that must stay closed (DFM review 2026-12-05)


def _axis_frame(a):
    a = np.asarray(a, float) / np.linalg.norm(a)
    u = np.cross(a, [0, 0, 1.0]) if abs(a[2]) < 0.9 else np.cross(a, [1.0, 0, 0])
    u /= np.linalg.norm(u)
    return a, u, np.cross(a, u)


def radial(p, point, axis):
    a = np.asarray(axis, float) / np.linalg.norm(axis)
    d = p - np.asarray(point, float)
    along = d @ a
    return np.linalg.norm(d - along[:, None] * a, axis=1), along


def check_wall(part, mesh, wall_min, bosses, pad_min, density=0.5):
    w = M.wall(mesh, tmax=8.0, density=density)
    t, p, n = w["t"], w["p"], w["n"]
    i = int(np.argmin(t))
    out = [V.judge(f"{part}: wall along the normal >= 4 x line_width", t[i] >= wall_min - TESS_TOL, round(float(t[i]), 3),
                   f">= {wall_min:.2f} mm (tol {TESS_TOL})", "head_checks ray wall (mesh_checks)")]
    out[-1]["detail"] = (f"min {t[i]:.3f} mm at {np.round(p[i], 1).tolist()}, p5 {np.percentile(t, 5):.3f}, median {np.median(t):.3f}; "
                         f"{len(t)} samples judged, {w['edge']} edge samples (opening/rim sides)")
    for b in bosses:
        r, along = radial(p, b["point"], b["axis"])
        sel = (r >= b["hole_r"] + 0.5) & (r <= b["pad_r"] - b["pad_fillet"]) & (np.abs(along) < 3.0) & (n @ np.asarray(b["axis"]) > 0.5)
        if not sel.any():
            out.append(V.verdict(f"{part}: {b['name']} pad wall >= boss_pad", V.UNVERIFIED, required=f">= {pad_min}",
                                 method="head_checks ray wall", detail="no outer-skin samples on the pad ring"))
            continue
        k = np.nonzero(sel)[0][np.argmin(t[sel])]
        v = V.judge(f"{part}: {b['name']} pad wall >= boss_pad", t[k] >= pad_min - TESS_TOL, round(float(t[k]), 3),
                    f">= {pad_min:.2f} mm", "head_checks ray wall over the pad ring")
        v["detail"] = f"min {t[k]:.3f} mm over {int(sel.sum())} samples (ring r {b['hole_r'] + 0.5:.1f}..{b['pad_r'] - b['pad_fillet']:.1f})"
        out.append(v)
    return out


def check_openings(part, mesh, bosses, n_ring=72):
    out = []
    for b in bosses:
        a, u, v = _axis_frame(b["axis"])
        rs = np.arange(b["hole_r"] + 0.3, b["od"] / 2 + OPENING_ZONE + 1e-9, 0.5)
        ang = np.linspace(0, 2 * math.pi, n_ring, endpoint=False)
        R, A = np.meshgrid(rs, ang)
        start = np.asarray(b["point"]) + 15.0 * a
        o = start + R.reshape(-1, 1) * (np.cos(A).reshape(-1, 1) * u + np.sin(A).reshape(-1, 1) * v)
        c = M.crossings(mesh, o, np.tile(-a, (len(o), 1)), 15.0 + b["len"] + 6.0)
        miss = int((c == 0).sum())
        st = V.PASS if miss == 0 else V.FAIL
        out.append(V.verdict(f"{part}: no opening within {OPENING_ZONE:g} mm of {b['name']}", st, miss, "0 open lines",
                             "head_checks lines parallel to the boss axis",
                             detail=f"{len(o)} lines r {rs[0]:.1f}..{rs[-1]:.1f} mm, {miss} meet no material"))
    return out


def check_overhang(part, mesh, bosses, max_deg):
    lim = -math.sin(math.radians(max_deg))
    c = mesh.t.mean(1)
    out = []
    for b in bosses:
        r, along = radial(c, b["point"], b["axis"])
        if "draft" in b:          # drafted pad (cone, wider inward): the boss region ends at the cone; the plain skin
            r_lim = b["pad_r"] + np.maximum(-along, 0.0) * b["draft"] + 0.1      # around it (head ceiling) is the shell's
        else:                     # own overhang (tree supports inside), not the boss
            r_lim = b["pad_r"] + 1.0
        sel = (r <= r_lim) & (r > b["hole_r"] + 0.05) & (along < 1.0) & (along > -b["len"] - 1.0)
        down = sel & (mesh.n[:, 2] < lim - 1e-3)
        area = float(mesh.area[down].sum())
        out.append(V.judge(f"{part}: {b['name']} underside overhang <= {max_deg:g} deg", area <= OVERHANG_AREA_MAX, round(area, 2),
                           f"<= {OVERHANG_AREA_MAX} mm2", "head_checks face normals (print frame rim down)"))
        out[-1]["detail"] = f"{area:.2f} mm2 of {float(mesh.area[sel].sum()):.0f} mm2 round the boss face down steeper than {max_deg:g} deg"
    return out


def rot(axis, ang):
    a = np.asarray(axis, float) / np.linalg.norm(axis)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * K @ K


def check_sweep(part, moving, place, skin, sw, step_deg=5.0):
    """moving: mesh in its part frame; place: (R0, p0) part frame -> world at rest angle 0 of the sweep;
    sw: {name, pivot, axis, range_deg, clear, exclude_r} (exclude_r: radius round the axis where contact is the design)."""
    pts, _, _ = moving.samples(0.5)
    vt = np.unique(moving.t.reshape(-1, 3).round(4), axis=0)     # vertices too: corners are the nearest points
    if len(vt) > 8000:
        vt = vt[np.random.default_rng(2).choice(len(vt), 8000, replace=False)]
    pts = np.concatenate([pts, vt])
    R0, p0 = np.asarray(place[0]), np.asarray(place[1])
    world0 = pts @ R0.T + p0
    rr, _ = radial(world0, sw["pivot"], sw["axis"])
    keep = rr > sw["exclude_r"]
    world0 = world0[keep]
    worst = (math.inf, None)
    lo, hi = sw["range_deg"]
    for deg in np.arange(lo, hi + 1e-9, step_deg):
        P = (world0 - sw["pivot"]) @ rot(sw["axis"], math.radians(deg)).T + sw["pivot"]
        near = np.all((P > skin.lo - 25) & (P < skin.hi + 25), 1)
        d = M.min_distance(P[near], skin, cap=CAP) if near.any() else np.array([CAP])
        if d.min() < worst[0]:
            worst = (float(d.min()), float(deg))
    v = V.judge(f"{part}: {sw['name']} sweep clears the P08 skin", worst[0] >= sw["clear"] - TESS_TOL, round(worst[0], 3),
                f">= {sw['clear']} mm", "head_checks sampled sweep (mesh_checks.min_distance)",
                known=sw.get("known"), pin=sw.get("pin"), tol=sw.get("tol", 0.05))
    v["detail"] = (f"min {worst[0]:.3f} mm at {worst[1]:+.0f} deg over {lo:+g}..{hi:+g} deg (step {step_deg:g}); "
                   f"faces within r {sw['exclude_r']:.1f} of the axis excluded (contact by design)")
    if v.get("known") and v["status"] == V.KNOWN:
        v["detail"] += f"  known: {v['known']}"
    return v


def run_sweeps(spec, out_dir, skin_mesh=None):
    """Check 4 (skin part): every sweep of the P08 head spec on the exported STLs (P12 arm, P10 ear)."""
    out_dir = Path(out_dir)
    skin = skin_mesh or M.Mesh(M.read_stl(out_dir / "P08_shell.stl"))
    res = []
    for sw in spec.get("sweeps", []):
        stl = out_dir / f"{sw['part']}.stl"
        if not stl.exists():
            res.append(V.verdict(f"P08_shell: {sw['name']} sweep clears the P08 skin", V.UNVERIFIED, method="head_checks sampled sweep",
                                 detail=f"no {stl.name}"))
            continue
        sk = skin
        ex = sw.get("skin_exclude")
        if ex:                                   # the contact face on the skin (friction pad / flange seat) is the design
            c = skin.t.mean(1)
            r, along = radial(c, ex["point"], ex["axis"])
            keep = ~((r < ex["r"]) & (along > ex["along_min"]))
            sk = M.Mesh(skin.t[keep])
        mv = M.Mesh(M.read_stl(stl))
        sw2 = dict(sw, pivot=np.asarray(sw["pivot"], float))
        res.append(check_sweep("P08_shell", mv, sw["place"], sk, sw2))
    return res


def run_shell(part, stl, spec):
    """All P08 mesh checks; spec = recipe "head" block with numbers resolved by sc_build."""
    mesh = M.Mesh(M.read_stl(stl))
    out = check_wall(part, mesh, spec["wall_min"], spec["bosses"], spec["pad_min"])
    out += check_openings(part, mesh, spec["bosses"])
    out += check_overhang(part, mesh, spec["bosses"], spec["overhang_max_deg"])
    return out, mesh


# ---------------------------------------------------------------- selftest (known answers + fixtures)
def _cyl_tris(r, length, n=48, axis=(0, 1, 0), base=(0, 0, 0)):
    a, u, v = _axis_frame(axis)
    ang = np.linspace(0, 2 * math.pi, n + 1)
    ring = lambda s: [np.asarray(base) + s * a + r * (math.cos(t) * u + math.sin(t) * v) for t in ang]
    r0, r1 = ring(0.0), ring(length)
    c0, c1 = np.asarray(base, float), np.asarray(base) + length * a
    tr = []
    for i in range(n):
        tr += [[r0[i], r1[i], r1[i + 1]], [r0[i], r1[i + 1], r0[i + 1]], [c0, r0[i + 1], r0[i]], [c1, r1[i], r1[i + 1]]]
    return np.array(tr)


def selftest():
    ok = True
    # 1 wall: fixture = the pre-D47 P08 export cropped at its thinnest station (1.18 mm at z 68, ID corner) -> FAIL
    fx = FIXTURES / "p08_wall_crop_pre_d47.stl"
    old = M.Mesh(M.read_stl(fx))
    v = check_wall("fixture", old, 1.8, [], 3.5, density=2.0)[0]
    ok &= v["status"] == V.FAIL
    print(f"{'OK' if v['status'] == V.FAIL else 'FAIL'}   wall fixture (pre-D47 crop) -> {v['status']} {v['detail'][:60]}")
    box = M.Mesh(np.concatenate([M.box_tris([-20] * 3, [20] * 3), M.box_tris([-18] * 3, [18] * 3)[:, ::-1]]))
    v = check_wall("box", box, 2.0, [], 3.5)[0]
    ok &= v["status"] == V.PASS
    print(f"{'OK' if v['status'] == V.PASS else 'FAIL'}   wall 2.0 box -> {v['status']}")
    # 2 openings: a boss placed 2 mm from the visor edge of the old crop (the crop has the visor opening) -> FAIL
    fo = json.loads((FIXTURES / "p08_opening_boss_pre_d47.json").read_text())
    om = M.Mesh(M.read_stl(FIXTURES / fo["stl"]))
    v = check_openings("fixture", om, [fo["boss"]])[0]
    ok &= v["status"] == V.FAIL
    print(f"{'OK' if v['status'] == V.FAIL else 'FAIL'}   opening fixture (boss 2 mm from the visor) -> {v['status']} {v['detail']}")
    # 8 overhang: a plain horizontal boss (no chin) -> FAIL
    cyl = M.Mesh(_cyl_tris(7.0, 7.0, axis=(0, -1, 0), base=(0, 0, 0)))
    b = {"name": "plain boss", "point": [0, 0, 0], "axis": [0, 1, 0], "pad_r": 9.0, "hole_r": 1.6, "len": 7.0}
    v = check_overhang("fixture", cyl, [b], 45.0)[0]
    ok &= v["status"] == V.FAIL
    print(f"{'OK' if v['status'] == V.FAIL else 'FAIL'}   overhang fixture (horizontal boss without chin) -> {v['status']} {v['detail']}")
    # 4 sweep: a 10 mm cube turned about z at 1 mm from a wall -> min 1.0 at every angle where its corner is nearest
    wall = M.Mesh(M.box_tris([-50, 10, -50], [50, 20, 50]))
    cube = M.Mesh(M.box_tris([-5, -5, -5], [5, 5, 5]))
    sw = {"name": "cube", "pivot": np.array([0, 0, 0.0]), "axis": [0, 0, 1], "range_deg": [0, 90], "clear": 1.0, "exclude_r": 0.0}
    v = check_sweep("fixture", cube, (np.eye(3), [0, 0, 0]), wall, sw)   # corner at r 7.07 -> 10 - 7.07 = 2.93 at 45 deg
    good = v["status"] == V.PASS and abs(v["measured"] - (10 - 50 ** 0.5)) < 0.05
    v2 = check_sweep("fixture", cube, (np.eye(3), [0, 4.5, 0]), wall, dict(sw, range_deg=[0, 0]))
    good &= v2["status"] == V.FAIL
    ok &= good
    print(f"{'OK' if good else 'FAIL'}   sweep known answer {v['measured']} (want {10 - 50 ** 0.5:.3f}); touching cube -> {v2['status']}")
    print(f"head_checks selftest: {'OK' if ok else 'FAILED'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else 0)
