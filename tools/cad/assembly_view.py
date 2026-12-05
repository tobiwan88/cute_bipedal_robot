#!/usr/bin/env python3
"""Full-assembly view of Pebble-Walker: sim kinematic tree + the SolidCraft STLs + placeholder boxes.

Writes track-b-sim/pebble_walker_assembly.xml (generated, do not hand-edit): the MJCF from track-b-sim/gen_mjcf.py
build() (same bodies, joints, keyframe; imported, not edited) with
  - the CAD parts from track-a-cad/out/*.stl as visual-only mesh geoms (contype 0, conaffinity 0, group 1) in their
    part frames (track-a-cad/README.md, recipe docs): P01 plate underside z = 0, P01c yaw axis + cap underside,
    P04/P05 lower axis at the origin and link along +Z, P06 sole z = 0 and ankle at legs.ankle_height, P08 rim z = 0;
  - placeholder boxes for parts not modelled yet (servo bodies, P02/P03, P07 deck, P10 ears, Nucleo, shield, face
    board, battery), sized from config; sizes that are not in config are listed in NOT_IN_CONFIG (UNVERIFIED);
  - the sim's own visual boxes removed and its collision geoms (shell ellipsoid, soles) moved to group 3 (hidden;
    toggle group 3 in the viewer to compare).
Torso origin = pelvis plate top (P08 recipe: rim at shell.bottom_below_pelvis_floor below the plate top; gen_mjcf
puts the shell bottom 6 mm below the torso origin).

Usage (repo root, venv):
  .venv/bin/python tools/cad/assembly_view.py            # MJCF + PNGs (front/side/iso) + out/assembly.glb + checks
  mjpython tools/cad/assembly_view.py --view            # interactive viewer, static pose (macOS needs mjpython)
  options: --pose neutral|zero|crouch, --mirror-right-leg, --shell-alpha A, --no-glb, --no-png, --pitch MM
Checks (FAIL = exit 1): STL parameters vs config (stale out/*), URDF leg lengths vs config, part placement vs MJCF
joint anchors, interpenetration of CAD-CAD mesh pairs > OVERLAP_MAX_MM3 (column ray-parity integration). A CAD-CAD
pair owned by an open decision goes in KNOWN_OVERLAPS with its pinned volume (tools/cad/verdict.py). Pairs with a
placeholder box stay INFO (placeholder sizes UNVERIFIED, O27/O28); a failed offscreen render is WARN.
Last line: assembly_view: OK | WARN | FAILED.
"""
import argparse
import json
import math
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verdict as V  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SIM = ROOT / "track-b-sim"
OUT = ROOT / "track-a-cad" / "out"
XML_OUT = SIM / "pebble_walker_assembly.xml"
GLB_OUT = OUT / "assembly.glb"
PNG_DIR = ROOT / "docs" / "research" / "renders"
CFG_PATH = ROOT / "config" / "pebble_walker.json"
GLB_MAX_MB = 15.0

# Sizes that config does not hold yet (mm). Each is UNVERIFIED; proposed config keys in the report.
NOT_IN_CONFIG = {
    "battery": ([105.0, 34.0, 25.0], "3S 2200 pack L x W x H, docs/research/2026-12-03-bom.md (Overlander), UNVERIFIED"),
    "deck_thickness": (3.0, "P07 plate, mass_items_g source text '140x84x3', UNVERIFIED"),
    "nucleo": ([70.0, 133.3, 12.0], "NUCLEO-N657X0-Q x, y (spec s3 P07: 133.3 x 70), height incl. parts UNVERIFIED"),
    "shield": ([80.0, 90.0, 1.6, 72.0], "adapter shield x, y, t, z above P01 (spec s4: 80 x 90, ~72 mm), UNVERIFIED"),
    "face_board_t": (8.0, "ESP32-S3-LCD-2 thickness; outline taken as shell.visor (board size UNVERIFIED)"),
    "ear_servo": ([22.8, 12.2, 28.5], "MG90S body L x W x H (datasheet, not read), UNVERIFIED"),
    "ear_flap": ([30.0, 6.0, 50.0], "P10 paddle x, y, z envelope (not drawn), UNVERIFIED"),
}

RGBA = {  # colours only (cosmetic)
    "P01": "0.93 0.62 0.25 1", "P01c": "0.98 0.80 0.35 1", "P04": "0.35 0.62 0.90 1", "P05": "0.30 0.75 0.65 1",
    "P06": "0.55 0.45 0.80 1", "P08": "0.92 0.94 0.97 {a}", "servo": "0.12 0.12 0.14 1", "P02": "0.90 0.35 0.35 1",
    "P03": "0.85 0.50 0.20 1", "P07": "0.60 0.80 0.40 1", "P10": "0.95 0.60 0.75 1", "P12": "1.0 0.55 0.45 1", "ear_servo": "0.25 0.25 0.30 1",
    "nucleo": "0.15 0.45 0.25 1", "shield": "0.10 0.30 0.60 1", "face": "0.10 0.10 0.10 1", "battery": "0.85 0.80 0.15 1",
    "standoff": "0.70 0.70 0.70 1",
}
CAD_PARTS = ["P01_pelvis_base", "P01c_yaw_servo_cap", "P04_thigh", "P05_shin", "P06_foot", "P08_shell"]


OVERLAP_MAX_MM3 = 1.0
KNOWN_OVERLAPS = {}   # ("l_P04_thigh", "l_P05_shin"): {"known": "Oxx ...", "pin": mm3, "tol": mm3}


def judge_overlap(a, b, v):
    k = KNOWN_OVERLAPS.get((a, b)) or KNOWN_OVERLAPS.get((b, a)) or {}
    return V.judge(f"overlap {a} x {b}", v <= OVERLAP_MAX_MM3, round(v, 1), f"<= {OVERLAP_MAX_MM3} mm3",
                   "assembly_view column ray parity", known=k.get("known"), pin=k.get("pin"), tol=k.get("tol", 1.0))


def fmt(*v):
    return " ".join(f"{x:.6g}" for x in v)


def mm(v):
    return v / 1000.0


# ---------------------------------------------------------------- config helpers
def cfg_get(cfg, key):
    """'servo_sts3215.body[1]' -> value."""
    cur = cfg
    for part in key.split("."):
        m = re.fullmatch(r"([A-Za-z0-9_]+)((?:\[\d+\])*)", part)
        cur = cur[m.group(1)]
        for idx in re.findall(r"\[(\d+)\]", m.group(2)):
            cur = cur[int(idx)]
    return cur


def stale_params(cfg):
    """Compare the parameters each STL was built with (out/sc_scripts/<part>.json) with config now."""
    rows = []
    for part in CAD_PARTS:
        p = OUT / "sc_scripts" / f"{part}.json"
        if not p.exists():
            rows.append((part, "MISSING", "no out/sc_scripts file"))
            continue
        cmds = json.loads(p.read_text()).get("commands", [])
        bad = []
        for c in cmds:
            if c.get("command") != "parameters.add":
                continue
            pr = c["params"]
            m = re.match(r"config (\S+)", pr.get("comment", ""))
            if not m:
                continue
            try:
                want = float(cfg_get(cfg, m.group(1)))
            except (KeyError, TypeError, ValueError, IndexError):
                continue
            got = float(re.match(r"\s*(-?[\d.eE+-]+)", pr["expression"]).group(1))
            if abs(got - want) > 1e-6:
                bad.append(f"{m.group(1)} built {got:g} config {want:g}")
        stl = OUT / f"{part}.stl"
        older = stl.exists() and stl.stat().st_mtime + 1 < p.stat().st_mtime
        rows.append((part, "WARN" if bad or older else "OK",
                     "; ".join(bad) + (" STL older than its script" if older else "") if bad or older else "STL params = config"))
    return rows


def urdf_rows(cfg):
    """out/leg_assembly URDF (SolidCraft export) joint offsets vs config lengths."""
    p = OUT / "leg_assembly" / "leg_assembly.urdf"
    if not p.exists():
        return [("leg_assembly URDF", "MISSING", str(p.relative_to(ROOT)))]
    r = ET.parse(p).getroot()
    j = {e.get("name"): [float(v) * 1000 for v in e.find("origin").get("xyz").split()] for e in r.findall("joint")}
    L = cfg["legs"]
    knee_ankle = j["ankle"][0]                      # ankle origin in the shin frame: (shin, 0, 0) m
    sole_knee = j["P04_thigh_fixed"][2]             # base (sole) -> thigh origin (knee) = ankle_height + shin
    out = []
    for name, got, want in (("URDF knee-ankle vs legs.shin", knee_ankle, L["shin"]),
                            ("URDF sole-knee vs ankle_height + shin", sole_knee, L["ankle_height"] + L["shin"])):
        out.append((name, "OK" if abs(got - want) < 0.01 else "WARN", f"{got:.2f} vs {want:.2f} mm"))
    return out


# ---------------------------------------------------------------- shell sections (for face board and ears)
def line_crossings(mesh, z, axis, c=0.0):
    """Crossings of the horizontal line {z, other horizontal coordinate = c} with the mesh surface (mm).
    axis 0: sorted x values on y = c; axis 1: sorted y values on x = c."""
    import trimesh
    seg = trimesh.intersections.mesh_plane(mesh, plane_normal=[0, 0, 1], plane_origin=[0, 0, z])
    o = 1 - axis
    a, b = seg[:, 0, :], seg[:, 1, :]
    ao, bo = a[:, o] - c, b[:, o] - c
    m = (ao * bo <= 0) & (ao != bo)
    t = ao[m] / (ao[m] - bo[m])
    return np.sort(a[m, axis] + t * (b[m, axis] - a[m, axis]))


def inner_wall(mesh, axis, zs, cs):
    """Smallest inner-skin coordinate (+axis side) over the lines z in zs, other coordinate in cs: the box placed
    inside that value clears the wall on all those lines (outer skin = last crossing, inner skin = the one before)."""
    v = []
    for z in zs:
        for c in cs:
            x = line_crossings(mesh, z, axis, c)
            x = x[x > 0]
            if len(x) >= 2:
                v.append(x[-2])
    return min(v)


# ---------------------------------------------------------------- MJCF assembly
def build_xml(cfg, args):
    sys.path.insert(0, str(SIM))
    import gen_mjcf                                  # reads the same config at import
    root = ET.fromstring(gen_mjcf.build())
    import trimesh

    L, SV, PR, PE, SH, DK, LK = (cfg[k] for k in ("legs", "servo_sts3215", "print", "pelvis", "shell", "deck", "link"))
    b0, b1, b2 = SV["body"]
    mbh, a_ax = SV["main_body_height"], SV["axis_from_shaft_end"]
    T, hs, clr, wall = PE["thickness"], L["hip_spacing"] / 2, PR["clearance"], PR["wall"]

    root.set("model", root.get("model") + "_assembly")
    root.insert(0, ET.Comment(" generated by tools/cad/assembly_view.py from gen_mjcf.build() + track-a-cad/out/*.stl - do not hand-edit "))
    comp = root.find("compiler")
    comp.set("meshdir", "../track-a-cad/out")       # relative to this file (public repo: no absolute paths)
    vis = ET.Element("visual")
    ET.SubElement(vis, "global", offwidth="1600", offheight="1600")
    ET.SubElement(vis, "headlight", ambient="0.35 0.35 0.35", diffuse="0.5 0.5 0.5")
    root.insert(list(root).index(comp) + 2, vis)
    dflt = root.find("default")
    dc = ET.SubElement(dflt, "default", {"class": "cad"})
    ET.SubElement(dc, "geom", contype="0", conaffinity="0", group="1", mass="0", density="0")

    asset = ET.Element("asset")
    root.insert(list(root).index(dflt) + 1, asset)
    ET.SubElement(asset, "texture", type="skybox", builtin="gradient", rgb1="0.95 0.96 0.98", rgb2="0.70 0.76 0.84",
                  width="256", height="256")
    ET.SubElement(asset, "texture", name="grid", type="2d", builtin="checker", rgb1="0.86 0.86 0.84",
                  rgb2="0.78 0.78 0.76", width="256", height="256")
    ET.SubElement(asset, "material", name="grid", texture="grid", texrepeat="20 20", texuniform="true")
    s = mm(1)
    for part in CAD_PARTS:
        ET.SubElement(asset, "mesh", name=part, file=f"{part}.stl", scale=fmt(s, s, s))
        ET.SubElement(asset, "mesh", name=part + "_m", file=f"{part}.stl", scale=fmt(s, -s, s))   # mirrored in Y

    bodies = {b.get("name"): b for b in root.iter("body")}
    for b in bodies.values():                        # drop the sim's visual boxes; hide its collision geoms
        for g in list(b.findall("geom")):
            if g.get("class") in ("link", "vis_srv"):
                b.remove(g)
            else:
                g.set("group", "3")
    floor = root.find("worldbody").find("geom")
    floor.set("material", "grid")
    floor.attrib.pop("rgba", None)

    place = {}                                       # name -> (body, local pos mm, mirrored) for the placement table

    def mesh(body, name, part, pos_mm, mirror=False, rgba=None):
        ET.SubElement(bodies[body], "geom", {"class": "cad", "name": name, "type": "mesh",
                      "mesh": part + ("_m" if mirror else ""), "pos": fmt(*[mm(v) for v in pos_mm]),
                      "rgba": rgba or RGBA[part.split("_")[0]]})
        place[name] = (body, np.array(pos_mm, float), mirror)

    def box(body, name, centre_mm, size_mm, key):
        ET.SubElement(bodies[body], "geom", {"class": "cad", "name": name, "type": "box",
                      "pos": fmt(*[mm(v) for v in centre_mm]), "size": fmt(*[mm(v) / 2 for v in size_mm]),
                      "rgba": RGBA[key]})

    def span(lo, hi):                                # (centre, size) of an interval
        return (lo + hi) / 2, abs(hi - lo)

    # --- torso: P01, P08, caps, yaw servos, battery, deck, electronics
    mesh("torso", "P01_pelvis_base", "P01_pelvis_base", [0, 0, -T])
    mesh("torso", "P08_shell", "P08_shell", [0, 0, -SH["bottom_below_pelvis_floor"]], rgba=RGBA["P08"].format(a=args.shell_alpha))
    wh = mbh + clr                                   # pocket wall top above the plate top = cap underside (P01 recipe)
    xs_c, xs_l = span(-(b0 - a_ax), a_ax)            # servo body along its length: shaft end at +a from the axis
    for side, n in ((1, "l"), (-1, "r")):
        mesh("torso", f"{n}_P01c_yaw_servo_cap", "P01c_yaw_servo_cap", [0, side * hs, wh], mirror=side < 0)
        box("torso", f"{n}_yaw_servo", [xs_c, side * hs, mbh / 2], [xs_l, b1, mbh], "servo")
    bl, bw, bh = NOT_IN_CONFIG["battery"][0]
    bay = PE["battery_bay"]
    box("torso", "battery", [0, 0, bh / 2], [min(bl, bay[0]), min(bw, bay[1]), bh], "battery")
    dz, dt = DK["height_above_pelvis"], NOT_IN_CONFIG["deck_thickness"][0]
    box("torso", "P07_deck", [0, 0, dz + dt / 2], [DK["size"][0], DK["size"][1], dt], "P07")
    for i, (x, y) in enumerate(PE["inserts"]):
        if abs(y) < hs / 2:                          # inner inserts = deck standoffs (spec s3 P01: 4 at +-28, +-30)
            ET.SubElement(bodies["torso"], "geom", {"class": "cad", "name": f"standoff{i}", "type": "cylinder",
                          "pos": fmt(mm(x), mm(y), mm(dz / 2)), "size": fmt(mm(PE["insert_boss"][0]) / 2, mm(dz) / 2),
                          "rgba": RGBA["standoff"]})
    nx, ny, nh = NOT_IN_CONFIG["nucleo"][0]
    box("torso", "nucleo", [0, 0, dz + dt + nh / 2], [nx, ny, nh], "nucleo")
    sx, sy, st, sz = NOT_IN_CONFIG["shield"][0]
    box("torso", "shield", [0, 0, sz + st / 2], [sx, sy, st], "shield")

    shell = trimesh.load(OUT / "P08_shell.stl")      # shell frame mm, rim z = 0
    z0 = SH["bottom_below_pelvis_floor"]
    zf = SH["face_z_frac"] * SH["height"]
    ft = NOT_IN_CONFIG["face_board_t"][0]
    vis_w, vis_h = SH["visor"]
    x_in = inner_wall(shell, 0, (zf - vis_h / 2, zf, zf + vis_h / 2), (-vis_w / 2, 0, vis_w / 2))
    box("torso", "face_board", [x_in - ft / 2, 0, zf - z0], [ft, vis_w, vis_h], "face")
    EA = cfg.get("ears") or {}
    x_ear = EA.get("x_offset", 0.0)
    z_ear = SH["z_widest"] + EA.get("crown_t", 0.5) * (SH["height"] - SH["z_widest"])   # crown station (0.5 = P08 section z4, gen_shell.py)
    (el, ew, eh), (fx_, fy_, fz_) = NOT_IN_CONFIG["ear_servo"][0], NOT_IN_CONFIG["ear_flap"][0]
    y_out = line_crossings(shell, z_ear, 1, x_ear)[-1]
    y_in = inner_wall(shell, 1, (z_ear - ew / 2, z_ear, z_ear + ew / 2), (-el / 2, 0, el / 2))
    for side, n in ((1, "l"), (-1, "r")):
        box("torso", f"{n}_ear_servo", [0, side * (y_in - eh / 2), z_ear - z0], [el, eh, ew], "ear_servo")
        if not EA or EA["shape"] == "box" and not EA["tilt_out_deg"]:
            fx_, fy_, fz_ = EA["size"] if EA else (fx_, fy_, fz_)
            box("torso", f"{n}_P10_ear", [x_ear, side * (y_out + fy_ / 2), z_ear - z0 + fz_ / 2 + (EA["rise"] if EA else 0)], [fx_, fy_, fz_], "P10")
        else:                                        # tilted or ellipsoid ear stand-in (config ears)
            ex, ey, ez = EA["size"]
            tilt = math.radians(EA["tilt_out_deg"]) * side
            g = {"class": "cad", "name": f"{n}_P10_ear", "type": EA["shape"], "rgba": RGBA["P10"],
                 "pos": fmt(mm(x_ear), mm(side * (y_out + ey / 2) + ez / 2 * math.sin(tilt)), mm(z_ear - z0 + EA["rise"] + ez / 2 * math.cos(tilt))),
                 "euler": fmt(-math.degrees(tilt), 0, 0)}
            g["size"] = fmt(mm(ex) / 2, mm(ey) / 2, mm(ez) / 2) if EA["shape"] == "ellipsoid" else fmt(mm(ex) / 2, mm(ey) / 2, mm(ez) / 2)
            ET.SubElement(bodies["torso"], "geom", g)

    AR = cfg.get("arms")
    if AR and AR.get("enabled", True):                # simple passive arms (config arms): ellipsoid stand-in hung from the shell side
        ax_, ay_, az_ = AR["size"]
        z_p = AR["z_frac"] * SH["height"]
        y_p = line_crossings(shell, z_p, 1, AR.get("x_offset", 0.0))[-1]
        out, fwd = math.radians(AR["rest_out_deg"]), math.radians(AR["rest_fwd_deg"])
        for side, n in ((1, "l"), (-1, "r")):
            d = np.array([math.sin(fwd), side * math.sin(out), -math.cos(out) * math.cos(fwd)])
            d /= np.linalg.norm(d)                    # from the pivot down the arm
            piv = np.array([AR.get("x_offset", 0.0), side * y_p + side * ay_ / 2, z_p - z0])
            c = piv + d * (az_ / 2 - AR["pivot_from_top"])
            ET.SubElement(bodies["torso"], "geom", {"class": "cad", "name": f"{n}_P12_arm", "type": "ellipsoid", "rgba": RGBA["P12"],
                          "pos": fmt(*[mm(v) for v in c]), "zaxis": fmt(*d), "size": fmt(mm(ax_) / 2, mm(ay_) / 2, mm(az_) / 2)})

    # --- legs
    th, sh_, ah = L["thigh"], L["shin"], L["ankle_height"]
    yr, ra = L["yaw_horn_above_roll"], L["roll_above_pitch"]
    hc = mbh / 2 + clr                               # link cheek inner face |y| (_link recipe)
    lz_c, lz_l = span(-a_ax, b0 - a_ax)              # link servo along +Z from its axis (_link recipe pocket)
    for side, n in ((1, "l"), (-1, "r")):
        mir = args.mirror_right_leg and side < 0
        # hip_yaw body (origin on the yaw axis at the plate top): roll servo, shaft along X, body inward along Y
        yc, yl = span(side * a_ax, -side * (b0 - a_ax))
        box(f"{n}_hip_yaw", f"{n}_roll_servo", [0, yc, -yr], [mbh, yl, b1], "servo")
        top, bot = -(T + SV["horn_thickness"]), -yr + b1 / 2       # P02 plate between the yaw horn and the roll servo
        if top - bot < wall:
            top = bot + wall
        box(f"{n}_hip_yaw", f"{n}_P02_plate", [0, yc, (top + bot) / 2], [mbh + 2 * (clr + wall), yl, top - bot], "P02")
        ic, il = span(-side * ((SV["horn_diameter"] + SV["horn_clearance"]) / 2 + clr), -side * (b0 - a_ax))
        for sx_ in (1, -1):
            box(f"{n}_hip_yaw", f"{n}_P02_cheek{'fb'[sx_ < 0]}", [sx_ * (hc + wall / 2), ic, (top - yr - b1 / 2) / 2],
                [wall, il, top + yr + b1 / 2], "P02")
        # hip_roll body (origin on the roll axis): pitch servo (gen_mjcf layout: length along -X, shaft along Y)
        box(f"{n}_hip_roll", f"{n}_pitch_servo", [xs_c, 0, -ra], [xs_l, mbh, b1], "servo")
        # P03: clevis plates on the roll horn / idler down to the pitch servo top, a rear bridge and a rear wall
        # behind the pitch servo (kept out of the thigh clevis sweep; front connection not modelled)
        ci = LK["clevis_inner"] / 2
        p_top, p_bot = (SV["horn_diameter"] + SV["horn_clearance"]) / 2, -ra + b1 / 2
        for sx_ in (1, -1):
            box(f"{n}_hip_roll", f"{n}_P03_cheek{'fb'[sx_ < 0]}", [sx_ * (ci + wall / 2), 0, (p_top + p_bot) / 2],
                [wall, b1, p_top - p_bot], "P03")
        xr = -(b0 - a_ax)                            # pitch servo rear face
        bx_c, bx_l = span(xr - wall, -ci)
        box(f"{n}_hip_roll", f"{n}_P03_bridge", [bx_c, 0, p_bot + wall / 2], [bx_l, 2 * (hc + wall), wall], "P03")
        box(f"{n}_hip_roll", f"{n}_P03_rear", [xr - wall / 2, 0, -ra + wall / 2], [wall, 2 * (hc + wall), b1 + wall], "P03")
        # links and foot
        mesh(f"{n}_thigh", f"{n}_P04_thigh", "P04_thigh", [0, 0, -th], mirror=mir)
        box(f"{n}_thigh", f"{n}_knee_servo", [0, 0, -th + lz_c], [b1, mbh, lz_l], "servo")
        mesh(f"{n}_shin", f"{n}_P05_shin", "P05_shin", [0, 0, -sh_], mirror=mir)
        box(f"{n}_shin", f"{n}_ankle_servo", [0, 0, -sh_ + lz_c], [b1, mbh, lz_l], "servo")
        mesh(f"{n}_foot", f"{n}_P06_foot", "P06_foot", [0, 0, -ah], mirror=mir)

    ET.indent(root, space="  ")
    return root, place


# ---------------------------------------------------------------- pose
def set_pose(m, d, cfg, pose):
    import mujoco
    k = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_KEY, "stand")
    d.qpos[:] = m.key_qpos[k]
    d.ctrl[:] = m.key_ctrl[k]
    if pose == "neutral":
        mujoco.mj_forward(m, d)
        return
    nd = cfg["legs"]["neutral_pose_deg"]
    f = 0.0 if pose == "zero" else 2.0              # crouch = twice the neutral angles (foot stays flat)
    for s in "lr":
        for j, key in (("hip_pitch", "hip_pitch"), ("knee", "knee"), ("ankle", "ankle")):
            jid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, f"{s}_{j}")
            d.qpos[m.jnt_qposadr[jid]] = math.radians(f * nd[key])
    mujoco.mj_forward(m, d)
    low = min(d.site_xpos[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_SITE, f"{s}_foot_site")][2] for s in "lr")
    d.qpos[2] += KEY_SOLE[0] - low                  # lowest sole at the keyframe's sole height
    mujoco.mj_forward(m, d)


KEY_SOLE = [0.0]                                     # sole height above the floor in the keyframe (m)


# ---------------------------------------------------------------- world meshes from the compiled model
def world_meshes(m, d):
    """name -> (trimesh in metres, rgba) for every visible (group < 3) non-plane geom."""
    import mujoco
    import trimesh
    out = {}
    for g in range(m.ngeom):
        if m.geom_group[g] >= 3 or m.geom_type[g] == mujoco.mjtGeom.mjGEOM_PLANE:
            continue
        name = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_GEOM, g) or f"geom{g}"
        t = m.geom_type[g]
        sz = m.geom_size[g]
        if t == mujoco.mjtGeom.mjGEOM_MESH:
            mi = m.geom_dataid[g]
            va, vn = m.mesh_vertadr[mi], m.mesh_vertnum[mi]
            fa, fn = m.mesh_faceadr[mi], m.mesh_facenum[mi]
            tm = trimesh.Trimesh(m.mesh_vert[va:va + vn].copy(), m.mesh_face[fa:fa + fn].copy(), process=True)
        elif t == mujoco.mjtGeom.mjGEOM_BOX:
            tm = trimesh.creation.box(extents=2 * sz[:3])
        elif t == mujoco.mjtGeom.mjGEOM_CYLINDER:
            tm = trimesh.creation.cylinder(radius=sz[0], height=2 * sz[1], sections=32)
        else:
            continue
        T4 = np.eye(4)
        T4[:3, :3] = d.geom_xmat[g].reshape(3, 3)
        T4[:3, 3] = d.geom_xpos[g]
        tm.apply_transform(T4)
        out[name] = (tm, m.geom_rgba[g].copy())
    return out


# ---------------------------------------------------------------- interpenetration (column ray parity)
def _columns(tris, gx, gy):
    """z crossings of the vertical grid lines (gx[i], gy[j]) with triangles tris (n, 3, 3). Each triangle is tested only
    against the grid lines inside its xy box. Returns {column index i * len(gy) + j: sorted z array}."""
    p0, ny = gx[1] - gx[0] if len(gx) > 1 else 1.0, len(gy)
    p1 = gy[1] - gy[0] if len(gy) > 1 else 1.0
    mn, mx = tris[:, :, :2].min(1), tris[:, :, :2].max(1)
    ix0 = np.clip(np.ceil((mn[:, 0] - gx[0]) / p0), 0, len(gx)).astype(int)
    ix1 = np.clip(np.floor((mx[:, 0] - gx[0]) / p0), -1, len(gx) - 1).astype(int)
    iy0 = np.clip(np.ceil((mn[:, 1] - gy[0]) / p1), 0, ny).astype(int)
    iy1 = np.clip(np.floor((mx[:, 1] - gy[0]) / p1), -1, ny - 1).astype(int)
    nxs, nys = np.maximum(ix1 - ix0 + 1, 0), np.maximum(iy1 - iy0 + 1, 0)
    cnt = nxs * nys
    ti = np.repeat(np.arange(len(tris)), cnt)
    k = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt)       # index inside each triangle's box
    ix = ix0[ti] + k // np.maximum(nys[ti], 1)
    iy = iy0[ti] + k % np.maximum(nys[ti], 1)
    px, py = gx[ix], gy[iy]
    a, b, c = tris[ti, 0], tris[ti, 1], tris[ti, 2]
    den = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    ok = np.abs(den) > 1e-12
    den = np.where(ok, den, 1.0)
    w0 = ((b[:, 1] - c[:, 1]) * (px - c[:, 0]) + (c[:, 0] - b[:, 0]) * (py - c[:, 1])) / den
    w1 = ((c[:, 1] - a[:, 1]) * (px - c[:, 0]) + (a[:, 0] - c[:, 0]) * (py - c[:, 1])) / den
    w2 = 1 - w0 - w1
    hit = ok & (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
    z = (w0 * a[:, 2] + w1 * b[:, 2] + w2 * c[:, 2])[hit]
    col = (ix * ny + iy)[hit]
    o = np.lexsort((z, col))
    col, z = col[o], z[o]
    cols, starts = np.unique(col, return_index=True)
    return dict(zip(cols.tolist(), np.split(z, starts[1:])))


def overlap_volume(A, B, pitch):
    """Volume (mm3) inside both closed meshes A and B (mm), by integrating inside intervals along vertical columns."""
    lo = np.maximum(A.bounds[0], B.bounds[0])
    hi = np.minimum(A.bounds[1], B.bounds[1])
    if np.any(hi <= lo):
        return 0.0, 0
    jit = pitch * np.array([0.1234567, 0.3456789])   # keep rays off edges and vertices
    gx = np.arange(lo[0] + pitch / 2, hi[0], pitch) + jit[0]
    gy = np.arange(lo[1] + pitch / 2, hi[1], pitch) + jit[1]
    if len(gx) == 0 or len(gy) == 0:
        return 0.0, 0
    res = []
    for M in (A, B):
        tr = M.triangles
        mn, mx = tr[:, :, :2].min(1), tr[:, :, :2].max(1)
        keep = np.all(mx >= lo[:2], 1) & np.all(mn <= hi[:2], 1)
        res.append(_columns(tr[keep], gx, gy))
    vol, odd = 0.0, 0
    ca, cb = res
    for col in ca.keys() & cb.keys():
        za, zb = ca[col], cb[col]
        if len(za) % 2 or len(zb) % 2:
            odd += 1
            continue
        ia, ib = za.reshape(-1, 2), zb.reshape(-1, 2)
        ov = np.minimum(ia[:, None, 1], ib[None, :, 1]) - np.maximum(ia[:, None, 0], ib[None, :, 0])
        vol += ov[ov > 0].sum()
    return vol * pitch * pitch, odd


def selftest():
    """Known answers: two 10 mm cubes offset 5 mm in x overlap 500 mm3; a sphere r 10 vs a cube 20 around it holds
    the sphere volume 4/3 pi r^3 = 4188.8 mm3 (icosphere is slightly smaller); disjoint cubes 0."""
    import trimesh
    a = trimesh.creation.box(extents=[10, 10, 10])
    b = a.copy().apply_translation([5, 0, 0])
    c = a.copy().apply_translation([10.5, 0, 0])
    sph = trimesh.creation.icosphere(subdivisions=4, radius=10)
    cube = trimesh.creation.box(extents=[20, 20, 20])
    ok = True
    for name, (A, B), want, tol in (("cubes 5 mm offset", (a, b), 500.0, 0.01),
                                    ("sphere in cube", (sph, cube), sph.volume, 0.01),
                                    ("disjoint cubes", (a, c), 0.0, 0.0)):
        v, odd = overlap_volume(A, B, 0.25)
        good = abs(v - want) <= tol * max(want, 1.0) and odd == 0
        ok &= good
        print(f"{'OK' if good else 'FAIL':4s} {name:20s} {v:9.1f} mm3 (want {want:.1f})")
    # gate: CAD-CAD overlap fails unless known with a matching pin (fail closed)
    KNOWN_OVERLAPS[("ta", "tb")] = {"known": "Oxx", "pin": 93.5, "tol": 1.0}
    cases = ((("x", "y", 0.4), V.PASS), (("x", "y", 5.0), V.FAIL), (("tb", "ta", 93.0), V.KNOWN),
             (("ta", "tb", 120.0), V.FAIL), (("ta", "tb", 0.0), V.FAIL))
    for args, want in cases:
        got = judge_overlap(*args)["status"]
        ok &= got == want
        print(f"{'OK' if got == want else 'FAIL':4s} overlap verdict {args} -> {got} (want {want})")
    del KNOWN_OVERLAPS[("ta", "tb")]
    print(f"assembly_view selftest: {'OK' if ok else 'FAILED'}")
    return 0 if ok else 1


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--view", action="store_true", help="interactive viewer (macOS: run with mjpython)")
    ap.add_argument("--pose", choices=("neutral", "zero", "crouch"), default="neutral")
    ap.add_argument("--mirror-right-leg", action="store_true",
                    help="mirror P04/P05/P06 on the right leg (ID proposal: horn outboard); default = same part both legs, horn +Y")
    ap.add_argument("--shell-alpha", type=float, default=0.35)
    ap.add_argument("--no-glb", action="store_true")
    ap.add_argument("--no-png", action="store_true")
    ap.add_argument("--pitch", type=float, default=0.5, help="grid pitch (mm) of the interpenetration check")
    ap.add_argument("--selftest", action="store_true", help="known-answer test of the interpenetration integrator")
    ap.add_argument("--wait", type=int, default=0, help="retry for N s while out/*.stl is incomplete (rebuild running)")
    args = ap.parse_args()

    import mujoco
    import trimesh
    if args.selftest:
        return selftest()
    cfg = json.loads(CFG_PATH.read_text())
    t_end = time.time() + args.wait
    while True:                                      # out/ may be mid-rebuild by sc_build.py
        bad = [p for p in CAD_PARTS if not (OUT / f"{p}.stl").exists() or not trimesh.load(OUT / f"{p}.stl").is_watertight]
        if not bad or time.time() > t_end:
            break
        print(f"waiting for {bad}")
        time.sleep(10)
    if bad:
        print(f"ERROR: missing or open STL {bad}; rerun sc_build.py or --wait 60")
        return 2

    root, place = build_xml(cfg, args)
    XML_OUT.write_text(ET.tostring(root, encoding="unicode") + "\n")
    print(f"wrote {XML_OUT.relative_to(ROOT)}")
    m = mujoco.MjModel.from_xml_path(str(XML_OUT))
    d = mujoco.MjData(m)
    k = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_KEY, "stand")
    d.qpos[:] = m.key_qpos[k]
    mujoco.mj_forward(m, d)
    KEY_SOLE[0] = min(d.site_xpos[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_SITE, f"{s}_foot_site")][2] for s in "lr")
    set_pose(m, d, cfg, args.pose)

    if args.view:
        import mujoco.viewer
        try:
            with mujoco.viewer.launch_passive(m, d) as v:   # static pose, no stepping
                while v.is_running():
                    v.sync()
                    time.sleep(0.02)
        except RuntimeError as e:                    # plain python on macOS: fall back to the blocking viewer
            print(f"launch_passive: {e}; using mujoco.viewer.launch (simulates; press space to pause)")
            mujoco.viewer.launch(m, d)
        return 0

    warn = False
    gate = []
    print(f"\n== STL build parameters vs config (pose {args.pose})")
    for r in stale_params(cfg) + urdf_rows(cfg):
        st = "OK" if r[1] == "OK" else "FAIL"
        gate.append(V.verdict(f"stl/urdf {r[0]}", V.PASS if st == "OK" else V.FAIL, detail=f"{r[1]} {r[2]}",
                              method="assembly_view parameters vs config"))
        print(f"{st:7s} {r[0]:40s} {r[2]}")

    # placement: part-frame features (from config) in world vs MJCF joint anchors
    print("\n== placement (world mm): CAD part feature vs MJCF")
    jid = lambda n: mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, n)
    anchor = lambda n: d.xanchor[jid(n)] * 1000
    bid = lambda n: mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, n)

    def feat(geom, local):
        body, pos, mir = place[geom]
        p = np.array(local, float) * (1, -1 if mir else 1, 1) + pos
        return d.xpos[bid(body)] * 1000 + d.xmat[bid(body)].reshape(3, 3) @ p

    L, PE, SH = cfg["legs"], cfg["pelvis"], cfg["shell"]
    wm = world_meshes(m, d)
    rows = [("P01 plate top", feat("P01_pelvis_base", [0, 0, PE["thickness"]]), d.xpos[bid("torso")] * 1000, "torso origin")]
    for s, sg in (("l", 1), ("r", -1)):
        rows += [
            (f"P01 yaw axis {s}", feat("P01_pelvis_base", [0, sg * L["hip_spacing"] / 2, PE["thickness"]]), anchor(f"{s}_hip_yaw"), f"{s}_hip_yaw anchor"),
            (f"P01c {s} yaw axis (xy)", feat(f"{s}_P01c_yaw_servo_cap", [0, 0, 0]) * (1, 1, 0), anchor(f"{s}_hip_yaw") * (1, 1, 0), f"{s}_hip_yaw anchor"),
            (f"P04 {s} upper axis", feat(f"{s}_P04_thigh", [0, 0, L["thigh"]]), anchor(f"{s}_hip_pitch"), f"{s}_hip_pitch anchor"),
            (f"P04 {s} lower axis", feat(f"{s}_P04_thigh", [0, 0, 0]), anchor(f"{s}_knee"), f"{s}_knee anchor"),
            (f"P05 {s} upper axis", feat(f"{s}_P05_shin", [0, 0, L["shin"]]), anchor(f"{s}_knee"), f"{s}_knee anchor"),
            (f"P05 {s} lower axis", feat(f"{s}_P05_shin", [0, 0, 0]), anchor(f"{s}_ankle"), f"{s}_ankle anchor"),
            (f"P06 {s} ankle axis", feat(f"{s}_P06_foot", [0, 0, L["ankle_height"]]), anchor(f"{s}_ankle"), f"{s}_ankle anchor"),
        ]
    for name, got, want, what in rows:
        dd = np.linalg.norm(got - want)
        st = "OK" if dd < 0.01 else "FAIL"
        gate.append(V.verdict(f"placement {name}", V.PASS if st == "OK" else V.FAIL, round(float(dd), 3), "< 0.01 mm",
                              "assembly_view feature vs MJCF anchor"))
        print(f"{st:5s} {name:24s} {fmt(*got.round(2)):>26s}  vs {what:18s} {fmt(*want.round(2)):>26s}  d {dd:.3f}")
    print("-- measured from the compiled meshes")
    for s in "lr":
        g = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, f"{s}_sole")
        sole_box = (d.geom_xpos[g][2] - m.geom_size[g][2]) * 1000
        low = wm[f"{s}_P06_foot"][0].bounds[0][2] * 1000
        print(f"INFO  P06 {s} lowest vertex z {low:.2f} mm; MJCF sole box bottom {sole_box:.2f} mm (floor 0)")
    gsh = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, "shell")
    sb = wm["P08_shell"][0].bounds * 1000
    ell = (d.geom_xpos[gsh] - m.geom_size[gsh]) * 1000, (d.geom_xpos[gsh] + m.geom_size[gsh]) * 1000
    print(f"INFO  P08 bbox x {sb[0][0]:.1f}..{sb[1][0]:.1f} y {sb[0][1]:.1f}..{sb[1][1]:.1f} z {sb[0][2]:.1f}..{sb[1][2]:.1f}; "
          f"MJCF shell ellipsoid x {ell[0][0]:.1f}..{ell[1][0]:.1f} y {ell[0][1]:.1f}..{ell[1][1]:.1f} z {ell[0][2]:.1f}..{ell[1][2]:.1f}")
    pb = wm["P01_pelvis_base"][0].bounds * 1000
    print(f"INFO  P01 bbox z {pb[0][2]:.1f}..{pb[1][2]:.1f}; torso origin z {d.xpos[bid('torso')][2]*1000:.1f}")

    # interpenetration: CAD-CAD pairs whose boxes overlap (FAIL unless known), and placeholder pairs (INFO)
    print(f"\n== interpenetration, pose {args.pose} (column ray parity, pitch {args.pitch} mm; mm3)")
    cad = [n for n in wm if n.endswith(tuple(CAD_PARTS))]
    other = [n for n in wm if n not in cad]
    mmesh = {n: wm[n][0].copy().apply_scale(1000.0) for n in wm}
    pairs = []
    names = cad + other
    part_of = lambda n: re.sub(r"_(plate|cheek[fb]|bridge|rear)$", "", n)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if part_of(a) == part_of(b) or (a.startswith("standoff") and b in ("P07_deck", "P01_pelvis_base")):
                continue                             # pieces of one placeholder part; standoffs end on deck / plate
            A, B = mmesh[a], mmesh[b]
            if np.all(A.bounds[1] > B.bounds[0]) and np.all(B.bounds[1] > A.bounds[0]):
                pairs.append((a, b))
    for a, b in pairs:
        v, odd = overlap_volume(mmesh[a], mmesh[b], args.pitch)
        both_cad = a in cad and b in cad
        note = ""
        if both_cad:
            g = judge_overlap(a, b, v)
            if odd:                                  # skipped columns: the volume is a lower bound only
                g = dict(g, status=V.UNVERIFIED if g["status"] == V.PASS else g["status"],
                         detail=f"{odd} odd columns skipped")
            gate.append(g)
            st = {V.PASS: "OK", V.KNOWN: "KNOWN"}.get(g["status"], g["status"])
            note = f"  {g['detail']}" if g["detail"] else ""
        else:
            st = "info" if v > 1.0 else "clear"
        print(f"{st:5s} {a:24s} x {b:24s} {v:9.1f}" + note + (f"  ({odd} odd columns skipped)" if odd and not both_cad else ""))

    if not args.no_png:
        PNG_DIR.mkdir(parents=True, exist_ok=True)
        try:
            r = mujoco.Renderer(m, 1200, 1200)
            cam = mujoco.MjvCamera()
            com = d.xpos[bid("torso")].copy()
            top = sb[1][2] / 1000
            cam.lookat[:] = (0, 0, top / 2)
            cam.distance = 1.7 * top
            from PIL import Image
            for view, az, el in (("front", 180, -5), ("side", 270, -5), ("iso", 140, -22)):
                cam.azimuth, cam.elevation = az, el
                r.update_scene(d, cam)
                p = PNG_DIR / f"assembly_{view}.png"
                Image.fromarray(r.render()).save(p, optimize=True)
                print(f"wrote {p.relative_to(ROOT)}")
            r.close()
        except Exception as e:                       # offscreen GL failed: report; GLB below still works
            print(f"WARN offscreen render failed: {e!r} (open the GLB or use --view)")
            warn = True

    if not args.no_glb:
        scene = trimesh.Scene()
        yup = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], float)   # glTF is Y-up
        for n, (tm, rgba) in wm.items():
            tm = tm.copy()
            tm.apply_transform(yup)
            mat = trimesh.visual.material.PBRMaterial(name=n, baseColorFactor=(rgba * 255).astype(np.uint8),
                                                      metallicFactor=0.0, roughnessFactor=0.7,
                                                      alphaMode="BLEND" if rgba[3] < 1 else "OPAQUE", doubleSided=rgba[3] < 1)
            tm.visual = trimesh.visual.TextureVisuals(material=mat)
            scene.add_geometry(tm, node_name=n, geom_name=n)
        GLB_OUT.write_bytes(scene.export(file_type="glb"))
        mb = GLB_OUT.stat().st_size / 1e6
        print(f"wrote {GLB_OUT.relative_to(ROOT)} ({mb:.1f} MB{', over ' + str(GLB_MAX_MB) + ' MB: do not commit' if mb > GLB_MAX_MB else ''})")

    print("\nNOT_IN_CONFIG placeholder sizes (UNVERIFIED): " + "; ".join(f"{k} {v[0]}" for k, v in NOT_IN_CONFIG.items()))
    doc = V.write(OUT / "assembly_gate.json", gate, tool="assembly_view", pose=args.pose,
                  mirror_right_leg=args.mirror_right_leg, pitch_mm=args.pitch)
    print("verdicts: " + ", ".join(f"{k} {c}" for k, c in doc["counts"].items()))
    print(f"assembly_view: {'FAILED' if doc['failed'] else 'WARN' if warn else 'OK'}")
    return 1 if doc["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
