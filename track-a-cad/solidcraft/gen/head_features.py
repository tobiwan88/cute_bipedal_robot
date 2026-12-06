"""Head features shared by gen_shell.py (P08 bosses) and gen_head.py (P09 bezel, P10 ear + hub + cradle, P12 arm,
P13 fit coupon): one definition of every pivot, axis and boss, all from config (`arms`, `ears`, `bezel`, `shell`,
`print`).

Placement numbers that depend on the skin (pivot points, skin normals, pad depths, the arm friction-face height) come
from shell_model.ShellModel and go into the recipes as derived numbers (like the inner loft sections): rerun the
generators after a config change. Features are built at the origin in a local frame (local +Z = boss axis outward,
local +Y = up, square to the axis) and placed with solid.move (matrix = local -> P08 frame).
"""
import math

import numpy as np

from shell_model import FIT_MARGIN

SIDES = ((1, "L"), (-1, "R"))       # +Y = left


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def rot(axis, ang):
    a = unit(axis)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * K @ K


def frame(axis, up=(0, 0, 1)):
    """(X, Y, Z) with Z = axis, Y = up made square to the axis, X = Y x Z (right-handed)."""
    z = unit(axis)
    y = unit(np.asarray(up, float) - np.dot(up, z) * z)
    return np.cross(y, z), y, z


def matrix(X, Y, Z, p):
    """solid.move matrix (row-major 3x4) of the local frame (X, Y, Z) at p."""
    R = np.column_stack([X, Y, Z])
    return [[float(R[i, 0]), float(R[i, 1]), float(R[i, 2]), round(float(p[i]), 6)] for i in range(3)]   # R unrounded: solid.move wants |RtR - I| < 1e-9


def num(v, unit_="mm"):
    return f"{float(v):.4f} {unit_}".strip()


# ------------------------------------------------------------------ arm (P12) and its shell boss
def arm_geom(SM, C, side):
    AR, S = C["arms"], C["shell"]
    H = S["height"]
    zp, xp = AR["z_frac"] * H, AR["x_offset"]
    P = SM.point_on(xp, zp, side)
    o = math.radians(AR["rest_out_deg"])
    a = np.array([0.0, side * math.cos(o), math.sin(o)])            # boss axis, outward; hanging arm leans out by o
    X, Y, Z = frame(a)
    d0 = np.array([0.0, side * math.sin(o), -math.cos(o)])          # hanging direction (square to a)
    w = a if np.dot(np.cross(a, d0), [1, 0, 0]) > 0 else -a        # +angle about w swings the tip forward (+X)
    R_p, c_off = AR["paddle_d"] / 2, AR["paddle_len"] / 2 - AR["pivot_from_top"]
    s_half = (AR["paddle_len"] - AR["paddle_d"]) / 2                # oval paddle (D54): disc swept over +-s_half
    # highest skin point (along a) under the paddle disc over the whole range -> friction face height
    xs, zs = np.meshgrid(np.arange(xp - 40, xp + 40.01, 0.5), np.arange(max(zp - 40, 0.5), min(zp + 40, H - 0.5), 0.5))
    pts = np.array([SM.point_on(x, z, side) for x, z in zip(xs.ravel(), zs.ravel())])
    rel = pts - P
    h = rel @ a
    q = rel - h[:, None] * a
    rr = [AR["range_deg"]] + ([AR["reserve_range_deg"]] if AR.get("reserve_range_deg") else [])
    lo, hi = min(r[0] for r in rr), max(r[1] for r in rr)          # D52: the driven range (+-100) stays clear too
    cov = np.zeros(len(pts), bool)
    for deg in np.arange(lo, hi + 0.01, 2.0):
        u = rot(w, math.radians(deg)) @ d0
        t_ = np.clip(q @ u, c_off - s_half, c_off + s_half)         # nearest point on the paddle centre line
        cov |= np.linalg.norm(q - t_[:, None] * u, axis=1) <= R_p
    bulge = float(h[cov].max())
    hF = max(bulge, 0.0) + AR["skin_gap"]
    pad_r = AR["boss_d"] / 2 + S["boss_pad"]
    n = SM.normal(pts[:, 0], pts[:, 1], pts[:, 2])
    r = np.linalg.norm(q, axis=1)
    inpad = r <= pad_r
    D = float(np.max(S["boss_pad"] * (n[inpad] @ a) - h[inpad])) + FIT_MARGIN
    return {"P": P, "a": a, "X": X, "Y": Y, "w": w, "d0": d0, "hF": hF, "bulge": bulge, "D_pad": D, "pad_r": pad_r, "c_off": c_off}


def arm_reserve(C, g):
    """Arm drive reserve (D52) in the arm boss frame (X, Y square to the axis a, Z = a outward, origin P on the skin):
    (centre, half extents) of the box kept free for a later 2-axis drive; servo size = ears.servo (UNVERIFIED)."""
    AR, sv, c = C["arms"], C["ears"]["servo"], C["print"]["clearance"]
    n, gap = AR["reserve"]
    depth = sv[2] + (sv[1] if n > 1 else 0.0) + 2 * c
    z0 = -(AR["boss_len"] + gap)
    half = np.array([sv[0] / 2 + c, sv[0] / 2 + c, depth / 2])
    return np.array([0.0, 0.0, z0 - depth / 2]), half


def arm_part_derived(C):
    """Arm paddle numbers used by P12 and by the P08 screw-stack rule (local thickness at the pivot, screw grip)."""
    AR, PR = C["arms"], C["print"]
    t, Rd = AR["paddle_t"], AR["dome_r"]
    r_piv = max(AR["paddle_len"] / 2 - AR["pivot_from_top"] - (AR["paddle_len"] - AR["paddle_d"]) / 2, 0.0)   # pivot to the swept centre line
    t_piv = t - (Rd - math.sqrt(Rd ** 2 - r_piv ** 2))               # dome height over the pivot
    cb_depth = AR["screw_head"][1] + PR["clearance"]
    return {"t_piv": t_piv, "grip": t_piv - cb_depth, "cb_depth": cb_depth}


# ------------------------------------------------------------------ ear (P10 + P10a hub + P10b cradle) and its shell boss
MY = np.diag([1.0, -1.0, 1.0])      # mirror in y: the right ear parts are the mirror images of the left ones


def ear_geom(SM, C):
    """Left ear, hub frame at the ear station E (crown_t, x_offset on the outer skin): Z = skin normal n (hub axis,
    outward), X = +x made square to n, Y = n x X. The right side is the mirror image in y (bodies mirrored on XZ,
    parts printed mirrored). Heights along Z from E: flange underside print.slide_clearance, hub inner end
    -(boss_len + hub_protrude), servo top one horn_t lower (horn on the hub end, UNVERIFIED)."""
    EA, S, PR = C["ears"], C["shell"], C["print"]
    H, zw = S["height"], S["z_widest"]
    z_e = zw + EA["crown_t"] * (H - zw)
    E = SM.point_on(EA["x_offset"], z_e, 1)
    n = SM.normal(*E)
    X = unit(np.array([1.0, 0, 0]) - n[0] * n)
    Y = np.cross(n, X)
    t = math.radians(EA["tilt_out_deg"])
    L = np.array([0.0, math.sin(t), math.cos(t)])                  # ear long axis (world, left)
    down = unit(np.array([0, 0, -1.0]) - (-n[2]) * n)               # world down, square to the hub axis
    td = math.tan(math.radians(EA["boss_draft_deg"]))
    pin_r = EA["cradle_pin"][0] / 2
    boss_end_r = EA["boss_od"] / 2 + EA["boss_len"] * td
    sv = EA["servo"]
    pin_y = max(boss_end_r + pin_r + EA["cradle_pin"][1], sv[1] / 2 + PR["clearance"] + EA["cradle_wall"] + pin_r)
    pad_r = max(EA["boss_od"] / 2 + S["boss_pad"], pin_y + pin_r + S["boss_pad_fillet"])
    xs, zs = np.meshgrid(np.arange(EA["x_offset"] - pad_r - 3, EA["x_offset"] + pad_r + 3.01, 0.5),
                         np.arange(z_e - pad_r - 6, min(z_e + pad_r + 6, H - 0.3), 0.5))
    pts = np.array([SM.point_on(x, z, 1) for x, z in zip(xs.ravel(), zs.ravel())])
    rel = pts - E
    h = rel @ n
    r = np.linalg.norm(rel - h[:, None] * n, axis=1)
    nn = SM.normal(pts[:, 0], pts[:, 1], pts[:, 2])
    inpad = r <= pad_r + td * 10
    D = float(np.max(S["boss_pad"] * (nn[inpad] @ n) - h[inpad])) + FIT_MARGIN
    z_fl0 = PR["slide_clearance"]
    z_hi = -(EA["boss_len"] + EA["hub_protrude"])
    z_st = z_hi - EA["horn_t"]
    lug_t = 2 * EA["cradle_wall"]
    # +angle about w swings the ear tip forward (+x)
    tip = L * EA["size"][2]
    w = n if np.cross(n, tip - (tip @ n) * n)[0] > 0 else -n
    lean = math.degrees(math.acos(float(np.clip(L @ n, -1, 1))))
    return {"E": E, "n": n, "X": X, "Y": Y, "L": L, "down": down, "td": td, "pin_r": pin_r, "pin_y": pin_y, "pad_r": pad_r,
            "D_pad": D, "z_fl0": z_fl0, "z_hi": z_hi, "z_st": z_st, "lug_t": lug_t, "w": w, "lean_deg": lean,
            "boss_end_r": boss_end_r, "z_e": z_e}


def ear_profile(C, h):
    """Ear half-width (fore-aft) and half-thickness at height h along its long axis: front view = neck_w at the base
    widening to size[0] over neck_h (smoothstep), straight, then a quarter ellipse of height tip_r to the tip; side view
    = half ellipse of size[1] x size[2] (the 'half ellipsoid')."""
    EA = C["ears"]
    A, B, Hh = EA["size"][0] / 2, EA["size"][1] / 2, EA["size"][2]
    nk, nh, tr = EA["neck_w"] / 2, EA["neck_h"], EA["tip_r"]
    hc = min(max(h, 0.0), Hh)
    u = min(hc / nh, 1.0)
    wx = nk + (A - nk) * (3 * u * u - 2 * u ** 3)
    if hc > Hh - tr:
        wx = min(wx, A * math.sqrt(max(1 - ((hc - (Hh - tr)) / tr) ** 2, 0.0)))
    wy = B * math.sqrt(max(1 - (hc / Hh) ** 2, 0.0))
    return wx, wy


def ear_local(g, v):
    """World vector -> left hub frame coordinates."""
    return np.array([v @ g["X"], v @ g["Y"], v @ g["n"]])


def ear_place(g, part, side=1, deg=0.0):
    """(R, p, mirrored) of an ear part frame in the P08 frame, swung by deg about the hub axis. Part frames: P10a hub and
    P10b cradle origins on the axis at E and at the servo top; P10 ear at the collar underside (flange underside)."""
    R = np.column_stack([g["X"], g["Y"], g["n"]])
    z0 = {"P10_ear": g["z_fl0"], "P10a_ear_hub": 0.0, "P10b_ear_cradle": g["z_st"]}[part]
    if part != "P10b_ear_cradle":
        R = rot(g["w"], math.radians(deg)) @ R
    p = g["E"] + z0 * g["n"]
    if side < 0:
        return MY @ R @ MY, MY @ p, True       # proper rotation of the mirrored (y) part mesh
    return R, p, False


# ------------------------------------------------------------------ visor bezel (P09) and its shell bosses
def bezel_geom(SM, C):
    """Bezel frame: origin = visor centre on the outer face flat, X = +y, Y = +z, Z = +x (outward); bosses at
    local x = +-yb on the inner face (axis -x), yb = visor/2 + 3 mm (opening rule) + boss_od/2 + 0.5."""
    S, BZ = C["shell"], C["bezel"]
    zf = S["face_z_frac"] * S["height"]
    xf = float(SM.abn(zf)[0]) - S["face_facet_depth"]
    yb = S["visor"][0] / 2 + OPENING_CLEAR + BZ["boss_od"] / 2 + 0.5
    return {"O": np.array([xf, 0.0, zf]), "X": np.array([0, 1.0, 0]), "Y": np.array([0, 0, 1.0]), "Z": np.array([1.0, 0, 0]),
            "xf": xf, "zf": zf, "yb": yb, "pad_r": BZ["boss_od"] / 2 + S["boss_pad"]}


OPENING_CLEAR = 3.0     # check 2: no opening edge within 3 mm of a boss (head_checks.OPENING_ZONE)


def bezel_place(g, side=1):
    return np.column_stack([g["X"], g["Y"], g["Z"]]), g["O"], False


def arm_place(g, deg=0.0):
    """(R, p): P12 part frame -> P08 frame with the arm swung by deg about its swing axis (0 = hanging, rest = rest_fwd_deg)."""
    Yp, Zp = -g["d0"], g["a"]
    R0 = np.column_stack([np.cross(Yp, Zp), Yp, Zp])
    piv = g["P"] + g["hF"] * g["a"]
    return rot(g["w"], math.radians(deg)) @ R0, piv


def placements(C):
    """Rest pose of the head parts in the P08 frame (rim z = 0): [(name, part STL, R, p, side, mirrored mesh)]."""
    import shell_model
    SM = shell_model.ShellModel(C)
    g = _geoms(SM, C)
    out = []
    if C.get("arms", {}).get("enabled", True):
        for side, tag in SIDES:
            R, p = arm_place(g["arm"][side], C["arms"]["rest_fwd_deg"])
            out.append((f"{'lr'[side < 0]}_P12_arm", "P12_arm", R, p, side, False))
            out.append((f"{'lr'[side < 0]}_P12a_arm_hub", "P12a_arm_hub", R, p, side, False))
    if C.get("ears", {}).get("enabled", True):
        for side, tag in SIDES:
            for part in ("P10_ear", "P10a_ear_hub", "P10b_ear_cradle"):
                R, p, mir = ear_place(g["ear"], part, side)
                out.append((f"{'lr'[side < 0]}_{part}", part, R, p, side, mir))
    if C.get("bezel", {}).get("enabled", True):
        R, p, mir = bezel_place(g["bezel"])
        out.append(("P09_bezel", "P09_bezel", R, p, 0, False))
    return out


# ------------------------------------------------------------------ P08 hooks
def shell_params():
    return ["print.line_width", "shell.boss_pad", "shell.boss_pad_fillet", "print.overhang_max_deg:deg", "print.screw_locate_d",
            "print.m3_nyloc_pocket[0]", "print.m3_nyloc_pocket[1]", "arms.boss_d", "arms.boss_len", "arms.friction_od",
            "arms.screw[1]", "arms.nut_h", "ears.boss_od", "ears.boss_len", "ears.hub_d", "print.slide_clearance", "ears.cradle_pin[0]",
            "bezel.boss_od", "bezel.boss_len", "bezel.pilot_d", "bezel.screw[1]", "bezel.tab[1]", "arms.interface[0]"]


_G = {}


def _geoms(SM, C):
    if "arm" not in _G:
        _G["arm"] = {s: arm_geom(SM, C, s) for s, _ in SIDES}
        _G["arm_part"] = arm_part_derived(C)
        _G["ear"] = ear_geom(SM, C)
        _G["bezel"] = bezel_geom(SM, C)
    return _G


def shell_derived(SM, C):
    g = _geoms(SM, C)
    al = g["arm"][1]
    out = [["arm_hF", num(al["hF"]), "arm friction face above the skin point along the axis: highest skin under the swept paddle + arms.skin_gap (head_features.arm_geom)"],
           ["arm_bulge", num(al["bulge"]), "highest skin point under the swept paddle, along the axis (head_features)"],
           ["arm_Dpad", num(al["D_pad"]), "arm pad depth along the axis: shell.boss_pad along the skin normal over the pad (head_features)"],
           ["arm_pad_r", "arms_boss_d/2 + shell_boss_pad", "arm pad radius"],
           ["arm_grip", num(g["arm_part"]["grip"]), "screw grip in the P12 arm: dome height at the pivot - counterbore (head_features.arm_part_derived)"],
           ["arm_nut_af", "print_m3_nyloc_pocket_0", "nyloc pocket across flats"],
           ["arm_nut_r", "print_m3_nyloc_pocket_0/sqrt(3)", "nyloc pocket corner radius"]]
    e = g["ear"]
    out += [["ear_Dpad", num(e["D_pad"]), "ear pad depth along the hub axis: shell.boss_pad along the skin normal over the pad (head_features.ear_geom)"],
            ["ear_pad_r", num(e["pad_r"]), "ear pad radius at the skin: covers the cradle pins + shell.boss_pad_fillet (head_features.ear_geom)"],
            ["ear_pin_y", num(e["pin_y"]), "cradle pin offset from the hub axis (clears the boss end + ears.cradle_pin[1])"],
            ["ear_pin_end", num(e["z_st"] - e["lug_t"]), "cradle pin end along the axis = cradle lug underside (servo top - 2 x ears.cradle_wall)"],
            ["ear_bore_r", "ears_hub_d/2 + print_slide_clearance", "ear hub bore radius"]]
    bz = g["bezel"]
    out += [["bz_yb", num(bz["yb"]), "bezel boss offset from the face centre (visor/2 + 3 mm + boss_od/2 + 0.5, head_features.bezel_geom)"],
            ["bz_pad_r", "bezel_boss_od/2 + shell_boss_pad", "bezel boss pad radius (teardrop)"]]
    return out


def _chin_steps(name, C, g, side):
    """45 deg chin under a boss along a near-horizontal axis: polygon in the level frame (Y = up, Z = axis projected
    on the horizontal), extruded across the pad width, placed by solid.move. Points are numbers from arm_geom; the
    chin line is the lowest print.overhang_max_deg line under both the boss end and the pad's inner bottom corner."""
    PR = C["print"]
    a, P = g["a"], g["P"]
    Zh = unit([a[0], a[1], 0.0])
    Yv = np.array([0, 0, 1.0])
    Xh = np.cross(Yv, Zh)
    L, rb = C["arms"]["boss_len"], C["arms"]["boss_d"] / 2
    lv = lambda v: (float(np.dot(v, Yv)), float(np.dot(v, Zh)))     # (sketch x = level Y, sketch y = level Z)
    _, ev, _ = frame(a)
    p1 = lv(2.0 * a)
    p2 = lv(-L * a)
    p3 = lv(-L * a - rb * ev)
    pr = rb + C["shell"]["boss_pad"]
    pc = lv(-g["D_pad"] * a - pr * ev)                               # pad cylinder, inner bottom corner
    tanv = math.tan(math.radians(PR["overhang_max_deg"]))
    k = min(p3[0] + p3[1] / tanv, pc[0] + pc[1] / tanv)              # lowest overhang_max line under boss end and pad
    p3b = (k - p3[1] / tanv, p3[1])
    p4 = (k - 2.0 / tanv, 2.0)
    poly = (p1, p2, p3, p3b, p4) if p3b[0] < p3[0] - 1e-3 else (p1, p2, p3, p4)
    pts = [list(map(lambda v: round(v, 4), p)) for p in poly]
    return [{"command": "sketch.create", "params": {"plane": "YZ", "offset": f"-{pr:.4f} mm", "name": f"{name}Sk"}},
            {"command": "sketch.line", "params": {"points": pts, "closed": True}},
            {"command": "sketch.finish", "params": {}},
            {"command": "solid.extrude", "params": {"sketch": f"{name}Sk", "distance": f"{2 * pr:.4f} mm", "operation": "new", "body_name": name, "name": name}},
            {"command": "solid.move", "params": {"bodies": [name], "matrix": matrix(Xh, Yv, Zh, P), "name": f"{name}Place"}}]


def shell_adds(C):
    """Bodies joined to the shell before the trim to the outer skin (each step: a body named in 'params.body_name'
    or a placed body; gen_shell joins them into Adds)."""
    import shell_model
    SM = shell_model.ShellModel(C)
    g = _geoms(SM, C)
    steps = []
    for side, tag in SIDES:
        ag = g["arm"][side]
        M = matrix(ag["X"], ag["Y"], ag["a"], ag["P"])
        pad, boss = f"ArmPad{tag}", f"ArmBoss{tag}"
        steps += [{"command": "solid.cylinder", "params": {"radius": "arm_pad_r", "height": "arm_Dpad + 2 mm", "base": [0, 0, "-arm_Dpad"], "operation": "new", "body_name": pad, "name": pad}},
                  {"command": "solid.move", "params": {"bodies": [pad], "matrix": M, "name": f"{pad}Place"}},
                  {"command": "solid.cylinder", "params": {"diameter": "arms_boss_d", "height": "arms_boss_len + 2 mm", "base": [0, 0, "-arms_boss_len"], "operation": "new", "body_name": boss, "name": boss}},
                  {"command": "solid.move", "params": {"bodies": [boss], "matrix": M, "name": f"{boss}Place"}}]
        steps += _chin_steps(f"ArmChin{tag}", C, ag, side)
    steps += _ear_adds(C, g["ear"])
    steps += _bezel_adds(C, g["bezel"])
    return steps   # "2 mm" outside the skin: construction, cut back by the trim


EAR_BODIES = ("EarPad", "EarBoss", "EarPinA", "EarPinB")
BEZEL_BODIES = ("BzPadL", "BzPostL", "BzPadR", "BzPostR")


def _bezel_adds(C, bz):
    """Two bezel screw bosses on the inner face of the face flat: teardrop pad (shell.boss_pad wall) and teardrop post
    (point down: no underside steeper than 45 deg), axis -x."""
    S = C["shell"]
    st = []
    for side, tag in SIDES:
        p = bz["O"] + side * bz["yb"] * bz["X"]
        M = matrix(np.array([0, -1.0, 0]), np.array([0, 0, -1.0]), np.array([1.0, 0, 0]), p)   # local +Y = world down (teardrop point down), Z = +x
        st += _teardrop(f"BzPad{tag}", "bz_pad_r", C["bezel"]["boss_od"] / 2 + S["boss_pad"], "-shell_boss_pad", "shell_boss_pad + 1 mm")
        st += [{"command": "solid.move", "params": {"bodies": [f"BzPad{tag}"], "matrix": M, "name": f"BzPad{tag}Place"}}]
        st += _teardrop(f"BzPost{tag}", "bezel_boss_od/2", C["bezel"]["boss_od"] / 2, "-shell_wall - bezel_boss_len", "bezel_boss_len + 1 mm")
        st += [{"command": "solid.move", "params": {"bodies": [f"BzPost{tag}"], "matrix": M, "name": f"BzPost{tag}Place"}}]
    return st   # "+ 1 mm": pads run 1 mm past the face flat and posts 1 mm into the wall (construction, trimmed / joined)


def _mirror_steps(names_l, tag_l="L", tag_r="R"):
    """Mirror left bodies on the XZ plane and name the copies ...R (the head is symmetric in y)."""
    st = [{"command": "solid.mirror", "params": {"bodies": list(names_l), "plane": "XZ", "name": f"{names_l[0]}Mirror"}}]
    for nm in names_l:
        st.append({"command": "body.rename", "params": {"body": f"{nm} (2)", "name": nm[:-len(tag_l)] + tag_r}})
    return st


def _ear_adds(C, e):
    """Left ear boss: pad and boss as cones (ears.boss_draft_deg, wider inward: the undersides stay within 45 deg at the
    crown slope), two teardrop cradle pins (point down); mirrored to the right."""
    EA = C["ears"]
    td = e["td"]
    M = matrix(e["X"], e["Y"], e["n"], e["E"])
    D, pr = e["D_pad"], e["pad_r"]
    br = EA["boss_od"] / 2
    st = [{"command": "solid.cone", "params": {"radius": num(pr + D * td), "top_radius": num(pr - 2 * td), "height": "ear_Dpad + 2 mm", "base": [0, 0, "-ear_Dpad"], "operation": "new", "body_name": "EarPadL", "name": "EarPadL"}},
          {"command": "solid.move", "params": {"bodies": ["EarPadL"], "matrix": M, "name": "EarPadLPlace"}},
          {"command": "solid.cone", "params": {"radius": num(br + EA["boss_len"] * td), "top_radius": num(br - 2 * td), "height": "ears_boss_len + 2 mm", "base": [0, 0, "-ears_boss_len"], "operation": "new", "body_name": "EarBossL", "name": "EarBossL"}},
          {"command": "solid.move", "params": {"bodies": ["EarBossL"], "matrix": M, "name": "EarBossLPlace"}}]
    z_pe = e["z_st"] - e["lug_t"]
    for k, sgn in (("A", 1), ("B", -1)):
        nm = f"EarPin{k}L"
        st += _teardrop(nm, "ears_cradle_pin_0/2", e["pin_r"], "ear_pin_end", num(-D + 0.5 - z_pe))
        st += [{"command": "solid.move", "params": {"bodies": [nm], "matrix": matrix(np.cross(e["down"], e["n"]), e["down"], e["n"], e["E"] + sgn * e["pin_y"] * e["Y"]), "name": f"{nm}Place"}}]
    st += _mirror_steps([f"{b}L" for b in EAR_BODIES])
    return st   # pins start 0.5 mm inside the pad (overlap for the join); cone radii: numbers (drafted from ears.boss_od, ear_pad_r)


def shell_add_bodies(C):
    return [f"{k}{t}" for _, t in SIDES for k in ("ArmPad", "ArmBoss", "ArmChin") + EAR_BODIES] + list(BEZEL_BODIES)


def shell_after_trim(C):
    """Bodies joined after the trim (outside the skin): the arm friction faces, teardrop with the point down (rim-down
    print: no underside steeper than 45 deg; the point stays under the paddle, pivot_from_top > friction_od/2*sqrt(2))."""
    import shell_model
    SM = shell_model.ShellModel(C)
    g = _geoms(SM, C)
    steps = []
    for side, tag in SIDES:
        ag = g["arm"][side]
        nm = f"ArmFriction{tag}"
        # starts half the pad depth inside the pad: a start 1 mm below P met the skin there (z_frac 0.40: internal face, open mesh)
        steps += _teardrop(nm, "arms_friction_od/2", C["arms"]["friction_od"] / 2, "-arm_Dpad/2", "arm_hF + arm_Dpad/2")
        steps += [{"command": "solid.move", "params": {"bodies": [nm], "matrix": matrix(-ag["X"], -ag["Y"], ag["a"], ag["P"]), "name": f"{nm}Place"}},
                  {"command": "solid.combine", "params": {"target": "Part", "tools": [nm], "operation": "join", "name": f"{nm}Join"}}]
    return steps


def _teardrop(name, r_expr, r_val, z0, length):
    """Teardrop along local Z (roof to local +Y): one closed loop, a 270 deg arc and two 45 deg lines to the apex (a
    circle plus a triangle as two regions left sliver faces at the tangent points and an open STL after the cuts).
    r_val is the number drawn (sketch arcs take numbers); r_expr names the config key it comes from (doc only)."""
    c = round(r_val * math.cos(math.pi / 4), 4)
    apex = round(r_val * math.sqrt(2), 4)
    return [{"command": "sketch.create", "params": {"plane": "XY", "offset": z0, "name": f"{name}Sk"}},
            {"command": "sketch.arc.three_point", "params": {"start": [c, c], "through": [0, round(-r_val, 4)], "end": [-c, c]}},
            {"command": "sketch.line", "params": {"points": [[-c, c], [0, apex], [c, c]]}},
            {"command": "sketch.finish", "params": {}},
            {"command": "solid.extrude", "params": {"sketch": f"{name}Sk", "distance": length, "operation": "new", "body_name": name, "name": name}}]


def shell_cuts(C):
    import shell_model
    SM = shell_model.ShellModel(C)
    g = _geoms(SM, C)
    PR = C["print"]
    steps = []
    for side, tag in SIDES:
        ag = g["arm"][side]
        M = matrix(ag["X"], ag["Y"], ag["a"], ag["P"])
        bore, nut = f"ArmBore{tag}", f"ArmNut{tag}"
        steps += _teardrop(bore, "print_screw_locate_d/2", PR["screw_locate_d"] / 2, "-arms_boss_len - 3 mm", "arms_boss_len + arm_hF + 6 mm")
        steps += [{"command": "solid.move", "params": {"bodies": [bore], "matrix": M, "name": f"{bore}Place"}},
                  {"command": "solid.combine", "params": {"target": "Part", "tools": [bore], "operation": "cut", "name": f"{bore}Cut"}},
                  {"command": "sketch.create", "params": {"plane": "XY", "offset": "-arms_boss_len - 1 mm", "name": f"{nut}Sk"}},
                  {"command": "sketch.polygon.inscribed", "params": {"center": [0, 0], "radius": round(PR["m3_nyloc_pocket"][0] / math.sqrt(3), 4), "sides": 6, "angle": 90}},   # number: the tool takes no expression here
                  {"command": "sketch.finish", "params": {}},
                  {"command": "solid.extrude", "params": {"sketch": f"{nut}Sk", "distance": "print_m3_nyloc_pocket_1 + 1 mm", "operation": "new", "body_name": nut, "name": nut}},
                  {"command": "solid.move", "params": {"bodies": [nut], "matrix": M, "name": f"{nut}Place"}},
                  {"command": "solid.combine", "params": {"target": "Part", "tools": [nut], "operation": "cut", "name": f"{nut}Cut"}}]
    e = g["ear"]
    up = -e["down"]
    steps += _teardrop("EarBoreL", "ear_bore_r", C["ears"]["hub_d"] / 2 + PR["slide_clearance"], "-ears_boss_len - 1 mm", "ears_boss_len + 3 mm")
    steps += [{"command": "solid.move", "params": {"bodies": ["EarBoreL"], "matrix": matrix(np.cross(up, e["n"]), up, e["n"], e["E"]), "name": "EarBoreLPlace"}}]
    steps += _mirror_steps(["EarBoreL"])
    steps += [{"command": "solid.combine", "params": {"target": "Part", "tools": ["EarBoreL", "EarBoreR"], "operation": "cut", "name": "EarBoreCut"}}]
    bz = g["bezel"]
    for side, tag in SIDES:
        steps += [{"command": "solid.cylinder", "params": {"diameter": "bezel_pilot_d", "height": "bezel_screw_1 - bezel_tab_1 + 1 mm", "axis": [1, 0, 0],
                   "base": ["xf - shell_wall - bezel_boss_len - 1 mm", f"{'-' if side < 0 else ''}bz_yb", "zf"], "operation": "cut", "targets": ["Part"], "name": f"BzPilot{tag}"}}]
    return steps   # "- 1 mm" / "+ 1 mm": the pocket cutter starts 1 mm past the boss end (construction)


def skin_allow(C, target):
    """Steps that add the intended outside features (arm friction faces, + 0.05 mm) to the skin copy of the
    'inside the outer skin' check, so only unintended material outside the skin counts."""
    import shell_model
    SM = shell_model.ShellModel(C)
    g = _geoms(SM, C)
    steps = []
    for side, tag in SIDES:
        ag = g["arm"][side]
        nm = f"AllowFriction{tag}"
        steps += _teardrop(nm, "arms_friction_od/2 + 0.05 mm", C["arms"]["friction_od"] / 2 + 0.05, "-arm_Dpad/2", "arm_hF + arm_Dpad/2 + 0.05 mm")   # start as ArmFriction
        steps += [{"command": "solid.move", "params": {"bodies": [nm], "matrix": matrix(-ag["X"], -ag["Y"], ag["a"], ag["P"])}},
                  {"command": "solid.combine", "params": {"target": target, "tools": [nm], "operation": "join"}}]
    return steps


def shell_checks(C):
    return []


def shell_gaps(C):
    return [{"name": "arm screw: thread past the nyloc >= 1 mm (check 7)",
             "value": "arms_screw_1 - (arm_grip + arm_hF + arms_boss_len - print_m3_nyloc_pocket_1 + arms_nut_h)", "min": "1 mm"},
            {"name": "arm boss wall round a later interface bore (arms.interface d + 2 x slide_clearance) >= 4 x line_width (D52)",
             "value": "(arms_boss_d - arms_interface_0 - 2*print_slide_clearance)/2", "min": "4*print_line_width"},
            {"name": "bezel screw pilot stops >= shell.wall short of the face",
             "value": "shell_wall + bezel_boss_len - (bezel_screw_1 - bezel_tab_1)", "min": "shell_wall"}]


def ear_collar_r(C):
    """Ear collar (skirt) radius round the hub flange: flange + print.clearance + a 4-line wall."""
    return C["ears"]["hub_flange"][0] / 2 + C["print"]["clearance"] + 4 * C["print"]["line_width"]


def shell_radii(C):
    """Check 6 entries (sc_build judge_radii, model.faces): bore radii of the P08 bosses vs config keys."""
    import shell_model
    SM = shell_model.ShellModel(C)
    g = _geoms(SM, C)
    return [{"name": f"arm boss {tag} bore r = print.screw_locate_d/2 (check 6)", "point": [round(float(v), 4) for v in g["arm"][side]["P"]],
             "axis": [round(float(v), 6) for v in g["arm"][side]["a"]], "r": "print_screw_locate_d/2"} for side, tag in SIDES] + \
        [{"name": f"ear boss {tag} bore r = ears.hub_d/2 + print.slide_clearance (check 6)", "point": [round(float(v), 4) for v in (MY @ g["ear"]["E"] if side < 0 else g["ear"]["E"])],
          "axis": [round(float(v), 6) for v in (MY @ g["ear"]["n"] if side < 0 else g["ear"]["n"])], "r": "ears_hub_d/2 + print_slide_clearance"} for side, tag in SIDES] + \
        [{"name": f"bezel boss {tag} pilot r = bezel.pilot_d/2 (check 6)", "point": [round(float(v), 4) for v in g["bezel"]["O"] + side * g["bezel"]["yb"] * g["bezel"]["X"]],
          "axis": [1, 0, 0], "r": "bezel_pilot_d/2"} for side, tag in SIDES]


def ARM_GAP_KNOWN(AR):
    """The paddle face sits arms.skin_gap above the highest skin under its sweep, so the sweep minimum is skin_gap by
    design; while skin_gap < sweep_clear that is open decision O55 (raise skin_gap to sweep_clear, or accept), pinned
    at skin_gap."""
    if AR["skin_gap"] >= AR["sweep_clear"]:
        return {}
    return {"known": "O55 (arm skin gap: arms.skin_gap below arms.sweep_clear)", "pin": AR["skin_gap"], "tol": 0.05}


def shell_head(C):
    """Spec of the mesh checks sc_build runs on the P08 export (tools/cad/head_checks.py); numbers from arm_geom."""
    import shell_model
    SM = shell_model.ShellModel(C)
    g = _geoms(SM, C)
    AR, S, PR = C["arms"], C["shell"], C["print"]
    bosses = []
    for side, tag in SIDES:
        ag = g["arm"][side]
        bosses.append({"name": f"arm boss {tag}", "point": [round(float(v), 4) for v in ag["P"]], "axis": [round(float(v), 6) for v in ag["a"]],
                       "od": AR["boss_d"], "pad_r": ag["pad_r"], "pad_fillet": S["boss_pad_fillet"],
                       "hole_r": PR["m3_nyloc_pocket"][0] / math.sqrt(3), "len": AR["boss_len"]})
    e, EA = g["ear"], C["ears"]
    collar_r = ear_collar_r(C)
    for side, tag in SIDES:
        Mi = MY if side < 0 else np.eye(3)
        bosses.append({"name": f"ear boss {tag}", "point": [round(float(v), 4) for v in Mi @ e["E"]], "axis": [round(float(v), 6) for v in Mi @ e["n"]],
                       "od": EA["boss_od"], "pad_r": e["pad_r"], "pad_fillet": S["boss_pad_fillet"],
                       "hole_r": (EA["hub_d"] / 2 + PR["slide_clearance"]) * math.sqrt(2), "len": round(-(e["z_st"] - e["lug_t"]), 4),
                       "draft": round(e["td"], 6)})
    bz, BZ = g["bezel"], C["bezel"]
    for side, tag in SIDES:
        bosses.append({"name": f"bezel boss {tag}", "point": [round(float(v), 4) for v in bz["O"] + side * bz["yb"] * bz["X"]], "axis": [1.0, 0.0, 0.0],
                       "od": BZ["boss_od"], "pad_r": bz["pad_r"], "pad_fillet": 0.0, "hole_r": BZ["pilot_d"] / 2, "len": S["wall"] + BZ["boss_len"]})
    sweeps = []
    for side, tag in SIDES:
        R, p, mir = ear_place(e, "P10_ear", 1)
        if side < 0:
            R, p = MY @ R, MY @ p                       # reflection: the left STL mirrored in place
        w = e["w"] if side > 0 else -(MY @ e["w"])     # mirrored turn sense: + = tip forward on both sides
        Mi = MY if side < 0 else np.eye(3)
        sweeps.append({"name": f"ear {tag}", "part": "P10_ear", "place": [R.round(9).tolist(), p.round(6).tolist()],
                       "pivot": (Mi @ e["E"]).round(6).tolist(), "axis": w.round(9).tolist(), "range_deg": EA["range_deg"],
                       "clear": EA["sweep_clear"], "exclude_r": collar_r + 0.1,   # the collar turns on its own axis: its gap to the skin is fixed (z_fl0 + sag)
                       "skin_exclude": {"point": (Mi @ e["E"]).round(6).tolist(), "axis": (Mi @ e["n"]).round(9).tolist(), "r": collar_r + 0.05, "along_min": -0.5}})
    for side, tag in SIDES:
        ag = g["arm"][side]
        R0, piv = arm_place(ag)
        rr = [AR["range_deg"]] + ([AR["reserve_range_deg"]] if AR.get("reserve_range_deg") else [])
        rng = [min(r[0] for r in rr), max(r[1] for r in rr)]      # D52: v1 range and the driven reserve range in one sweep
        sweeps.append({"name": f"arm {tag} over {rng[0]:+g}..{rng[1]:+g} deg (v1 range + drive reserve)", "part": "P12_arm", "mirror_y": False,
                       "place": [R0.round(9).tolist(), piv.round(6).tolist()],
                       "pivot": piv.round(6).tolist(), "axis": ag["w"].round(9).tolist(), "range_deg": rng,
                       "clear": AR["sweep_clear"], **ARM_GAP_KNOWN(AR), "exclude_r": AR["friction_od"] / 2 * math.sqrt(2),
                       "skin_exclude": {"point": ag["P"].round(6).tolist(), "axis": ag["a"].round(9).tolist(), "r": (AR["friction_od"] / 2 + 0.05) * math.sqrt(2), "along_min": -0.5}})
    return {"kind": "shell", "wall_min": "print.line_width*4", "pad_min": "shell.boss_pad",
            "overhang_max_deg": "print.overhang_max_deg", "bosses": bosses, "sweeps": sweeps}
