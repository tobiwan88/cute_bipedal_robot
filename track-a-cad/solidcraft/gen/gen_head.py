"""Writes the head part recipes ../P12_arm.json (and the other head parts as they are added) from config.

P12 arm (D49, D54): oval paddle (stadium: width arms.paddle_d, length arms.paddle_len along the arm) x paddle_t, flat inner face on z = 0 (prints face down, no support), domed
outer face (sphere arms.dome_r swept along the straight part), round edge arms.edge_r between dome and side; pivot at the origin, the paddle hangs
along -Y (paddle centre paddle_len/2 - pivot_from_top below the pivot); axle bore print.screw_slide_clear with an
chamfer at the bed edge now on the P12a bushing (D52); counterbore for the screw head (arms.screw_head + print.clearance) so the
head sits below the dome. Frame: z = 0 is the friction face that bears on the P08 friction pad.
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import head_features as HF  # noqa: E402
from shell_model import ShellModel, load_cfg  # noqa: E402

C = load_cfg()
SM = ShellModel(C)
OUT = os.path.join(HERE, "..")


def write(rec):
    json.dump(rec, open(os.path.join(OUT, f"{rec['part']}.json"), "w"), indent=1)
    print("wrote", rec["part"])


# ------------------------------------------------------------------ P12 arm
ap = HF.arm_part_derived(C)
arm = {
    "part": "P12_arm",
    "doc": __doc__.strip().splitlines()[2].strip() + " Frame: origin = pivot on the friction face (z = 0, bed face), +Z = axle outward, paddle along -Y.",
    "params": ["arms.paddle_d", "arms.paddle_len", "arms.paddle_t", "arms.dome_r", "arms.edge_r", "arms.pivot_from_top", "arms.screw_head[0]",
               "arms.screw_head[1]", "print.screw_slide_clear", "print.clearance", "arms.interface[0]", "arms.interface[1]",
               "arms.interface[2]", "print.friction_plug", "print.line_width"],
    "derived": [["c_off", "arms_paddle_len/2 - arms_pivot_from_top", "paddle centre below the pivot"],
                ["s_half", "(arms_paddle_len - arms_paddle_d)/2", "half the straight part of the oval"],
                ["y_a", "s_half - c_off", "arc centre near the pivot (y)"], ["y_b", "-s_half - c_off", "arc centre at the hand (y)"],
                ["z_edge", "arms_paddle_t - (arms_dome_r - sqrt(arms_dome_r*arms_dome_r - arms_paddle_d*arms_paddle_d/4))", "dome edge height"],
                ["t_piv", "arms_paddle_t - (arms_dome_r - sqrt(arms_dome_r*arms_dome_r - max(c_off - s_half, 0 mm)*max(c_off - s_half, 0 mm)))", "dome height over the pivot"],
                ["arm_grip", "t_piv - arms_screw_head_1 - print_clearance", "counterbore floor = screw grip in the arm"]],
    "steps": [
        # oval = two discs + the box between them (primitives: a sketch slot takes numbers only, these follow config)
        {"command": "solid.cylinder", "params": {"diameter": "arms_paddle_d", "height": "arms_paddle_t", "base": [0, "y_a", 0], "operation": "new", "body_name": "Part", "name": "Paddle"}},
        {"command": "solid.cylinder", "params": {"diameter": "arms_paddle_d", "height": "arms_paddle_t", "base": [0, "y_b", 0], "operation": "join", "targets": ["Part"], "name": "PaddleHand"}},
        {"command": "solid.box", "params": {"length": "arms_paddle_d", "width": "2*s_half", "height": "arms_paddle_t", "center": [0, "-c_off", "arms_paddle_t/2"], "operation": "join", "targets": ["Part"], "name": "PaddleMid"}},
        # dome: sphere arms.dome_r swept along the straight part (two spheres + a cylinder) -> uniform edge height z_edge
        {"command": "solid.sphere", "params": {"radius": "arms_dome_r", "center": [0, "y_a", "arms_paddle_t - arms_dome_r"], "operation": "new", "body_name": "DomeTool", "name": "DomeA"}},
        {"command": "solid.sphere", "params": {"radius": "arms_dome_r", "center": [0, "y_b", "arms_paddle_t - arms_dome_r"], "operation": "join", "targets": ["DomeTool"], "name": "DomeB"}},
        {"command": "solid.cylinder", "params": {"radius": "arms_dome_r", "height": "2*s_half", "base": [0, "y_a", "arms_paddle_t - arms_dome_r"], "axis": [0, -1, 0], "operation": "join", "targets": ["DomeTool"], "name": "DomeMid"}},
        {"command": "solid.combine", "params": {"target": "Part", "tools": ["DomeTool"], "operation": "intersect", "name": "Dome"}},
        {"command": "solid.fillet", "params": {"edges": [["arms_paddle_d/2", "-c_off", "z_edge"], ["-arms_paddle_d/2", "-c_off", "z_edge"], [0, "y_a + arms_paddle_d/2", "z_edge"], [0, "y_b - arms_paddle_d/2", "z_edge"]], "radius": "arms_edge_r", "name": "EdgeRound"}},
        {"command": "solid.cylinder", "params": {"diameter": "print_screw_slide_clear", "height": "arms_paddle_t + 2 mm", "base": [0, 0, "-1 mm"], "operation": "cut", "targets": ["Part"], "name": "AxleBore"}},
        {"command": "solid.cylinder", "params": {"diameter": "arms_screw_head_0 + 2*print_clearance", "height": "arms_paddle_t", "base": [0, 0, "arm_grip"], "operation": "cut", "targets": ["Part"], "name": "HeadCounterbore"}},
        # D52 swappable hub: keyed D-socket in the friction face (passive bushing P12a now, driven adapter later)
        {"command": "solid.cylinder", "params": {"radius": "arms_interface_0/2 - print_friction_plug", "height": "arms_interface_2 + 1 mm", "base": [0, 0, "-1 mm"], "operation": "new", "body_name": "Socket", "name": "SocketCyl"}},
        {"command": "solid.box", "params": {"length": "arms_interface_0", "width": "arms_interface_0 + 2 mm", "height": "arms_interface_2 + 3 mm",
                                            "center": ["arms_interface_0 - arms_interface_1 - print_friction_plug", 0, "arms_interface_2/2"], "operation": "cut", "targets": ["Socket"], "name": "SocketFlat"}},
        {"command": "solid.combine", "params": {"target": "Part", "tools": ["Socket"], "operation": "cut", "name": "SocketCut"}},
    ],
    "checks": [{"name": "bore chamfer and counterbore cut material", "kind": "hits", "min_mm3": 1.0, "steps": [
        {"command": "solid.cylinder", "params": {"diameter": "arms_screw_head_0 + 2*print_clearance + 0.5 mm", "height": "arms_paddle_t", "base": [0, 0, "arm_grip"], "operation": "cut", "targets": ["Part"]}}]}],
    "gaps": [{"name": "paddle between the hub socket and the head counterbore >= 4 x line_width", "value": "arm_grip - arms_interface_2", "min": "4*print_line_width"}],
    "radii": [{"name": "hub socket r = arms.interface[0]/2 - print.friction_plug (check 6)", "point": [0, 0, 0], "axis": [0, 0, 1], "r": "arms_interface_0/2 - print_friction_plug"},
              {"name": "axle bore r = print.screw_slide_clear/2 (check 6)", "point": [0, 0, 0], "axis": [0, 0, 1], "r": "print_screw_slide_clear/2"},
              {"name": "head counterbore r = arms.screw_head[0]/2 + print.clearance (check 6)", "point": [0, 0, 0], "axis": [0, 0, 1], "r": "arms_screw_head_0/2 + print_clearance"}],
    "probes": [{"name": "probe: edge round acts at paddle 40 x 9", "set": {"arms_paddle_d": "40 mm", "arms_paddle_t": "9 mm"}, "acts": "EdgeRound"}],
}
write(arm)

arm_hub = {
    "part": "P12a_arm_hub",
    "doc": "Passive arm hub (D52): keyed D-plug arms.interface in the P12 socket (press fit, print.friction_plug per side), M3 axle bore "
           "print.screw_slide_clear; its outer face is part of the friction face. A later driven adapter takes its place. Frame: "
           "origin = pivot on the friction face, +Z into the paddle. Prints friction face down.",
    "params": ["arms.interface[0]", "arms.interface[1]", "arms.interface[2]", "print.screw_slide_clear", "arms.bore_chamfer"],
    "steps": [
        {"command": "solid.cylinder", "params": {"diameter": "arms_interface_0", "height": "arms_interface_2", "base": [0, 0, 0], "operation": "new", "body_name": "Part", "name": "Plug"}},
        {"command": "solid.box", "params": {"length": "arms_interface_0", "width": "arms_interface_0 + 2 mm", "height": "arms_interface_2 + 2 mm",
                                            "center": ["arms_interface_0 - arms_interface_1", 0, "arms_interface_2/2"], "operation": "cut", "targets": ["Part"], "name": "PlugFlat"}},
        {"command": "solid.cylinder", "params": {"diameter": "print_screw_slide_clear", "height": "arms_interface_2 + 2 mm", "base": [0, 0, "-1 mm"], "operation": "cut", "targets": ["Part"], "name": "AxleBore"}},
        {"command": "solid.chamfer", "params": {"edges": [["print_screw_slide_clear/2", 0, 0]], "distance": "arms_bore_chamfer", "name": "BoreBedChamfer"}},
    ],
    "probes": [{"name": "probe: bore chamfer acts at bore 3.6", "set": {"print_screw_slide_clear": "3.6 mm"}, "acts": "BoreBedChamfer", "min_mm3": 0.05}],
    "checks": [{"name": "axle bore cuts the plug", "kind": "hits", "min_mm3": 1.0, "steps": [
        {"command": "solid.cylinder", "params": {"diameter": "print_screw_slide_clear + 1 mm", "height": "arms_interface_2", "base": [0, 0, 0], "operation": "cut", "targets": ["Part"]}}]}],
    "radii": [{"name": "plug r = arms.interface[0]/2 (check 6)", "point": [0, 0, 0], "axis": [0, 0, 1], "r": "arms_interface_0/2"},
              {"name": "axle bore r = print.screw_slide_clear/2 (check 6)", "point": [0, 0, 0], "axis": [0, 0, 1], "r": "print_screw_slide_clear/2"}],
}
write(arm_hub)


# ------------------------------------------------------------------ ears: P10a hub, P10 ear, P10b cradle (D50)
G = HF._geoms(SM, C)
EG = HF.ear_geom(SM, C)
EA, PR = C["ears"], C["print"]
num = HF.num

hub = {
    "part": "P10a_ear_hub",
    "doc": "Ear hub (D50): pin ears.hub_d turning in the P08 boss bore (+ print.slide_clearance per side), flange ears.hub_flange "
           "on the skin, D-spigot ears.spigot for the P10 ear, servo horn pilot on the inner end. Frame: origin = ear station "
           "on the outer skin, +Z = hub axis outward (skin normal). Prints inner end down; the 2 mm flange ledge is bridged.",
    "params": ["ears.hub_d", "ears.boss_len", "ears.hub_protrude", "ears.hub_flange[0]", "ears.hub_flange[1]", "ears.spigot[0]",
               "ears.spigot[1]", "ears.spigot[2]", "ears.horn_screw[1]", "ears.horn_screw_r", "ears.horn_pilot_d", "ears.horn_t",
               "print.slide_clearance", "print.line_width"],
    "derived": [["z_hi", "-(ears_boss_len + ears_hub_protrude)", "hub inner end (horn face)"],
                ["z_fl0", "print_slide_clearance", "flange underside above the skin point"],
                ["z_fl1", "z_fl0 + ears_hub_flange_1", "flange top"],
                ["z_sp", "z_fl1 + ears_spigot_2", "spigot top (ear hole depth from the pocket ceiling, minus the same gap)"]],
    "steps": [
        {"command": "solid.cylinder", "params": {"diameter": "ears_hub_d", "height": "z_fl1 - z_hi", "base": [0, 0, "z_hi"], "operation": "new", "body_name": "Part", "name": "Pin"}},
        {"command": "solid.cylinder", "params": {"diameter": "ears_hub_flange_0", "height": "ears_hub_flange_1", "base": [0, 0, "z_fl0"], "operation": "join", "targets": ["Part"], "name": "Flange"}},
        {"command": "solid.cylinder", "params": {"diameter": "ears_spigot_0", "height": "z_sp - z_fl1", "base": [0, 0, "z_fl1"], "operation": "join", "targets": ["Part"], "name": "Spigot"}},
        {"command": "solid.box", "params": {"length": "ears_spigot_0", "width": "ears_spigot_0 + 2 mm", "height": "z_sp - z_fl1 + 1 mm",
                                            "center": ["ears_spigot_0 - ears_spigot_1", 0, "(z_sp + z_fl1)/2 + 0.5 mm"], "operation": "cut", "targets": ["Part"], "name": "SpigotFlat"}},
        {"command": "solid.cylinder", "params": {"diameter": "ears_horn_pilot_d", "height": "ears_horn_screw_1 - ears_horn_t + 1 mm", "base": ["ears_horn_screw_r", 0, "z_hi - 1 mm"],
                                                 "operation": "cut", "targets": ["Part"], "name": "HornPilot"}},
    ],
    "checks": [{"name": "horn pilot cuts the pin", "kind": "hits", "min_mm3": 1.0, "steps": [
        {"command": "solid.cylinder", "params": {"diameter": "ears_horn_pilot_d + 0.4 mm", "height": "ears_horn_screw_1 - ears_horn_t", "base": ["ears_horn_screw_r", 0, "z_hi"], "operation": "cut", "targets": ["Part"]}}]}],
    "gaps": [{"name": "pin wall outside the horn pilot >= 2 x line_width", "value": "ears_hub_d/2 - ears_horn_screw_r - ears_horn_pilot_d/2", "min": "2*print_line_width"}],
    "radii": [{"name": "pin r = ears.hub_d/2 (check 6)", "point": [0, 0, 0], "axis": [0, 0, 1], "r": "ears_hub_d/2"},
              {"name": "spigot r = ears.spigot[0]/2 (check 6)", "point": [0, 0, 0], "axis": [0, 0, 1], "r": "ears_spigot_0/2"}],
    "probes": [{"name": "probe: spigot flat acts at flat 1.0", "set": {"ears_spigot_1": "1.0 mm"}, "acts": "SpigotFlat"}],
}
write(hub)

# ear sections in the ear frame (z' = long axis, h = 0 at the base centre), placed on the hub axis at the collar top
Hh = EA["size"][2]
hs = [-8.0] + [round(v, 3) for v in np.linspace(0.0, Hh - 3.0, 14)]
Lloc = HF.ear_local(EG, EG["L"])
xe = HF.unit(np.array([1.0, 0, 0]) - Lloc[0] * Lloc)
ye = np.cross(Lloc, xe)
ear_steps = [{"command": "solid.cylinder", "params": {"radius": "collar_r", "height": "ears_skirt", "base": [0, 0, 0], "operation": "new", "body_name": "Part", "name": "Collar"}}]
secs = []
for k, h in enumerate(hs):
    wx, wy = HF.ear_profile(C, h)
    nm = f"EarSec{k}"
    ear_steps += [{"command": "sketch.create", "params": {"plane": "XY", "offset": num(h), "name": nm}},
                  {"command": "sketch.ellipse", "params": {"center": [0, 0], "major": [round(wx, 4), 0], "minor_radius": round(wy, 4)}},
                  {"command": "sketch.finish", "params": {}}]
    secs.append({"sketch": nm})
ear_steps += [{"command": "solid.loft", "params": {"sections": secs, "operation": "new", "body_name": "EarBody", "name": "EarLoft"}},
              {"command": "sketch.create", "params": {"plane": "XY", "offset": num(Hh), "name": "EarApexSk"}},
              {"command": "sketch.point", "params": {"point": [0, 0]}},
              {"command": "sketch.finish", "params": {}},
              {"command": "solid.loft", "params": {"sections": [secs[-1], {"sketch": "EarApexSk", "point": "p1", "tip": "tangent"}], "operation": "join", "targets": ["EarBody"], "name": "EarTip"}},
              {"command": "solid.move", "params": {"bodies": ["EarBody"], "matrix": HF.matrix(xe, ye, Lloc, [0, 0, C["ears"]["skirt"]]), "name": "EarLean"}},
              {"command": "solid.box", "params": {"length": "80 mm", "width": "80 mm", "height": "40 mm", "center": [0, 0, "ears_skirt - 20 mm"], "operation": "cut", "targets": ["EarBody"], "name": "EarBaseCut"}},
              {"command": "solid.combine", "params": {"target": "Part", "tools": ["EarBody"], "operation": "join", "name": "EarJoin"}},
              {"command": "solid.cylinder", "params": {"diameter": "ears_hub_flange_0 + 2*print_clearance", "height": "z_pc + 1 mm", "base": [0, 0, "-1 mm"], "operation": "cut", "targets": ["Part"], "name": "FlangePocket"}},
              {"command": "solid.cylinder", "params": {"radius": "ears_spigot_0/2 - print_friction_plug", "height": "ears_spigot_2", "base": [0, 0, "z_pc - 0.01 mm"], "operation": "new", "body_name": "DHole", "name": "DHoleCyl"}},
              {"command": "solid.box", "params": {"length": "ears_spigot_0", "width": "ears_spigot_0 + 2 mm", "height": "ears_spigot_2 + 2 mm",
                                                  "center": ["ears_spigot_0 - ears_spigot_1 - print_friction_plug", 0, "z_pc + ears_spigot_2/2"], "operation": "cut", "targets": ["DHole"], "name": "DHoleFlat"}},
              {"command": "solid.combine", "params": {"target": "Part", "tools": ["DHole"], "operation": "cut", "name": "DHoleCut"}}]
ear = {
    "part": "P10_ear",
    "doc": f"Ear (D50): ears.size half ellipsoid with neck ears.neck_w and tip ears.tip_r, leaning {EG['lean_deg']:.1f} deg off the hub axis "
           "(tilt_out_deg vs the skin normal); collar (ears.skirt) over the hub flange; D-hole for the hub spigot with print.friction_plug "
           "per side. Frame: origin = hub axis at the collar underside (= flange underside), +Z = hub axis. Prints collar down.",
    "params": ["ears.size[0]", "ears.size[1]", "ears.size[2]", "ears.neck_w", "ears.neck_h", "ears.tip_r", "ears.tilt_out_deg:deg", "ears.skirt",
               "ears.hub_flange[0]", "ears.hub_flange[1]", "ears.spigot[0]", "ears.spigot[1]", "ears.spigot[2]", "print.clearance",
               "print.friction_plug", "print.line_width"],
    "derived": [["collar_r", "ears_hub_flange_0/2 + print_clearance + 4*print_line_width", "collar radius (4-line wall round the flange pocket)"],
                ["z_pc", "ears_hub_flange_1 + print_clearance", "flange pocket ceiling"]],
    "steps": ear_steps,
    "checks": [{"name": "D-hole flat leaves material in the hole", "kind": "hits", "min_mm3": 0.5, "steps": [
        {"command": "solid.cylinder", "params": {"radius": "ears_spigot_0/2", "height": "ears_spigot_2 - 0.5 mm", "base": [0, 0, "z_pc + 0.25 mm"], "operation": "cut", "targets": ["Part"]}}]}],
    "gaps": [{"name": "neck wall beside the D-hole >= 4 x line_width", "value": f"{num(HF.ear_profile(C, 0.0)[1] - math.tan(math.radians(EG['lean_deg'])) * (EA['hub_flange'][1] + PR['clearance'] + EA['spigot'][2] - EA['skirt']))} - ears_spigot_0/2",
              "min": "4*print_line_width"}],
    "radii": [{"name": "D-hole r = ears.spigot[0]/2 - print.friction_plug (check 6)", "point": [0, 0, 0], "axis": [0, 0, 1], "r": "ears_spigot_0/2 - print_friction_plug"}],
    "probes": [{"name": "probe: D-hole flat acts at flat 1.0", "set": {"ears_spigot_1": "1.0 mm"}, "acts": "DHoleFlat"}],
}
write(ear)

# cradle: cup round the servo (UNVERIFIED size) + two lugs with teardrop holes on the P08 pins, frame at the servo top
down_l = HF.ear_local(EG, EG["down"])
dl3 = HF.unit(np.array([down_l[0], down_l[1], 0.0]))
cr_steps = [
    {"command": "solid.box", "params": {"length": "x1 - x0 + 2*ears_cradle_wall", "width": "2*(yi + ears_cradle_wall)", "height": "-zf + ears_cradle_wall",
                                        "center": ["(x0 + x1)/2", 0, "(zf - ears_cradle_wall)/2"], "operation": "new", "body_name": "Part", "name": "Cup"}},
    {"command": "solid.box", "params": {"length": "2*(ear_pin_r + ears_cradle_wall)", "width": "2*(ear_pin_y + ear_pin_r + ears_cradle_wall)", "height": "lug_t",
                                        "center": [0, 0, "-lug_t/2"], "operation": "join", "targets": ["Part"], "name": "Lugs"}},
    {"command": "solid.box", "params": {"length": "x1 - x0", "width": "2*yi", "height": "-zf + 1 mm", "center": ["(x0 + x1)/2", 0, "zf/2 + 0.5 mm"],
                                        "operation": "cut", "targets": ["Part"], "name": "ServoPocket"}},
    {"command": "solid.box", "params": {"length": "ears_cradle_wall * 2", "width": "yi", "height": "ears_cradle_wall + 2 mm", "center": ["x0 + ears_cradle_wall", 0, "zf"],
                                        "operation": "cut", "targets": ["Part"], "name": "WireSlot"}},
]
for k, sgn in (("A", 1), ("B", -1)):
    nm = f"PinHole{k}"
    cr_steps += HF._teardrop(nm, "ear_pin_r - print_friction_plug", EG["pin_r"] - PR["friction_plug"], "-lug_t - 1 mm", "lug_t + 2 mm")
    cr_steps += [{"command": "solid.move", "params": {"bodies": [nm], "matrix": HF.matrix(np.cross(dl3, [0, 0, 1.0]), dl3, [0, 0, 1.0], [0, sgn * EG["pin_y"], 0]), "name": f"{nm}Place"}},
                 {"command": "solid.combine", "params": {"target": "Part", "tools": [nm], "operation": "cut", "name": f"{nm}Cut"}}]
cradle = {
    "part": "P10b_ear_cradle",
    "doc": "Ear servo cradle (D50): cup round ears.servo (UNVERIFIED placeholder, DM-S0020 not measured) + print.clearance, wall "
           "ears.cradle_wall, two lugs pressed on the P08 teardrop pins (print.friction_plug per side), wire slot in the floor. "
           "Frame: origin = hub axis at the servo top, +Z = hub axis outward; shaft at the origin, body toward -X. Left part; "
           "the right cradle is printed mirrored. Prints lugs down (z_down).",
    "params": ["ears.servo[0]", "ears.servo[1]", "ears.servo[2]", "ears.servo_shaft_from_end", "ears.cradle_wall", "ears.cradle_pin[0]",
               "print.clearance", "print.friction_plug"],
    "derived": [["x0", "-(ears_servo_0 - ears_servo_shaft_from_end) - print_clearance", "pocket rear face"],
                ["x1", "ears_servo_shaft_from_end + print_clearance", "pocket front face"],
                ["yi", "ears_servo_1/2 + print_clearance", "pocket half width"],
                ["zf", "-(ears_servo_2 + print_clearance)", "pocket floor"],
                ["lug_t", "2*ears_cradle_wall", "lug thickness"],
                ["ear_pin_r", "ears_cradle_pin_0/2", "pin radius"],
                ["ear_pin_y", num(EG["pin_y"]), "pin offset from the hub axis (head_features.ear_geom)"]],
    "steps": cr_steps,
    "checks": [{"name": "pin holes cut the lugs", "kind": "hits", "min_mm3": 1.0, "steps": [
        {"command": "solid.cylinder", "params": {"radius": "ear_pin_r + 0.5 mm", "height": "lug_t", "base": [0, "ear_pin_y", "-lug_t"], "operation": "cut", "targets": ["Part"]}}]}],
    "radii": [{"name": "pin hole r = ears.cradle_pin[0]/2 - print.friction_plug (check 6)", "point": [0, num(EG["pin_y"]), 0], "axis": [0, 0, 1], "r": "ear_pin_r - print_friction_plug"}],
}
write(cradle)


# ------------------------------------------------------------------ P09 visor bezel (D51)
BG = G["bezel"]
bz_steps = [
    {"command": "sketch.create", "params": {"plane": "XY", "offset": "-bezel_t", "name": "RingSk"}},
    {"command": "sketch.rectangle.rounded", "params": {"p0": ["-ow/2", "-oh/2"], "p1": ["ow/2", "oh/2"], "radius": "orr"}},
    {"command": "sketch.finish", "params": {}},
    {"command": "solid.extrude", "params": {"sketch": "RingSk", "distance": "bezel_t", "operation": "new", "body_name": "Part", "name": "Ring"}},
    {"command": "sketch.create", "params": {"plane": "XY", "offset": "-bezel_t - 1 mm", "name": "WindowSk"}},
    {"command": "sketch.rectangle.rounded", "params": {"p0": ["-ow/2 + bezel_w", "-oh/2 + bezel_w"], "p1": ["ow/2 - bezel_w", "oh/2 - bezel_w"], "radius": "orr - bezel_w"}},
    {"command": "sketch.finish", "params": {}},
    {"command": "solid.extrude", "params": {"sketch": "WindowSk", "distance": "bezel_t + 2 mm", "operation": "cut", "targets": ["Part"], "name": "Window"}},
    # lens ring clipped to the ring outline (D54: visor 60 high, the ring would reach past the opening into the wall)
    {"command": "solid.cylinder", "params": {"diameter": "bezel_lens_seat_0 + 8*print_line_width", "height": "bezel_t", "base": [0, "shell_camera_offset_z", "-bezel_t"], "operation": "new", "body_name": "LensR", "name": "LensRing"}},
    {"command": "sketch.create", "params": {"plane": "XY", "offset": "-bezel_t - 1 mm", "name": "LensClipSk"}},
    {"command": "sketch.rectangle.rounded", "params": {"p0": ["-ow/2", "-oh/2"], "p1": ["ow/2", "oh/2"], "radius": "orr"}},
    {"command": "sketch.finish", "params": {}},
    {"command": "solid.extrude", "params": {"sketch": "LensClipSk", "distance": "bezel_t + 2 mm", "operation": "intersect", "targets": ["LensR"], "name": "LensClip"}},
    {"command": "solid.combine", "params": {"target": "Part", "tools": ["LensR"], "operation": "join", "name": "LensJoin"}},
    {"command": "solid.cylinder", "params": {"diameter": "bezel_lens_aperture_d", "height": "bezel_t + 2 mm", "base": [0, "shell_camera_offset_z", "-bezel_t - 1 mm"], "operation": "cut", "targets": ["Part"], "name": "LensAperture"}},
    {"command": "solid.cylinder", "params": {"diameter": "bezel_lens_seat_0", "height": "bezel_lens_seat_1 + 1 mm", "base": [0, "shell_camera_offset_z", "-bezel_t - 1 mm"], "operation": "cut", "targets": ["Part"], "name": "LensSeat"}},
]
for side, tag in HF.SIDES:
    sg = "" if side > 0 else "-"
    bz_steps += [
        {"command": "solid.box", "params": {"length": "bezel_tab_1", "width": "bezel_tab_0", "height": "-bezel_t + 0.01 mm - zt1",
                                            "center": [f"{sg}(ow/2 - bezel_tab_1/2)", 0, "(zt1 + (-bezel_t + 0.01 mm))/2"], "operation": "join", "targets": ["Part"], "name": f"Leg{tag}"}},
        {"command": "solid.box", "params": {"length": "tab_x1 - (ow/2 - bezel_tab_1)", "width": "bezel_tab_0", "height": "bezel_tab_1",
                                            "center": [f"{sg}((tab_x1 + ow/2 - bezel_tab_1)/2)", 0, "zt0 - bezel_tab_1/2"], "operation": "join", "targets": ["Part"], "name": f"Tab{tag}"}},
        {"command": "solid.cylinder", "params": {"diameter": "print_m2_clear", "height": "bezel_tab_1 + 2 mm", "base": [f"{sg}bz_yb", 0, "zt1 - 1 mm"], "operation": "cut", "targets": ["Part"], "name": f"ScrewHole{tag}"}},
    ]
bezel = {
    "part": "P09_bezel",
    "doc": "Visor bezel (D51): ring bezel.w x bezel.t in the P08 visor opening (bezel.gap per side), front flush with the face flat, "
           "lens seat bezel.lens_seat with a bezel.lens_aperture_d window at the camera (shell.camera_offset_z), two L tabs onto the "
           "P08 bezel bosses (M2 x 6, print.m2_clear). Frame: origin = visor centre on the face flat, +X = P08 +y, +Y = P08 +z, "
           "+Z = P08 +x (outward). Prints face down (orient flip), supports under the tabs.",
    "params": ["shell.visor[0]", "shell.visor[1]", "shell.visor_r", "shell.wall", "shell.camera_offset_z", "bezel.w", "bezel.t", "bezel.gap",
               "bezel.boss_od", "bezel.boss_len", "bezel.tab[0]", "bezel.tab[1]", "bezel.lens_seat[0]", "bezel.lens_seat[1]", "bezel.lens_aperture_d",
               "print.m2_clear", "print.line_width"],
    "derived": [["ow", "shell_visor_0 - 2*bezel_gap", "ring outer width"], ["oh", "shell_visor_1 - 2*bezel_gap", "ring outer height"],
                ["orr", "shell_visor_r - bezel_gap", "ring outer corner radius"],
                ["bz_yb", num(BG["yb"]), "boss offset (head_features.bezel_geom)"],
                ["zt0", "-(shell_wall + bezel_boss_len)", "tab front = boss end"], ["zt1", "zt0 - bezel_tab_1", "tab back"],
                ["tab_x1", "bz_yb + bezel_boss_od/2 + 1 mm", "tab outer end"]],
    "steps": bz_steps,
    "checks": [{"name": "screw holes cut the tabs", "kind": "hits", "min_mm3": 1.0, "steps": [
        {"command": "solid.cylinder", "params": {"diameter": "print_m2_clear + 1 mm", "height": "bezel_tab_1", "base": ["bz_yb", 0, "zt1"], "operation": "cut", "targets": ["Part"]}}]}],
    "gaps": [{"name": "ring clear of the visor edge (bezel.gap per side)", "value": "(shell_visor_0 - ow)/2", "min": "bezel_gap"},
             {"name": "bezel rim below the lens seat >= 2 x line_width", "value": "oh/2 + shell_camera_offset_z - bezel_lens_seat_0/2", "min": "2*print_line_width",
              "known": "O63 (visor 60 high vs camera_offset_z -22: camera position UNVERIFIED)", "pin_mm": 0.8, "tol_mm": 0.05}],
    "radii": [{"name": "screw hole r = print.m2_clear/2 (check 6)", "point": [num(BG["yb"]), 0, 0], "axis": [0, 0, 1], "r": "print_m2_clear/2"},
              {"name": "lens seat r = bezel.lens_seat[0]/2 (check 6)", "point": [0, num(C["shell"]["camera_offset_z"]), 0], "axis": [0, 0, 1], "r": "bezel_lens_seat_0/2"}],
}
write(bezel)


# ------------------------------------------------------------------ P13 fit coupon (D48): print before the head parts
# Layout (coupon frame, bed z = 0): standing plate (thickness shell.wall) along x at y 0..wall; arm boss with nyloc pocket
# and locating bore on a foot at x < 0; ear bore block (axis 40 deg up, bores hub_d + 2 x (slide_clearance + k x 0.05))
# at x > 0; in front (y < 0), joined by sprues: four hubs with D-spigots at the fits FITS, one ear D-hole block and a
# 20 mm arm stub with the axle bore and head counterbore. Pieces are cut off the sprues before the test.
FITS = (-0.05, 0.0, 0.05, 0.1)           # spigot interference per side tried by the coupon (mm), around print.friction_plug
EAR_TILT = 40.0                           # ear bore elevation on the coupon (deg): about the crown slope at the ear station
pitch = EA["hub_flange"][0] + 3.0
AR_, LW = C["arms"], PR["line_width"]
_plate_x0 = -(AR_["boss_d"] + 4 * LW)                      # numbers for the solid.move matrices (same formulas as "derived")
_arm_x, _arm_z = _plate_x0 + AR_["boss_d"] / 2 + 2 * LW, AR_["boss_d"] / 2 + 4 * LW
_ear_rmax = EA["hub_d"] / 2 + PR["slide_clearance"] + 0.05
_ear_pitch = 2 * _ear_rmax * math.sqrt(2) + 4 * LW
_ear_x0 = _arm_x + AR_["boss_d"] / 2 + 4 * LW
_ear_z = _ear_rmax + 4 * LW
cp = [
    {"command": "solid.box", "params": {"length": "plate_l", "width": "shell_wall", "height": "plate_h", "center": ["plate_x0 + plate_l/2", "shell_wall/2", "plate_h/2"], "operation": "new", "body_name": "Part", "name": "Plate"}},
    # arm boss on a foot (no overhang), teardrop locating bore, nyloc pocket at the boss end
    {"command": "solid.box", "params": {"length": "arms_boss_d", "width": "arms_boss_len", "height": "arm_z", "center": ["arm_x", "arms_boss_len/2", "arm_z/2"], "operation": "join", "targets": ["Part"], "name": "ArmFoot"}},
    {"command": "solid.cylinder", "params": {"diameter": "arms_boss_d", "height": "arms_boss_len", "base": ["arm_x", 0, "arm_z"], "axis": [0, 1, 0], "operation": "join", "targets": ["Part"], "name": "ArmBoss"}},
]
cp += HF._teardrop("CArmBore", "print_screw_locate_d/2", PR["screw_locate_d"] / 2, "-1 mm", "arms_boss_len + 2 mm")
cp += [{"command": "solid.move", "params": {"bodies": ["CArmBore"], "matrix": [[1, 0, 0, round(_arm_x, 4)], [0, 0, 1, 0], [0, -1, 0, round(_arm_z, 4)]], "name": "CArmBorePlace"}}]
cp += [{"command": "solid.combine", "params": {"target": "Part", "tools": ["CArmBore"], "operation": "cut", "name": "CArmBoreCut"}},
       {"command": "sketch.create", "params": {"plane": "XZ", "offset": "-(arms_boss_len - print_m3_nyloc_pocket_1)", "name": "CNutSk"}},
       {"command": "sketch.polygon.inscribed", "params": {"center": [0, 0], "radius": round(PR["m3_nyloc_pocket"][0] / math.sqrt(3), 4), "sides": 6, "angle": 90}},
       {"command": "sketch.finish", "params": {}},
       {"command": "solid.extrude", "params": {"sketch": "CNutSk", "distance": "print_m3_nyloc_pocket_1 + 1 mm", "operation": "new", "body_name": "CNut", "name": "CNut"}},
       {"command": "solid.move", "params": {"bodies": ["CNut"], "matrix": [[1, 0, 0, round(_arm_x, 4)], [0, 1, 0, 0], [0, 0, 1, round(_arm_z, 4)]], "name": "CNutPlace"}},
       {"command": "solid.combine", "params": {"target": "Part", "tools": ["CNut"], "operation": "cut", "name": "CNutCut"}},
       # ear bore block: three bores at slide_clearance - 0.05 / 0 / + 0.05 per side, axis EAR_TILT up from +y
       {"command": "solid.box", "params": {"length": "ear_blk_l", "width": "ear_blk_w", "height": "ear_blk_h", "center": ["ear_x0 + ear_blk_l/2", "ear_blk_w/2", "ear_blk_h/2"], "operation": "join", "targets": ["Part"], "name": "EarBlock"}}]
ct, st_ = math.cos(math.radians(EAR_TILT)), math.sin(math.radians(EAR_TILT))
for k, dc in enumerate((-0.05, 0.0, 0.05)):
    nm = f"CEarBore{k}"
    r = EA["hub_d"] / 2 + PR["slide_clearance"] + dc
    cp += HF._teardrop(nm, f"ears_hub_d/2 + print_slide_clearance + {dc} mm", r, "-6 mm", "40 mm")
    cp += [{"command": "solid.move", "params": {"bodies": [nm], "matrix": [[-1, 0, 0, round(_ear_x0 + 4 * LW + _ear_pitch * k + _ear_rmax, 4)], [0, -st_, ct, 0], [0, ct, st_, round(_ear_z, 4)]], "name": f"{nm}Place"}},
           {"command": "solid.combine", "params": {"target": "Part", "tools": [nm], "operation": "cut", "name": f"{nm}Cut"}}]
# front row: four loose hubs (pin + flange + D-spigot at FITS) and an ear D-hole block, second row: arm stub; sprues
for k, fit in enumerate(FITS):
    x = f"plate_x0 + {pitch / 2 + k * pitch:.3f} mm"
    cp += [{"command": "solid.cylinder", "params": {"diameter": "ears_hub_d", "height": "ears_boss_len + ears_hub_protrude", "base": [x, "row1_y", 0], "operation": "join", "targets": ["Part"], "name": f"CHubPin{k}"}},
           {"command": "solid.cylinder", "params": {"diameter": "ears_hub_flange_0", "height": "ears_hub_flange_1", "base": [x, "row1_y", "ears_boss_len + ears_hub_protrude"], "operation": "join", "targets": ["Part"], "name": f"CHubFlange{k}"}},
           {"command": "solid.cylinder", "params": {"radius": f"ears_spigot_0/2 + {fit} mm", "height": "ears_spigot_2", "base": [x, "row1_y", "ears_boss_len + ears_hub_protrude + ears_hub_flange_1"], "operation": "new", "body_name": f"CSp{k}", "name": f"CSpigot{k}"}},
           {"command": "solid.box", "params": {"length": "ears_spigot_0", "width": "ears_spigot_0 + 2 mm", "height": "ears_spigot_2 + 2 mm",
                                               "center": [f"{x} + ears_spigot_0 - ears_spigot_1 + {fit} mm", "row1_y", "ears_boss_len + ears_hub_protrude + ears_hub_flange_1 + ears_spigot_2/2"], "operation": "cut", "targets": [f"CSp{k}"], "name": f"CSpigotFlat{k}"}},
           {"command": "solid.combine", "params": {"target": "Part", "tools": [f"CSp{k}"], "operation": "join", "name": f"CSpJoin{k}"}},
           {"command": "solid.box", "params": {"length": "sprue", "width": "-row1_y", "height": "sprue", "center": [x, "row1_y/2", "sprue/2"], "operation": "join", "targets": ["Part"], "name": f"CSprue{k}"}}]
xd = f"plate_x0 + {pitch / 2 + len(FITS) * pitch:.3f} mm"
cp += [{"command": "solid.cylinder", "params": {"diameter": "ears_hub_flange_0 + 2*print_clearance + 8*print_line_width", "height": "ears_spigot_2 + 1 mm", "base": [xd, "row1_y", 0], "operation": "join", "targets": ["Part"], "name": "CDBlock"}},
       {"command": "solid.cylinder", "params": {"radius": "ears_spigot_0/2 - print_friction_plug", "height": "ears_spigot_2", "base": [xd, "row1_y", "1 mm"], "operation": "new", "body_name": "CDH", "name": "CDHole"}},
       {"command": "solid.box", "params": {"length": "ears_spigot_0", "width": "ears_spigot_0 + 2 mm", "height": "ears_spigot_2 + 2 mm",
                                           "center": [f"{xd} + ears_spigot_0 - ears_spigot_1 - print_friction_plug", "row1_y", "1 mm + ears_spigot_2/2"], "operation": "cut", "targets": ["CDH"], "name": "CDHoleFlat"}},
       {"command": "solid.combine", "params": {"target": "Part", "tools": ["CDH"], "operation": "cut", "name": "CDHoleCut"}},
       # the D-hole block sits past the plate end in x: its sprue runs along the hub row to the last hub
       {"command": "solid.box", "params": {"length": f"{pitch:.3f} mm", "width": "sprue", "height": "sprue", "center": [f"plate_x0 + {pitch * len(FITS):.3f} mm", "row1_y", "sprue/2"], "operation": "join", "targets": ["Part"], "name": "CSprueD"}},
       # arm stub: 20 mm of paddle at the pivot thickness, axle bore + head counterbore, sprue to the first hub
       {"command": "solid.box", "params": {"length": "20 mm", "width": "arms_boss_d", "height": "arm_t_piv", "center": ["plate_x0 + 10 mm", "row2_y", "arm_t_piv/2"], "operation": "join", "targets": ["Part"], "name": "CArmStub"}},
       {"command": "solid.cylinder", "params": {"diameter": "print_screw_slide_clear", "height": "arm_t_piv + 2 mm", "base": ["plate_x0 + 10 mm", "row2_y", "-1 mm"], "operation": "cut", "targets": ["Part"], "name": "CStubBore"}},
       {"command": "solid.cylinder", "params": {"diameter": "arms_screw_head_0 + 2*print_clearance", "height": "arm_t_piv", "base": ["plate_x0 + 10 mm", "row2_y", "arm_grip"], "operation": "cut", "targets": ["Part"], "name": "CStubCounterbore"}},
       {"command": "solid.box", "params": {"length": "sprue", "width": "row1_y - row2_y", "height": "sprue", "center": [f"plate_x0 + {pitch / 2:.3f} mm", "(row1_y + row2_y)/2", "sprue/2"], "operation": "join", "targets": ["Part"], "name": "CSprueStub"}}]
AP = HF.arm_part_derived(C)
coupon = {
    "part": "P13_fit_coupon",
    "doc": "Fit coupon (D48): print first, in the shell profile. Arm boss (arms.boss_d x boss_len) with the nyloc pocket "
           "(print.m3_nyloc_pocket) and locating bore (print.screw_locate_d); ear bores hub_d + 2 x (print.slide_clearance - 0.05 / 0 / "
           "+ 0.05) at 40 deg; four hubs ears.hub_d with D-spigots at -0.05 / 0 / +0.05 / +0.1 mm per side; ear D-hole "
           "(print.friction_plug); 20 mm arm stub with the axle bore and head counterbore. Pieces on sprues: one body. Frame: bed z = 0.",
    "params": ["shell.wall", "arms.boss_d", "arms.boss_len", "arms.screw_head[0]", "print.screw_locate_d", "print.screw_slide_clear", "print.m3_nyloc_pocket[1]",
               "print.slide_clearance", "print.friction_plug", "print.clearance", "print.line_width", "ears.hub_d", "ears.boss_len", "ears.hub_protrude",
               "ears.hub_flange[0]", "ears.hub_flange[1]", "ears.spigot[0]", "ears.spigot[1]", "ears.spigot[2]"],
    "derived": [["plate_x0", "-(arms_boss_d + 4*print_line_width)", "plate start x"],
                ["arm_x", "plate_x0 + arms_boss_d/2 + 2*print_line_width", "arm boss axis x"], ["arm_z", "arms_boss_d/2 + 4*print_line_width", "arm boss axis height"],
                ["ear_bore_rmax", "ears_hub_d/2 + print_slide_clearance + 0.05 mm", "largest ear bore radius"],
                ["ear_wall", "4*print_line_width", "ear block wall"], ["ear_pitch", "2*ear_bore_rmax*sqrt(2) + ear_wall", "ear bore pitch (teardrop width + wall)"],
                ["ear_x0", "arm_x + arms_boss_d/2 + ear_wall", "ear block start x"], ["ear_blk_l", "3*ear_pitch + ear_wall", "ear block length"],
                ["ear_blk_w", "ears_boss_len + 2 mm", "ear block depth"], ["ear_z", "ear_bore_rmax + ear_wall", "ear bore axis height at the plate"],
                ["ear_blk_h", "ear_z + ear_bore_rmax*sqrt(2) + ear_wall + ear_blk_w", "ear block height (bore rises along y)"],
                ["plate_l", "ear_x0 + ear_blk_l - plate_x0", "plate length"], ["plate_h", "max(ear_blk_h, 2*arm_z)", "plate height"],
                ["row1_y", f"-{pitch / 2 + 2.0:.3f} mm", "hub row y"], ["row2_y", f"row1_y - {pitch:.3f} mm", "arm stub row y"], ["sprue", "1.2 mm", "sprue section"],
                ["arm_t_piv", num(AP["t_piv"]), "paddle thickness at the pivot (head_features.arm_part_derived)"], ["arm_grip", num(AP["grip"]), "counterbore floor"]],
    "steps": cp,
    "checks": [{"name": "nyloc pocket cuts the boss", "kind": "hits", "min_mm3": 1.0, "steps": [
        {"command": "solid.cylinder", "params": {"diameter": "4 mm", "height": "print_m3_nyloc_pocket_1 - 0.2 mm", "base": ["arm_x", "arms_boss_len - print_m3_nyloc_pocket_1 + 0.1 mm", "arm_z"], "axis": [0, 1, 0], "operation": "cut", "targets": ["Part"]}}]}],
    "radii": [{"name": "ear bore r nominal = ears.hub_d/2 + print.slide_clearance (check 6)", "point": ["ear_x0 + ear_wall + ear_pitch + ear_bore_rmax", 0, "ear_z"], "axis": [0, ct, st_], "r": "ears_hub_d/2 + print_slide_clearance"},
              {"name": "arm locating bore r = print.screw_locate_d/2 (check 6)", "point": ["arm_x", 0, "arm_z"], "axis": [0, 1, 0], "r": "print_screw_locate_d/2"}],
}
write(coupon)
