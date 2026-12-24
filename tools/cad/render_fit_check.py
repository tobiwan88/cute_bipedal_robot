#!/usr/bin/env python3
"""Pictures for the fit check guide, from the coupon STLs in track-a-cad/out.

Run by build_fit_check.py: blender --background --python tools/cad/render_fit_check.py [-- name ...]
"""

import json
import math
import sys
from importlib import import_module
from itertools import pairwise
from pathlib import Path

bpy = import_module("bpy")
Vector = import_module("mathutils").Vector
Matrix = import_module("mathutils").Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blender_parts as bp
import render_assembly_manual as ram
from render_assembly_manual import (
    C_NEW_ACCENT,
    C_NEW_PRIMARY,
    C_PETG,
    C_SERVO,
    CFG,
    SQUARE,
    arrow,
    bearing,
    bolt,
    box,
    drive,
    horn,
    mm,
    plug,
    ring,
    wire,
)

LABELS = ram.OUT_IMG / "fit_labels.json"
WOOD = "#E3C08B"
STEEL = "#C9CED3"

servo, prn, fork, lcd = (
    CFG[k] for k in ("servo_sts3215", "print", "disc_fork", "display")
)
measured, spec = servo["measured"], CFG["idler_bearing"]
land = measured["mount_land_span"] / 2
near = servo["mount_grid_axis_offset"]
far = {
    1: near + servo["mount_grid_top"][0],
    -1: near + servo["mount_grid_bottom"][0],
}
pitch_x = servo["mount_grid_top"][1] / 2
socket = (-servo["connector_socket"][0] / 4, -land - 3, servo["connector_socket_z"])
drive_face = land + measured["drive_disc_over_land"]
idler_face = drive_face - measured["disc_span"]
seat_pitch = spec["flange_d"] + 2 * prn["clearance"] + prn["wall"]
insert_pitch = CFG["pelvis"]["insert_boss"][0] + prn["wall"]
insert_top = prn["wall"] + CFG["pelvis"]["insert_boss"][1]
ring_pitch = fork["disc_d"] + fork["sprue"]
axis_z = CFG["legs"]["ankle_height"]
fork_out = CFG["link"]["clevis_inner"] / 2 + CFG["foot"]["tab_wall"]
UP, BACK, FRONT = (0, 0, 1), (0, 1, 0), (0, -1, 0)

scene = ram.setup_scene()
only = set(sys.argv[sys.argv.index("--") + 1 :]) if "--" in sys.argv else set()
labels = json.loads(LABELS.read_text()) if LABELS.exists() else {}


def load(name):
    bpy.ops.wm.stl_import(filepath=str(ram.ROOT / f"track-a-cad/out/{name}.stl"))
    obj = bpy.context.active_object
    mesh = obj.data
    mesh.transform(Matrix.Scale(0.001, 4))
    mesh.use_fake_user = True
    bp.smooth(mesh)
    bpy.data.objects.remove(obj, do_unlink=True)
    return mesh


mesh = {
    name[:3]: load(name)
    for name in (
        "P16_servo_fit",
        "P17_ankle_fit",
        "P18_bearing_fit",
        "P19_display_fit",
        "P20_board_fit",
        "P21_plug_fit",
        "P22_fastener_fit",
        "P23_disc_spacers",
        "ST3215_servo",
    )
}
ram.paint_servo(mesh["ST3"], Vector())
mesh["bare"] = ram.without_disc(mesh["ST3"], Vector())


def part(key, offset=(0, 0, 0), color=C_PETG):
    return ram.add_mesh_obj(scene, mesh[key], key, color, mm(offset))


def motor():
    part("ST3", color=C_SERVO)
    box((0, 1 - land, socket[2]), (0.45, 2, servo["connector_socket"][1]), "#CAD8DB")


def rod(p, axis, radius, depth, color):
    ram.add_marker_cyl(scene, mm(p), axis, radius / 1000, depth / 1000, color)


def spacer(i, move):
    center = Vector((i * ring_pitch, 0, 0))
    key = f"ring{i}"
    if key not in mesh:
        mesh[key] = ram.trimmed(
            mesh["P23"],
            lambda c: math.hypot(c.x - center.x, c.y) < fork["disc_d"] / 2 + 0.05,
        )
    obj = part(key, color=C_NEW_PRIMARY)
    obj.matrix_world = move @ Matrix.Translation(-mm(center))


def moved(draw, move):
    before = set(scene.collection.objects)
    draw()
    bpy.context.view_layer.update()
    for obj in set(scene.collection.objects) - before:
        obj.matrix_world = move @ obj.matrix_world


def shot(
    name, az, el, tags=None, focus=None, width=None, margin=1.12, size=(1200, 900)
):
    if not only or name in only:
        scene.render.resolution_x, scene.render.resolution_y = size
        ram.frame_and_render(
            scene,
            ram.OUT_IMG / f"{name}.png",
            az,
            el,
            margin,
            focus=mm(focus) if focus else None,
            width=width / 1000 if width else None,
        )
        bpy.context.view_layer.update()
        view = scene.camera.matrix_world.inverted()
        scale = size[0] / scene.camera.data.ortho_scale
        spots = {}
        for text, p in (tags or {}).items():
            q = view @ mm(p)
            spots[text] = [
                round(size[0] / 2 + q.x * scale),
                round(size[1] / 2 - q.y * scale),
            ]
        labels[name] = {"size": size, "tags": spots}
    ram.clear_scene_objects(scene)


def toothpick(side):
    motor()
    for x in (-pitch_x, pitch_x):
        ring(
            (x, side * (land + (0.3 if side > 0 else 0.8)), far[side]),
            BACK,
            1.5,
            2.6,
            0.4,
            C_NEW_ACCENT,
        )
    x = side * pitch_x
    rod((x, side * (land + 16), far[side]), BACK, 0.75, 38, WOOD)
    shot(
        "fit_t_drive" if side > 0 else "fit_t_socket",
        52 if side > 0 else -52,
        18,
        focus=(0, side * 20, 13),
        width=92,
    )


def coupon(key, name):
    motor()
    lift = 27 if key == "P16" else 32
    part(key, (0, 0, lift), C_NEW_PRIMARY)
    arrow((20, -8, 26 + lift), (20, -8, 31), 1.6)
    low = 26 if key == "P16" else 15
    shot(
        name,
        -58,
        20,
        {"notch": (0, -19.2, low + lift + 2), "sockets": (6, -16, socket[2])},
        margin=1.08,
    )


def bearings():
    y = min(v.co.y for v in mesh["P18"].vertices) * 1000
    toward = Vector((2 * seat_pitch, 0, seat_pitch / 2))
    sizes = {f"s{i + 2}": (i * seat_pitch, y, seat_pitch + 4) for i in range(-2, 3)}
    notch = {"notch": (2.5 * seat_pitch + 2, 0, seat_pitch + 8)}
    part("P18")
    bearing(toward + Vector((0, y - 17, 0)))
    arrow(toward + Vector((0, y - 14, 0)), toward + Vector((0, y - 1, 0)), 1.1)
    shot("fit_p18_in", -68, 24, sizes | notch, margin=1.14)
    part("P18")
    bearing(toward + Vector((0, y - 9, 0)))
    rod(toward + Vector((0, 14, 0)), BACK, 2.6, 26, WOOD)
    arrow(toward + Vector((0, 40, 0)), toward + Vector((0, 28, 0)), 1.1)
    x, top = seat_pitch, seat_pitch + 5
    arrow((x * 1.95, y / 2, top), (x * 1.05, y / 2, top), 1.1)
    shot(
        "fit_p18_out",
        66,
        30,
        {k: (p[0] + (9 if k == "s4" else -3), 2, -2) for k, p in sizes.items()},
        margin=1.14,
    )


def insert(p):
    for h in (-2, 0, 2):
        ring(Vector(p) + Vector((0, 0, h)), UP, 1.5, 2.3, 1.5, "#E5BB63")
    ring(p, UP, 1.5, 2.05, 5.7, "#E5BB63")


def fasteners():
    holes = [i * insert_pitch for i in range(-2, 3)]
    tags = {f"h{i}": (x, -7, 0) for i, x in enumerate(holes)}
    view = {"az": -75, "el": 38, "margin": 1.14}
    part("P22")
    drive((holes[0], 0, prn["wall"]), UP, 2, 6, 9, 0.7)
    drive((holes[4], 0, prn["wall"]), UP, 3, 6, 9, 0.9)
    shot("fit_p22_screws", tags=tags, **view)
    part("P22")
    for x in holes[1:3]:
        insert((x, 0, insert_top + 5))
    insert((holes[3], 0, insert_top - 1.4))
    rod((holes[3], 0, insert_top + 8), UP, 1.4, 14, STEEL)
    rod((holes[3], 0, insert_top + 21), UP, 3, 14, STEEL)
    arrow((holes[3] + 7, 0, insert_top + 22), (holes[3] + 7, 0, insert_top + 6), 1)
    shot("fit_p22_iron", tags=tags, **view)
    part("P22")
    for x in holes[1:4]:
        insert((x, 0, insert_top - 2.85))
        drive((x, 0, insert_top), UP, 3, 6, 7, 0.8)
    shot("fit_p22_turn", tags=tags, **view)


def discs():
    part("bare", color=C_SERVO)
    rod((0, land + 1, 0), BACK, 3, 3, "#C5CFD8")
    half = servo["horn_thickness"] / 2
    horn((0, drive_face - half, 0), BACK)
    horn((0, idler_face + half, 0), FRONT)


TO_IDLER = Matrix.Rotation(math.pi / 2, 4, "X")


def joint(angle=0, lift=0, step=2):
    turn = Matrix.Translation(mm((0, 0, axis_z + lift))) @ Matrix.Rotation(
        math.radians(angle), 4, "Y"
    )

    def draw():
        discs()
        spacer(step, Matrix.Translation(mm((0, idler_face, 0))) @ TO_IDLER)

    moved(draw, turn)


def ankle():
    discs()
    spacer(0, Matrix.Translation(mm((0, idler_face - 20, 0))) @ TO_IDLER)
    arrow((0, idler_face - 18, 0), (0, idler_face - 2, 0), 1.3)
    shot("fit_p23_on", -48, 20, {"one": (0, idler_face - 24, 11)})

    part("P17")
    joint(lift=48)
    arrow((23, 0, axis_z + 46), (23, 0, axis_z + 14), 1.9)
    shot(
        "fit_p17_in",
        -32,
        24,
        {"plain": (0, -fork_out, 12), "hub": (15, 21, 30)},
        margin=1.1,
    )

    part("P17")
    joint()
    drive((0, fork_out - 5, axis_z), BACK, 3, 6, 24, 0.8)
    for x, z in SQUARE:
        drive((x, fork_out, axis_z + z), BACK, 3, 6, 9, 0.6)
    shot(
        "fit_p17_drive",
        42,
        19,
        {"first": (0, fork_out + 45, axis_z - 1)},
        (0, fork_out - 2, axis_z + 2),
        112,
    )

    part("P17")
    joint()
    for x, z in SQUARE:
        drive((x, -fork_out, axis_z + z), FRONT, 3, fork["idler_screw_length"], 9, 0.6)
    shot("fit_p17_idler", -45, 19, None, (0, -fork_out + 2, axis_z + 2), 108)

    part("P17")
    joint(angle=30)
    for x, z in SQUARE:
        bolt((x, -fork_out + 0.4, axis_z + z), FRONT, 3, 10)
    path = [
        (52 * math.sin(math.radians(a)), axis_z + 52 * math.cos(math.radians(a)))
        for a in range(-40, 25, 8)
    ]
    for (x0, z0), (x1, z1) in pairwise(path[:-1]):
        ram.add_marker_cyl(
            scene,
            mm(((x0 + x1) / 2, -10, (z0 + z1) / 2)),
            (x1 - x0, 0, z1 - z0),
            0.0016,
            0.0082,
            ram.C_ARROW,
        )
    (x0, z0), (x1, z1) = path[-2:]
    arrow((x0, -10, z0), (x1 + 3, -10, z1 - 1.2), 1.7)
    shot("fit_p17_turn", -66, 14, margin=1.1)


def display():
    w, h = lcd["mount_grid"]
    y, plate_x, z = lcd["mount_offset_y"], 57.4, 50

    def module(x):
        bp.screen(mm, (x, 0, z), lcd)

    module(0)
    end = -lcd["depth"]
    left, right = y + w / 2, y - w / 2
    shot(
        "fit_p19_size",
        205,
        24,
        {
            "a0": (end, left, z + h / 2),
            "a1": (end, right, z + h / 2),
            "b0": (end, left, z - h / 2),
            "b1": (end, left, z + h / 2),
            "c0": (end, right, z - h / 2),
            "c1": (0, right, z - h / 2),
        },
        margin=1.5,
    )
    part("P19")
    module(plate_x + lcd["depth"] + 24)
    for a in (-1, 1):
        for b in (-1, 1):
            py, pz = y + a * w / 2, z + b * h / 2
            arrow((plate_x + 22, py, pz), (plate_x + 1, py, pz), 0.8)
    shot("fit_p19_on", -35, 26)


def board():
    part("P20")
    x, z = -2, 52 + 24
    w, h = CFG["deck"]["size"]
    bp.block(mm, (x, 0, z), (w, h, 1.6), "#1D7A4C", 3, 2)
    for a in (-1, 1):
        for b in (-1, 1):
            px = x + a * CFG["deck"]["mount_grid"][0] / 2
            py = b * CFG["deck"]["mount_grid"][1] / 2
            ring((px, py, z + 0.85), UP, 1.7, 3, 0.1, "#E5BB63")
            rod((px, py, z + 0.8), UP, 1.7, 0.2, "#F2EEE5")
            arrow((px, py, z - 2), (px, py, 53), 1)
    shot("fit_p20_on", -30, 34)


def overview():
    """Every coupon lying on the bench, with its number."""
    spots = {
        "P16": ((-74, 66), (0, 0, -26), None),
        "P21": ((-24, 66), (0, 0, -8.3), None),
        "P17": ((26, 62), (0, 0, -5.53), None),
        "P19": ((78, 58), (-50, 0, -51.6), "lay"),
        "P18": ((-52, 18), (0, 0, 0), None),
        "P22": ((34, 8), (0, 0, 0), None),
        "P23": ((-81, -24), (0, 0, 0), None),
        "P20": ((52, -84), (0, 0, -44), "spin"),
    }
    tags = {}
    for key, ((x, y), base, how) in spots.items():
        obj = part(key, color=C_NEW_PRIMARY if key == "P17" else C_PETG)
        turn = Matrix.Identity(4)
        shift = Vector(base)
        if how == "lay":
            turn = Matrix(((0, 0, 1, 0), (0, 1, 0, 0), (1, 0, 0, 0), (0, 0, 0, 1)))
        elif how == "spin":
            turn = Matrix.Rotation(math.pi / 2, 4, "Z")
        obj.matrix_world = Matrix.Translation(mm(Vector((x, y, 0)) + shift)) @ turn
        bpy.context.view_layer.update()
        corners = [obj.matrix_world @ Vector(c) * 1000 for c in obj.bound_box]
        tags[key] = (
            sum(c.x for c in corners) / 8,
            min(c.y for c in corners) - 6,
            0,
        )
    shot("fit_all", -90, 58, tags, margin=1.12)


def spacers():
    part("P23", color=C_NEW_PRIMARY)
    shot(
        "fit_p23",
        -90,
        52,
        {f"r{i}": (i * ring_pitch, -13, 0) for i in range(5)}
        | {f"n{i}": (i * ring_pitch, 17, 3) for i in range(5)},
        margin=1.12,
        size=(1200, 640),
    )


toothpick(1)
toothpick(-1)
coupon("P16", "fit_p16_on")
motor()
part("P16", color=C_NEW_PRIMARY)
for x in (-pitch_x, pitch_x):
    arrow((x, -33, far[-1]), (x, -land - 4, far[-1]), 0.9)
shot("fit_p16_holes", -58, 17, focus=(0, -18, 20), width=78)
coupon("P21", "fit_p21_on")
motor()
part("P21", color=C_NEW_PRIMARY)
sx, sy, sz = socket
plug((sx, sy - 17, sz))
wire(
    [
        (sx, sy - 20, sz),
        (sx, sy - 34, sz),
        (sx - 4, sy - 38, sz + 12),
        (sx - 6, sy - 38, sz + 30),
    ]
)
arrow((sx + 9, sy - 18, sz), (sx + 9, sy - 1, sz), 1.2)
shot("fit_p21_plug", -40, 20)
bearings()
fasteners()
spacers()
ankle()
display()
board()
overview()
LABELS.write_text(json.dumps(labels))
