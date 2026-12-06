#!/usr/bin/env python3
"""Technical drawings (A3, third angle) of the track A parts for print review, made with solidcraft-cli (headless).

    .venv/bin/python tools/cad/sc_drawings.py                  # every part sc_build.py builds (recipes)
    .venv/bin/python tools/cad/sc_drawings.py P04 P06_foot     # parts whose name starts with these
    .venv/bin/python tools/cad/sc_drawings.py --keep DIR       # keep the work copies (.sc with the drawing) in DIR

Per part: track-a-cad/sc/<part>.sc is copied to a work folder (the repo design is never saved; the drawing lives
only in the copy) and drawn:
  - drawing.create (iso-a3-part, third angle), drawing.view.standard (front, top, right + iso pictorial) at the
    largest ISO 5455 scale at which all views, the sections and the note block fit the sheet (own packer, then
    drawing.view.move); an extra view for holes no standard view sees is projected in its third-angle place
    (back right of the right view, bottom below the front) when it fits, else placed freely and labelled so;
  - section views (drawing.view.section, full) through the thinnest load path, planes from the part's own
    SolidCraft parameters (SECTIONS below), each labelled SECTION X-X by a note under it; wall thicknesses on each
    section: the cut of the STL is scanned along both in-plane axes, the thinnest walls get a `faces` dimension;
  - datums, origin marks and joint dimensions (DATUMS below: picks are expressions in the part's SolidCraft
    parameters; centre marks, notes with leaders, linear / radial / faces dimensions); a request the tool refuses
    is listed on the sheet as NOT DIMENSIONED with the tool's reason, never drawn by hand;
  - holes: inspect.hole_stacks, each hole named by the recipe step that cut it (out/sc_scripts/<part>.json: the
    solid.cylinder cut and its circular patterns, matched by axis and diameter; its config keys) and grouped per
    interface (config drawing.interfaces); one callout per interface (radial dimension, text "n x {value} THRU
    label"; drawing.hole_callout is not available in this SolidCraft build), positions from the datum hole and the
    hole spacing, bolt circles (centre-to-centre of the opposite holes);
  - note block: quantity and L/R, datums, material, printer and process (Bambu profile), orientation, build
    direction, supports (config or the open decision in config drawing.support_decisions) and support zones (flat
    ceilings of print_analysis.ceilings, leaders on the sheet), masses with and without supports
    (track-a-cad/out/slice_results.json), hardware (config drawing.hardware, quantities from the holes, grips from
    config), tolerances (config drawing.general_tolerance / functional_tolerance), CAD gate rows of the part
    (track-a-cad/out/cad_gate.json: KNOWN rows, joint ranges), UNVERIFIED servo keys the recipe reads;
    title block (document type and general tolerance from config, revision = config revision);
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
from print_analysis import Caster, BED_FACE, ORIENT, process_profile, ceilings, gate_verdict  # noqa: E402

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
# a cut SolidCraft cannot hatch (open fill loop) is moved by these steps (mm), first that exports wins
SECTION_MOVES = (0.0, 0.5, -0.5, 1.5, -1.5, 5.0, -5.0, 10.0, -10.0, 20.0, -20.0, 30.0, -35.0)   # -35: P08 z 40 -> 5, the only plan cut it hatches

# Datums, origin marks and joint dimensions. Picks are [x, y, z] expressions in the part's SolidCraft parameters:
# ("pt", p) a point on an edge or a vertex, ("centre", p) a point on a circle or arc edge (its centre), ("face", p)
# a point on a face; ("hole", label, "max_y" | "first") the visible edge of a hole of that interface (config
# drawing.interfaces). Datum letters follow the stage-1 review: link A lower axis, B upper axis, C y = 0; foot A sole,
# B ankle axis, C y = 0; pelvis A plate underside, B/C yaw axes; shell A rim plane.
_TRIM = ["(hw + xo)/2", "-yo", "-sqrt(rtrim^2 - ((hw + xo)/2)^2)"]          # trim arc about the lower axis (-Y side)
_SEAT = ("hole", "bearing seat, provisional (O3)", "first")
_CHX = "(servo_connector_window_0/2 + servo_mount_grid_top_1/2 - print_m2_clear/2)/2"   # x between window and M2 hole
LINK = {
    "marks": [("front", ("pt", _TRIM)), ("front", _SEAT)],
    "datums": [("A", "lower servo axis = link origin (0, 0, 0)", "front", ("pt", _TRIM)),
               ("B", "upper axis (z = link length)", "front", _SEAT),
               ("C", "XZ mid plane y = 0 (symmetry plane: no edge to attach a leader)", None, None)],
    "ref": [_SEAT, ("hole", "horn screw relief", "first")],
    "origin": "ORIGIN = lower servo axis (datum A, centre mark on the trim arc); link along +Z; B at z {length:.1f}",
    "dims": [("A to B, axis to axis", "front", {"linear": {"a": ("centre", _TRIM), "b": _SEAT, "direction": "vertical"}}),
             ("B to cradle bottom (overall Z = this + lobe radius)", "front",
              {"linear": {"a": ("pt", ["hw", "-yo", "-sqrt(rtrim^2 - hw^2)"]), "b": _SEAT, "direction": "vertical"}}),
             ("clevis lobe radius (top of overall Z)", "front", {"radial": {"edge": ("pt", ["0", "-py1", "length + xc"]), "diameter": False}}),
             ("cradle trim radius about A", "front", {"radial": {"edge": ("pt", _TRIM), "diameter": False}}),
             ("clevis inner gap", "sec0", {"faces": {"a": ("face", ["0", "py0", "(zb + length)/2"]), "b": ("face", ["0", "-py0", "(zb + length)/2"])}}),
             ("cheek gap (servo pocket in y)", "sec1", {"faces": {"a": ("face", [_CHX, "hc", "zm2"]), "b": ("face", [_CHX, "-hc", "zm2"])}})],
}
DATUMS = {
    "P04_thigh": LINK, "P05_shin": LINK,
    "P06_foot": {
        "marks": [("front", _SEAT)],
        "datums": [("A", "sole plane z = 0", "front", ("pt", ["(x0 + x1)/2", "-foot_width/2", "0"])),
                   ("B", "ankle axis", "front", _SEAT),
                   ("C", "XZ mid plane y = 0 (symmetry plane: no edge to attach a leader)", None, None)],
        "ref": [_SEAT, ("hole", "horn screw relief", "first")],
        "origin": "ORIGIN on datum A under datum B (ankle axis at z {az:.1f}); toe +X",
        "dims": [("sole to ankle axis (ankle height)", "front",
                  {"linear": {"a": ("pt", ["x0", "-(foot_width/2 - foot_corner_r)", "0"]), "b": _SEAT, "direction": "vertical"}}),
                 ("heel to ankle axis", "front",
                  {"linear": {"a": ("pt", ["x0", "-(foot_width/2 - foot_corner_r)", "0"]), "b": _SEAT, "direction": "horizontal"}}),
                 ("tab radius (top of overall Z)", "front", {"radial": {"edge": ("pt", ["0", "-py1", "az + foot_tab_half_x"]), "diameter": False}}),
                 ("clevis tab gap", "right", {"faces": {"a": ("face", ["0", "py0", "az + (foot_tab_half_x + hbc + print_m3_clear/2)/2"]),
                                                        "b": ("face", ["0", "-py0", "az + (foot_tab_half_x + hbc + print_m3_clear/2)/2"])}})],
    },
    "P01_pelvis_base": {
        "marks": [("top", ("hole", "yaw horn / spline passage (yaw axis)", "max_y")),
                  ("top", ("hole", "yaw horn / spline passage (yaw axis)", "min_y"))],
        "centre_lines": [("top", ("hole", "yaw horn / spline passage (yaw axis)", "max_y"), ("hole", "yaw horn / spline passage (yaw axis)", "min_y"))],
        "datums": [("A", "plate underside z = 0", "front", ("pt", ["0", "-pelvis_width_y/2", "0"])),
                   ("B", "left yaw axis (+Y)", "top", ("hole", "yaw horn / spline passage (yaw axis)", "max_y")),
                   ("C", "right yaw axis (-Y)", "top", ("hole", "yaw horn / spline passage (yaw axis)", "min_y"))],
        "ref": [("hole", "yaw horn / spline passage (yaw axis)", "max_y")],
        "origin": "ORIGIN = plate centre on datum A, midway between B and C (centre line); yaw axes at y +-{hs:.1f}",
        "dims": [("yaw axis to yaw axis", "top", {"linear": {"a": ("hole", "yaw horn / spline passage (yaw axis)", "max_y"),
                                                             "b": ("hole", "yaw horn / spline passage (yaw axis)", "min_y"), "direction": "vertical"}})],
    },
    "P01c_yaw_servo_cap": {
        "marks": [("top", ("hole", "screw into the P01 cap boss insert", "max_x"))],
        "datums": [("A", "cap underside z = 0 (seat on the boss columns)", "front", ("pt", ["(cbx0 + cbx1)/2", "-(hw + pelvis_yaw_wall)", "0"])),
                   ("B", "front screw hole (cbx1)", "top", ("hole", "screw into the P01 cap boss insert", "max_x")),
                   ("C", "XZ plane y = 0 through the yaw axis (no edge on it)", None, None)],
        "ref": [("hole", "screw into the P01 cap boss insert", "max_x")],
        "origin": "ORIGIN = yaw axis on datum A, {cbx1:.2f} behind datum B (-X)",
        "dims": [],
    },
    "P08_shell": {
        "marks": [],
        "datums": [("A", "rim plane z = 0 (bed face)", "front", ("pt", ["a0/4", "-b0", "0"])),
                   ("B", "XZ plane y = 0 (symmetry plane: no edge to attach a leader)", None, None),
                   ("C", "YZ plane x = 0 (no edge to attach a leader)", None, None)],
        "origin": "ORIGIN = rim centre on datum A (x 0, y 0); P01 plate top at z {zp:.1f}",
        "dims": [],
    },
}
NAMED = {(0, 1, 0): "front", (0, -1, 0): "back", (0, 0, -1): "top", (0, 0, 1): "bottom", (-1, 0, 0): "right", (1, 0, 0): "left"}
VIEW_AXES = {"front": (0, 2), "back": (0, 2), "top": (0, 1), "bottom": (0, 1), "right": (1, 2), "left": (1, 2)}   # (horizontal, vertical)
# extra views in their third-angle place: (parent, side of drawing.view.projected)
PROJECTED = {"back": ("right", "right"), "bottom": ("front", "below"), "left": ("front", "left")}
VERT = {"front": (2, 1), "back": (2, 1), "right": (2, 1), "left": (2, 1), "top": (1, 1), "bottom": (1, -1)}   # paper-up axis, sign
SIDE = {"front": "-Y", "back": "+Y", "top": "+Z", "bottom": "-Z", "right": "+X", "left": "-X"}   # the side a view shows
ROOM = {}                                  # paper room above a view for its stacked hole callouts (set per part)
HOLE_SHEET_MIN = 5                         # a view with this many callout groups gets its own hole-position sheet
SHEET1_CALLOUTS = 2                        # ... and keeps this many on sheet 1 (drawing.check counts no coverage on a copied view)
CALLOUT_H = 4.5                            # paper height of one stacked callout text
LABEL_H = 12.0                             # paper room for a view label (tool label above a section, note under an extra view)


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

    def last_error(self):
        e = self.log[-1]["error"] if self.log else "?"
        if isinstance(e, dict):
            e = e.get("error", e)
        return str(e).replace("invalid parameters for `drawing.dimension.add`: ", "")[:240]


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
    return (n + 1) * CAP * 1.62 + 4


def chars_for(width):
    return int(width / (CAP * 0.80))   # measured: about 0.76 x cap per character


def layout(sizes, s, nlines, proj=()):
    """sizes: {'front': (w,h), 'top', 'right', others...} at 1:1 (model mm); without 'front' the views are packed
    freely (second sheet). proj: extra views placed in their third-angle position (back, bottom, left).
    nlines(chars) = note lines at that width. The note block goes lower left, above the title block or upper left,
    whichever lets the views fit. Returns {name: centre, 'notes': (x, top y, width)} or None."""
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
        got = _layout(sizes, s, nb, proj)
        if not got and "iso" in sizes:                 # the pictorial may go one scale step smaller
            got = _layout(dict(sizes, iso=(sizes["iso"][0] / 2.5, sizes["iso"][1] / 2.5)), s, nb, proj)
            if got:
                got["iso_smaller"] = True
        if got:
            got["notes"] = (nb[0], nb[3], w)
            got["projected"] = list(proj)
            return got
    return None


def _layout(sizes, s, nb, proj=()):
    taken = [TITLE, nb]
    pos = {}
    if "front" not in sizes:
        got = pack(sizes, s, taken, [(FREE[0], FREE[3]), (FREE[2], FREE[3])])
        if got is None:
            return None
        pos.update(got)
        return pos
    W = {k: (v[0] * s, v[1] * s) for k, v in sizes.items()}
    z = (0.0, 0.0)
    fw, fh = W["front"]
    tw, th = W["top"]
    rw, rh = W["right"]
    lw, lh = W["left"] if "left" in proj else z
    kw, kh = W["back"] if "back" in proj else z
    bw, bh = W["bottom"] if "bottom" in proj else z
    colL = lw + 2 * M if lw else 0.0
    colF = max(fw, tw, bw) + 2 * M
    colR = rw + 2 * M
    colK = kw + 2 * M if kw else 0.0
    rowB = bh + 2 * M + ROOM.get("bottom", 0.0) if bh else 0.0
    rowM = max(fh + ROOM.get("front", 0.0), rh + ROOM.get("right", 0.0), lh + ROOM.get("left", 0.0), kh + ROOM.get("back", 0.0)) + 2 * M
    rowT = th + 2 * M + ROOM.get("top", 0.0)
    blk = place(colL + colF + colR + colK, rowB + rowM + rowT, taken, (FREE[0], FREE[3]))
    if not blk:
        return None
    cx = blk[0] + colL + colF / 2
    cy = blk[1] + rowB + (rowM - max(ROOM.get(k, 0.0) for k in ("front", "right", "left", "back"))) / 2
    pos["front"] = (cx, cy)
    pos["top"] = (cx, blk[1] + rowB + rowM + (rowT - ROOM.get("top", 0.0)) / 2)
    pos["right"] = (blk[0] + colL + colF + colR / 2, cy)
    if lw:
        pos["left"] = (blk[0] + colL / 2, cy)
    if kw:
        pos["back"] = (blk[0] + colL + colF + colR + colK / 2, cy)
    if bh:
        pos["bottom"] = (cx, blk[1] + rowB / 2)
    taken += [(blk[0] + colL, blk[1] + rowB + rowM, blk[0] + colL + tw + 2 * M + max(0, fw - tw), blk[3]),   # top row
              (blk[0], blk[1] + rowB, blk[2], blk[1] + rowB + rowM)]                                       # middle row
    if bh:
        taken.append((blk[0] + colL, blk[1], blk[0] + colL + colF, blk[1] + rowB))
    rest = {k: v for k, v in sizes.items() if k not in ("front", "top", "right") and k not in proj}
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
            lab = LABEL_H if name != "iso" else 0.0          # sections: tool label above; extra views: label note below
            rm = ROOM.get(name, 0.0)                          # stacked callouts above
            r = place(w * s + 2 * M, h * s + 2 * M + lab + rm, tk, tg)
            if not r:
                break
            tk.append(r)
            shift = (-lab / 2 if name.startswith("sec") else lab / 2) - rm / 2
            out[name] = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 + shift)
        if len(out) == len(order):
            return out
    return None


def scale_factor(text):
    a, b = text.split(":")
    return float(a) / float(b)


# ---------------------------------------------------------------- holes: recipe step, config keys, interface
def recipe_cuts(part, ev):
    """Cylindrical cuts of the part's command script (out/sc_scripts/<part>.json) with their circular-pattern copies:
    [{feature, d, base, axis, keys}], keys = config keys the diameter expression reads (parameters.add comments)."""
    sp = OUT / "sc_scripts" / f"{part}.json"
    if not sp.exists():
        return [], {}
    s = json.loads(sp.read_text())
    cmds = s["commands"] if isinstance(s, dict) else s
    pkey = {}
    for c in cmds:
        if c["command"] == "parameters.add":
            m = re.match(r"config (\S+)", c["params"].get("comment", ""))
            if m:
                pkey[c["params"]["name"]] = m.group(1)
    cuts, byname = [], {}
    for c in cmds:
        p = c.get("params", {})
        if c["command"] == "solid.cylinder" and p.get("operation") == "cut":
            try:
                d = ev(p["diameter"]) if "diameter" in p else 2 * ev(p["radius"])
                base = np.array([ev(x) for x in p.get("base", [0, 0, 0])], float)
            except Exception:
                continue
            ax = np.array(p.get("axis", [0, 0, 1]), float)
            ax /= np.linalg.norm(ax)
            expr = str(p.get("diameter", p.get("radius", "")))
            keys = sorted({pkey[n] for n in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", expr) if n in pkey})
            cut = {"feature": p.get("name", "?"), "d": d, "base": base, "axis": ax, "keys": keys, "expr": expr}
            cuts.append(cut)
            byname[cut["feature"]] = cut
        elif c["command"] == "solid.pattern.circular":
            a = p.get("axis", {})
            try:
                o = np.array([ev(x) for x in a.get("origin", [0, 0, 0])], float)
            except Exception:
                continue
            u = np.array(a.get("dir", [0, 0, 1]), float)
            u /= np.linalg.norm(u)
            n = int(p.get("count", 1))
            tot = math.radians(float(p.get("angle", 360.0)))
            step = tot / n if abs(tot - 2 * math.pi) < 1e-9 else tot / max(n - 1, 1)
            for f in p.get("features", []):
                src = byname.get(f)
                if not src:
                    continue
                for k in range(1, n):
                    t = k * step
                    v = src["base"] - o
                    vr = v * math.cos(t) + np.cross(u, v) * math.sin(t) + u * (u @ v) * (1 - math.cos(t))
                    ar = src["axis"] * math.cos(t) + np.cross(u, src["axis"]) * math.sin(t) + u * (u @ src["axis"]) * (1 - math.cos(t))
                    cuts.append(dict(src, feature=f"{f} ({p.get('name', 'pattern')})", base=o + vr, axis=ar))
    return cuts, pkey


def name_hole(h, cuts, cfg, recipe_keys):
    """(feature, keys) of the recipe cut that made hole h (same diameter, base on the hole axis); without a match every
    config key of the recipe whose value equals the diameter (feature None)."""
    at = np.array(h["at"], float)
    ax = np.array(h["axis"], float)
    ax /= np.linalg.norm(ax)
    for c in cuts:
        if abs(c["d"] - h["d_mm"]) > 0.011 or abs(abs(float(c["axis"] @ ax)) - 1) > 1e-3:
            continue
        v = c["base"] - at
        if np.linalg.norm(v - (v @ ax) * ax) < 0.05:
            return c["feature"], c["keys"]
    match = []
    for k in recipe_keys:
        try:
            if abs(float(sc_params.lookup(cfg, k)) - h["d_mm"]) < 0.011:
                match.append(k)
        except Exception:
            pass
    return None, match


def interface_of(feature, part, cfg):
    for rx, label in cfg.get("drawing", {}).get("interfaces", {}).get(part, []):
        if feature and re.search(rx, feature.split(" (")[0]):
            return label
    return (feature.split(" (")[0] if feature else "unnamed hole")


def inside(caster, p):
    """Point in the solid: the first face a ray meets faces away from the ray (normal along it)."""
    d = np.array([0.5773, 0.5774, 0.5773])
    d /= np.linalg.norm(d)
    t, j = caster.first_hit(p, d, 1000.0, index=True)
    return j >= 0 and float(caster.n[j] @ d) > 0


def hole_groups(holes, caster, names):
    """Group holes by (d, axis, depth, through, interface); each hole gets its visible end and the view direction
    that sees it, the recipe feature and config keys."""
    groups = {}
    for h, (feature, keys, label) in zip(holes, names):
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
        key = (round(h["d_mm"], 2), tuple(np.round(np.abs(ax), 3)), round(h["depth_mm"], 2), through, label)
        groups.setdefault(key, []).append({"at": at.tolist(), "vis": vis, "axis": ax.tolist(), "r": r, "u": u.tolist(),
                                           "feature": feature, "keys": keys})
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


def gate_rows(part):
    """CAD gate rows (track-a-cad/out/cad_gate.json) of the part that are not PASS."""
    p = OUT / "cad_gate.json"
    rows = json.loads(p.read_text()).get("verdicts", []) if p.exists() else []
    return [r for r in rows if r.get("check", "").startswith(part + ":") and r.get("status") != "PASS"]


def qty_of(part, cfg):
    """Pieces per robot from mass_items_g (item name starts with the part id; group leg counts twice)."""
    pid = part.split("_")[0]
    for it in cfg.get("mass_items_g", {}).get("items", []):
        if it["item"].split(" ")[0] == pid or it["item"].startswith(pid + " "):
            n = it.get("qty", 1) * (2 if it.get("group") == "leg" else 1)
            return n, f"mass_items_g '{it['item']}' qty {it.get('qty', 1)}" + (" x 2 legs" if it.get("group") == "leg" else "")
    return None, "not in mass_items_g"


def gen_tol_text(dr):
    g = dr.get("general_tolerance", {})
    return (f"Unless stated: linear ±{g.get('linear_mm', '?')} mm, angles ±{g.get('angular_deg', '?')}°. "
            f"Break sharp edges {g.get('break_edges_mm', '?')} mm.")


def hardware_lines(part, cfg, gcount):
    """Hardware per part (config drawing.hardware): quantity = holes of the named interface, grip = sum of the keys."""
    out = []
    for h in cfg.get("drawing", {}).get("hardware", {}).get(part, []):
        n = gcount.get(h.get("holes"), 0)
        txt = f"{n}x {h['item']} ({h.get('holes')})"
        if h.get("grip"):
            vals = [float(sc_params.lookup(cfg, k)) for k in h["grip"]]
            txt += f", grip {' + '.join(f'{k} {v:g}' for k, v in zip(h['grip'], vals))} = {sum(vals):g} mm"
        txt += f": {h.get('status', '')}"
        out.append(txt)
    if not any(lab for lab in gcount if "insert" in lab.lower()):
        out.append("no heat-set inserts in this part")
    return out


def notes_text(part, cfg, prof, pp, sl, s_text, secs, holes_txt, limits, bbox, ctx, extra):
    t = []
    pr = cfg["print"]
    dr = cfg.get("drawing", {})
    t.append(f"PEBBLE-WALKER {part}: {dr.get('document_type', 'drawing').lower()}, generated by tools/cad/sc_drawings.py from "
             f"track-a-cad/sc/{part}.sc (commit {git_rev()}, config revision {cfg.get('revision', '?')}). Units mm. "
             f"THIRD ANGLE PROJECTION. Scale {s_text}.")
    n, src = qty_of(part, cfg)
    hand = dr.get("handed", {}).get(part)
    t.append(f"QTY {n if n else '?'} per robot ({src})" + (f"; {hand}." if hand else "."))
    t.append(f"Overall (SolidCraft bbox): {bbox[0]:.1f} x {bbox[1]:.1f} x {bbox[2]:.1f} mm (X x Y x Z, part frame); "
             "view names follow SolidCraft: FRONT looks along +Y, RIGHT along -X.")
    for line in ctx.get("datum_lines", []):
        t.append(line)
    orient = prof.get("orient", "z_up")
    printers = pp.get("compatible_printers", [])
    mach = pp.get("machine") or "?"
    t.append(f"MATERIAL {prof.get('material', '?')}; PRINTER {mach}; process '{pp.get('process', '?')}'"
             + (f" (Bambu system process, its compatible printers include the {mach})" if mach in printers else
                " (printer not listed by the process: UNVERIFIED)") + ".")
    t.append(f"PRINT ORIENTATION {orient}: {BED_FACE[orient]} ON THE BUILD PLATE (config print.parts.{part}.orient); "
             f"BUILD DIRECTION print +Z = part {ctx.get('up_axis', '?')} (no arrow symbol in this SolidCraft build: see the BUILD PLATE leader).")
    dec = dr.get("support_decisions", {}).get(part)
    sup = prof.get("supports", "?")
    t.append(f"SUPPORTS: decision {dec} open (config print.parts.{part}.supports '{sup}' is under review)" if dec else
             f"SUPPORTS: {sup} (config print.parts.{part}.supports).")
    for z in ctx.get("zones", []):
        t.append(f"SUPPORT ZONE {z['n']}: flat ceiling {z['area_mm2']} mm2, span {z['span_mm']} x {z['length_mm']} mm at print z "
                 f"{z['z']} (print_analysis.ceilings; leader on the sheet{'' if z.get('drawn') else ': not placed, no corner accepted'}).")
    t.append(f"Layer {pp['layer_height']:.2f} mm, {prof.get('walls', '?')} walls ({pp['outer_wall_line_width']}/"
             f"{pp['inner_wall_line_width']} mm lines), {prof.get('infill_pct', '?')} % gyroid; profile: {pp['source']}.")
    if sl:
        ms = f"MASS (sliced, Bambu Studio CLI, track-a-cad/out/slice_results.json): {sl['part_g']} g / {sl['minutes']} min without supports"
        ms += (f"; {sl['with_supports_g']} g / {sl['with_supports_min']} min with supports" if sl.get("with_supports_g") else
               "; with supports: not sliced (no supports in config)")
        t.append(ms + ".")
    else:
        t.append("MASS: not in slice_results.json (run tools/cad/slice_mass.py).")
    for h in ctx.get("hardware", []):
        t.append("HARDWARE: " + h)
    t.append(f"TOLERANCES: general (title block) {gen_tol_text(dr)}")
    for k in ctx.get("tol_keys", []):
        t.append(f"TOLERANCE {k}: {dr.get('functional_tolerance', {}).get(k)}.")
    t.append(f"Clearances from config: print.clearance {pr['clearance']} per side; holes: {holes_txt}.")
    for letter, why in secs:
        t.append(f"SECTION {letter}-{letter}: {why}. Wall dimensions = thinnest walls between parallel faces in that cut.")
    t += ctx.get("section_notes", [])
    t += ctx.get("joint_lines", [])
    for r in gate_rows(part):
        t.append(f"CAD GATE {r['status']}: {r['check'].split(': ', 1)[-1]}: {r.get('detail', '')}.")
    srv = ctx.get("servo_keys", [])
    if srv:
        t.append("UNVERIFIED until servo #1 is measured (config servo_sts3215._verify), servo keys this part reads: " + ", ".join(srv) + ".")
    t += ctx.get("not_dimensioned", [])
    t += dr.get("notes", {}).get(part, [])
    t += extra
    return t


SHORT = ("PEBBLE-WALKER", "QTY", "DATUM", "ORIGIN", "PRINT ORIENTATION", "SUPPORTS", "SUPPORT ZONE", "MASS", "TOLERANCES:")
# sheet 1 of these parts keeps fewer lines: their views alone take about 1 MB of SVG (loft isolines), and each note line
# about 25 kB, so the full short set would pass the 2 MB SVG limit; the rest is on the notes sheet
# (and their sections go on sheet 2 even when one sheet would take them)
LEAN = {"P08_shell": ("PEBBLE-WALKER", "QTY")}


def short_notes(lines, part, cfg, ctx, notes_sheet):
    """Sheet 1 keeps the identification, datums, print and mass lines; the full notes go on the notes sheet (a PDF page:
    an SVG draws each glyph as a path, about 25 kB per note line)."""
    out = [ln for ln in lines if ln.startswith(LEAN.get(part, SHORT))]
    if ctx.get("servo_keys"):
        out.append(f"UNVERIFIED: servo-dependent sizes until servo #1 is measured ({len(ctx['servo_keys'])} servo keys, listed on sheet "
                   f"{notes_sheet}).")
    out += cfg.get("drawing", {}).get("notes", {}).get(part, [])
    out.append(f"FULL NOTES on sheet {notes_sheet} (PDF page {notes_sheet}): hardware, tolerances per feature, holes with recipe "
               "keys, sections, joint dimensions, CAD gate rows, UNVERIFIED keys, items the tool could not draw.")
    return out


def sec_note(part, scale, letters, extra=()):
    return ([f"{part} sheet 2: section views at {scale}; wall dimensions = thinnest walls between parallel faces in each cut."]
            + [f"SECTION {a}-{a}: {w}." for a, w in letters] + list(extra))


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
    dr = cfg.get("drawing", {})
    mesh = trimesh.load(stl, force="mesh")
    caster = Caster(mesh.triangles)
    lo, hi = mesh.bounds
    ext = hi - lo
    recipe = sc_params.load_recipe(part)
    recipe_keys = [e.partition(":")[0] for e in recipe.get("params", [])]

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
    evl = sc_params.Evaluator()
    for p in base[2].get("parameters", []):
        if isinstance(p.get("value"), (int, float)):
            evl.set(p["name"], float(p["value"]), p.get("unit", "mm"))
    cuts, _ = recipe_cuts(part, evl.eval)
    names = []
    for h in holes:
        feat, keys = name_hole(h, cuts, cfg, recipe_keys)
        names.append((feat, keys, interface_of(feat, part, cfg)))
    groups = hole_groups(holes, caster, names)

    # sections
    secs = []
    for parent, axis, expr, why in SECTIONS.get(part, [("front", "x", str(round((lo[0] + hi[0]) / 2, 2)), "YZ at the bbox centre (default)")]):
        try:
            c = float(evl.eval(expr))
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
    proj_ok = tuple(nm for nm in extra_views if nm in PROJECTED)
    # stacked callouts per view: room above it, or a hole-position sheet when the view carries many interfaces
    vdir = {"front": (0, 1, 0), "top": (0, 0, -1), "right": (-1, 0, 0)}
    vdir.update({nm: [k for k, v in NAMED.items() if v == nm][0] for nm in extra_views})
    ccount = {}
    for key, mem in groups.items():
        vm_ = [m for m in mem if m["vis"]]
        if vm_:
            vn_ = next((n for n, dd in vdir.items() if tuple(dd) == tuple(int(round(x)) for x in vm_[0]["vis"][1])), None)
            if vn_:
                ccount[vn_] = ccount.get(vn_, 0) + 1
    hole_sheet_views = [vn_ for vn_, c_ in ccount.items() if c_ >= HOLE_SHEET_MIN]
    ROOM.clear()
    ROOM.update({vn_: min(c_, SHEET1_CALLOUTS if vn_ in hole_sheet_views else c_) * CALLOUT_H + 3 for vn_, c_ in ccount.items()})

    # holes text for the notes (numbers from inspect.hole_stacks, names from the recipe)
    htxt, gcount, tol_keys = [], {}, []
    for (d, axk, depth, thru, label), mem in sorted(groups.items(), key=lambda kv: (kv[0][4], kv[0][0])):
        feats = sorted({m["feature"].split(" (")[0] for m in mem if m["feature"]})
        keys = sorted({k for m in mem for k in m["keys"]})
        src_ = (f"recipe {', '.join(feats)}; Ø {', '.join(keys) or 'no config key'}" if feats else
                f"no recipe cut matched; Ø equals {' or '.join(keys) if keys else 'no config key'}")
        htxt.append(f"{len(mem)}x Ø{d:.2f} {'THRU' if thru else f'DEPTH {depth:.1f}'} {label} ({src_})")
        gcount[label] = gcount.get(label, 0) + len(mem)
        tol_keys += [k for k in keys if k in dr.get("functional_tolerance", {}) and k not in tol_keys]
    if any(k.startswith("servo_sts3215.body") for k in recipe_keys) and "print.clearance" in recipe_keys and \
            "print.clearance" in dr.get("functional_tolerance", {}):
        tol_keys.append("print.clearance")
    holes_txt = "; ".join(htxt) if htxt else "none"

    sl = slices.get(part)
    sec_letters = [(chr(65 + i), s_["why"]) for i, s_ in enumerate(secs)]
    R = ORIENT[prof.get("orient", "z_up")]
    up_part = R.T @ np.array([0, 0, 1.0])
    k_up = int(np.argmax(np.abs(up_part)))
    up_axis = ("+" if up_part[k_up] > 0 else "-") + "XYZ"[k_up]
    zones = [dict(z, n=i + 1) for i, z in enumerate(c_ for c_ in ceilings(mesh, prof.get("orient", "z_up"))
                                                    if c_["area_mm2"] >= dr.get("support_zone_min_area_mm2", 1e9))][:3]
    dspec = DATUMS.get(part, {})
    servo_keys = [k for k in recipe_keys if k.startswith("servo_sts3215.")]
    ctx = {"up_axis": up_axis, "zones": zones, "hardware": hardware_lines(part, cfg, gcount), "tol_keys": tol_keys,
           "servo_keys": servo_keys, "datum_lines": [], "joint_lines": [], "not_dimensioned": [], "section_notes": []}
    for L_, what, vn_, pick in dspec.get("datums", []):
        ctx["datum_lines"].append(f"DATUM {L_}: {what}" + (f" (leader on the {vn_} view)" if vn_ else "") + ".")
    if dspec.get("origin"):
        ctx["datum_lines"].append(dspec["origin"].format(**pvals) + ".")
    elif not dspec:
        ctx["datum_lines"].append(f"DATUM A = build-plate face ({BED_FACE[prof.get('orient', 'z_up')]}, BUILD PLATE leader); "
                                  "B, C not defined for this part; ORIGIN = part frame origin of the recipe.")
    for j, joint_parts in (("knee", ("P04_thigh", "P05_shin")), ("ankle", ("P06_foot",))):
        if part in joint_parts and limits.get(j):
            a_, b_ = limits[j]
            ctx["joint_lines"].append(f"{j.upper()}: parts touch at {a_:.1f} / {b_:.1f} deg (leg assembly joint.find_limits, parts only), "
                                      f"config limit {cfg['joint_limits_deg'][j]} deg; CAD gate {gate_verdict(f'leg_assembly {j} range')} "
                                      "(track-a-cad/out/cad_gate.json).")
    reserve = ["NOT DIMENSIONED (tool): reserve line"] * (len(dspec.get("dims", [])) + len(extra_views) + len(secs) + 4)

    def n_notes(with_secs):
        return lambda ch: len(wrap(short_notes(notes_text(part, cfg, prof, pp, sl, "1:10 (all views; iso 1:10; sections 1:10 on sheet 2)",
                                                          sec_letters if with_secs else [], holes_txt, limits, ext, ctx,
                                                          reserve + ([] if with_secs else ["SECTIONS on sheet 2."])), part, cfg, ctx, 3),
                                   ch)) + 1

    def n_sec(ch):
        return len(wrap(sec_note(part, "1:10", sec_letters, ["reserve"] * 2), ch)) + 1 + 6 * len(sec_letters)   # + room for a moved cut's reason and its wall list

    s1 = {k: v for k, v in sizes.items() if not k.startswith("sec")}
    s2 = {k: v for k, v in sizes.items() if k.startswith("sec")}

    def lay(sz, s, nn):
        return (layout(sz, s, nn, proj_ok) if proj_ok else None) or layout(sz, s, nn)

    one = next(((st_, p_) for st_ in SCALES if (p_ := lay(sizes, scale_factor(st_), n_notes(True)))), None)
    two = None
    if s2:
        for st_ in SCALES:
            p1 = lay(s1, scale_factor(st_), n_notes(False))
            p2 = layout(s2, scale_factor(st_), n_sec) if p1 else None
            if p1 and p2:
                two = (st_, p1, p2)
                break
    st2 = None
    if two and (not one or scale_factor(two[0]) > scale_factor(one[0]) or part in LEAN):   # LEAN: sections off the heavy sheet 1
        st, pos, pos2 = two
        report["sheets"] = 2
        for st_ in SCALES:                          # the sections get the largest scale sheet 2 takes
            if scale_factor(st_) < scale_factor(st):
                break
            p2 = layout(s2, scale_factor(st_), n_sec)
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
    projected = (pos or {}).get("projected", [])

    D = Drawing(design)
    drw = D.one("drawing.create", {"name": part, "template": "iso-a3-part", "projection": "third", "units": "mm"})
    D.did = drw["id"]
    sheet = drw["sheets"][0]["id"]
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
        tried = []
        for dc in SECTION_MOVES:
            p_ = [[q[0] + (dc if (sc["axis"] == "x") else 0), q[1] + (dc if sc["axis"] != "x" else 0)] for q in pts]
            probe = D.run([{"command": "drawing.view.section", "params": {"parent": par, "line": {"kind": "full", "points": p_,
                                                                                                    "arrows": "left"}}},
                           {"command": "drawing.export", "params": {"sheets": [sheet], "format": "pdf",
                                                                    "path": str(work / "probe.pdf")}}], save=False, need=False)
            if probe is None:
                tried.append(f"{c + dc:.2f}")
                continue
            r = D.one("drawing.view.section", {"parent": par, "line": {"kind": "full", "points": p_, "arrows": "left"}}, need=False)
            if r and dc:
                sc["c"] = c + dc
                why = D.log[-1]["error"] if D.log else ""
                why = re.sub(r".*\(paper scene: ", "", str(why.get("error", why) if isinstance(why, dict) else why)).rstrip(")'} ")
                sc["why"] += (f", moved {dc:+.1f} mm to {axis_name(sc['axis'])} = {c + dc:.2f}: SolidCraft could not hatch the cut at "
                              + (f"{', '.join(tried)}" if len(tried) <= 3 else f"{len(tried)} positions from {min(map(float, tried)):.2f} to "
                              f"{max(map(float, tried)):.2f}") + f" (export refused: '{why}')")
            break
        if r:
            views[f"sec{i}"] = r["view"]
            sc["letter"] = r.get("letter")
            report["steps"].append(f"section {r.get('letter')} {sc['axis']}={sc['c']:.2f}: ok")
        else:
            report["failed"].append(f"section {sc['axis']}={c:.2f}: {D.last_error()}")
            ctx["section_notes"].append(f"SECTION at {sc['axis']} = {c:.2f} ({sc['why']}) NOT DRAWN: {D.last_error()}.")
    extra_label = {}
    for nm in extra_views:
        r = None
        if nm in projected:
            par, side = PROJECTED[nm]
            r = D.one("drawing.view.projected", {"parent": views[par], "side": side}, need=False)
            if r:
                extra_label[nm] = f"VIEW OF THE {SIDE[nm]} SIDE ({nm.upper()} VIEW, third-angle position, projected from the {par} view)"
        if not r:
            r = D.one("drawing.view.base", {"sheet": sheet, "view": nm, "scale": st}, need=False)
            if r:
                extra_label[nm] = (f"VIEW OF THE {SIDE[nm]} SIDE ({nm.upper()} VIEW, placed freely: its third-angle place does not fit "
                                    f"on A3 at {st} next to the notes)")
        if r:
            views[nm] = r["view"]
            report["steps"].append(f"extra {nm} view for hole callouts: ok ({extra_label[nm]})")
        else:
            report["failed"].append(f"extra {nm} view: {D.last_error()}")
    # layout
    if pos:
        D.one("drawing.view.move", {"view": views["front"], "to_mm": list(pos["front"])})
        D.one("drawing.view.move", {"view": views["top"], "to_mm": list(pos["top"])})       # moves along its free axis
        D.one("drawing.view.move", {"view": views["right"], "to_mm": list(pos["right"])})
        for nm in projected:
            if nm in views:
                D.one("drawing.view.move", {"view": views[nm], "to_mm": list(pos[nm])}, need=False)
        for nm, v in views.items():
            if nm in ("front", "top", "right") or nm in projected or nm not in pos:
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
                        report["failed"].append(f"section scale {st2}: {D.last_error()}")
        report["scale2"] = st2 or st

    # hole-position sheet: a copy of a crowded view at the largest scale that fits, with its callouts and positions
    hole_view = {}
    for vn_ in hole_sheet_views:
        if vn_ not in views:
            continue
        room = ccount[vn_] * CALLOUT_H + 3
        w_, h_ = view_size(vn_, ext)
        aw, ah = FREE[2] - FREE[0] - 2 * M, FREE[3] - TITLE[3] - 2 - 2 * M - room - 8
        sh_ = next((x for x in SCALES if w_ * scale_factor(x) <= aw and h_ * scale_factor(x) <= ah), SCALES[-1])
        shh = D.one("drawing.sheet.add", {"name": f"Sheet {len(sheets) + 1} holes", "size": {"standard": "a3"},
                                          "orientation": "landscape", "title_block": "built-in"})["sheet"]
        sheets.append(shh)
        ctr = [(FREE[0] + FREE[2]) / 2, (TITLE[3] + 2 + FREE[3] - room - 8) / 2]
        r_ = D.one("drawing.view.copy_to_sheet", {"view": views[vn_], "sheet": shh, "position_mm": ctr, "with_linked": False}, need=False)
        if not r_:
            report["failed"].append(f"hole sheet {vn_}: {D.last_error()}")
            continue
        if D.one("drawing.view.edit", {"view": r_["view"], "set": {"scale": sh_}}, need=False):
            D.one("drawing.view.move", {"view": r_["view"], "to_mm": ctr}, need=False)
        views[f"holes_{vn_}"] = r_["view"]
        hole_view[vn_] = f"holes_{vn_}"
        D.one("drawing.note.add", {"anchor": {"sheet": shh}, "at": [FREE[0], FREE[3] - 4],
                                   "content": f"{part} sheet {len(sheets)}: hole callouts and positions, {vn_.upper()} view (shows the "
                                              f"{SIDE[vn_]} side) at {sh_}; positions from the datum hole, spacing between holes of one "
                                              "interface.", "cap_mm": CAP})
        report["steps"].append(f"hole sheet {len(sheets)} {vn_} {sh_}: ok")
        ctx["section_notes"].append(f"HOLES of the {vn_.upper()} view: sheet {len(sheets)} at {sh_} ({ccount[vn_]} interfaces).")

    # dimensions
    dims = []

    def dim(view, kind, why, quiet=False, **kw):
        p = {"view": view, "kind": kind}
        p.update(kw)
        r = D.one("drawing.dimension.add", p, need=False)
        if r:
            dims.append((why, r.get("text") or r.get("measured_text")))
            return r
        if not quiet:
            report["failed"].append(f"dim {why}: {D.last_error()}")
        return None

    bnd = {}       # paper boundary (xmin, ymin, xmax, ymax) per view

    def boundaries():
        for nm, v in views.items():
            b = D.one("drawing.view.inspect", {"view": v}, save=False, need=False)
            if b:
                bnd[nm] = tuple(b["boundary_mm"]["min"]) + tuple(b["boundary_mm"]["max"])
    boundaries()

    def paper_y(vn, p, b):
        """Paper y of a model point in a view (its boundary spans the part's bbox along the view's vertical axis)."""
        k_, sg = VERT[vn]
        span = hi[k_] - lo[k_]
        if span < 1e-9:
            return (b[1] + b[3]) / 2
        f = (p[k_] - lo[k_]) / span
        return b[1] + (f if sg > 0 else 1 - f) * (b[3] - b[1])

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

    # hole picks for datums and references
    def hole_pick(label, how):
        mem = [m for (d_, a_, dp_, th_, lab), ms in groups.items() if lab == label for m in ms if m["vis"]]
        if not mem:
            return None
        k = {"max_y": (1, max), "min_y": (1, min), "max_x": (0, max), "min_x": (0, min)}.get(how)
        m = k[1](mem, key=lambda q: q["vis"][2][k[0]]) if k else mem[0]
        return m

    def pick(spec):
        """A pick spec -> (corner/edge param, world point) or (None, reason)."""
        if spec is None:
            return None, "no pick"
        if spec[0] == "hole":
            m = hole_pick(spec[1], spec[2])
            if not m:
                return None, f"no visible hole of '{spec[1]}'"
            return {"centre": [round(x, 6) for x in m["vis"][0]]}, m["vis"][2]
        try:
            p = [round(float(evl.eval(x)), 6) for x in spec[1]]
        except Exception as e:
            return None, f"pick {spec[1]}: {e}"
        if spec[0] == "centre":
            return {"centre": p}, p
        return p, p

    # centre marks, centre lines, datum notes
    for vn, spec in dspec.get("marks", []):
        q, _ = pick(spec)
        e = q["centre"] if isinstance(q, dict) else q
        if e is None or vn not in views:
            report["failed"].append(f"centre mark {spec}: {_}")
            continue
        if D.one("drawing.center_mark.add", {"view": views[vn], "edge": e, "overshoot_mm": 2.5}, need=False):
            report["steps"].append(f"centre mark on {vn}: ok")
        else:
            report["failed"].append(f"centre mark {vn}: {D.last_error()}")
    for vn, sa, sb in dspec.get("centre_lines", []):
        qa, _ = pick(sa)
        qb, _ = pick(sb)
        if qa and qb and D.one("drawing.center_line.add", {"view": views[vn], "a": qa, "b": qb, "overshoot_mm": 3}, need=False):
            report["steps"].append(f"centre line on {vn}: ok")
        else:
            report["failed"].append(f"centre line {vn}: {D.last_error() if qa and qb else 'pick'}")
    used_note_side = {}
    for L_, what, vn, spec in dspec.get("datums", []):
        if not vn or vn not in views:
            continue
        q, wp = pick(spec)
        if q is None:
            report["failed"].append(f"datum {L_}: {wp}")
            ctx["not_dimensioned"].append(f"DATUM {L_} leader not drawn: {wp}.")
            continue
        b = bnd.get(vn, (0, 0, 0, 0))
        k = used_note_side.get(vn, 0)
        used_note_side[vn] = k + 1
        py = paper_y(vn, wp, b)
        txt_w = 3 * 3.5 * 0.8
        if b[0] - 4 - txt_w > FREE[0] - 4:          # left of the view, at the feature's height (ISO 5459 symbol: no command)
            at, al = [-(b[2] - b[0]) / 2 - 4, py - (b[1] + b[3]) / 2 + (4 if k % 2 else 0)], "right"
        else:
            at, al = [(b[2] - b[0]) / 2 + 4, py - (b[1] + b[3]) / 2 + (4 if k % 2 else 0)], "left"
        anchor = {"corner": {"view": views[vn], "corner": q}} if isinstance(q, dict) else {"edge": {"view": views[vn], "edge": q}}
        if D.one("drawing.note.add", {"anchor": anchor, "at": at, "content": f"[{L_}]", "cap_mm": 3.5, "align": al}, need=False):
            report["steps"].append(f"datum {L_} on {vn}: ok")
        else:
            err_ = D.last_error()
            report["failed"].append(f"datum {L_} leader: {err_}")
            ctx["not_dimensioned"].append(f"DATUM {L_} leader not drawn: {err_}.")

    # joint dimensions
    for why, vn, kind in dspec.get("dims", []):
        if vn not in views:
            ctx["not_dimensioned"].append(f"NOT DIMENSIONED (tool): {why}: no {vn} view on the sheet.")
            continue
        kk, spec = next(iter(kind.items()))
        par = {}
        bad = None
        for f, v in spec.items():
            if isinstance(v, tuple):
                q, p = pick(v)
                if q is None:
                    bad = p
                elif kk in ("radial", "faces") and isinstance(q, dict):
                    q = q["centre"]                 # an edge or a face point, not a centre
                par[f] = q
            else:
                par[f] = v
        if bad:
            ctx["not_dimensioned"].append(f"NOT DIMENSIONED: {why}: {bad}.")
            continue
        r = dim(views[vn], {kk: par}, why, quiet=True, decimals=1 if kk != "radial" else 2)
        if r:
            ctx["joint_lines"].append(f"JOINT DIMENSION {why}: {r.get('text') or r.get('measured_text') or 'drawn'} ({vn} view).")
        else:
            err_ = D.last_error()
            report["failed"].append(f"dim {why}: {err_}")
            ctx["not_dimensioned"].append(f"NOT DIMENSIONED (tool refused): {why}: '{err_}'.")

    # hole callouts and positions
    stack = {}
    view_dir = {"front": (0, 1, 0), "top": (0, 0, -1), "right": (-1, 0, 0)}
    for nm in extra_views:
        view_dir[nm] = [k for k, v in NAMED.items() if v == nm][0]
    refs = [m for m in (hole_pick(r_[1], r_[2]) for r_ in dspec.get("ref", [])) if m and m["vis"]]
    for (d, axk, depth, thru, label), mem in sorted(groups.items(), key=lambda kv: (kv[0][4], kv[0][0])):
        vm = [m for m in mem if m["vis"]]
        txt = f"{len(mem)}x {{value}} {'THRU' if thru else f'DEPTH {depth:.1f}'} {label}"
        if not vm:
            report["failed"].append(f"hole callout {label} Ø{d}: no unobstructed end (callout in notes only)")
            continue
        v = vm[0]["vis"]
        vd = tuple(int(round(x)) for x in v[1])
        vn = next((n for n, dd in view_dir.items() if tuple(dd) == vd), None)
        if not vn or vn not in views:
            report["failed"].append(f"hole callout {label} Ø{d}: axis {vd} not along a view (callout in notes only)")
            continue
        hv = hole_view.get(vn, vn)                      # the copy on the hole-position sheet, when there is one
        i = stack.get(hv, 0)
        stack[hv] = i + 1
        b = bnd[hv]
        # callout texts stacked above the view (paper mm) so they do not sit on each other or on the part; kept on the
        # paper (dimension text about 3.5 mm high, 0.76 x height per character)
        hw_ = len(txt) * 3.5 * 0.76 / 2 + 2
        dim(views[hv], {"radial": {"edge": v[0], "diameter": True}}, f"hole {len(mem)}x Ø{d} {label}", override_text=txt, decimals=2,
            text_to_mm=[min(max((b[0] + b[2]) / 2, FREE[0] + hw_), FREE[2] - hw_), b[3] + 3 + 4.5 * i])
        if hv != vn and stack.get(vn, 0) < SHEET1_CALLOUTS:     # the first interfaces also on sheet 1 (coverage counts there)
            j_ = stack.get(vn, 0)
            stack[vn] = j_ + 1
            b1 = bnd[vn]
            dim(views[vn], {"radial": {"edge": v[0], "diameter": True}}, f"hole {len(mem)}x Ø{d} {label} (sheet 1)", override_text=txt,
                decimals=2, text_to_mm=[min(max((b1[0] + b1[2]) / 2, FREE[0] + hw_), FREE[2] - hw_), b1[3] + 3 + 4.5 * j_])
        bc = bolt_circle(mem)
        if bc and bc[1]["vis"] and bc[2]["vis"]:
            dim(views[hv], {"linear": {"a": {"centre": bc[1]["vis"][0]}, "b": {"centre": bc[2]["vis"][0]}}},
                f"bolt circle {bc[0]} {label}", override_text="BC {value}", decimals=2)
            continue
        ha, va = VIEW_AXES[vn]
        m0 = vm[0]
        c0 = np.array(m0["vis"][2])
        for kax, oax, dirn in ((ha, va, "horizontal"), (va, ha, "vertical")):
            cand = [m for m in vm[1:] if abs(m["vis"][2][oax] - c0[oax]) < 0.05 and abs(m["vis"][2][kax] - c0[kax]) > 0.05]
            if cand:
                m1 = max(cand, key=lambda m: abs(m["vis"][2][kax] - c0[kax]))
                dim(views[hv], {"linear": {"a": {"centre": m0["vis"][0]}, "b": {"centre": m1["vis"][0]}, "direction": dirn}},
                    f"spacing {dirn} {label}", decimals=2)
        ref_m = next((m for m in refs if tuple(int(round(x)) for x in m["vis"][1]) == vd), None)
        if ref_m and ref_m is not m0 and not any(ref_m is m for m in vm):
            cr = np.array(ref_m["vis"][2])
            for kax, dirn in ((ha, "horizontal"), (va, "vertical")):
                if abs(cr[kax] - c0[kax]) > 0.05:
                    dim(views[hv], {"linear": {"a": {"centre": ref_m["vis"][0]}, "b": {"centre": m0["vis"][0]}, "direction": dirn}},
                        f"position {dirn} {label} from datum hole", decimals=2)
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
    boundaries()
    # section labels (the tool labels a section VIEW X and draws no cutting-plane line on the parent in this build)
    for i, sc in enumerate(secs):
        vn = f"sec{i}"
        if vn not in views or vn not in bnd:
            continue
        b = bnd[vn]
        L_ = sc.get("letter") or "?"
        if D.one("drawing.note.add", {"anchor": {"view": views[vn]}, "at": [0, -(b[3] - b[1]) / 2 - 5],
                                      "content": f"SECTION {L_}-{L_}", "cap_mm": 3.5, "align": "centre"}, need=False):
            report["steps"].append(f"label SECTION {L_}-{L_}: ok")
        else:
            report["failed"].append(f"label SECTION {L_}-{L_}: {D.last_error()}")
        sc["why"] += (f"; cut {axis_name(sc['axis'])} = {sc['c']:.2f} on the {sc['parent'].upper()} view, looking "
                      f"{'-' if sc['axis'] == 'x' else '+'}{sc['axis'].upper()} (arrows left)")
    for nm, txt in extra_label.items():
        if nm in bnd:
            b = bnd[nm]
            D.one("drawing.note.add", {"anchor": {"view": views[nm]}, "at": [0, -(b[3] - b[1]) / 2 - 11], "content": txt.split(" (")[0],   # below the spacing dimension
                                       "cap_mm": 3.0, "align": "centre"}, need=False)
            ctx["section_notes"].append(txt + ": extra view for the hole callouts.")
    if secs:
        ctx["section_notes"].append("Cutting-plane lines: drawing.view.section saves the line on the parent view, but solidcraft-cli "
                                    "0.50.0 draws none in the PNG/PDF/SVG export and labels the section VIEW X; the plane is "
                                    "stated per section and each section carries a SECTION X-X note.")

    # build plate leader: a corner of the bed face in the front view (or the iso)
    k = k_up
    sgn = np.sign(up_part[k])
    bed_c = lo[k] if sgn > 0 else hi[k]
    vtx = mesh.vertices[np.abs(mesh.vertices[:, k] - bed_c) < 1e-3]
    leader_ok = False
    bp_txt = f"BUILD PLATE: {BED_FACE[prof.get('orient', 'z_up')]}; print +Z = part {up_axis}" + ("" if dspec else " (DATUM A)")
    for vn in ("front", "top", "right", "iso"):
        if not len(vtx):
            break
        b = D.one("drawing.view.inspect", {"view": views[vn]}, save=False)["boundary_mm"]
        at = [-(b["max"][0] - b["min"][0]) / 2, -(b["max"][1] - b["min"][1]) / 2 - 11]   # below the view, from its centre
        cands = []
        for ax_ in range(3):
            if ax_ != k:
                cands += [vtx[np.argmin(vtx[:, ax_])], vtx[np.argmax(vtx[:, ax_])]]
        r = None
        for corner in cands:
            r = D.one("drawing.note.add", {"anchor": {"corner": {"view": views[vn], "corner": corner.tolist()}}, "at": at,
                                           "content": bp_txt, "cap_mm": 3.0, "align": "left"}, need=False)
            if r:
                break
        if r:
            leader_ok = True
            report["steps"].append(f"build-plate leader on {vn}: ok")
            break
    if not leader_ok:
        report["failed"].append("build-plate leader: no corner accepted (stated in the notes)")
    # support zones: a leader to a corner of each large flat ceiling
    for z in zones:
        fv = mesh.vertices[np.unique(mesh.faces[z["faces"]].ravel())]
        cands = [fv[np.argmin(fv[:, a])] for a in range(3)] + [fv[np.argmax(fv[:, a])] for a in range(3)]
        dec = dr.get("support_decisions", {}).get(part)
        txt = f"SUPPORT ZONE {z['n']}: ceiling {z['area_mm2']:.0f} mm2, span {z['span_mm']}" + (f" (decision {dec} open)" if dec else "")
        for vn in ("front", "top", "right", "iso"):
            b = bnd.get(vn)
            if not b:
                continue
            y_abs = b[1] - 11 - 4.5 * z["n"]                  # under the BUILD PLATE note; above the view when off the sheet
            if y_abs < FREE[1] + 2:
                y_abs = b[3] + 4 + 4.5 * (z["n"] + stack.get(vn, 0))
            nb_ = pos.get("notes") if pos else None        # (x0, top y, width) of the notes block: never write on it
            if nb_ and y_abs - 3 < nb_[1] and b[0] < nb_[0] + nb_[2] and b[0] + len(txt) * CAP * 0.8 > nb_[0]:
                continue
            at = [-(b[2] - b[0]) / 2, y_abs - (b[1] + b[3]) / 2]
            r = None
            for corner in cands:
                r = D.one("drawing.note.add", {"anchor": {"corner": {"view": views[vn], "corner": corner.tolist()}}, "at": at,
                                               "content": txt, "cap_mm": 2.5, "align": "left"}, need=False)
                if r:
                    break
            if r:
                z["drawn"] = True
                report["steps"].append(f"support zone {z['n']} leader on {vn}: ok")
                break
        if not z.get("drawn"):
            report["failed"].append(f"support zone {z['n']}: no corner accepted")

    # notes and title block
    sl_ = [(s_.get("letter") or "?", s_["why"]) for s_ in secs if "letter" in s_]
    scale_txt = st + " (all views" + (f"; iso {report['iso_scale']}" if report.get("iso_scale") else "") + \
        (f"; sections {report.get('scale2', st)} on sheet 2" if pos2 else "") + ")"
    if not any(w.startswith("overall Z") for w, _ in dims):
        oz = next((x for x in report["failed"] if x.startswith("dim overall Z")), None)
        if oz:
            ctx["not_dimensioned"].append(f"OVERALL Z {ext[2]:.1f} (bbox) is not one dimension: drawing.dimension.add overall refuses "
                                          f"('{oz.split(': ', 1)[-1][:150]}'); "
                                          + ("the joint dimensions above bound it." if dspec.get("dims") else "no bounding pair defined."))
    full = notes_text(part, cfg, prof, pp, sl, scale_txt, sl_, holes_txt, limits, ext, ctx, [])
    notes_no = len(sheets) + 1
    lines = wrap(short_notes(notes_text(part, cfg, prof, pp, sl, scale_txt, [], holes_txt, limits, ext, ctx,
                                        ["SECTIONS on sheet 2."] if pos2 else []), part, cfg, ctx, notes_no),
                 chars_for(pos["notes"][2]) if pos else 110)
    if pos2:
        l2 = wrap(sec_note(part, report.get("scale2", st), sl_, [x for x in ctx["section_notes"] if x.startswith("Cutting")]),
                  chars_for(pos2["notes"][2]))
        for i, ln in enumerate(l2):
            D.one("drawing.note.add", {"anchor": {"sheet": sheets[1]}, "at": [pos2["notes"][0], pos2["notes"][1] - CAP * 1.62 * (i + 1)],
                                       "content": ln, "cap_mm": CAP})
    if pos:
        # one note per line: a long note exceeds the sketch curve limit (20000) and is left out of the export
        room = int((pos["notes"][1] - FREE[1]) / (CAP * 1.62)) if pos["notes"][1] > TITLE[3] + 2 else 999
        if len(lines) > room:
            report["failed"].append(f"notes: {len(lines)} lines, room for {room}")
        for i, ln in enumerate(lines):
            D.one("drawing.note.add", {"anchor": {"sheet": sheet}, "at": [pos["notes"][0], pos["notes"][1] - CAP * 1.62 * (i + 1)],
                                       "content": ln, "cap_mm": CAP})
    # notes sheet: two columns, left of and above the title block
    shn = D.one("drawing.sheet.add", {"name": f"Sheet {notes_no} notes", "size": {"standard": "a3"}, "orientation": "landscape",
                                      "title_block": "built-in"})["sheet"]
    sheets.append(shn)
    cols = [(FREE[0], FREE[3], FREE[1]), (TITLE[0] + 2, FREE[3], TITLE[3] + 2)]
    width = min(TITLE[0] - FREE[0] - 3, FREE[2] - TITLE[0] - 2)
    nl = wrap([f"{part} sheet {notes_no}: full notes."] + full, chars_for(width))
    ci, y = 0, cols[0][1]
    for ln in nl:
        y -= CAP * 1.62
        if y < cols[ci][2]:
            ci += 1
            if ci >= len(cols):
                report["failed"].append(f"notes sheet: {len(nl)} lines do not fit")
                break
            y = cols[ci][1] - CAP * 1.62
        D.one("drawing.note.add", {"anchor": {"sheet": shn}, "at": [cols[ci][0], y], "content": ln, "cap_mm": CAP})
    report["notes_lines"] = len(nl)
    mat = prof.get("material", "")
    D.one("document.metadata.set", {"values": {"material": f"{mat} (Bambu), FDM", "finish": f"as printed, {prof.get('orient')} "
                                               f"({BED_FACE[prof.get('orient', 'z_up')]} on plate)", "organization": "Pebble-Walker",
                                               "author": "Pebble-Walker", "part_number": part.split("_")[0], "project": "Pebble-Walker"}}, need=False)
    D.one("drawing.properties.set", {"values": {"part_number": part.split("_")[0], "organization": "Pebble-Walker", "author": "Pebble-Walker",
                                                "material": f"{mat} (Bambu), FDM", "project": "Pebble-Walker"}}, need=False)
    rev = str(cfg.get("revision", "-"))
    D.one("drawing.revision.add", {"set": {"revision": rev, "description": f"config revision {rev}, track-a-cad/sc at {git_rev()} "
                                           "(sc_drawings.py, print review)", "designer": "Pebble-Walker", "checker": "-", "date": today}},
          need=False)
    ov = {"document_status": "for review", "department": "track A CAD", "title": part, "document_type": dr.get("document_type", ""),
          "general_tolerances": gen_tol_text(dr), "material": f"{mat} (Bambu), FDM",
          "finish": f"as printed; {BED_FACE[prof.get('orient', 'z_up')]} on plate"}
    if sl:
        ov["mass"] = f"{sl['part_g']} g sliced"
    short = {"mass": [f"{sl['part_g']} g" if sl else ""], "finish": ["as printed"], "title": [part.split("_")[0]],
             "material": [f"{mat}, FDM"], "document_type": ["Print review"], "department": ["track A"]}
    cur = {}
    for kk_, sh in enumerate(sheets):
        # SolidCraft 0.55 title block already shows the base-view scale; typing the same text is an "overridden" finding
        o = dict(ov)
        if sh == shn:
            o["scale"] = "-"
        cur[sh] = o
        D.one("drawing.sheet.set", {"sheet": sh, "title_block_overrides": o}, need=False)
    # text that does not fit its title block cell: shorter text, then report
    ins = D.one("drawing.inspect", {}, save=False, need=False) or {}
    fix = {}
    for shd in ins.get("sheets", []):
        for cell in shd.get("title_block_cells", []):
            if cell.get("notes") and cell["name"] in short:
                fix.setdefault(shd["id"], {})[cell["name"]] = short[cell["name"]][0]
    for sh, f in fix.items():
        base_o = dict(ov)
        if sh == shn:
            base_o["scale"] = "-"
        cur[sh] = dict(base_o, **f)
        D.one("drawing.sheet.set", {"sheet": sh, "title_block_overrides": cur[sh]}, need=False)
    ins = D.one("drawing.inspect", {}, save=False, need=False) or {}
    over = [f"{shd['name']}: {c['name']} ({c['notes']})" for shd in ins.get("sheets", []) for c in shd.get("title_block_cells", [])
            if c.get("notes")]
    # the title block shows the base-view scale itself; with views at mixed scales it has no value: type it then
    # (typing it when it is shown is an "overridden" finding, SolidCraft 0.55)
    s0 = sheets[0]
    if "sheet.scale has no value" in json.dumps(D.one("drawing.check", {"sheet": s0}, save=False, need=False) or {}):
        cur[s0] = dict(cur[s0], scale=st)
        D.one("drawing.sheet.set", {"sheet": s0, "title_block_overrides": cur[s0]}, need=False)
    report["title_overflow"] = over
    for o_ in over:
        report["failed"].append(f"title block overflow {o_}")

    # check + export (pdf: every sheet, one page each; svg: one file per sheet)
    chk = {}
    for kk_, sh in enumerate(sheets):
        chk[f"sheet{kk_ + 1}"] = D.one("drawing.check", {"sheet": sh}, save=False, need=False) or {"error": D.log[-1]["error"]}
    DOCS.mkdir(parents=True, exist_ok=True)
    for f in DOCS.glob(f"{part}_sheet*.svg"):          # stale extra sheets of an earlier run
        f.unlink()
    files = [DOCS / f"{part}.pdf"]
    r = D.one("drawing.export", {"format": "pdf", "sheets": sheets, "path": str(files[0])}, save=False, need=False)
    if not r:
        report["failed"].append(f"export pdf: {D.last_error()}")
    for kk_, sh in enumerate(sheets):
        if sh != shn:                                   # the notes sheet is a PDF page only (SVG glyph paths are large)
            f = DOCS / (f"{part}.svg" if kk_ == 0 else f"{part}_sheet{kk_ + 1}.svg")
            files.append(f)
            if not D.one("drawing.export", {"sheet": sh, "format": "svg", "path": str(f)}, save=False, need=False):
                report["failed"].append(f"export svg sheet {kk_ + 1}: {D.last_error()}")
        D.one("drawing.export", {"sheet": sh, "format": "png", "path": str(work / f"{part}_preview{kk_ + 1}.png"), "dpi": 110},
              save=False, need=False)
    for f in files:
        if f.exists():
            scrub(f)
    report["files"] = [f.name for f in files if f.exists()]
    report["dims"] = dims
    report["check"] = chk
    report["views"] = list(views)
    report["holes"] = htxt
    return report


def axis_name(a):
    return a.lower()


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
        # whole drawing: a feature counts as covered when one sheet covers it (sections and hole sheets split the views)
        st_ = {}
        for c in rep["check"].values():
            for x in c.get("coverage", []):
                st_.setdefault(x.get("name"), set()).add(x.get("state"))
        cov["all_sheets"] = {"covered": sum("covered" in s for s in st_.values()),
                             "not_covered": sum("covered" not in s and "not_covered" in s for s in st_.values())}
        allchk[part] = {"summary": summ, "counts": counts, "coverage_counts": cov, "scale": rep["scale"],
                        "findings": {sh: [{k: f.get(k) for k in ("kind", "why")} | {"object": f.get("object", {}).get("kind")}
                                          for f in c.get("findings", [])] for sh, c in rep["check"].items()},
                        "coverage": {sh: [{k: x.get(k) for k in ("feature", "name", "state")} for x in c.get("coverage", [])]
                                     for sh, c in rep["check"].items()},
                        "sheets": rep.get("sheets"), "files": rep.get("files"), "holes": rep.get("holes"),
                        "dimensions": [f"{w}: {t}" for w, t in rep["dims"]], "not_drawn": rep["failed"], "bytes": sizes}
        big = [f for f, b in sizes.items() if b > 2 * 1024 * 1024]
        nfind = sum(sum(v.values()) for v in counts.values())
        st = "OK" if (f"{part}.pdf" in sizes and not big and not any(x.startswith("export") for x in rep["failed"])
                      and not nfind and not rep.get("title_overflow")) else "FAIL"
        fail |= st == "FAIL"
        cv = "; ".join(f"{sh} " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())) for sh, c in cov.items())
        print(f"{st:7s} {part:22s} scale {rep['scale']:5s} views {len(rep['views'])} dims {len(rep['dims'])} "
              f"drawing.check {summ}; coverage {cv}; files " + ", ".join(f"{f} {b // 1024} kB" for f, b in sizes.items()))
        for x in rep["failed"]:
            print(f"        not drawn: {x}")
    if limits:
        allchk["_joint_contact_deg"] = {j: [round(a, 1), round(b, 1)] for j, (a, b) in limits.items()}
        allchk["_joint_contact_deg"]["source"] = "joint.find_limits on track-a-cad/sc/leg_assembly.sc (read only)"
        allchk["_joint_contact_deg"]["gate"] = {j: gate_verdict(f"leg_assembly {j} range") for j in limits}
    cj.write_text(json.dumps(dict(sorted(allchk.items())), indent=1) + "\n")
    if keep is None:
        shutil.rmtree(work, ignore_errors=True)
    print("sc_drawings: " + ("FAILED" if fail else "OK"))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
