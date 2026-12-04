#!/usr/bin/env python3
"""Technical drawings (A3, third angle) of the track A parts for print review, made with solidcraft-cli (headless).

    .venv/bin/python tools/cad/sc_drawings.py                  # every part sc_build.py builds (recipes)
    .venv/bin/python tools/cad/sc_drawings.py P04 P06_foot     # parts whose name starts with these
    .venv/bin/python tools/cad/sc_drawings.py --keep DIR       # keep the work copies (.sc with the drawing) in DIR

Per part: track-a-cad/sc/<part>.sc is copied to a work folder (the repo design is never saved; the drawing lives
only in the copy) and drawn:
  - drawing.create (iso-a3-part, third angle), drawing.view.standard (front, top, right + iso pictorial) at the
    largest ISO 5455 scale at which all views, the sections and the note block fit the sheet (own packer, then
    drawing.view.move);
  - section views (drawing.view.section, full) through the thinnest load path, planes from the part's own
    SolidCraft parameters (SECTIONS below, why on the sheet); wall thicknesses on each section: the cut of the STL is
    scanned along both in-plane axes, the thinnest walls between two parallel faces get a `faces` dimension;
  - overall size (drawing.dimension.add overall), hole callouts (inspect.hole_stacks -> a radial dimension per hole
    group with the text "n x d THRU / DEPTH", purpose from the config key of that diameter; drawing.hole_callout
    is not available in this SolidCraft build), horn bolt circles (centre-to-centre of the opposite holes);
  - note block: material, print orientation and build-plate face (config print.parts, leader to the bed face),
    layer height / walls / infill (slicer profile + config), sliced mass (track-a-cad/out/slice_results.json),
    scale, sections, open items; title block (metadata, revision row, author "Pebble-Walker");
  - drawing.check per sheet -> docs/drawings/drawing_check.json; drawing.export -> docs/drawings/<part>.pdf + .svg.
Needs solidcraft-cli; trimesh + numpy (venv) for the section scan. Last line `sc_drawings: OK|FAILED`.
"""
import datetime
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sc_params  # noqa: E402
from print_analysis import Caster, BED_FACE, ORIENT, process_profile  # noqa: E402

ROOT = sc_params.ROOT
CAD = ROOT / "track-a-cad"
OUT = CAD / "out"
DOCS = ROOT / "docs/drawings"
CLI = shutil.which("solidcraft-cli") or "/Applications/SolidCraft.app/Contents/MacOS/solidcraft-cli"
SCALES = ["5:1", "2:1", "1:1", "1:2", "1:5", "1:10"]
SHEET = (420.0, 297.0)
FREE = (25.0, 14.0, 405.0, 283.0)          # x0, y0, x1, y1 inside the A3 border
TITLE = (228.0, 8.0, 412.0, 73.0)          # built-in title block keep-out (180 x 61 at the lower right)
M = 13.0                                   # paper room round a view for its dimensions
CAP = 2.5                                  # note text height
WALL_MAX = 15.0                            # a cut run longer than this is not a wall

# Section planes: (parent view, plane axis, expression in the part's SolidCraft parameters, why).
# front view: x = c (YZ cut) or z = c (XY cut); top view: x = c (YZ cut) or y = c (XZ cut).
SECTIONS = {
    "P04_thigh": [("front", "x", "0", "YZ at x 0: cheeks, box spine walls, both clevis plates, bearing seat and horn plate"),
                  ("front", "z", "zm2", "XY at the far M2 pair (zm2): servo pocket, cradle walls, cheeks"),
                  ("front", "z", "(zs0 + zs1)/2", "XY at mid spine: closed spine_wall box (bending, torsion)")],
    "P06_foot": [("front", "x", "0", "YZ at x 0: both tabs, tab roots, bearing seat, horn relief, plate"),
                 ("top", "y", "(py0 + py1)/2", "XZ mid horn tab: tab root fillets, horn bolt holes, block, ramp")],
    "P01_pelvis_base": [("top", "y", "hs", "XZ at the yaw axis (hs): pocket walls, cap boss columns, plate"),
                        ("top", "x", "(xa + xb)/2", "YZ mid pocket: plate roll path, rails, pocket walls")],
    "P01c_yaw_servo_cap": [("top", "y", "0", "XZ at y 0: cap plate and ribs (bending under the leg load)"),
                           ("top", "x", "cbx1", "YZ at the front boss (cbx1): boss, rim")],
    "P08_shell": [("front", "x", "0", "YZ at x 0: shell wall, lower band, crown"),
                  ("front", "z", "zw", "XY at the widest line (zw): plan wall")],
    "P11a_bench_clamp": [("top", "y", "0", "XZ at y 0: C-frame, jaws, nut trap, socket")],
    "P11b_bench_leg_mount": [("top", "y", "byc", "XZ through the socket block (byc)"),
                             ("top", "x", "bxc", "YZ through the socket block (bxc)")],
}
SECTIONS["P05_shin"] = SECTIONS["P04_thigh"]

# Hole purpose by the config key whose value equals the hole diameter (names only, values come from config).
HOLE_KEYS = [("print.insert_hole_m3", "M3 heat-set insert"), ("print.m3_clear", "M3 clearance"),
             ("print.m2_clear", "M2 clearance"), ("print.bearing_seat_d", "bearing seat (MF105ZZ, coupon C1)"),
             ("print.m5_clear", "M5 clearance"), ("print.m8_clear", "M8 clearance"),
             ("servo_sts3215.horn_relief_diameter", "horn screw relief"), ("pelvis.horn_hole_d", "horn / spline boss hole")]
NAMED = {(0, 1, 0): "front", (0, -1, 0): "back", (0, 0, -1): "top", (0, 0, 1): "bottom", (-1, 0, 0): "right", (1, 0, 0): "left"}


# ---------------------------------------------------------------- solidcraft-cli
def cli_run(design, cmds, save=True):
    """Run commands on a design (one CLI process); returns (results, error)."""
    with tempfile.TemporaryDirectory() as td:
        sp = Path(td) / "s.json"
        jo = Path(td) / "o.json"
        sp.write_text(json.dumps({"commands": cmds}))
        args = [CLI, "run", str(sp), "--in", str(design), "--results", "--json-out", str(jo), "--quiet"]
        if save:
            args += ["--save", str(design)]
        r = subprocess.run(args, capture_output=True, text=True, timeout=900)
        out = json.loads(jo.read_text()) if jo.exists() else None
        if r.returncode:
            err = out.get("error") if isinstance(out, dict) else None
            return (out.get("results") if isinstance(out, dict) else None), (err or (r.stderr or r.stdout).strip()[-800:])
        return out, None


class Drawing:
    """The drawing of a work copy; every call opens it first (ids are random, so each call reads them back)."""

    def __init__(self, design):
        self.design = design
        self.did = None
        self.log = []

    def run(self, cmds, save=True, need=True):
        pre = [{"command": "drawing.open", "params": {"drawing": self.did}}] if self.did else []
        res, err = cli_run(self.design, pre + cmds, save=save)
        if err:
            self.log.append({"cmds": [c["command"] for c in cmds], "error": err})
            if need:
                raise RuntimeError(f"{[c['command'] for c in cmds]}: {err}")
            return None
        return res[len(pre):]

    def one(self, cmd, params, save=True, need=True):
        r = self.run([{"command": cmd, "params": params}], save=save, need=need)
        return r[0] if r else None


# ---------------------------------------------------------------- geometry from the STL
def plane_basis(axis):
    """In-plane world axes of a cut square to `axis` ('x', 'y' or 'z')."""
    return {"x": (1, 2), "y": (0, 2), "z": (0, 1)}[axis]


def section_walls(mesh, axis, c, n_pick=4):
    """Thinnest walls between parallel faces on the cut axis = c: [(thickness, p_a, p_b)] (world points on the faces)."""
    k = "xyz".index(axis)
    nrm = np.zeros(3)
    nrm[k] = 1
    org = np.zeros(3)
    org[k] = c
    seg = trimesh.intersections.mesh_plane(mesh, nrm, org)
    if not len(seg):
        return []
    i1, i2 = plane_basis(axis)
    walls = {}
    for sa, la in ((i1, i2), (i2, i1)):           # scan along sa, lines at constant la
        a = seg[:, :, sa]
        b = seg[:, :, la]
        lo, hi = b.min(), b.max()
        for line in np.arange(math.floor(lo) + 0.25, hi, 0.5):
            m = (np.minimum(b[:, 0], b[:, 1]) < line) & (np.maximum(b[:, 0], b[:, 1]) > line)
            if m.sum() < 2:
                continue
            t = (line - b[m, 0]) / (b[m, 1] - b[m, 0])
            xs = np.sort(a[m, 0] + t * (a[m, 1] - a[m, 0]))
            if len(xs) % 2:
                continue
            for x0, x1 in zip(xs[0::2], xs[1::2]):
                L = x1 - x0
                if 0.3 < L <= WALL_MAX:
                    key = (sa, round(x0, 1), round(x1, 1))
                    walls.setdefault(key, []).append(line)
    cand = []
    for (sa, x0, x1), lines in walls.items():
        if len(lines) < 5 or len(lines) * 0.5 < 1.5 * (x1 - x0):   # a wall: >= 2.5 mm long and longer than 1.5 x thick
            continue
        mid = lines[len(lines) // 2]
        la = i2 if sa == i1 else i1
        pa = np.zeros(3)
        pb = np.zeros(3)
        pa[k] = pb[k] = c
        pa[sa], pb[sa] = x0, x1
        pa[la] = pb[la] = mid
        cand.append((round(x1 - x0, 2), pa, pb, len(lines)))
    cand.sort(key=lambda w: (w[0], -w[3]))
    picked = []
    for w in cand:
        if any(abs(w[0] - p[0]) < 0.05 for p in picked):
            continue
        picked.append(w)
        if len(picked) >= n_pick:
            break
    return [(w[0], w[1].tolist(), w[2].tolist()) for w in picked]


def view_size(direction, ext):
    """Paper size at 1:1 of a view along a named direction of an axis-aligned box ext = (X, Y, Z)."""
    X, Y, Z = ext
    return {"front": (X, Z), "back": (X, Z), "top": (X, Y), "bottom": (X, Y), "right": (Y, Z), "left": (Y, Z)}[direction]


# ---------------------------------------------------------------- layout
def overlaps(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def place(w, h, taken, target, step=2.5):
    """Bottom-left scan for a free w x h box on the sheet nearest to target (paper mm)."""
    best = None
    x0, y0, x1, y1 = FREE
    for y in np.arange(y0, y1 - h + 1e-6, step):
        for x in np.arange(x0, x1 - w + 1e-6, step):
            r = (x, y, x + w, y + h)
            if any(overlaps(r, t) for t in taken):
                continue
            d = math.hypot(x + w / 2 - target[0], y + h / 2 - target[1])
            if best is None or d < best[0]:
                best = (d, r)
    return best[1] if best else None


def notes_h(n):
    return n * CAP * 1.62 + 4


def chars_for(width):
    return int(width / (CAP * 0.80))   # measured: about 0.76 x cap per character


def layout(sizes, s, nlines):
    """sizes: {'front': (w,h), 'top', 'right', others...} at 1:1 (model mm); without 'front' the views are packed
    freely (second sheet). nlines(chars) = note lines at that width. The note block goes lower left, above the
    title block or upper left, whichever lets the views fit. Returns {name: centre, 'notes': (x, top y, width)} or None."""
    for x0, w, where in ((FREE[0], TITLE[0] - FREE[0] - 3, "low"), (TITLE[0] + 2, FREE[2] - TITLE[0] - 2, "title"),
                         (FREE[0], TITLE[0] - FREE[0] - 3, "high")):
        h = notes_h(nlines(chars_for(w)))
        if where == "low":
            nb = (x0, FREE[1], x0 + w, FREE[1] + h)
        elif where == "title":
            nb = (x0, TITLE[3] + 2, x0 + w, TITLE[3] + 2 + h)
        else:
            nb = (x0, FREE[3] - h, x0 + w, FREE[3])
        if nb[3] > FREE[3] or nb[1] < FREE[1]:
            continue
        got = _layout(sizes, s, nb)
        if not got and "iso" in sizes:                 # the pictorial may go one scale step smaller
            got = _layout(dict(sizes, iso=(sizes["iso"][0] / 2.5, sizes["iso"][1] / 2.5)), s, nb)
            if got:
                got["iso_smaller"] = True
        if got:
            got["notes"] = (nb[0], nb[3], w)
            return got
    return None


def _layout(sizes, s, nb):
    taken = [TITLE, nb]
    pos = {}
    if "front" not in sizes:
        got = pack(sizes, s, taken, [(FREE[0], FREE[3]), (FREE[2], FREE[3])])
        if got is None:
            return None
        pos.update(got)
        return pos
    fw, fh = sizes["front"][0] * s, sizes["front"][1] * s
    tw, th = sizes["top"][0] * s, sizes["top"][1] * s
    rw, rh = sizes["right"][0] * s, sizes["right"][1] * s
    bw = max(fw, tw) + 2 * M + rw + 2 * M
    bh = max(fh, rh) + 2 * M + th + 2 * M
    blk = place(bw, bh, taken, (FREE[0], FREE[3]))
    if not blk:
        return None
    cx = blk[0] + M + max(fw, tw) / 2
    cy = blk[1] + M + max(fh, rh) / 2
    pos["front"] = (cx, cy)
    pos["top"] = (cx, cy + max(fh, rh) / 2 + 2 * M + th / 2)
    pos["right"] = (cx + max(fw, tw) / 2 + 2 * M + rw / 2, cy)
    taken += [(blk[0], blk[1], blk[0] + max(fw, tw) + 2 * M, blk[1] + max(fh, rh) + 2 * M),
              (blk[0], blk[1] + max(fh, rh) + 2 * M, blk[0] + tw + 2 * M + max(0, fw - tw), blk[3]),
              (blk[0] + max(fw, tw) + 2 * M, blk[1], blk[0] + max(fw, tw) + 4 * M + rw, blk[1] + rh + 2 * M)]
    rest = {k: v for k, v in sizes.items() if k not in ("front", "top", "right")}
    got = pack(rest, s, taken, [(cx + fw, cy + fh), (FREE[2], FREE[3]), (FREE[2], TITLE[3]), (FREE[0], FREE[1])])
    if got is None:
        return None
    pos.update(got)
    return pos


def pack(items, s, taken, targets):
    """Place the boxes (largest first) each nearest to one target; try each target until all fit."""
    order = sorted(items.items(), key=lambda kv: -(kv[1][0] + 2 * M / s) * (kv[1][1] + 2 * M / s))
    for tg in targets:
        tk = list(taken)
        out = {}
        for name, (w, h) in order:
            r = place(w * s + 2 * M, h * s + 2 * M, tk, tg)
            if not r:
                break
            tk.append(r)
            out[name] = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
        if len(out) == len(order):
            return out
    return None


def scale_factor(text):
    a, b = text.split(":")
    return float(a) / float(b)


# ---------------------------------------------------------------- one part
def config_hole_labels(cfg):
    out = []
    for path, label in HOLE_KEYS:
        try:
            out.append((float(sc_params.lookup(cfg, path)), label, path))
        except Exception:
            pass
    return out


def hole_label(d, labels):
    for v, label, path in labels:
        if abs(v - d) < 0.011:
            return f"{label} ({path})"
    return ""


def inside(caster, p):
    """Point in the solid: the first face a ray meets faces away from the ray (normal along it)."""
    d = np.array([0.5773, 0.5774, 0.5773])
    d /= np.linalg.norm(d)
    t, j = caster.first_hit(p, d, 1000.0, index=True)
    return j >= 0 and float(caster.n[j] @ d) > 0


def hole_groups(holes, caster, bbox_lo, bbox_hi):
    """Group lone holes by (d, axis, depth); each hole gets its visible end and the view direction that sees it."""
    groups = {}
    for h in holes:
        ax = np.array(h["axis"], float)
        at = np.array(h["at"], float)
        r = h["d_mm"] / 2
        u = np.cross(ax, [0, 0, 1.0])
        if np.linalg.norm(u) < 1e-6:
            u = np.cross(ax, [1.0, 0, 0])
        u /= np.linalg.norm(u)
        start, end = at, at + ax * h["depth_mm"]
        through = not inside(caster, end + ax * 0.3)
        ends = [(start, -ax)] + ([(end, ax)] if through else [])
        vis = None
        for p, out in ends:
            e = p + u * r
            if caster.first_hit(e + out * 0.05, out, 1000.0) >= 1000.0:   # nothing in front of the edge
                vis = (e.tolist(), (-out).round(6).tolist(), p.tolist())
                break
        key = (round(h["d_mm"], 2), tuple(np.round(np.abs(ax), 3)), round(h["depth_mm"], 2), through)
        groups.setdefault(key, []).append({"at": at.tolist(), "vis": vis, "axis": ax.tolist(), "r": r, "u": u.tolist()})
    return groups


def bolt_circle(members):
    """Centre-to-centre pair of opposite holes when >= 3 holes lie on one circle: (diameter, a_edge, b_edge)."""
    if len(members) < 3:
        return None
    c = np.array([m["at"] for m in members])
    ax = np.array(members[0]["axis"], float)
    if np.ptp(c @ ax) > 0.05:                 # entries in one plane square to the axis
        return None
    cen = c.mean(axis=0)
    rr = np.linalg.norm(c - cen, axis=1)
    if rr.std() > 0.05 or rr.mean() < 1:
        return None
    u = (c[0] - cen) / np.linalg.norm(c[0] - cen)
    w = np.cross(ax, u)
    ang = np.sort(np.degrees(np.arctan2((c - cen) @ w, (c - cen) @ u)) % 360)
    gaps = np.diff(np.append(ang, ang[0] + 360))
    if np.ptp(gaps) > 0.5:                    # equally spaced on the circle
        return None
    best = None
    for i in range(len(c)):
        for j in range(i + 1, len(c)):
            dd = np.linalg.norm(c[i] - c[j])
            if best is None or dd > best[0]:
                best = (dd, i, j)
    if abs(best[0] - 2 * rr.mean()) > 0.05:
        return None
    return round(2 * rr.mean(), 2), members[best[1]], members[best[2]]


def git_rev():
    r = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%h", "--", "track-a-cad/sc"], capture_output=True, text=True)
    return r.stdout.strip() or "unknown"


def knee_contact():
    """joint.find_limits on the leg assembly (read only): {joint: (min, max)}."""
    leg = CAD / "sc/leg_assembly.sc"
    if not leg.exists():
        return {}
    res, err = cli_run(leg, [{"command": "joint.find_limits", "params": {"joint": j}} for j in ("knee", "ankle")], save=False)
    if err or not res:
        return {}
    return {j: (r["values"][0]["min"], r["values"][0]["max"]) for j, r in zip(("knee", "ankle"), res)}


def notes_text(part, cfg, prof, pp, sl, s_text, secs, holes_txt, limits, bbox, extra):
    t = []
    pr = cfg["print"]
    t.append(f"PEBBLE-WALKER {part}: print review drawing, generated by tools/cad/sc_drawings.py from track-a-cad/sc/{part}.sc "
             f"(commit {git_rev()}). Units mm. THIRD ANGLE PROJECTION. Scale {s_text}.")
    t.append(f"Overall (SolidCraft bbox): {bbox[0]:.1f} x {bbox[1]:.1f} x {bbox[2]:.1f} mm (X x Y x Z, part frame).")
    orient = prof.get("orient", "z_up")
    t.append(f"MATERIAL {prof.get('material', '?')}; Bambu P1S 0.4 nozzle. PRINT ORIENTATION {orient}: {BED_FACE[orient]} ON THE "
             f"BUILD PLATE (config print.parts.{part}.orient). Supports: {prof.get('supports', '?')}.")
    t.append(f"Layer {pp['layer_height']:.2f} mm, {prof.get('walls', '?')} walls ({pp['outer_wall_line_width']}/"
             f"{pp['inner_wall_line_width']} mm lines), {prof.get('infill_pct', '?')} % gyroid; profile: {pp['source']}.")
    if sl:
        ms = f"SLICED MASS {sl['part_g']} g part, {sl['minutes']} min"
        if sl.get("with_supports_g"):
            ms += f"; {sl['with_supports_g']} g / {sl['with_supports_min']} min with supports"
        t.append(ms + " (Bambu Studio CLI, track-a-cad/out/slice_results.json).")
    else:
        t.append("SLICED MASS: not in slice_results.json (run tools/cad/slice_mass.py).")
    t.append(f"Clearances from config: print.clearance {pr['clearance']} per side; holes: {holes_txt}.")
    for letter, why in secs:
        t.append(f"SECTION {letter}: {why}. Wall dimensions = thinnest walls between parallel faces in that cut.")
    if limits.get("knee") and part in ("P04_thigh", "P05_shin"):
        lo, hi = limits["knee"]
        t.append(f"KNEE: links touch at {lo:.1f} / {hi:.1f} deg (leg assembly joint.find_limits), config limit "
                 f"{cfg['joint_limits_deg']['knee']} deg: open decision O18 (D10 chamfer stopped).")
    if part in ("P04_thigh", "P05_shin", "P06_foot", "P01_pelvis_base", "P01c_yaw_servo_cap", "P11b_bench_leg_mount"):
        t.append("UNVERIFIED: servo-dependent sizes (body, axis_from_shaft_end, M2 grids, horn, connector window) until servo #1 is measured.")
    t += extra
    return t


def sec_note(part, scale, letters):
    return ([f"{part} sheet 2: section views at {scale}; wall dimensions = thinnest walls between parallel faces in each cut."]
            + [f"SECTION {a}: {w}." for a, w in letters])


def wrap(lines, width):
    out = []
    for ln in lines:
        while len(ln) > width:
            cut = ln.rfind(" ", 0, width)
            cut = cut if cut > 20 else width
            out.append(ln[:cut])
            ln = "   " + ln[cut:].lstrip()
        out.append(ln)
    return out


def draw_part(part, cfg, work, pp, slices, limits, today):
    src = CAD / "sc" / f"{part}.sc"
    stl = OUT / f"{part}.stl"
    design = work / f"{part}.sc"
    shutil.copy2(src, design)
    report = {"part": part, "steps": [], "failed": []}
    prof = cfg["print"]["parts"].get(part, {"orient": "z_up"})
    mesh = trimesh.load(stl, force="mesh")
    caster = Caster(mesh.triangles)
    lo, hi = mesh.bounds
    ext = hi - lo

    # model facts
    base, err = cli_run(design, [{"command": "inspect.hole_stacks", "params": {}},
                                 {"command": "inspect.measure", "params": {"names_only": True}},
                                 {"command": "parameters.list", "params": {}}], save=False)
    if err:
        raise RuntimeError(f"model facts: {err}")
    holes = base[0].get("lone", []) + [dict(body=l["body"], d_mm=l["d_mm"], at=s["start"], axis=s["axis"], depth_mm=l["t"][1] - l["t"][0])
                                        for s in base[0].get("stacks", []) for l in s["layers"]]
    bodies = [b["name"] for b in base[1].get("bodies", [])] or ["Part"]
    body = bodies[0]
    pvals = {p["name"]: float(p["value"]) for p in base[2].get("parameters", []) if isinstance(p.get("value"), (int, float))}
    groups = hole_groups(holes, caster, lo, hi)
    labels = config_hole_labels(cfg)

    # sections
    secs = []
    for parent, axis, expr, why in SECTIONS.get(part, [("front", "x", str(round((lo[0] + hi[0]) / 2, 2)), "YZ at the bbox centre (default)")]):
        try:
            c = float(eval(expr, {"__builtins__": {}}, dict(pvals, sqrt=math.sqrt)))
        except Exception as e:
            report["failed"].append(f"section {expr}: {e}")
            continue
        secs.append({"parent": parent, "axis": axis, "c": c, "why": why + f" ({axis} = {c:.2f})"})
    # extra views for holes no standard view sees
    std_dirs = {"front": (0, 1, 0), "top": (0, 0, -1), "right": (-1, 0, 0)}
    extra_views = []
    for key, mem in groups.items():
        v = mem[0]["vis"]
        if not v:
            continue
        nm = NAMED.get(tuple(int(round(x)) for x in v[1]))
        if nm and nm not in std_dirs and nm not in extra_views:
            extra_views.append(nm)

    sizes = {"front": view_size("front", ext), "top": view_size("top", ext), "right": view_size("right", ext)}
    X, Y, Z = ext
    sizes["iso"] = (0.7071 * (X + Y), 0.4082 * (X + Y) + 0.8165 * Z)
    for i, sc in enumerate(secs):
        if sc["parent"] == "front":
            sizes[f"sec{i}"] = (Y, Z) if sc["axis"] == "x" else (X, Y)
        else:
            sizes[f"sec{i}"] = (Z, Y) if sc["axis"] == "x" else (X, Z)   # x cut from the top view lies on its side
    for nm in extra_views:
        sizes[nm] = view_size(nm, ext)

    # holes text for the notes (numbers from inspect.hole_stacks)
    htxt = []
    for (d, axk, depth, thru), mem in sorted(groups.items()):
        lab = hole_label(d, labels)
        htxt.append(f"{len(mem)}x Ø{d:.2f} {'THRU' if thru else f'DEPTH {depth:.1f}'}" + (f" = {lab}" if lab else ""))
    holes_txt = "; ".join(htxt) if htxt else "none"

    sl = slices.get(part)
    sec_letters = [(chr(65 + i), s_["why"]) for i, s_ in enumerate(secs)]

    def n_notes(with_secs):
        return lambda ch: len(wrap(notes_text(part, cfg, prof, pp, sl, "1:10 (all views; iso 1:10; sections 1:10 on sheet 2)",
                                              sec_letters if with_secs else [], holes_txt, limits, ext,
                                              [] if with_secs else ["SECTIONS on sheet 2."]), ch)) + 1

    def n_sec(ch):
        return len(wrap(sec_note(part, "1:10", sec_letters), ch)) + 1

    s1 = {k: v for k, v in sizes.items() if not k.startswith("sec")}
    s2 = {k: v for k, v in sizes.items() if k.startswith("sec")}
    one = next(((st_, p_) for st_ in SCALES if (p_ := layout(sizes, scale_factor(st_), n_notes(True)))), None)
    two = None
    if s2:
        for st_ in SCALES:
            p1 = layout(s1, scale_factor(st_), n_notes(False))
            p2 = layout(s2, scale_factor(st_), n_sec) if p1 else None
            if p1 and p2:
                two = (st_, p1, p2)
                break
    st2 = None
    if two and (not one or scale_factor(two[0]) > scale_factor(one[0])):
        st, pos, pos2 = two
        report["sheets"] = 2
        n2 = n_sec
        for st_ in SCALES:                          # the sections get the largest scale sheet 2 takes
            if scale_factor(st_) < scale_factor(st):
                break
            p2 = layout(s2, scale_factor(st_), n2)
            if p2:
                st2, pos2 = st_, p2
                break
    elif one:
        st, pos = one
        pos2 = None
        report["sheets"] = 1
    else:
        st, pos, pos2 = SCALES[-1], None, None
        report["failed"].append("layout: nothing fits A3 at 1:10")
    s = scale_factor(st)
    report["scale"] = st

    D = Drawing(design)
    dr = D.one("drawing.create", {"name": part, "template": "iso-a3-part", "projection": "third", "units": "mm"})
    D.did = dr["id"]
    sheet = dr["sheets"][0]["id"]
    sv = D.one("drawing.view.standard", {"sheet": sheet, "scale": st, "gap_mm": 2 * M, "iso": True})
    views = {"front": sv["view"], "top": sv["top"], "right": sv["right"], "iso": sv["iso"]}
    report["steps"].append(f"drawing.view.standard {st}: ok")
    # sections
    for i, sc in enumerate(secs):
        par = views[sc["parent"]]
        c = sc["c"]
        if sc["parent"] == "front":       # plane coords (X, Z)
            pts = [[c, lo[2] - 5], [c, hi[2] + 5]] if sc["axis"] == "x" else [[lo[0] - 5, c], [hi[0] + 5, c]]
        else:                             # top: (X, Y)
            pts = [[c, lo[1] - 5], [c, hi[1] + 5]] if sc["axis"] == "x" else [[lo[0] - 5, c], [hi[0] + 5, c]]
        r = None
        for dc in (0.0, 0.5, -0.5, 1.5, 5.0, -5.0, 10.0, 20.0, 30.0):   # a cut SolidCraft cannot hatch (open fill loop) is moved
            p_ = [[q[0] + (dc if (sc["axis"] == "x") else 0), q[1] + (dc if sc["axis"] != "x" else 0)] for q in pts]
            probe = D.run([{"command": "drawing.view.section", "params": {"parent": par, "line": {"kind": "full", "points": p_,
                                                                                                    "arrows": "left"}}},
                           {"command": "drawing.export", "params": {"sheet": sheet, "format": "png", "dpi": 25,
                                                                    "path": str(work / "probe.png")}}], save=False, need=False)
            if probe is None:
                continue
            r = D.one("drawing.view.section", {"parent": par, "line": {"kind": "full", "points": p_, "arrows": "left"}}, need=False)
            if r and dc:
                sc["c"] = c + dc
                sc["why"] += f", moved {dc:+.1f} mm: SolidCraft could not hatch the cut at {c:.2f}"
            break
        if r:
            views[f"sec{i}"] = r["view"]
            sc["letter"] = r.get("letter")
            report["steps"].append(f"section {r.get('letter')} {sc['axis']}={c:.2f}: ok")
        else:
            report["failed"].append(f"section {sc['axis']}={c:.2f}: {D.log[-1]['error']}")
    for nm in extra_views:
        r = D.one("drawing.view.base", {"sheet": sheet, "view": nm, "scale": st}, need=False)
        if r:
            views[nm] = r["view"]
            report["steps"].append(f"extra {nm} view for hole callouts: ok")
        else:
            report["failed"].append(f"extra {nm} view: {D.log[-1]['error']}")
    # layout
    if pos:
        D.one("drawing.view.move", {"view": views["front"], "to_mm": list(pos["front"])})
        D.one("drawing.view.move", {"view": views["top"], "to_mm": list(pos["top"])})       # moves along its free axis
        D.one("drawing.view.move", {"view": views["right"], "to_mm": list(pos["right"])})
        for nm, v in views.items():
            if nm in ("front", "top", "right") or nm not in pos:
                continue
            D.one("drawing.view.move", {"view": v, "to_mm": list(pos[nm]), "break_alignment": True}, need=False)
    if pos and pos.get("iso_smaller"):
        st_iso = SCALES[min(SCALES.index(st) + 1, len(SCALES) - 1)]
        if D.one("drawing.view.edit", {"view": views["iso"], "set": {"scale": st_iso}}, need=False):
            D.one("drawing.view.move", {"view": views["iso"], "to_mm": list(pos["iso"]), "break_alignment": True}, need=False)
            report["iso_scale"] = st_iso
    sheets = [sheet]
    if pos2 and not any(k.startswith("sec") for k in views):
        pos2 = None                                    # no section could be drawn: no second sheet
    if pos2:
        sh2 = D.one("drawing.sheet.add", {"name": "Sheet 2 sections", "size": {"standard": "a3"}, "orientation": "landscape",
                                          "title_block": "built-in"})["sheet"]
        sheets.append(sh2)
        for nm, v in views.items():
            if nm in pos2:
                D.one("drawing.view.move_to_sheet", {"view": v, "sheet": sh2, "position_mm": list(pos2[nm]), "break_alignment": True},
                      need=False)
                if st2 and st2 != st:
                    if D.one("drawing.view.edit", {"view": v, "set": {"scale": st2}}, need=False):
                        D.one("drawing.view.move", {"view": v, "to_mm": list(pos2[nm]), "break_alignment": True}, need=False)
                    else:
                        report["failed"].append(f"section scale {st2}: {D.log[-1]['error']}")
        report["scale2"] = st2 or st

    # dimensions
    dims = []

    def dim(view, kind, why, **kw):
        p = {"view": view, "kind": kind}
        p.update(kw)
        r = D.one("drawing.dimension.add", p, need=False)
        if r:
            dims.append((why, r.get("text") or r.get("measured_text")))
            return r
        report["failed"].append(f"dim {why}: {D.log[-1]['error'][:200] if isinstance(D.log[-1]['error'], str) else D.log[-1]['error']}")
        return None

    bnd = {}       # paper boundary (xmin, ymin, xmax, ymax) per view
    for nm, v in views.items():
        b = D.one("drawing.view.inspect", {"view": v}, save=False, need=False)
        if b:
            bnd[nm] = tuple(b["boundary_mm"]["min"]) + tuple(b["boundary_mm"]["max"])

    def below(vn):
        b = bnd[vn]
        return [(b[0] + b[2]) / 2, b[1] - 7]

    def left(vn):
        b = bnd[vn]
        return [b[0] - 7, (b[1] + b[3]) / 2]

    dim(views["front"], {"overall": {"body": body, "direction": "horizontal"}}, "overall X (front)", decimals=1,
        line_through_mm=below("front"))
    for vn in ("front", "right"):       # a round top (tab, clevis) bulges past the flat faces: try the next view
        n0 = len(report["failed"])
        if dim(views[vn], {"overall": {"body": body, "direction": "vertical"}}, f"overall Z ({vn})", decimals=1,
               line_through_mm=left(vn)):
            del report["failed"][n0:]
            break
    dim(views["top"], {"overall": {"body": body, "direction": "vertical"}}, "overall Y (top)", decimals=1, line_through_mm=left("top"))
    stack = {}
    view_dir = {"front": (0, 1, 0), "top": (0, 0, -1), "right": (-1, 0, 0)}
    for nm in extra_views:
        view_dir[nm] = [k for k, v in NAMED.items() if v == nm][0]
    for (d, axk, depth, thru), mem in sorted(groups.items()):
        v = mem[0]["vis"]
        lab = hole_label(d, labels)
        short = lab.split(" (")[0] if lab else ""
        txt = f"{len(mem)}x {{value}} {'THRU' if thru else f'DEPTH {depth:.1f}'}" + (f" {short}" if short else "")
        if not v:
            report["failed"].append(f"hole callout D{d}: no unobstructed end (callout in notes only)")
            continue
        vd = tuple(int(round(x)) for x in v[1])
        vn = next((n for n, dd in view_dir.items() if tuple(dd) == vd), None)
        if not vn:
            report["failed"].append(f"hole callout D{d}: axis {vd} not along a view (callout in notes only)")
            continue
        i = stack.get(vn, 0)
        stack[vn] = i + 1
        b = bnd[vn]
        # callout texts stacked above the view (paper mm) so they do not sit on each other or on the part
        dim(views[vn], {"radial": {"edge": v[0], "diameter": True}}, f"hole {len(mem)}x Ø{d}", override_text=txt, decimals=2,
            text_to_mm=[(b[0] + b[2]) / 2, b[3] + 3 + 4.5 * i])
        bc = bolt_circle(mem)
        if bc and bc[1]["vis"] and bc[2]["vis"]:
            dim(views[vn], {"linear": {"a": {"centre": bc[1]["vis"][0]}, "b": {"centre": bc[2]["vis"][0]}}},
                f"bolt circle {bc[0]}", override_text="BC {value}", decimals=2)
    # walls on the sections
    for i, sc in enumerate(secs):
        if f"sec{i}" not in views:
            continue
        curved = []
        for t, pa, pb in section_walls(mesh, sc["axis"], sc["c"]):
            if not dim(views[f"sec{i}"], {"faces": {"a": pa, "b": pb}}, f"wall {t} section {sc.get('letter')}", decimals=2,
                       offset_mm=8):
                curved.append(f"{t:.2f} at {[round(x, 1) for x in pa]}")
        if curved:      # a curved wall takes no faces dimension: its scanned thickness goes into the section note
            sc["why"] += "; walls on curved faces (STL cut scan, not dimensioned): " + ", ".join(curved)

    # build plate leader: a corner of the bed face in the front view (or the iso)
    R = ORIENT[prof.get("orient", "z_up")]
    up_part = R.T @ np.array([0, 0, 1.0])
    k = int(np.argmax(np.abs(up_part)))
    sgn = np.sign(up_part[k])
    bed_c = lo[k] if sgn > 0 else hi[k]
    vtx = mesh.vertices[np.abs(mesh.vertices[:, k] - bed_c) < 1e-3]
    leader_ok = False
    for vn in ("front", "top", "right", "iso"):
        if not len(vtx):
            break
        # corners on the outline of the bed face: extremes of the bed-face vertices (an STL vertex there is a model corner
        # when it lies on two edges; try a few)
        b = D.one("drawing.view.inspect", {"view": views[vn]}, save=False)["boundary_mm"]
        at = [-(b["max"][0] - b["min"][0]) / 2, -(b["max"][1] - b["min"][1]) / 2 - 11]   # below the view, from its centre
        cands = []
        for ax_ in range(3):
            if ax_ != k:
                cands += [vtx[np.argmin(vtx[:, ax_])], vtx[np.argmax(vtx[:, ax_])]]
        for corner in cands:
            r = D.one("drawing.note.add", {"anchor": {"corner": {"view": views[vn], "corner": corner.tolist()}}, "at": at,
                                           "content": f"BUILD PLATE: {BED_FACE[prof.get('orient', 'z_up')]}", "cap_mm": 3.0,
                                           "align": "left"}, need=False)
            if r:
                break
        if r:
            leader_ok = True
            report["steps"].append(f"build-plate leader on {vn}: ok")
            break
    if not leader_ok:
        report["failed"].append("build-plate leader: no corner accepted (stated in the notes)")

    # notes and title block
    sl_ = [(s_.get("letter") or "?", s_["why"]) for s_ in secs if "letter" in s_]
    scale_txt = st + " (all views" + (f"; iso {report['iso_scale']}" if report.get("iso_scale") else "") + \
        (f"; sections {report.get('scale2', st)} on sheet 2" if pos2 else "") + ")"
    lines = wrap(notes_text(part, cfg, prof, pp, sl, scale_txt, [] if pos2 else sl_, holes_txt, limits, ext,
                            ["SECTIONS on sheet 2."] if pos2 else []), chars_for(pos["notes"][2]) if pos else 110)
    if pos2:
        l2 = wrap(sec_note(part, report.get("scale2", st), sl_), chars_for(pos2["notes"][2]))
        for i, ln in enumerate(l2):
            D.one("drawing.note.add", {"anchor": {"sheet": sheets[1]}, "at": [pos2["notes"][0], pos2["notes"][1] - CAP * 1.62 * (i + 1)],
                                       "content": ln, "cap_mm": CAP})
    if pos:
        # one note per line: a long note exceeds the sketch curve limit (20000) and is left out of the export
        for i, ln in enumerate(lines):
            D.one("drawing.note.add", {"anchor": {"sheet": sheet}, "at": [pos["notes"][0], pos["notes"][1] - CAP * 1.62 * (i + 1)],
                                       "content": ln, "cap_mm": CAP})
    mat = prof.get("material", "")
    D.one("document.metadata.set", {"values": {"material": f"{mat} (Bambu), FDM", "finish": f"as printed, {prof.get('orient')} "
                                               f"({BED_FACE[prof.get('orient', 'z_up')]} on plate)", "organization": "Pebble-Walker",
                                               "author": "Pebble-Walker", "part_number": part, "project": "Pebble-Walker"}}, need=False)
    D.one("drawing.properties.set", {"values": {"part_number": part, "organization": "Pebble-Walker", "author": "Pebble-Walker",
                                                "material": f"{mat} (Bambu), FDM", "project": "Pebble-Walker"}}, need=False)
    D.one("drawing.revision.add", {"set": {"revision": "A", "description": "generated for print review (sc_drawings.py)",
                                           "designer": "Pebble-Walker", "checker": "-", "date": today}}, need=False)
    ov = {"document_status": "for review", "department": "track A CAD", "title": part,
          "material": f"{mat} (Bambu), FDM", "finish": f"as printed; {BED_FACE[prof.get('orient', 'z_up')]} on plate"}
    if sl:
        ov["mass"] = f"{sl['part_g']} g sliced"
    for k, sh in enumerate(sheets):
        # the scale cell stays empty when one view has another scale (smaller iso): type the main scale
        o = dict(ov, scale=st) if k == 0 and report.get("iso_scale") else ov
        D.one("drawing.sheet.set", {"sheet": sh, "title_block_overrides": o}, need=False)

    # check + export (pdf: every sheet, one page each; svg: one file per sheet)
    chk = {}
    for k, sh in enumerate(sheets):
        chk[f"sheet{k + 1}"] = D.one("drawing.check", {"sheet": sh}, save=False, need=False) or {"error": D.log[-1]["error"]}
    DOCS.mkdir(parents=True, exist_ok=True)
    for f in DOCS.glob(f"{part}_sheet*.svg"):          # stale extra sheets of an earlier run
        f.unlink()
    files = [DOCS / f"{part}.pdf"]
    r = D.one("drawing.export", {"format": "pdf", "sheets": sheets, "path": str(files[0])}, save=False, need=False)
    if not r:
        report["failed"].append(f"export pdf: {D.log[-1]['error']}")
    for k, sh in enumerate(sheets):
        f = DOCS / (f"{part}.svg" if k == 0 else f"{part}_sheet{k + 1}.svg")
        files.append(f)
        if not D.one("drawing.export", {"sheet": sh, "format": "svg", "path": str(f)}, save=False, need=False):
            report["failed"].append(f"export svg sheet {k + 1}: {D.log[-1]['error']}")
        D.one("drawing.export", {"sheet": sh, "format": "png", "path": str(work / f"{part}_preview{k + 1}.png"), "dpi": 110},
              save=False, need=False)
    for f in files:
        if f.exists():
            scrub(f)
    report["files"] = [f.name for f in files if f.exists()]
    report["dims"] = dims
    report["check"] = chk
    report["views"] = list(views)
    return report


def scrub(path):
    """No home paths or user names in an exported file (public repo)."""
    b = path.read_bytes()
    nb = re.sub(rb"/(Users|home)/[A-Za-z0-9._-]+", b"~", b)
    if nb != b:
        path.write_bytes(nb)


def summarise_check(chk):
    """Per sheet: findings by kind and the coverage counts."""
    out, counts, cov = [], {}, {}
    for sh, c in chk.items():
        cn = {x["kind"]: x["count"] for x in c.get("counts", [])}
        cv = {x["state"]: x["count"] for x in c.get("coverage_counts", [])}
        counts[sh], cov[sh] = cn, cv
        out.append(f"{sh}: " + (", ".join(f"{k} {v}" for k, v in sorted(cn.items())) or "0 findings"))
    return "; ".join(out), counts, cov


def main(argv):
    keep = None
    if "--keep" in argv:
        keep = Path(argv[argv.index("--keep") + 1])
        argv = [a for a in argv if a not in ("--keep", str(keep))]
    cfg = sc_params.load_cfg()
    parts = sorted(r.stem for r in sc_params.RECIPES.glob("*.json") if not r.name.startswith("_"))
    sel = [a for a in argv if not a.startswith("-")]
    if sel:
        parts = [p for p in parts if any(p.startswith(x) for x in sel)]
    slices = json.loads((OUT / "slice_results.json").read_text()) if (OUT / "slice_results.json").exists() else {}
    pp = process_profile()
    limits = knee_contact()
    today = datetime.date.today().isoformat()
    work = Path(tempfile.mkdtemp(prefix="sc_drawings_")) if keep is None else keep
    work.mkdir(parents=True, exist_ok=True)
    cj = DOCS / "drawing_check.json"
    allchk = json.loads(cj.read_text()) if cj.exists() else {}
    fail = False
    for part in parts:
        if not (CAD / "sc" / f"{part}.sc").exists() or not (OUT / f"{part}.stl").exists():
            print(f"MISSING {part}: no .sc or STL (run sc_build.py)")
            fail = True
            continue
        try:
            rep = draw_part(part, cfg, work, pp, slices, limits, today)
        except Exception as e:
            print(f"FAIL    {part}: {e}")
            fail = True
            continue
        summ, counts, cov = summarise_check(rep["check"])
        sizes = {f: (DOCS / f).stat().st_size for f in rep.get("files", [])}
        allchk[part] = {"summary": summ, "counts": counts, "coverage_counts": cov, "scale": rep["scale"],
                        "findings": {sh: [{k: f.get(k) for k in ("kind", "why")} | {"object": f.get("object", {}).get("kind")}
                                          for f in c.get("findings", [])] for sh, c in rep["check"].items()},
                        "sheets": rep.get("sheets"), "files": rep.get("files"),
                        "dimensions": [f"{w}: {t}" for w, t in rep["dims"]], "not_drawn": rep["failed"], "bytes": sizes}
        big = [f for f, b in sizes.items() if b > 2 * 1024 * 1024]
        st = "OK" if f"{part}.pdf" in sizes and not big and not any(x.startswith("export") for x in rep["failed"]) else "FAIL"
        fail |= st == "FAIL"
        print(f"{st:7s} {part:22s} scale {rep['scale']:5s} views {len(rep['views'])} dims {len(rep['dims'])} "
              f"drawing.check {summ}; files " + ", ".join(f"{f} {b // 1024} kB" for f, b in sizes.items()))
        for x in rep["failed"]:
            print(f"        not drawn: {x}")
    if limits:
        allchk["_joint_contact_deg"] = {j: [round(a, 1), round(b, 1)] for j, (a, b) in limits.items()}
        allchk["_joint_contact_deg"]["source"] = "joint.find_limits on track-a-cad/sc/leg_assembly.sc (read only)"
    cj.write_text(json.dumps(dict(sorted(allchk.items())), indent=1) + "\n")
    if keep is None:
        shutil.rmtree(work, ignore_errors=True)
    print("sc_drawings: " + ("FAILED" if fail else "OK"))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
