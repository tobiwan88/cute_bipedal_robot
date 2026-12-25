#!/usr/bin/env python3
"""Photorealistic pictures and a turntable of the finished robot with Cycles.

Uses the neutral-pose mesh cache of render_assembly_manual.py (see its docstring) and the
face sheet from the fw-app host test. Options go after a bare --.
  --shot hero|social|portrait|turntable
  --meshes DIR      mesh cache, default /tmp/bunny_manual_meshes
  --out DIR         default docs/showcase
  --samples N       default 128, turntable 40
  --scale PCT       resolution percentage
  --range A-B       turntable frames, to render in parts
Usage:
    blender --background --python tools/cad/render_showcase.py -- --shot hero
"""

from __future__ import annotations

import json
import math
import sys
from importlib import import_module
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "cad"))
import blender_parts as bp
import render_assembly_manual as manual

bpy = import_module("bpy")
mathutils = import_module("mathutils")
Vector, Matrix = mathutils.Vector, mathutils.Matrix

FRAMES, FPS = 144, 24
CREAM, PINK, GREY = "#F1DFC6", "#EE8AA2", "#6E6A66"
BACKDROP = "#86B3B8"


def option(name: str, default: str) -> str:
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def printed(color: str, gloss: float, translucent=0.0):
    """Filament with rounded edges and faint print texture."""
    mat = bpy.data.materials.new(f"printed {color}")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = bp.rgba(color)
    shader.inputs["Roughness"].default_value = gloss
    shader.inputs["Subsurface Weight"].default_value = translucent
    shader.inputs["Subsurface Radius"].default_value = (1.0, 0.7, 0.5)
    shader.inputs["Subsurface Scale"].default_value = 0.002
    edge = nodes.new("ShaderNodeBevel")
    edge.samples, edge.inputs["Radius"].default_value = 6, 0.0005
    place = nodes.new("ShaderNodeTexCoord")
    layers = nodes.new("ShaderNodeTexWave")
    layers.wave_type, layers.bands_direction = "BANDS", "Z"
    layers.inputs["Scale"].default_value = 2 * math.pi / 0.0002 / 20
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.10
    bump.inputs["Distance"].default_value = 0.00004
    links.new(place.outputs["Object"], layers.inputs["Vector"])
    links.new(layers.outputs["Color"], bump.inputs["Height"])
    links.new(edge.outputs["Normal"], bump.inputs["Normal"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return mat


def rigid(source, target):
    """Rotation and translation that carry one pose of a mesh onto another."""
    import numpy as np

    def points(mesh):
        data = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", data)
        return data.reshape(-1, 3).astype(float)

    a, b = points(source), points(target)
    ca, cb = a.mean(0), b.mean(0)
    u, _, vt = np.linalg.svd((a - ca).T @ (b - cb))
    turn = vt.T @ np.diag([1, 1, np.sign(np.linalg.det(vt.T @ u.T))]) @ u.T
    error = np.abs((a - ca) @ turn.T + cb - b).max()
    if error > 1e-4:
        raise ValueError(f"{source.name}: poses differ by {error * 1000:.2f} mm")
    move = Matrix(turn.tolist()).to_4x4()
    move.translation = Vector(cb - turn @ ca)
    return move


def screws(cfg: dict, z, n) -> None:
    """M3 heads on every horn and the flanged bearings opposite, following the pose."""
    servo, link, legs = cfg["servo_sts3215"], cfg["link"], cfg["legs"]
    hip = legs["hip_spacing"] / 2
    ankle = (
        manual._mesh_bounds(z["l_ankle_servo"])[1].z * 1000
        - servo["body"][0]
        + servo["measured"]["axis_from_end_approx"]
    )
    knee = ankle + legs["shin"]
    pitch = knee + legs["thigh"]
    roll = pitch + legs["roll_above_pitch"]
    rim = link["clevis_inner"] / 2 + cfg["print"]["wall"]
    foot_rim = link["clevis_inner"] / 2 + cfg["foot"]["tab_wall"]
    seat = servo["measured"]["pin_to_horn"] / 2 + cfg["joint_fork"]["horn_grip"]
    saddle = "P03_hip_roll_bracket"
    lo, _ = (c * 1000 for c in manual._mesh_bounds(z[f"l_{saddle}"]))
    joints = [
        ("P06_foot", (0, hip, ankle), (0, 1, 0), foot_rim),
        ("P05_shin", (0, hip, knee), (0, 1, 0), rim),
        ("P04_thigh", (0, hip, pitch), (0, 1, 0), rim),
        (saddle, (0, hip, roll), (1, 0, 0), -lo.x),
    ]
    h = servo["horn_bolt_circle"] / math.sqrt(8)
    for side, mirror in (("l", 1), ("r", -1)):
        for key, center, axis, pin_face in joints:
            move = rigid(z[f"{side}_{key}"], n[f"{side}_{key}"])
            before = set(bpy.context.scene.collection.objects)
            out, mid = Vector(axis), Vector(center)

            def place(p, mirror=mirror):
                return Vector((p[0], p[1] * mirror, p[2])) * 0.001

            across = Vector((1, 0, 0)) if axis[1] else Vector((0, 1, 0))
            real = Vector((axis[0], axis[1] * mirror, axis[2]))
            for a in (-h, h):
                for b in (-h, h):
                    p = mid + across * a + Vector((0, 0, b)) + out * (seat + 1.2)
                    bp.rod(place, p, real, 2.8, 2.4, "#C9CDD1")
                    for turn in (across, Vector((0, 0, 1))):
                        cross = Vector((turn[0], turn[1] * mirror, turn[2]))
                        bp.rod(place, p + out * 1.1, cross, 0.32, 3.2, "#0B0D12")
            p = mid - out * (pin_face - 1.4)
            bearing = cfg["idler_bearing"]
            bp.rod(place, p, real, bearing["od"] / 2 - 0.1, 2.6, "#B4B6B8")
            bp.rod(place, p - out * 1.35, real, 3.6, 0.1, "#0B0D12")
            bp.rod(place, p - out * 1.4, real, 3, 0.2, "#C9CED3")
            bpy.context.view_layer.update()
            for obj in set(bpy.context.scene.collection.objects) - before:
                obj.matrix_world = move @ obj.matrix_world


def robot(meshes: Path):
    cfg = json.loads((ROOT / "config/bunny.json").read_text())
    z = manual.load_all_meshes(meshes / "zero")
    n = manual.load_all_meshes(meshes / "neutral")
    if not z or not n:
        sys.exit(f"ERROR: no meshes under {meshes}")
    manual.seat_inlays(n)
    shell = printed(CREAM, 0.55, 0.12)
    pink = printed(PINK, 0.5, 0.12)
    frame = printed(GREY, 0.38)
    case = bp.material("#23252B")
    skip = {"battery", "face_board", "l_ear_servo", "r_ear_servo", "mainboard"}
    for key, mesh in n.items():
        if key.startswith("obs_") or key in skip:
            continue
        cream = any(k in key for k in ("P06", "P08", "P10", "P12", "P14", "P15"))
        mesh.materials.clear()
        mesh.materials.append(
            pink
            if "P10i" in key
            else shell
            if cream
            else case
            if key.endswith("_servo")
            else frame
        )
        manual.add_mesh_obj(bpy.context.scene, mesh, key, CREAM)
    board = meshes / "mainboard.glb"
    if board.exists():
        real = manual._aligned_board_mesh(board, n["mainboard"])
        manual.add_mesh_obj(bpy.context.scene, real, "mainboard", CREAM)

    def mm(p):
        return Vector(p) * 0.001

    lo, hi = (c * 1000 for c in manual._mesh_bounds(n["face_board"]))
    sheet = ROOT / "track-c-hw-fw/fw-app/build/faces.ppm"
    faces = [bp.face_image(sheet, i, 0) for i in (0, 1)] if sheet.exists() else []
    glow = bp.glowing(faces[0]) if faces else None
    bp.screen(
        mm,
        (hi.x, 0, (lo.z + hi.z) / 2),
        cfg["display"],
        glow,
    )
    top = manual._mesh_bounds(n["mainboard"])[1].z * 1000
    bp.devkit(mm, (-2, 1.6, top + 11))
    screws(cfg, z, n)
    return faces, glow


def lamp(name, position, target, size, watts, color):
    data = bpy.data.lights.new(name, "AREA")
    data.shape, data.size, data.size_y = "RECTANGLE", *size
    data.energy, data.color = watts, bp.rgba(color)[:3]
    obj = bpy.data.objects.new(name, data)
    obj.location = position
    aim = Vector(position) - Vector(target)
    obj.rotation_euler = aim.to_track_quat("Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(obj)


def studio() -> None:
    """Seamless paper sweep with key, fill and rim light."""
    profile = [(3.0, 0.0), (-0.9, 0.0)]
    bend = 0.6
    for i in range(1, 17):
        a = i / 16 * math.pi / 2
        profile.append((-0.9 - bend * math.sin(a), bend * (1 - math.cos(a))))
    profile.append((-1.5, 4.0))
    mesh = bpy.data.meshes.new("sweep")
    mesh.from_pydata(
        [(x, y, h) for x, h in profile for y in (-5, 5)],
        [],
        [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(profile) - 1)],
    )
    mesh.shade_smooth()
    paper = bpy.data.materials.new("paper")
    paper.use_nodes = True
    inputs = paper.node_tree.nodes["Principled BSDF"].inputs
    inputs["Base Color"].default_value = bp.rgba(BACKDROP)
    inputs["Roughness"].default_value = 0.9
    mesh.materials.append(paper)
    sweep = bpy.data.objects.new("sweep", mesh)
    bpy.context.scene.collection.objects.link(sweep)
    aim = (0, 0, 0.26)
    lamp("key", (1.3, -1.1, 1.35), aim, (0.8, 0.8), 58, "#FFF0DE")
    lamp("fill", (1.2, 1.5, 0.6), aim, (1.2, 1.2), 5, "#EAF1FF")
    lamp("rim", (-0.8, 0.9, 1.2), aim, (0.3, 1.0), 26, "#FFFFFF")
    lamp("top", (0.1, 0, 1.7), aim, (1.0, 1.0), 9, "#FFFFFF")
    world = bpy.data.worlds.new("room")
    world.use_nodes = True
    sky = world.node_tree.nodes["Background"].inputs
    sky["Color"].default_value, sky["Strength"].default_value = bp.rgba("#E6ECEE"), 0.14
    bpy.context.scene.world = world


def camera(azimuth, elevation, distance, target, lens, stop):
    data = bpy.data.cameras.new("camera")
    data.lens, data.clip_start = lens, 0.01
    data.dof.use_dof, data.dof.aperture_fstop = True, stop
    obj = bpy.data.objects.new("camera", data)
    az, el = math.radians(azimuth), math.radians(elevation)
    ray = Vector(
        (math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))
    )
    obj.location = Vector(target) + ray * distance
    obj.rotation_euler = ray.to_track_quat("Z", "Y").to_euler()
    data.dof.focus_distance = distance - 0.06
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.scene.camera = obj


SHOTS = {
    # resolution, azimuth, elevation, distance, target, lens, f-stop
    "hero": ((1920, 1200), 22, 7, 1.7, (0, 0, 0.226), 72, 5.6),
    "social": ((1080, 1350), 24, 7, 1.45, (0, 0, 0.222), 78, 5.6),
    "portrait": ((1080, 1350), 20, 6, 0.95, (0, 0, 0.36), 85, 4),
    "turntable": ((1080, 1080), 0, 9, 1.48, (0, 0, 0.226), 78, 11),
}


def main() -> None:
    name = option("--shot", "hero")
    size, *view = SHOTS[name]
    out = Path(option("--out", str(ROOT / "docs/showcase")))
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    faces, glow = robot(Path(option("--meshes", "/tmp/bunny_manual_meshes")))
    body = list(scene.collection.objects)
    bpy.context.view_layer.update()
    floor = min((obj.matrix_world @ Vector(c)).z for obj in body for c in obj.bound_box)
    stand = bpy.data.objects.new("stand", None)
    scene.collection.objects.link(stand)
    for obj in body:
        obj.parent = stand
    stand.location.z = -floor
    studio()
    camera(*view)

    preferences = bpy.context.preferences.addons["cycles"].preferences
    preferences.compute_device_type = "METAL" if sys.platform == "darwin" else "NONE"
    preferences.get_devices()
    for device in preferences.devices:
        device.use = True
    render = scene.render
    render.engine, scene.cycles.device = "CYCLES", "GPU"
    scene.cycles.samples = int(
        option("--samples", "40" if name == "turntable" else "128")
    )
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 6
    render.use_persistent_data = True
    render.resolution_x, render.resolution_y = size
    render.resolution_percentage = int(option("--scale", "100"))
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.25
    if name != "turntable":
        render.filepath = str(out / f"{name}.png")
        bpy.ops.render.render(write_still=True)
        return
    first, last = map(int, option("--range", f"0-{FRAMES - 1}").split("-"))
    for i in range(first, last + 1):
        stand.rotation_euler.z = math.radians(20) + i / FRAMES * math.tau
        if faces:
            # Smiles after passing the back.
            texture = next(
                node for node in glow.node_tree.nodes if node.type == "TEX_IMAGE"
            )
            texture.image = faces[i >= FRAMES // 2]
        render.filepath = str(out / "frames" / f"{i:04d}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
