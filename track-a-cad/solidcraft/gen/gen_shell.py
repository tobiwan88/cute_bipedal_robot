"""Writes ../P08_shell.json: one-piece lift-off pebble shell (ID 2026-12-03 M1-M5, D47-D49).

Outer skin: loft through superellipse sections (equation curves). The eight config sections (rim = pelvis outline +
rim_offset with plan_n_rim, widest line width_y x depth_x at z_widest with plan_n_low, face height, crown half-widths
f = (1 - t^crown_exp)^(1/crown_exp) with plan_n_high, flat cap) stay SolidCraft expressions of the config keys; fill-in
sections between them (no gap over shell_model.SECTION_GAP) are numbers from shell_model.py, which follows the
loft through the eight sections.
Inner skin: loft through superellipses fitted inside the 3D offset of that model by shell.wall along the normal
(shell_model.inner_sections), so the wall measured normal to the skin stays >= shell.wall at every station
(D37/D47; checked on the export by sc_build "head" checks). Numbers computed here from config: rerun this script
after a shell config change, then tools/cad/sc_build.py.
Added material (tabs; bosses from gen_head.py) is built as one body, cut to the outer skin (intersect with a copy of
the outer loft) and then joined, so nothing pokes through the skin (D37 tab trim).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_pelvis import pocket_derived, pocket_params  # noqa: E402  (one definition of the yaw pocket / cap bosses)
from shell_model import ShellModel  # noqa: E402
import head_features  # noqa: E402  (arm / ear / bezel bosses: one definition for P08 and the head parts)

ROOT = os.path.join(HERE, "..", "..", "..")
C = json.load(open(os.path.join(ROOT, "config", "pebble_walker.json")))
S, PV = C["shell"], C["pelvis"]
SM = ShellModel(C)
H = S["height"]
ZO = SM.outer_z()                                  # outer section heights (config sections + fill-ins)
CFG_K = {round(z, 6): k for k, z in enumerate(SM.Z)}   # config section index by height
ZI = [0.0] + ZO[1:-1] + [H - S["wall"]]            # inner section heights (flat inner cap at H - wall)
INNER = SM.inner_sections(S["wall"], ZI)

params = ["shell.height", "shell.width_y", "shell.depth_x", "shell.z_widest", "shell.rim_offset", "shell.plan_n_rim:",
          "shell.plan_n_low:", "shell.plan_n_high:", "shell.crown_exp:", "shell.cap_d[0]", "shell.cap_d[1]", "shell.wall",
          "shell.face_facet[0]", "shell.face_facet[1]", "shell.face_facet_depth",
          "shell.visor[0]", "shell.visor[1]", "shell.visor_r", "shell.face_z_frac:", "shell.camera_offset_z",
          "shell.camera_countersink_d", "shell.hatch_rear[0]", "shell.hatch_rear[1]", "shell.hatch_r",
          "shell.bottom_below_pelvis_floor",
          "shell.tab_size[0]", "shell.tab_size[1]", "shell.tab_insert_hole", "shell.face_facet_inner_margin",
          "pelvis.width_y", "pelvis.depth_x", "pelvis.corner_r", "pelvis.thickness", "pelvis.insert_boss[0]", "pelvis.insert_boss[1]",
          "pelvis.inserts[0][0]", "pelvis.inserts[0][1]", "deck.height_above_pelvis", "deck.size[0]", "deck.size[1]",
          "legs.hip_spacing", "servo_sts3215.body[0]", "servo_sts3215.body[1]", "servo_sts3215.main_body_height",
          "servo_sts3215.axis_from_shaft_end", "print.clearance", "pelvis.yaw_wall", "pelvis.cap_boss[0]", "pelvis.cap_boss_dy[0]", "pelvis.cap_boss_dy[1]",
          "pelvis.cap_thickness", "pelvis.cap_rib[1]"]
params += [k for k in pocket_params() + head_features.shell_params() if k not in params]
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
# outer sections: config section k -> its expressions; a fill-in -> numbers from shell_model (loft model)
OUT_SEC = []
for j, z in enumerate(ZO):
    k = CFG_K.get(round(z, 6))
    if k is not None:
        OUT_SEC.append((f"z{k}", f"a{k}", f"b{k}", f"n{k}"))
        continue
    a, b, n = (float(v) for v in SM.abn(z))
    derived += [[f"zo{j}", f"{z:.4f} mm", "fill-in section height (gen_shell.py, shell_model)"],
                [f"ao{j}", f"{a:.4f} mm", "fill-in half depth (shell_model)"], [f"bo{j}", f"{b:.4f} mm", "fill-in half width (shell_model)"],
                [f"no{j}", f"{n:.4f}", "fill-in plan exponent (shell_model)", ""]]
    OUT_SEC.append((f"zo{j}", f"ao{j}", f"bo{j}", f"no{j}"))
IN_SEC = []
for j, (z, a, b, n) in enumerate(INNER):
    derived += [[f"zi{j}", f"{z:.4f} mm", "inner section height (gen_shell.py)"],
                [f"ai{j}", f"{a:.4f} mm", "inner half depth: superellipse inside the offset by shell_wall along the normal (shell_model)"],
                [f"bi{j}", f"{b:.4f} mm", "inner half width (shell_model)"], [f"ni{j}", f"{n:.4f}", "inner plan exponent (shell_model)", ""]]
    IN_SEC.append((f"zi{j}", f"ai{j}", f"bi{j}", f"ni{j}"))
derived += [["xf", "a3 - shell_face_facet_depth", "face flat x"],
            ["zh1", "zp + shell_hatch_rear_1", "hatch top"],
            ["ztab", "zp + pelvis_insert_boss_1", "tab underside = P01 insert boss top"],
            ["hs", "legs_hip_spacing/2", ""]] + pocket_derived() + [
            ["zcap", "zp + servo_main_body_height + print_clearance + pelvis_cap_thickness + pelvis_cap_rib_1", "yaw cap top"]]
derived += head_features.shell_derived(SM, C)


def eq(a, b, n):
    return {"command": "sketch.equation_curve", "params": {
        "x": f"{a} * sign(cos(t)) * pow(abs(cos(t)), 2/{n})", "y": f"{b} * sign(sin(t)) * pow(abs(sin(t)), 2/{n})",
        "start": 0, "end": 360, "tolerance": 0.02}}


steps = []
for k, (z, a, b, n) in enumerate(OUT_SEC):
    steps += [{"command": "sketch.create", "params": {"plane": "XY", "offset": z, "name": f"OuterSec{k}"}},
              eq(a, b, n), {"command": "sketch.finish", "params": {}}]
steps.append({"command": "solid.loft", "params": {"sections": [{"sketch": f"OuterSec{k}"} for k in range(len(OUT_SEC))], "name": "OuterSkin", "body_name": "Part"}})
# face flat on the outer skin
steps += [{"command": "sketch.create", "params": {"plane": "YZ", "offset": "xf", "name": "FacetSk"}},
          {"command": "sketch.equation_curve", "params": {"x": "shell_face_facet_0/2 * cos(t)", "y": "zf + shell_face_facet_1/2 * sin(t)", "start": 0, "end": 360}},
          {"command": "sketch.finish", "params": {}},
          {"command": "solid.extrude", "params": {"sketch": "FacetSk", "distance": "60 mm", "operation": "cut", "targets": ["Part"], "name": "FaceFlat"}}]
# inner skin (a section 1 mm below the rim so the hollow cut passes through the rim plane)
inner = [("InnerSec_", "-1 mm") + IN_SEC[0][1:]] + [(f"InnerSec{k}",) + s for k, s in enumerate(IN_SEC)]
for name, z, a, b, n in inner:
    steps += [{"command": "sketch.create", "params": {"plane": "XY", "offset": z, "name": name}}, eq(a, b, n), {"command": "sketch.finish", "params": {}}]
steps.append({"command": "solid.loft", "params": {"sections": [{"sketch": s[0]} for s in inner], "operation": "new", "name": "InnerSkin", "body_name": "Inner"}})
steps += [{"command": "sketch.create", "params": {"plane": "YZ", "offset": "xf - shell_wall", "name": "FacetInnerSk"}},
          {"command": "sketch.equation_curve", "params": {"x": "(shell_face_facet_0/2 + shell_face_facet_inner_margin) * cos(t)", "y": "zf + (shell_face_facet_1/2 + shell_face_facet_inner_margin) * sin(t)", "start": 0, "end": 360}},
          {"command": "sketch.finish", "params": {}},
          {"command": "solid.extrude", "params": {"sketch": "FacetInnerSk", "distance": "60 mm", "operation": "cut", "targets": ["Inner"], "name": "FaceFlatInner"}},
          {"command": "solid.combine", "params": {"target": "Part", "tools": ["Inner"], "operation": "cut", "name": "Hollow"}}]
# added material: tabs onto the 4 P01 shell inserts (M3 heat-set insert in the tab, screw from below through P01),
# run out past the skin and cut back to it (copy of the outer loft + face flat), then joined (D37: no corner through the skin)
adds = []
for sx in ("", "-"):
    for sy in ("", "-"):
        nm = f"Tab{'F' if sx == '' else 'B'}{'L' if sy == '' else 'R'}"
        adds.append({"command": "solid.box", "params": {"length": "shell_tab_size_0", "width": "bm + 2 mm - (pelvis_inserts_0_1 - shell_tab_size_0/2)",
                     "height": "shell_tab_size_1", "center": [f"{sx}pelvis_inserts_0_0", f"{sy}((bm + 2 mm + pelvis_inserts_0_1 - shell_tab_size_0/2)/2)", "ztab + shell_tab_size_1/2"],
                     "name": nm}})   # bm + 2 mm: past the widest skin line (construction; the trim sets the end)
for i, s in enumerate(adds):
    s["params"]["operation"] = "new" if i == 0 else "join"
    if i == 0:
        s["params"]["body_name"] = "Adds"
    else:
        s["params"]["targets"] = ["Adds"]
steps += adds
steps += head_features.shell_adds(C)               # boss, pad and chin bodies, placed by solid.move
head_bodies = head_features.shell_add_bodies(C)
if head_bodies:
    steps.append({"command": "solid.combine", "params": {"target": "Adds", "tools": head_bodies, "operation": "join", "name": "HeadAddsJoin"}})
steps.append({"command": "solid.loft", "params": {"sections": [{"sketch": f"OuterSec{k}"} for k in range(len(OUT_SEC))], "operation": "new", "name": "OuterKeep", "body_name": "Keep"}})
steps += [{"command": "solid.extrude", "params": {"sketch": "FacetSk", "distance": "60 mm", "operation": "cut", "targets": ["Keep"], "name": "FaceFlatKeep"}},
          {"command": "solid.combine", "params": {"target": "Adds", "tools": ["Keep"], "operation": "intersect", "name": "AddsToSkin"}},
          {"command": "solid.combine", "params": {"target": "Part", "tools": ["Adds"], "operation": "join", "name": "AddsJoin"}}]
steps += head_features.shell_after_trim(C)          # outside the skin on purpose (arm friction faces)
for sx in ("", "-"):
    for sy in ("", "-"):
        nm = f"TabInsert{'F' if sx == '' else 'B'}{'L' if sy == '' else 'R'}"
        steps.append({"command": "solid.cylinder", "params": {"diameter": "shell_tab_insert_hole", "height": "shell_tab_size_1 + 2 mm",
                      "base": [f"{sx}pelvis_inserts_0_0", f"{sy}pelvis_inserts_0_1", "ztab - 1 mm"], "operation": "cut", "name": nm}})
steps += head_features.shell_cuts(C)
# openings. Literal lengths in the cuts below (extrude 60 / 30 mm, sketch planes xf - 10, -a0 - 10, tab hole + 2 / - 1 mm)
# are construction only: cut depths and plane offsets that pass through the wall, they set no drawn size.
steps += [{"command": "sketch.create", "params": {"plane": "YZ", "offset": "xf - 10 mm", "name": "VisorSk"}},
          {"command": "sketch.rectangle.rounded", "params": {"p0": ["-shell_visor_0/2", "zf - shell_visor_1/2"], "p1": ["shell_visor_0/2", "zf + shell_visor_1/2"], "radius": "shell_visor_r"}},
          {"command": "sketch.finish", "params": {}},
          {"command": "solid.extrude", "params": {"sketch": "VisorSk", "distance": "30 mm", "operation": "cut", "targets": ["Part"], "name": "Visor"}},
          {"command": "sketch.create", "params": {"plane": "YZ", "offset": "-a0 - 10 mm", "name": "HatchSk"}},
          {"command": "sketch.rectangle.rounded", "params": {"p0": ["-shell_hatch_rear_0/2", "zp"], "p1": ["shell_hatch_rear_0/2", "zh1"], "radius": "shell_hatch_r"}},
          {"command": "sketch.finish", "params": {}},
          {"command": "solid.extrude", "params": {"sketch": "HatchSk", "distance": "30 mm", "operation": "cut", "targets": ["Part"], "name": "RearHatch"}}]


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
    # D47 (wall 1.8 along the normal, plan_n_low 3.6) moves the inner skin 0.2 mm in at the deck corners: the stale Nucleo envelope
    # touches it; the board layout is open (PD-4, D38: deck redrawn for the DevKit), so the overlap is pinned, not hidden
    {"name": "P07 deck plate + 15 mm parts", "kind": "clear", "known": "PD-4 (deck and board layout open since D24/D38; envelope = Nucleo fall-back)", "pin_mm3": 1.8, "tol_mm3": 1.0, "steps": [
        {"command": "solid.box", "params": {"length": "deck_size_0", "width": "deck_size_1", "height": "18 mm", "center": [0, 0, "zp + deck_height_above_pelvis + 9 mm"], "operation": "cut", "targets": ["Part"]}}]},
    {"name": "camera + countersink inside the visor opening", "kind": "clear", "steps": [
        {"command": "solid.cylinder", "params": {"diameter": "shell_camera_countersink_d", "height": "40 mm", "base": ["xf - 20 mm", 0, "zf + shell_camera_offset_z"], "axis": [1, 0, 0], "operation": "cut", "targets": ["Part"]}}]},
    # D37 / check 3: nothing outside the outer skin (tabs, bosses): cut the part with (big box - outer loft copy - face flat)
    {"name": "tabs and bosses inside the outer skin", "kind": "clear", "max_mm3": 0.5, "steps": [
        {"command": "solid.loft", "params": {"sections": [{"sketch": f"OuterSec{k}"} for k in range(len(OUT_SEC))], "operation": "new", "body_name": "SkinCopy"}},
        {"command": "solid.extrude", "params": {"sketch": "FacetSk", "distance": "60 mm", "operation": "cut", "targets": ["SkinCopy"]}}]
        + head_features.skin_allow(C, "SkinCopy") + [
        {"command": "solid.box", "params": {"length": "2*am + 40 mm", "width": "2*bm + 40 mm", "height": "shell_height + 20 mm", "center": [0, 0, "shell_height/2"], "operation": "new", "body_name": "OutsideSkin"}},
        {"command": "solid.combine", "params": {"target": "OutsideSkin", "tools": ["SkinCopy"], "operation": "cut"}},
        {"command": "solid.combine", "params": {"target": "Part", "tools": ["OutsideSkin"], "operation": "cut"}}]},
] + head_features.shell_checks(C)
rec = {"part": "P08_shell", "doc": __doc__.strip().splitlines()[0] + " Frame: z = 0 at the rim (bottom_below_pelvis_floor below the pelvis plate top), +X forward (face), yaw axes at y = +-legs_hip_spacing/2. Prints rim down, tree supports inside only. P07 deck checks (deck plate, plate + 15 mm parts): Nucleo fall-back, superseded by D24/D29, board mounting open (PD-4).",
       "params": params, "derived": derived, "steps": steps, "checks": checks, "gaps": head_features.shell_gaps(C), "radii": head_features.shell_radii(C),
       "head": head_features.shell_head(C)}
json.dump(rec, open(os.path.join(HERE, "..", "P08_shell.json"), "w"), indent=1)
print("outer sections z", [round(z, 1) for z in ZO])
print("inner sections", [tuple(round(v, 2) for v in s) for s in INNER])
