"""Writes ../P08_shell.json: one-piece lift-off pebble shell (ID 2026-12-03 M1-M5).

Outer skin: loft through 8 superellipse sections (equation curves driven by SolidCraft parameters named after the
config shell keys): rim (pelvis outline + rim_offset, plan_n_rim), widest line (width_y x depth_x at z_widest,
plan_n_low), face height, then crown half-widths f = (1 - t^crown_exp)^(1/crown_exp) with plan_n_high, flat cap.
Inner skin: loft through the same sections moved in by the wall (wall_lower_band up to lower_band_h) times a
slope factor sqrt(1 + (dr/dz)^2) per section, so the wall is measured normal to the skin. The slope factors are
numbers computed here from config (rerun this script after a shell config change, then tools/cad/sc_build.py).
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_pelvis import pocket_derived, pocket_params  # noqa: E402  (one definition of the yaw pocket / cap bosses)
ROOT = os.path.join(HERE, "..", "..", "..")
C = json.load(open(os.path.join(ROOT, "config", "pebble_walker.json")))
S, PV = C["shell"], C["pelvis"]
PORT_SIGN = S["port_side_y_sign"]   # read at generation time (the sketch plane direction is not an expression)
if PORT_SIGN not in (1, -1):
    sys.exit(f"gen_shell: shell.port_side_y_sign must be 1 or -1, not {PORT_SIGN!r}")

# ---- the section table, numerically (same formulas as the SolidCraft expressions below)
H, zw, ce = S["height"], S["z_widest"], S["crown_exp"]
a0, b0 = PV["depth_x"] / 2 + S["rim_offset"], PV["width_y"] / 2 + S["rim_offset"]
am, bm = S["depth_x"] / 2, S["width_y"] / 2
zf = S["face_z_frac"] * H
f = lambda t: (1 - t ** ce) ** (1 / ce)
T = [None, None, None, (zf - zw) / (H - zw), 0.5, 0.75, 0.9, None]
Z = [0, zw / 2, zw, zf] + [zw + t * (H - zw) for t in T[4:7]] + [H]
A = [a0, am - (am - a0) * 0.25, am] + [am * f(t) for t in T[3:7]] + [S["cap_d"][1] / 2]
B = [b0, bm - (bm - b0) * 0.25, bm] + [bm * f(t) for t in T[3:7]] + [S["cap_d"][0] / 2]


def slope(R, k):
    lo, hi = max(k - 1, 0), min(k + 1, len(Z) - 1)
    return math.sqrt(1 + ((R[hi] - R[lo]) / (Z[hi] - Z[lo])) ** 2)


SA = [slope(A, k) for k in range(8)]
SB = [slope(B, k) for k in range(8)]
s7a = math.sqrt(1 + ((A[6] - A[7]) / (H - Z[6])) ** 2)
s7b = math.sqrt(1 + ((B[6] - B[7]) / (H - Z[6])) ** 2)

params = ["shell.height", "shell.width_y", "shell.depth_x", "shell.z_widest", "shell.rim_offset", "shell.plan_n_rim:",
          "shell.plan_n_low:", "shell.plan_n_high:", "shell.crown_exp:", "shell.cap_d[0]", "shell.cap_d[1]", "shell.wall",
          "shell.wall_lower_band", "shell.lower_band_h", "shell.face_facet[0]", "shell.face_facet[1]", "shell.face_facet_depth",
          "shell.visor[0]", "shell.visor[1]", "shell.visor_r", "shell.face_z_frac:", "shell.camera_offset_z",
          "shell.camera_countersink_d", "shell.hatch_rear[0]", "shell.hatch_rear[1]", "shell.hatch_r", "shell.switch_cut[0]",
          "shell.switch_cut[1]", "shell.switch_recess[0]", "shell.switch_recess[1]", "shell.switch_recess[2]",
          "shell.port_side[0]", "shell.port_side[1]", "shell.port_side_dz_above_deck", "shell.bottom_below_pelvis_floor",
          "shell.tab_size[0]", "shell.tab_size[1]", "shell.tab_insert_hole", "shell.tab_rim_inset", "shell.switch_recess_r",
          "shell.switch_recess_above_hatch", "shell.face_facet_inner_margin",
          "pelvis.width_y", "pelvis.depth_x", "pelvis.corner_r", "pelvis.thickness", "pelvis.insert_boss[0]", "pelvis.insert_boss[1]",
          "pelvis.inserts[0][0]", "pelvis.inserts[0][1]", "deck.height_above_pelvis", "deck.size[0]", "deck.size[1]",
          "legs.hip_spacing", "servo_sts3215.body[0]", "servo_sts3215.body[1]", "servo_sts3215.main_body_height",
          "servo_sts3215.axis_from_shaft_end", "print.clearance", "pelvis.yaw_wall", "pelvis.cap_boss[0]", "pelvis.cap_boss_dy[0]", "pelvis.cap_boss_dy[1]",
          "pelvis.cap_thickness", "pelvis.cap_rib[1]"]
params += [k for k in pocket_params() if k not in params]
H_ = "shell_height"
fx = lambda t: f"pow(1 - pow({t}, shell_crown_exp), 1/shell_crown_exp)"
derived = [
    ["zw", "shell_z_widest", "widest line above the rim"],
    ["zf", "shell_face_z_frac * shell_height", "face centre above the rim"],
    ["zp", "shell_bottom_below_pelvis_floor", "pelvis plate top above the rim"],
    ["am", "shell_depth_x/2", "half depth at the widest line"], ["bm", "shell_width_y/2", "half width at the widest line"],
    ["z0", "0 mm", "rim"], ["a0", "pelvis_depth_x/2 + shell_rim_offset", "rim half depth"], ["b0", "pelvis_width_y/2 + shell_rim_offset", "rim half width"], ["n0", "shell_plan_n_rim", "", ""],
    ["z1", "zw/2", ""], ["a1", "am - (am - a0)*0.25", ""], ["b1", "bm - (bm - b0)*0.25", ""], ["n1", "(shell_plan_n_rim + shell_plan_n_low)/2", "", ""],
    ["z2", "zw", ""], ["a2", "am", ""], ["b2", "bm", ""], ["n2", "shell_plan_n_low", "", ""],
    ["z3", "zf", "face section"], ["a3", "am*" + fx("(zf - zw)/(shell_height - zw)"), ""], ["b3", "bm*" + fx("(zf - zw)/(shell_height - zw)"), ""], ["n3", "shell_plan_n_low", "", ""],
]
for k, t in ((4, "0.5"), (5, "0.75"), (6, "0.9")):
    derived += [[f"z{k}", f"zw + {t}*(shell_height - zw)", ""], [f"a{k}", f"am*{fx(t)}", ""], [f"b{k}", f"bm*{fx(t)}", ""],
                [f"n{k}", "shell_plan_n_high", "", ""]]
derived += [["z7", "shell_height", "flat cap"], ["a7", "shell_cap_d_1/2", ""], ["b7", "shell_cap_d_0/2", ""], ["n7", "shell_plan_n_high", "", ""]]
for k in range(8):
    w = "shell_wall_lower_band" if Z[k] <= S["lower_band_h"] else "shell_wall"
    derived += [[f"sa{k}", f"{SA[k]:.4f}", "slope factor (gen_shell.py)", ""], [f"sb{k}", f"{SB[k]:.4f}", "slope factor (gen_shell.py)", ""]]
    if k < 7:
        derived += [[f"ai{k}", f"a{k} - {w}*sa{k}", "inner"], [f"bi{k}", f"b{k} - {w}*sb{k}", "inner"]]
derived += [["zi7", "shell_height - shell_wall", "inner cap"],
            ["ai7", f"a7 + (a6 - a7)*shell_wall/(shell_height - z6) - shell_wall*{s7a:.4f}", "inner cap half depth"],
            ["bi7", f"b7 + (b6 - b7)*shell_wall/(shell_height - z6) - shell_wall*{s7b:.4f}", "inner cap half width"],
            ["xf", "a3 - shell_face_facet_depth", "face flat x"],
            ["zh1", "zp + shell_hatch_rear_1", "hatch top"],
            ["zsw", "zh1 + shell_switch_recess_above_hatch + shell_switch_recess_1/2", "switch recess centre"],
            ["xsw", "-(am - shell_switch_recess_2)", "switch recess floor x (approx. rear skin - depth)"],
            # side port, switch recess / cut and the deck checks: Nucleo fall-back, superseded by D24/D29, board mounting open (PD-4)
            ["zport", "zp + deck_height_above_pelvis + shell_port_side_dz_above_deck", "side USB opening centre (Nucleo fall-back, superseded by D24/D29, board mounting open (PD-4))"],
            ["ztab", "zp + pelvis_insert_boss_1", "tab underside = P01 insert boss top"],
            ["hs", "legs_hip_spacing/2", ""]] + pocket_derived() + [
            ["zcap", "zp + servo_main_body_height + print_clearance + pelvis_cap_thickness + pelvis_cap_rib_1", "yaw cap top"]]


def eq(a, b, n):
    return {"command": "sketch.equation_curve", "params": {
        "x": f"{a} * sign(cos(t)) * pow(abs(cos(t)), 2/{n})", "y": f"{b} * sign(sin(t)) * pow(abs(sin(t)), 2/{n})",
        "start": 0, "end": 360, "tolerance": 0.02}}


steps = []
for k in range(8):
    steps += [{"command": "sketch.create", "params": {"plane": "XY", "offset": f"z{k}", "name": f"OuterSec{k}"}},
              eq(f"a{k}", f"b{k}", f"n{k}"), {"command": "sketch.finish", "params": {}}]
steps.append({"command": "solid.loft", "params": {"sections": [{"sketch": f"OuterSec{k}"} for k in range(8)], "name": "OuterSkin", "body_name": "Part"}})
# face flat on the outer skin
steps += [{"command": "sketch.create", "params": {"plane": "YZ", "offset": "xf", "name": "FacetSk"}},
          {"command": "sketch.equation_curve", "params": {"x": "shell_face_facet_0/2 * cos(t)", "y": "zf + shell_face_facet_1/2 * sin(t)", "start": 0, "end": 360}},
          {"command": "sketch.finish", "params": {}},
          {"command": "solid.extrude", "params": {"sketch": "FacetSk", "distance": "60 mm", "operation": "cut", "targets": ["Part"], "name": "FaceFlat"}}]
# switch recess on the outer skin (rounded box from behind): Nucleo fall-back, superseded by D24/D29, board mounting open (PD-4); D18 loop key (PD-6)
steps += [{"command": "sketch.create", "params": {"plane": "YZ", "offset": "xsw", "name": "RecessSk"}},
          {"command": "sketch.rectangle.rounded", "params": {"p0": ["-shell_switch_recess_0/2", "zsw - shell_switch_recess_1/2"], "p1": ["shell_switch_recess_0/2", "zsw + shell_switch_recess_1/2"], "radius": "shell_switch_recess_r"}},
          {"command": "sketch.finish", "params": {}},
          {"command": "solid.extrude", "params": {"sketch": "RecessSk", "distance": "40 mm", "direction": "negative", "operation": "cut", "targets": ["Part"], "name": "SwitchRecess"}}]
# inner skin
inner = [("InnerSec_", "-1 mm", "ai0", "bi0", "n0")] + [(f"InnerSec{k}", f"z{k}", f"ai{k}", f"bi{k}", f"n{k}") for k in range(7)] + [("InnerSec7", "zi7", "ai7", "bi7", "n7")]
for name, z, a, b, n in inner:
    steps += [{"command": "sketch.create", "params": {"plane": "XY", "offset": z, "name": name}}, eq(a, b, n), {"command": "sketch.finish", "params": {}}]
steps.append({"command": "solid.loft", "params": {"sections": [{"sketch": s[0]} for s in inner], "operation": "new", "name": "InnerSkin", "body_name": "Inner"}})
steps += [{"command": "sketch.create", "params": {"plane": "YZ", "offset": "xf - shell_wall", "name": "FacetInnerSk"}},
          {"command": "sketch.equation_curve", "params": {"x": "(shell_face_facet_0/2 + shell_face_facet_inner_margin) * cos(t)", "y": "zf + (shell_face_facet_1/2 + shell_face_facet_inner_margin) * sin(t)", "start": 0, "end": 360}},
          {"command": "sketch.finish", "params": {}},
          {"command": "solid.extrude", "params": {"sketch": "FacetInnerSk", "distance": "60 mm", "operation": "cut", "targets": ["Inner"], "name": "FaceFlatInner"}},
          {"command": "sketch.create", "params": {"plane": "YZ", "offset": "xsw + shell_wall", "name": "RecessInnerSk"}},
          {"command": "sketch.rectangle.rounded", "params": {"p0": ["-shell_switch_recess_0/2 - shell_wall", "zsw - shell_switch_recess_1/2 - shell_wall"], "p1": ["shell_switch_recess_0/2 + shell_wall", "zsw + shell_switch_recess_1/2 + shell_wall"], "radius": "shell_switch_recess_r + shell_wall"}},
          {"command": "sketch.finish", "params": {}},
          {"command": "solid.extrude", "params": {"sketch": "RecessInnerSk", "distance": "40 mm", "direction": "negative", "operation": "cut", "targets": ["Inner"], "name": "SwitchRecessInner"}},
          {"command": "solid.combine", "params": {"target": "Part", "tools": ["Inner"], "operation": "cut", "name": "Hollow"}}]
# tabs onto the 4 P01 shell inserts (M3 heat-set insert in the tab, screw from below through P01)
for sx in ("", "-"):
    for sy in ("", "-"):
        nm = f"Tab{'F' if sx == '' else 'B'}{'L' if sy == '' else 'R'}"
        steps.append({"command": "solid.box", "params": {"length": "shell_tab_size_0", "width": "b0 - shell_tab_rim_inset - (pelvis_inserts_0_1 - shell_tab_size_0/2)",
                      "height": "shell_tab_size_1", "center": [f"{sx}pelvis_inserts_0_0", f"{sy}((b0 - shell_tab_rim_inset + pelvis_inserts_0_1 - shell_tab_size_0/2)/2)", "ztab + shell_tab_size_1/2"],
                      "operation": "join", "name": nm}})
for sx in ("", "-"):
    for sy in ("", "-"):
        nm = f"TabInsert{'F' if sx == '' else 'B'}{'L' if sy == '' else 'R'}"
        steps.append({"command": "solid.cylinder", "params": {"diameter": "shell_tab_insert_hole", "height": "shell_tab_size_1 + 2 mm",
                      "base": [f"{sx}pelvis_inserts_0_0", f"{sy}pelvis_inserts_0_1", "ztab - 1 mm"], "operation": "cut", "name": nm}})
# openings. Literal lengths in the cuts below and above (extrude 60 / 40 / 30 mm, sketch planes xf - 10, -a0 - 10,
# SwitchCut length 20, tab hole + 2 / - 1 mm) are construction only: cut depths and plane offsets that pass through
# the wall, they set no drawn size.
steps += [{"command": "sketch.create", "params": {"plane": "YZ", "offset": "xf - 10 mm", "name": "VisorSk"}},
          {"command": "sketch.rectangle.rounded", "params": {"p0": ["-shell_visor_0/2", "zf - shell_visor_1/2"], "p1": ["shell_visor_0/2", "zf + shell_visor_1/2"], "radius": "shell_visor_r"}},
          {"command": "sketch.finish", "params": {}},
          {"command": "solid.extrude", "params": {"sketch": "VisorSk", "distance": "30 mm", "operation": "cut", "name": "Visor"}},
          {"command": "sketch.create", "params": {"plane": "YZ", "offset": "-a0 - 10 mm", "name": "HatchSk"}},
          {"command": "sketch.rectangle.rounded", "params": {"p0": ["-shell_hatch_rear_0/2", "zp"], "p1": ["shell_hatch_rear_0/2", "zh1"], "radius": "shell_hatch_r"}},
          {"command": "sketch.finish", "params": {}},
          {"command": "solid.extrude", "params": {"sketch": "HatchSk", "distance": "30 mm", "operation": "cut", "name": "RearHatch"}},
          {"command": "solid.box", "params": {"length": "20 mm", "width": "shell_switch_cut_0", "height": "shell_switch_cut_1", "center": ["xsw", 0, "zsw"], "operation": "cut", "name": "SwitchCut"}},
          # side port on the shell.port_side_y_sign side: plane normal = x_dir x +Z = -Y * sign, offset -(bm - 15) puts the
          # sketch 15 mm inside the skin on that side, the "negative" extrude cuts outward (15 mm: construction only)
          {"command": "sketch.create", "params": {"plane": {"origin": [0, 0, 0], "x_dir": [PORT_SIGN, 0, 0], "y_dir": [0, 0, 1]}, "offset": "-(bm - 15 mm)", "name": "PortSk"}},
          {"command": "sketch.rectangle.rounded", "params": {"p0": ["-shell_port_side_0/2", "zport - shell_port_side_1/2"], "p1": ["shell_port_side_0/2", "zport + shell_port_side_1/2"], "radius": "shell_port_side_1/2 - 0.1 mm"}},  # - 0.1 mm: corner radius just under half the height (tool limit), cosmetic
          {"command": "sketch.finish", "params": {}},
          {"command": "solid.extrude", "params": {"sketch": "PortSk", "distance": "30 mm", "direction": "negative", "operation": "cut", "name": "SidePort"}}]


def ko(steps_):
    return steps_


checks = [
    {"name": "pelvis plate inside the rim", "kind": "clear", "steps": [
        {"command": "solid.box", "params": {"length": "pelvis_depth_x", "width": "pelvis_width_y - 2*pelvis_corner_r", "height": "pelvis_thickness - 0.1 mm", "center": [0, 0, "zp - pelvis_thickness/2"], "operation": "cut", "targets": ["Part"]}},
        {"command": "solid.box", "params": {"length": "pelvis_depth_x - 2*pelvis_corner_r", "width": "pelvis_width_y", "height": "pelvis_thickness - 0.1 mm", "center": [0, 0, "zp - pelvis_thickness/2"], "operation": "cut", "targets": ["Part"]}}]
        + [{"command": "solid.cylinder", "params": {"radius": "pelvis_corner_r", "height": "pelvis_thickness - 0.1 mm", "base": [f"{sx}(pelvis_depth_x/2 - pelvis_corner_r)", f"{sy}(pelvis_width_y/2 - pelvis_corner_r)", "zp - pelvis_thickness + 0.05 mm"], "operation": "cut", "targets": ["Part"]}}
           for sx in ("", "-") for sy in ("", "-")]},
    {"name": "yaw servos, pocket walls and caps", "kind": "clear", "steps": [
        {"command": "solid.box", "params": {"length": "xb - xa + 2*pelvis_yaw_wall", "width": "2*(hw + pelvis_yaw_wall)", "height": "zcap - zp", "center": ["(xa + xb)/2", y, "(zp + zcap)/2"], "operation": "cut", "targets": ["Part"]}} for y in ("hs", "-hs")]
        + [{"command": "solid.cylinder", "params": {"diameter": "pelvis_cap_boss_0", "height": "zcap - zp", "base": [x, f"{sy}(hs + {dy})", "zp"], "operation": "cut", "targets": ["Part"]}}
           for x, dy in (("cbx0", "pelvis_cap_boss_dy_0"), ("cbx1", "pelvis_cap_boss_dy_1")) for sy in ("", "-")]},
    # deck checks: deck.size / height_above_pelvis and the 15 mm part envelope follow the Nucleo stack: Nucleo fall-back, superseded by D24/D29, board mounting open (PD-4)
    {"name": "P07 deck plate (3 mm)", "kind": "clear", "steps": [
        {"command": "solid.box", "params": {"length": "deck_size_0", "width": "deck_size_1", "height": "3 mm", "center": [0, 0, "zp + deck_height_above_pelvis + 1.5 mm"], "operation": "cut", "targets": ["Part"]}}]},
    {"name": "P07 deck plate + 15 mm parts", "kind": "clear", "known": "deck parts height UNVERIFIED (15 mm assumed): the envelope corners (+-42, +-70) touch the inner skin at shell depth_x 130 (D9); P07 not designed yet; pin 14.3 re-measured under SolidCraft 0.55 (P08 loft kernel volume +0.34 %, was 12.0), the P08 round D37/D44 changes the shell anyway", "pin_mm3": 14.3, "tol_mm3": 1.0, "steps": [
        {"command": "solid.box", "params": {"length": "deck_size_0", "width": "deck_size_1", "height": "18 mm", "center": [0, 0, "zp + deck_height_above_pelvis + 9 mm"], "operation": "cut", "targets": ["Part"]}}]},
    {"name": "camera + countersink inside the visor opening", "kind": "clear", "steps": [
        {"command": "solid.cylinder", "params": {"diameter": "shell_camera_countersink_d", "height": "40 mm", "base": ["xf - 20 mm", 0, "zf + shell_camera_offset_z"], "axis": [1, 0, 0], "operation": "cut", "targets": ["Part"]}}]},
]
rec = {"part": "P08_shell", "doc": __doc__.strip().splitlines()[0] + " Frame: z = 0 at the rim (bottom_below_pelvis_floor below the pelvis plate top), +X forward (face), yaw axes at y = +-legs_hip_spacing/2. Prints rim down, tree supports inside only. Side port, switch recess and cut, and the P07 deck checks (deck plate, plate + 15 mm parts): Nucleo fall-back, superseded by D24/D29, board mounting open (PD-4).",
       "params": params, "derived": derived, "steps": steps, "checks": checks}
json.dump(rec, open(os.path.join(HERE, "..", "P08_shell.json"), "w"), indent=1)
print("sections z", [round(z, 1) for z in Z])
print("A", [round(a, 1) for a in A]); print("B", [round(b, 1) for b in B])
