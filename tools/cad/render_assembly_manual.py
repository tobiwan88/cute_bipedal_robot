#!/usr/bin/env python3
"""Render the assembly step illustrations and part thumbnails for docs/assembly-manual via Blender 5.x.

Prerequisite (rebuild the servo and mating parts before exporting the poses):
    .venv/bin/python .agents/skills/solidcraft-cad/scripts/sc_build.py ST3215 P04 P05 P06
    .venv/bin/python tools/cad/assembly_view.py --no-checks --no-png --no-glb --mirror-right-leg \\
        --manual-meshes /tmp/bunny_manual_meshes

Optional, real mainboard instead of the placeholder slab (KiCad 10):
    kicad-cli pcb export glb -f -o /tmp/bunny_manual_meshes/mainboard.glb \\
        track-c-hw-fw/mainboard/kicad/bunny_mainboard.kicad_pcb

P11a/P11b come from the STLs in track-a-cad/out. Options go after a bare --.
  --tht-only            board images only, needs KiCad but no STLs
  --frames all|a,b      robot frames only, all or by name
  --shard i/n           every n-th frame, to render in parallel
  --meshes DIR          mesh cache, default /tmp/bunny_manual_meshes
    blender --background --python tools/cad/render_assembly_manual.py
"""

from __future__ import annotations

import json
import math
import sys
from importlib import import_module
from pathlib import Path

bpy = import_module("bpy")
bmesh = import_module("bmesh")
Vector = import_module("mathutils").Vector
Matrix = import_module("mathutils").Matrix

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "cad"))
import blender_parts as bp

OUT_IMG = ROOT / "docs" / "assembly-manual" / "img"
OUT_IMG.mkdir(parents=True, exist_ok=True)

CFG = json.loads((ROOT / "config/bunny.json").read_text())
H4 = CFG["servo_sts3215"]["horn_bolt_circle"] / math.sqrt(8)
SQUARE = [(a * H4, b * H4) for a in (-1, 1) for b in (-1, 1)]

C_BG = "#F7F6F2"
C_INK = "#22182C"
C_PETG = "#B9B4AC"
C_PLA = "#F2EEE5"
C_PINK = "#F7B4C2"
C_SERVO = "#3B4051"
C_PCB = "#1D7A4C"
C_BATT = "#2B2D42"
C_FACE = "#1D1628"
C_NEW_PRIMARY = "#FFB703"  # TRMK Marigold
C_NEW_SECOND = "#00A859"  # TRMK Emerald
C_NEW_ACCENT = "#FF5D8F"  # TRMK Coral
C_ARROW = "#0077E6"  # TRMK Cobalt
C_CABLE = "#00A6FB"  # TRMK Sky (Signal / Bus Cable)
C_PWR_CABLE = "#FF5D8F"  # TRMK Coral (Power / Ribbons)


def srgb_to_lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgba(h: str, a: float = 1.0) -> tuple[float, float, float, float]:
    h = h.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    return (srgb_to_lin(r), srgb_to_lin(g), srgb_to_lin(b), a)


def default_color(name: str) -> str:
    if "servo" in name and "P01c" not in name:
        return C_SERVO
    if "mainboard" in name:
        return C_PCB
    if "battery" in name:
        return C_BATT
    if "face_board" in name:
        return C_FACE
    if "P10i" in name:
        return C_PINK
    if any(k in name for k in ("P08", "P10", "P12", "P14", "P15", "P06")):
        return C_PLA
    return C_PETG


def setup_scene(res_x: int = 1280, res_y: int = 800) -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.studio_light = "studio.sl"
    sh.color_type = "OBJECT"
    sh.show_object_outline = True
    sh.object_outline_color = hex_rgba(C_INK)[:3]
    sh.show_cavity = True
    sh.cavity_type = "BOTH"
    sh.cavity_ridge_factor = 1.25
    sh.cavity_valley_factor = 1.45
    sh.curvature_ridge_factor = 1.25
    sh.curvature_valley_factor = 1.45
    sh.show_shadows = True
    sh.shadow_intensity = 0.24
    scene.display.light_direction = (0.48, -0.42, 0.77)

    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.compression = 95
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"

    world = bpy.data.worlds.new("TRMKWorld")
    scene.world = world
    world.use_nodes = True
    sky = world.node_tree.nodes["Background"].inputs
    sky["Color"].default_value, sky["Strength"].default_value = (1, 1, 1, 1), 0.55
    scene.eevee.taa_render_samples = 32
    return scene


def load_all_meshes(mesh_dir: Path) -> dict[str, bpy.types.Mesh]:
    cache: dict[str, bpy.types.Mesh] = {}
    for stl in sorted(mesh_dir.glob("*.stl")):
        bpy.ops.wm.stl_import(filepath=str(stl))
        obj = bpy.context.active_object
        mesh = obj.data
        mesh.name = f"m_{mesh_dir.name}_{stl.stem}"
        mesh.use_fake_user = True
        bp.smooth(mesh)
        cache[stl.stem] = mesh
        bpy.data.objects.remove(obj, do_unlink=True)
    return cache


def clear_scene_objects(scene: bpy.types.Scene) -> None:
    for obj in list(scene.collection.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def add_mesh_obj(
    scene: bpy.types.Scene,
    mesh: bpy.types.Mesh,
    name: str,
    color_hex: str,
    offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.location = Vector(offset)
    obj.color = hex_rgba(color_hex)
    return obj


def add_arrow(
    scene: bpy.types.Scene,
    p_start: tuple[float, float, float],
    p_end: tuple[float, float, float],
    color_hex: str = C_ARROW,
    radius: float = 0.0020,
) -> list[bpy.types.Object]:
    v0, v1 = Vector(p_start), Vector(p_end)
    dv = v1 - v0
    length = dv.length
    if length < 1e-4:
        return []
    head_len = min(length * 0.42, radius * 5.0)
    shaft_len = max(length - head_len, 0.001)
    direction = dv.normalized()
    quat = direction.to_track_quat("Z", "Y")

    bpy.ops.mesh.primitive_cylinder_add(vertices=36, radius=radius, depth=shaft_len)
    shaft = bpy.context.active_object
    shaft.location = v0 + direction * (shaft_len / 2.0)
    shaft.rotation_euler = quat.to_euler()
    shaft.color = hex_rgba(color_hex)

    bpy.ops.mesh.primitive_cone_add(
        vertices=36, radius1=radius * 2.35, radius2=0.0, depth=head_len
    )
    cone = bpy.context.active_object
    cone.location = v0 + direction * (shaft_len + head_len / 2.0)
    cone.rotation_euler = quat.to_euler()
    cone.color = hex_rgba(color_hex)
    return [shaft, cone]


def add_cable(
    scene: bpy.types.Scene,
    points: list[tuple[float, float, float]],
    color_hex: str = C_CABLE,
    radius: float = 0.0019,
) -> bpy.types.Object:
    curve_data = bpy.data.curves.new("CableCurve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = radius
    curve_data.bevel_resolution = 12
    spline = curve_data.splines.new("NURBS")
    spline.resolution_u = 24
    spline.points.add(len(points) - 1)
    for i, (x, y, z) in enumerate(points):
        spline.points[i].co = (x, y, z, 1.0)
    spline.use_endpoint_u = True
    spline.order_u = min(4, len(points))
    obj = bpy.data.objects.new("Cable", curve_data)
    scene.collection.objects.link(obj)
    obj.color = hex_rgba(color_hex)
    return obj


def add_marker_cyl(
    scene: bpy.types.Scene,
    pos: tuple[float, float, float],
    axis: tuple[float, float, float],
    radius: float,
    depth: float,
    color_hex: str,
    sides: int = 36,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(vertices=sides, radius=radius, depth=depth)
    obj = bpy.context.active_object
    obj.location = Vector(pos)
    obj.rotation_euler = Vector(axis).normalized().to_track_quat("Z", "Y").to_euler()
    obj.color = hex_rgba(color_hex)
    return obj


def dress(obj) -> None:
    """Give plain coloured objects a studio finish of that colour."""
    slots = obj.material_slots
    if len(slots) > 1 or slots and slots[0].material:
        return
    if not slots:
        obj.data.materials.append(None)
    channels = (
        c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
        for c in obj.color[:3]
    )
    slots[0].link = "OBJECT"
    slots[0].material = bp.material(
        "#" + "".join(f"{round(c * 255):02X}" for c in channels)
    )
    if obj.type == "MESH" and obj.data.users == 1:
        bp.smooth(obj.data)


def pixels(path: Path):
    import numpy as np

    image = bpy.data.images.load(str(path))
    image.colorspace_settings.name = "Non-Color"
    w, h = image.size
    data = np.empty(w * h * 4, dtype=np.float32)
    image.pixels.foreach_get(data)
    bpy.data.images.remove(image)
    return data.reshape(h, w, 4)


def illustrate(scene, out_path: Path, targets, rotation) -> None:
    """Soft studio light, then ink lines from the normals and the part outlines."""
    import tempfile

    import numpy as np

    render, shading = scene.render, scene.display.shading
    lamps = []
    for direction, energy, angle in (
        ((-0.45, 0.75, 0.9), 2.6, 0.35),
        ((0.9, 0.15, 0.5), 0.9, 0.8),
    ):
        lamp = bpy.data.lights.new("sun", "SUN")
        lamp.energy, lamp.angle = energy, angle
        obj = bpy.data.objects.new("sun", lamp)
        obj.rotation_euler = (
            (rotation @ Vector(direction)).to_track_quat("Z", "Y").to_euler()
        )
        scene.collection.objects.link(obj)
        lamps.append(obj)
    colors = [obj.color[:] for obj in targets]
    for i, obj in enumerate(targets):
        quiet = obj.get("quiet") or len(obj.material_slots) > 6
        group = i if not obj.get("group") else hash(obj["group"]) % 3600
        obj.color = (
            1.0 if quiet else 0.2,
            (group % 60) / 60,
            (group // 60 % 60) / 60,
            1,
        )
    with tempfile.TemporaryDirectory() as tmp:
        layers = {
            name: Path(tmp) / f"{name}.png" for name in ("beauty", "id", "normal")
        }
        render.engine, render.film_transparent = "BLENDER_EEVEE", True
        render.filepath = str(layers["beauty"])
        bpy.ops.render.render(write_still=True)
        render.engine, render.resolution_percentage = "BLENDER_WORKBENCH", 200
        scene.display.render_aa = "OFF"
        shading.show_object_outline = shading.show_cavity = shading.show_shadows = False
        for name, light, color in (
            ("id", "FLAT", "OBJECT"),
            ("normal", "MATCAP", "SINGLE"),
        ):
            shading.light, shading.color_type = light, color
            if light == "MATCAP":
                shading.studio_light = "check_normal+y.exr"
                shading.single_color = (1, 1, 1)
            render.filepath = str(layers[name])
            bpy.ops.render.render(write_still=True)
        render.resolution_percentage = 100
        beauty, ident, normal = (pixels(layers[k]) for k in ("beauty", "id", "normal"))
    for obj, color in zip(targets, colors, strict=True):
        obj.color = color
    for lamp in lamps:
        bpy.data.objects.remove(lamp, do_unlink=True)

    solid = ident[..., 3:] > 0.5
    ident = np.where(solid, ident, 0)
    quiet = ident[..., 0] > 0.8
    outline, crease = np.zeros(quiet.shape, bool), np.zeros(quiet.shape, bool)
    for axis in (0, 1):
        ahead = np.roll(ident, -1, axis)
        outline |= np.abs(ident - ahead).max(-1) > 0.008
        turn = np.linalg.norm(
            normal[..., :3] - np.roll(normal, -1, axis)[..., :3], axis=-1
        )
        crease |= turn > 0.13
    crease &= ~quiet & solid[..., 0]
    for mask in (outline, crease):
        mask[-2:] = mask[:, -2:] = False
    small = render.resolution_x < 700

    def widen(mask, steps):
        for _ in range(steps):
            mask = (
                mask
                | np.roll(mask, 1, 0)
                | np.roll(mask, -1, 0)
                | np.roll(mask, 1, 1)
                | np.roll(mask, -1, 1)
            )
        return mask

    def half(mask):
        h, w = mask.shape
        return mask.reshape(h // 2, 2, w // 2, 2).mean((1, 3))

    ink = np.maximum(half(widen(outline, 0 if small else 1)), 0.62 * half(crease))[
        ..., None
    ]
    alpha = beauty[..., 3:]
    paper = beauty[..., :3] * alpha + 1 - alpha
    dark = np.array([int(C_INK[i : i + 2], 16) / 255 for i in (1, 3, 5)])
    result = np.ones_like(beauty)
    result[..., :3] = paper * (1 - ink) + dark * ink
    height, width = quiet.shape[0] // 2, quiet.shape[1] // 2
    image = bpy.data.images.new("out", width, height)
    image.pixels.foreach_set(result.astype(np.float32).ravel())
    image.file_format = "PNG"
    image.filepath_raw = str(out_path)
    image.save()
    bpy.data.images.remove(image)


def frame_and_render(
    scene: bpy.types.Scene,
    out_path: Path,
    az_deg: float = 36.0,
    el_deg: float = 24.0,
    margin: float = 1.18,
    *,
    focus=None,
    width=None,
) -> None:
    bpy.context.view_layer.update()
    targets = [o for o in scene.collection.objects if o.type in ("MESH", "CURVE")]
    for obj in targets:
        dress(obj)
    corners: list[Vector] = []
    for obj in targets:
        for c in obj.bound_box:
            corners.append(obj.matrix_world @ Vector(c))

    az = math.radians(az_deg)
    el = math.radians(el_deg)
    cam_dir = Vector(
        (math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))
    )
    rot_q = (-cam_dir).to_track_quat("-Z", "Y")
    rot_m = rot_q.to_matrix()
    right = rot_m @ Vector((1, 0, 0))
    up = rot_m @ Vector((0, 1, 0))

    xs = [p.dot(right) for p in corners]
    ys = [p.dot(up) for p in corners]
    zs = [p.dot(cam_dir) for p in corners]

    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    cz = 0.5 * (min(zs) + max(zs))
    center = right * cx + up * cy + cam_dir * cz

    w = max(max(xs) - min(xs), 1e-3)
    h = max(max(ys) - min(ys), 1e-3)
    aspect = scene.render.resolution_x / scene.render.resolution_y
    ortho_scale = max(w, h * aspect) * margin

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.type = "ORTHO"
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.ortho_scale = width or ortho_scale
    if focus is not None:
        center = focus
    cam_data.clip_start = 0.001
    cam_data.clip_end = 20.0
    cam_obj = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    cam_obj.location = center + cam_dir * 2.0
    cam_obj.rotation_euler = rot_q.to_euler()

    if scene.get("plain"):
        scene.render.filepath = str(out_path)
        bpy.ops.render.render(write_still=True)
        return
    illustrate(scene, out_path, targets, rot_m)


# Signs per KiCad-import axis when mapping onto the placeholder board frame.
# Verified against the .kicad_pcb: components face +Z, and the KiCad +X edge
# (C_BULK, SW_USR) faces robot rear (-X). Axes after GLB import are
# (KiCad 60 mm axis, KiCad 90 mm axis, thickness) = (x, y, z) here.
BOARD_SIGNS = (-1, -1, 1)


def _mesh_bounds(mesh: bpy.types.Mesh) -> tuple[Vector, Vector]:
    import numpy as np

    n = len(mesh.vertices)
    arr = np.empty(n * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", arr)
    arr = arr.reshape(n, 3)
    return Vector(arr.min(axis=0)), Vector(arr.max(axis=0))


def _aligned_board_mesh(
    board: Path, placeholder: bpy.types.Mesh
) -> bpy.types.Mesh | None:
    """Import the KiCad GLB board, bbox-align it onto the placeholder slab
    (60x90 mm footprint, per-pose centre) and return one joined mesh."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(board))
    bpy.context.view_layer.update()
    objs = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    if not objs:
        return None
    k_min = Vector((math.inf,) * 3)
    k_max = Vector((-math.inf,) * 3)
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            k_min = Vector(map(min, k_min, w))
            k_max = Vector(map(max, k_max, w))
    p_min, p_max = _mesh_bounds(placeholder)
    k_ext, p_ext = k_max - k_min, p_max - p_min
    # match axes by extent rank (thickness < 60 mm < 90 mm are well separated)
    k_ord = sorted(range(3), key=lambda i: k_ext[i])
    p_ord = sorted(range(3), key=lambda i: p_ext[i])
    rot = Matrix.Identity(3)
    for t in range(3):
        rot[p_ord[t]][k_ord[t]] = BOARD_SIGNS[k_ord[t]]
    if rot.determinant() < 0:  # keep it a proper rotation, not a mirror
        rot[p_ord[0]][k_ord[0]] *= -1
    # Align the substrate plane (densest ~1.6 mm slab of verts along the
    # thickness axis), NOT the bbox centre: components make the bbox taller
    # than the board, so centre-alignment would sink the PCB into the bosses.
    import numpy as np

    thick = k_ord[0]
    samples = []
    for o in objs:
        vs = o.data.vertices
        if not vs:
            continue
        step = max(1, len(vs) // 500)
        mw = o.matrix_world
        samples.extend((mw @ vs[i].co)[thick] for i in range(0, len(vs), step))
    samples = np.array(samples)  # metres (GLB import units)
    hist, edges = np.histogram(
        samples, bins=np.arange(samples.min(), samples.max() + 0.0005, 0.0005)
    )
    win = 3  # ~1.5 mm window vs 1.6 mm substrate
    best = int(np.argmax(np.convolve(hist, np.ones(win), mode="valid")))
    k_target = Vector((k_min + k_max) / 2)
    k_target[thick] = 0.5 * (edges[best] + edges[best + win])
    align = (
        Matrix.Translation((p_min + p_max) / 2)
        @ rot.to_4x4()
        @ Matrix.Translation(-k_target)
    )
    for o in objs:
        if o.data.users > 1:
            o.data = o.data.copy()
        o.data.transform(align @ o.matrix_world)
        o.matrix_world = Matrix.Identity(4)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    data = joined.data
    data.name = "mainboard_kicad"
    data.use_fake_user = True
    bpy.data.objects.remove(joined, do_unlink=True)
    return data


def render_tht() -> None:
    """Render successive top views from temporary KiCad copies and loose GLB parts."""
    import re
    import shutil
    import subprocess
    import tempfile

    cli = (
        shutil.which("kicad-cli")
        or "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
    )
    board = ROOT / "track-c-hw-fw/mainboard/kicad/bunny_mainboard.kicad_pcb"
    if not Path(cli).is_file() and "--tht-only" not in sys.argv:
        print("WARN KiCad CLI missing, skipping Part 1 images")
        return
    groups = [
        ("J_EAR_L", "J_EAR_R", "J_DBG"),
        ("J_EXT",),
        ("J_BUS_L", "J_BUS_R"),
        ("J_DEVKIT_A", "J_DEVKIT_B"),
        ("C_BULK",),
    ]
    pending = {ref for group in groups for ref in group}
    blocks = board.read_text().split("\n\t(footprint ")
    with tempfile.TemporaryDirectory() as tmp:
        glb = Path(tmp) / "parts.glb"
        subprocess.run(
            [
                cli,
                "pcb",
                "export",
                "glb",
                "--component-filter",
                ",".join(sorted(pending)),
                "-o",
                str(glb),
                str(board),
            ],
            check=True,
        )
        scene = setup_scene(720, 480)
        scene.display.shading.color_type = "MATERIAL"
        scene["plain"] = False
        bpy.ops.import_scene.gltf(filepath=str(glb))
        bpy.context.view_layer.update()
        parts = {}
        for group in groups:
            ref = group[0]
            (obj,) = [
                o for o in bpy.data.objects[ref].children_recursive if o.type == "MESH"
            ]
            mesh = obj.data.copy()
            mesh.transform(obj.matrix_world)
            parts[ref] = mesh
        for ref, mesh in parts.items():
            clear_scene_objects(scene)
            obj = bpy.data.objects.new(ref, mesh)
            scene.collection.objects.link(obj)
            frame_and_render(
                scene,
                OUT_IMG / f"thumb_{ref}.png",
                az_deg=-78 if ref == "J_DEVKIT_A" else -42,
                el_deg=28,
            )

        # Keep pads and silkscreen even when the corresponding body is still absent.
        copy = Path(tmp) / board.name
        for group in [("pcba",), *groups]:
            pending.difference_update(group)
            stage = blocks.copy()
            for i, block in enumerate(blocks[1:], 1):
                ref = block.split('(property "Reference" "')[1].split('"')[0]
                if ref in pending:
                    stage[i], count = re.subn(
                        r"\n\t\t\(model .*?\n\t\t\)", "", block, flags=re.DOTALL
                    )
                    if count != 1:
                        raise ValueError(f"Expected one KiCad model for {ref}")
            copy.write_text("\n\t(footprint ".join(stage))
            subprocess.run(
                [
                    cli,
                    "pcb",
                    "render",
                    "--width",
                    "1000",
                    "--height",
                    "1400",
                    "-o",
                    str(OUT_IMG / f"tht_{group[0]}.png"),
                    str(copy),
                ],
                check=True,
            )


def trimmed(mesh: bpy.types.Mesh, keep, cuts=()) -> bpy.types.Mesh:
    """Copy with only the faces whose centre passes `keep`."""
    copy = mesh.copy()
    bm = bmesh.new()
    bm.from_mesh(copy)
    for point, normal in cuts:
        bmesh.ops.bisect_plane(
            bm,
            geom=[*bm.verts, *bm.edges, *bm.faces],
            plane_co=point * 0.001,
            plane_no=normal,
        )
    bmesh.ops.delete(
        bm,
        geom=[f for f in bm.faces if not keep(f.calc_center_median() * 1000)],
        context="FACES",
    )
    bm.to_mesh(copy)
    bm.free()
    return copy


def seat_inlays(cache: dict[str, bpy.types.Mesh]) -> None:
    """The view model shows the ear pocket at the back and the inlay in mid air."""
    for side in "lr":
        ear, inlay = cache[f"{side}_P10_ear"], cache[f"{side}_P10i_ear_inner"]
        lo, hi = _mesh_bounds(ear)
        ear.transform(
            Matrix.Translation((lo.x + hi.x, 0, 0)) @ Matrix.Scale(-1, 4, (1, 0, 0))
        )
        ear.flip_normals()
        front = _mesh_bounds(inlay)[1].x
        inlay.transform(Matrix.Translation((hi.x + 0.0004 - front, 0, 0)))


def mm(p):
    return Vector(p) * 0.001


def arrow(a, b, r=1.6):
    add_arrow(bpy.context.scene, mm(a), mm(b), C_ARROW, r / 1000)


def box(p, d, color):
    bpy.ops.mesh.primitive_cube_add(size=1, location=mm(p))
    obj = bpy.context.object
    obj.dimensions = mm(d)
    obj.color = hex_rgba(color)


def ring(p, axis, r1, r2, depth, color, sides=64):
    verts = [
        (
            r * math.cos(i * math.tau / sides),
            r * math.sin(i * math.tau / sides),
            h,
        )
        for r, h in (
            (r1, -depth / 2),
            (r2, -depth / 2),
            (r2, depth / 2),
            (r1, depth / 2),
        )
        for i in range(sides)
    ]
    faces = [
        tuple(
            (j + b) % 4 * sides + (i + a) % sides
            for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))
        )
        for j in range(4)
        for i in range(sides)
    ]
    annulus = bpy.data.meshes.new("ring")
    annulus.from_pydata([mm(v) for v in verts], [], faces)
    obj = add_mesh_obj(bpy.context.scene, annulus, "ring", color, mm(p))
    obj.rotation_euler = Vector(axis).to_track_quat("Z", "Y").to_euler()


def bearing(p, axis=(0, -1, 0)):
    bearing_spec = CFG["idler_bearing"]
    depth, flange = bearing_spec["width"], bearing_spec["flange_thickness"]
    outer = bearing_spec["od"] / 2
    ring(p, axis, bearing_spec["bore"] / 2, 3.5, depth, "#DCE7EC")
    ring(p, axis, 3.5, 4.4, depth - 0.4, "#82E2BA")
    ring(p, axis, 4.4, outer, depth, C_NEW_PRIMARY)
    center = Vector(p) + Vector(axis) * ((depth - flange) / 2)
    ring(center, axis, outer, bearing_spec["flange_d"] / 2, flange, C_NEW_PRIMARY)


def bolt(p, axis, d=2, length=8, head="#9DAEC1"):
    tag = f"bolt {len(bpy.context.scene.collection.objects)}"

    def cyl(distance, r, h, c, sides=36):
        obj = add_marker_cyl(
            bpy.context.scene,
            mm(Vector(p) + Vector(axis) * distance),
            axis,
            r / 1000,
            h / 1000,
            c,
            sides,
        )
        obj["group"], obj["quiet"] = tag, True

    cyl(-length / 2, d * 0.46, length, "#A6B7C7")
    for i in range(1, length * 2):
        cyl(-i / 2, d / 2, 0.22, "#75889E")
    if length == 6:  # pan head with cross, supplied with the servos
        cyl(d * 0.4, d * 0.93, d * 0.8, head)
        u = Vector(axis).orthogonal().normalized()
        for arm in (u, Vector(axis).cross(u)):
            for side in (-1, 1):
                dot = Vector(p) + Vector(axis) * d * 0.8 + arm * side * d * 0.24
                slot = add_marker_cyl(
                    bpy.context.scene,
                    mm(dot),
                    arm,
                    d * 0.13 / 1000,
                    d * 0.52 / 1000,
                    C_INK,
                    12,
                )
                slot["group"], slot["quiet"] = tag, True
    else:
        cyl(d / 2, d * 0.9, d, head)
        cyl(d, d * 0.46, 0.08, C_INK, 6)


def drive(p, axis, d=3, length=8, gap=14, r=0.9):
    """A screw held off its hole with an arrow towards it."""
    p, axis = Vector(p), Vector(axis)
    bolt(p + axis * (gap + length), axis, d, length, C_NEW_PRIMARY)
    arrow(p + axis * (gap - 1), p + axis, r)


def plug(p):
    x, y, h = p
    box(p, (8, 6, 4), "#FAFAF9")
    box((x, y, h + 2.35), (4, 4, 0.7), "#B4BFCE")
    for i in (-2.4, 0, 2.4):
        box((x + i, y - 3, h), (1.4, 0.15, 1.7), C_INK)


def wire(path, axis=0):
    for shift, col in ((-1.25, "#007DBA"), (0, "#36CFFF"), (1.25, "#009EE6")):
        points = [Vector(p) for p in path]
        for p in points:
            p[axis] += shift
        add_cable(bpy.context.scene, [mm(p) for p in points], col, 0.00057)


def horn(p, axis, color="#C5CFD8"):
    p, axis = Vector(p), Vector(axis)
    ring(
        p,
        axis,
        3,
        CFG["servo_sts3215"]["horn_diameter"] / 2,
        CFG["servo_sts3215"]["horn_thickness"],
        color,
    )
    u = axis.orthogonal().normalized()
    v = axis.cross(u)
    for a, b in SQUARE:
        add_marker_cyl(
            bpy.context.scene,
            mm(p + u * a + v * b),
            axis,
            0.00125,
            CFG["servo_sts3215"]["horn_thickness"] / 1000 + 0.0002,
            C_INK,
        )


def paint_servo(mesh, axis) -> None:
    """Give disc, pin, rear plate and sockets their own material; axis = servo axis."""
    servo = CFG["servo_sts3215"]
    half = servo["measured"]["mount_land_span"] / 2
    dz = servo["connector_socket_z"]
    for color in (C_SERVO, "#C5CFD8", "#2B3040", "#15171B"):
        mat = bpy.data.materials.new("ST3215")
        mat.use_nodes = True
        bp.finish(mat, color)
        mesh.materials.append(mat)
    for face in mesh.polygons:
        x, y, h = (face.center - axis) * 1000
        if y > half + 0.01 or (y < -half - 0.01 and h < servo["rear_pin_d"] / 2):
            face.material_index = 1
        elif y < -half - 0.01:
            face.material_index = 2
        elif (
            abs(h - dz) <= servo["connector_socket"][1] / 2
            and y < 0
            and abs(x) <= servo["connector_socket"][0] / 2
        ):
            face.material_index = 3


def without_disc(mesh, axis) -> bpy.types.Mesh:
    servo = CFG["servo_sts3215"]
    face = axis.y * 1000 + servo["measured"]["mount_land_span"] / 2 - 1.3
    radius = servo["horn_diameter"] / 2 + 0.3
    return trimmed(
        mesh,
        lambda c: c.y < face or math.hypot(c.x, c.z - axis.z * 1000) > radius,
    )


def render_frames(scene, z, n, only: set[str], shard: tuple[int, int]) -> None:
    """Every manual frame and part thumbnail. Millimetres relative to `origin`."""
    cfg = CFG
    servo, link, legs, foot = (
        cfg[k] for k in ("servo_sts3215", "link", "legs", "foot")
    )
    ears, lcd, pelvis = cfg["ears"], cfg["display"], cfg["pelvis"]
    wall = cfg["print"]["wall"]
    rim = link["clevis_inner"] / 2 + wall
    foot_rim = link["clevis_inner"] / 2 + foot["tab_wall"]
    half = servo["measured"]["mount_land_span"] / 2
    cheek = half + cfg["print"]["clearance"] + link["cheek_wall"]
    dz = servo["connector_socket_z"]
    socket_x = -servo["connector_socket"][0] / 4
    plug_y = -half - 3
    near = servo["mount_grid_axis_offset"]
    rear_z = near + servo["mount_grid_bottom"][0]
    front_z = near + servo["mount_grid_top"][0]
    knee = legs["shin"]
    pitch = knee + legs["thigh"]
    roll = pitch + legs["roll_above_pitch"]
    hip = legs["hip_spacing"] / 2
    mesh = z["l_ankle_servo"]
    lo, hi = _mesh_bounds(mesh)
    if (
        len(mesh.polygons) <= 12
        or abs((hi.y - lo.y) * 1000 - servo["main_body_height"]) < 0.01
    ):
        raise ValueError(
            "Missing ST3215 CAD mesh. Rebuild ST3215_servo and export both poses."
        )
    left, right = _mesh_bounds(z["l_P05_shin"])
    leg = Vector(
        (
            0,
            (left.y + right.y) / 2,
            hi.z
            - (servo["body"][0] - servo["measured"]["axis_from_end_approx"]) / 1000,
        )
    )
    deck = Vector(
        (0, 0, _mesh_bounds(z["P01_pelvis_base"])[0].z + pelvis["thickness"] / 1000)
    )
    origin = leg
    paint_servo(mesh, leg)
    indices = [face.material_index for face in mesh.polygons]
    for key, other in z.items():
        if (
            key.endswith("_servo")
            and other is not mesh
            and len(other.polygons) == len(indices)
        ):
            for mat in mesh.materials:
                other.materials.append(mat)
            other.polygons.foreach_set("material_index", indices)

    def part(key, offset=(0, 0, 0), color=None, cache=z):
        return add_mesh_obj(
            scene, cache[key], key, color or default_color(key), mm(offset) - origin
        )

    def turned(draw, center, degrees):
        """Draw at the origin, then turn about Z and move to `center`."""
        before = set(scene.collection.objects)
        draw(lambda p: Vector(p) * 0.001)
        bpy.context.view_layer.update()
        move = Matrix.Translation(mm(center)) @ Matrix.Rotation(
            math.radians(degrees), 4, "Z"
        )
        for obj in set(scene.collection.objects) - before:
            obj.matrix_world = move @ obj.matrix_world

    names = []

    def shot(name, az=-58, el=17, focus=None, width=None, margin=1.1):
        names.append(name)
        if name in only or not only and len(names) % shard[1] == shard[0]:
            size = (600, 480) if name.startswith("thumb_") else (1200, 900)
            if name in ("robot", "robot_open"):
                size = (900, 1200)
            scene.render.resolution_x, scene.render.resolution_y = size
            frame_and_render(
                scene,
                OUT_IMG / f"{name}.png",
                az,
                el,
                margin,
                focus=mm(focus) if focus else None,
                width=width / 1000 if width else None,
            )
        clear_scene_objects(scene)

    def motor(h=0):
        part("l_ankle_servo", (0, 0, h), C_SERVO)
        box((0, -half + 1, dz + h), (0.45, 2, servo["connector_socket"][1]), "#CAD8DB")

    def routed(h=0):
        plug((socket_x, plug_y, dz + h))
        wire(
            [
                (x, y, h + v)
                for x, y, v in (
                    (socket_x, plug_y - 3, dz),
                    (socket_x, -26, dz + 3),
                    (-7, -23, 41),
                    (-10, -24, 57),
                    (-10, -28, 61),
                    (-10, -28, 76),
                    (-12, -29, 80),
                    (-13, -29, knee - 9),
                    (-14, -29, knee + 10),
                )
            ]
        )
        plug((-14, -29, h + knee + 10))

    def lower_leg(shift=0, cover=True):
        for key in ("l_P06_foot", "l_P05_shin", "l_P15_shin_cover"):
            if cover or "P15" not in key:
                part(key, (0, 0, shift))
        motor(shift)

    def upper_leg(shift=0, cover=True, color=None):
        part("l_P04_thigh", (0, 0, shift), color)
        part("l_knee_servo", (0, 0, shift))
        if cover:
            part("l_P15_thigh_cover", (0, 0, shift))

    def hip_unit(shift=0, color=None):
        part("l_P03_hip_roll_bracket", (0, 0, shift), color)
        part("l_pitch_servo", (0, 0, shift))

    def horn_side(name, h, face):
        for x, v in SQUARE:
            drive((x, face, h + v), (0, 1, 0), 3, 6, 12, 0.6)
        shot(name, 42, 19, (0, face + 6, h), 88)

    def pin_side(name, h, face):
        bearing((0, -face - 22, h))
        arrow((0, -face - 18, h), (0, -face - 2, h), 1.3)
        shot(name, -48, 20, (0, -face - 4, h), 88)

    # Leg
    z["bare"] = without_disc(mesh, leg)
    part("bare", color=C_SERVO)
    add_marker_cyl(scene, mm((0, half + 1.6, 0)), (0, 1, 0), 0.003, 0.0032, "#C5CFD8")
    horn((0, half + 20, 0), (0, 1, 0), C_NEW_PRIMARY)
    arrow((0, half + 17, 0), (0, half + 5, 0), 1.2)
    shot("servo_horn", 48, 18)

    part("l_P06_foot")
    x0 = foot["ankle_aft_of_centre"] - foot["length"] / 2 + foot["pad_inset"]
    x1 = (
        foot["ankle_aft_of_centre"]
        + foot["length"] / 2
        - foot["toe_chamfer_len"]
        - foot["pad_toe_gap"]
    )
    size = (x1 - x0, foot["width"] - 2 * foot["pad_inset"], foot["pad_thickness"])
    box(((x0 + x1) / 2, 0, -52), size, C_NEW_ACCENT)
    for x in (-24, 24):
        arrow((x, 0, -48), (x, 0, -29), 1.6)
    shot("sole", 37, -28)
    box((0, 0, 0), size, C_NEW_ACCENT)
    shot("thumb_M03", 37, 35)

    motor()
    plug((socket_x, -39, dz))
    wire(
        [
            (socket_x, -42, dz),
            (-6, -51, dz),
            (-12, -52, dz + 10),
            (-13, -52, dz + 28),
        ]
    )
    plug((-13, -52, dz + 28))
    arrow((socket_x, -34, dz), (socket_x, -half - 1, dz))
    shot("servo_plug", -35, 23)
    part("l_P05_shin", color=C_NEW_PRIMARY)
    motor(-52)
    plug((socket_x, plug_y, dz - 52))
    wire([(socket_x, plug_y - 3, dz - 52), (0, -30, -22), (0, -32, 2), (0, -32, dz)])
    plug((0, -32, dz))
    arrow((24, -10, -46), (24, -10, -14), 1.9)
    shot("servo_slide", -58, 13, (0, 0, 10), 190)
    for sign, grid, h, name, az in (
        (-1, servo["mount_grid_bottom"], rear_z, "servo_m2_window", -63),
        (1, servo["mount_grid_top"], front_z, "servo_m2_horn", 63),
    ):
        part("l_P05_shin")
        motor()
        for x in (-grid[1] / 2, grid[1] / 2):
            drive((x, sign * cheek, h), (0, sign, 0), 2, 6, 9, 0.55)
        shot(name, az, 17, (0, sign * (cheek + 5), h - 7), 92)
    part("l_P05_shin")
    motor()
    routed()
    shot("servo_cable", -64, 12)

    part("l_P06_foot", (0, 0, -48), C_NEW_PRIMARY)
    part("l_P05_shin")
    motor()
    routed()
    arrow((34, 0, -36), (34, 0, -4), 2.2)
    shot("ankle_join", 38, 14, (4, 0, 8), 190)
    part("l_P06_foot")
    part("l_P05_shin")
    motor()
    horn_side("ankle_screws", 0, foot_rim)
    part("l_P06_foot")
    part("l_P05_shin")
    motor()
    pin_side("ankle_bearing", 0, foot_rim)

    lower_leg(cover=False)
    routed()
    part("l_P15_shin_cover", (0, 0, 88), C_NEW_PRIMARY)
    arrow((34, -15, 152), (34, -15, 100), 2.4)
    shot("cover_shin", -60, 14, (0, 0, 92), 240)
    part("l_P04_thigh")
    motor(knee)
    routed(knee)
    part("l_P15_thigh_cover", (0, 0, 88), C_NEW_PRIMARY)
    arrow((34, -15, knee + 152), (34, -15, knee + 100), 2.4)
    shot("cover_thigh", -60, 14, (0, 0, knee + 92), 240)

    lift = 62
    lower_leg()
    part("l_P04_thigh", (0, 0, lift))
    motor(knee + lift)
    top = knee + lift + dz
    plug((-socket_x, plug_y - 10, top))
    wire(
        [
            (-12, -29, knee - 25),
            (-13, -30, knee + 6),
            (-8, -36, knee + 40),
            (-socket_x, plug_y - 24, top - 6),
            (-socket_x, plug_y - 13, top),
        ]
    )
    arrow((-socket_x + 7, plug_y - 17, top), (-socket_x + 7, plug_y + 1, top), 1.2)
    shot("knee_plug", -62, 13, (0, -8, knee + 38), 170)
    lower_leg()
    upper_leg(lift, color=C_NEW_PRIMARY)
    arrow((36, 0, knee + 62), (36, 0, knee + 18), 2.6)
    shot("knee_join", 38, 14, (0, 0, knee + 34), 270)
    lower_leg()
    upper_leg()
    horn_side("knee_screws", knee, rim)
    lower_leg()
    upper_leg()
    pin_side("knee_bearing", knee, rim)

    part("l_P03_hip_roll_bracket", color=C_NEW_PRIMARY)
    part("l_pitch_servo", (0, 0, -52))
    arrow((-14, -24, pitch - 46), (-14, -24, pitch - 20), 1.8)
    shot("hip_servo", -52, 14)
    side = (_mesh_bounds(z["l_P03_hip_roll_bracket"])[1].y - leg.y) * 1000
    for sign, grid, name, az in (
        (-1, servo["mount_grid_bottom"], "hip_m2_window", -58),
        (1, servo["mount_grid_top"], "hip_m2_horn", 122),
    ):
        hip_unit()
        x = -near - grid[0]
        for dv in (-grid[1] / 2, grid[1] / 2):
            drive((x, sign * side, pitch + dv), (0, sign, 0), 2, 6, 9, 0.55)
        shot(name, az, 14, (x + 12, sign * side, pitch + 8), 110)

    for name in ("hip_plug", "hip_join"):
        upper_leg(color=None)
        hip_unit(lift, C_NEW_PRIMARY if name == "hip_join" else None)
        if name == "hip_plug":
            socket = pitch + lift
            for shift, tail in (
                (-5, (-24, -42, pitch + 4)),
                (5, (-44, -40, pitch + 96)),
            ):
                tip = (-dz, plug_y - 12, socket + shift)
                wire(
                    [
                        (
                            tail[0],
                            tail[1] + 10,
                            tail[2] - 30 * (1 if shift < 0 else -1),
                        ),
                        tail,
                        (-dz - 4, plug_y - 26, socket + shift),
                        (-dz, plug_y - 15, socket + shift),
                    ],
                    2,
                )
                box(tip, (4, 6, 8), "#FAFAF9")
                arrow(
                    (-dz + 9, plug_y - 14, socket + shift),
                    (-dz + 9, plug_y + 2, socket + shift),
                    1,
                )
            shot(name, -62, 12, (-6, 0, pitch + 44), 200)
        else:
            arrow((36, 0, pitch + 62), (36, 0, pitch + 18), 2.6)
            shot(name, 38, 14, (0, 0, pitch + 30), 250)
    upper_leg()
    hip_unit()
    horn_side("hip_screws", pitch, rim)
    upper_leg()
    hip_unit()
    pin_side("hip_bearing", pitch, rim)
    lower_leg()
    upper_leg()
    hip_unit()
    shot("leg_done", 38, 14)

    # Pelvis, origin on the plate between both hips
    origin = Vector((0, 0, leg.z))
    floor = (_mesh_bounds(z["P01_pelvis_base"])[0].z - origin.z) * 1000
    plate = floor + pelvis["thickness"]
    sides = (("l", hip), ("r", -hip))
    core = [
        "P01_pelvis_base",
        *(f"{s}_{k}" for k in ("yaw_servo", "P01c_yaw_servo_cap") for s in "lr"),
    ]
    cages = [f"{s}_{k}" for k in ("P02_hip_yaw_bracket", "roll_servo") for s in "lr"]

    def parts(keys, offset=(0, 0, 0), color=None):
        for key in keys:
            part(key, offset, color)

    def insert(p, normal):
        p, normal = Vector(p), Vector(normal)
        ring(
            p + normal * 13,
            normal,
            1.5,
            cfg["print"]["insert_hole_m3"] / 2,
            5.7,
            C_NEW_PRIMARY,
        )
        arrow(p + normal * 10, p + normal, 0.9)

    part("P01_pelvis_base")
    boss = plate + pelvis["insert_boss"][1]
    for x, y in pelvis["inserts"][4:]:
        insert((x, y, boss), (0, 0, 1))
    columns = [
        c.co * 1000 - origin * 1000
        for c in z["P01_pelvis_base"].vertices
        if c.co.z * 1000 - origin.z * 1000 > plate + 25
    ]
    tall = max(c.z for c in columns)
    for sx in (-1, 1):
        for sy in (-1, 1):
            group = [
                c
                for c in columns
                if (c.x + 13) * sx > 0 and c.y * sy > 0 and c.z > tall - 0.1
            ]
            cx = (min(c.x for c in group) + max(c.x for c in group)) / 2
            cy = (min(c.y for c in group) + max(c.y for c in group)) / 2
            insert((cx, cy, tall), (0, 0, 1))
    shot("pelvis_inserts", 26, 42)

    part("P01_pelvis_base")
    for s, y in sides:
        part(f"{s}_yaw_servo", (0, 0, 46))
        arrow((-13, y, plate + 44), (-13, y, plate + 14), 2.2)
    shot("yaw_servo", 38, 30)
    part("P01_pelvis_base")
    parts(["l_yaw_servo", "r_yaw_servo"])
    far = -near - servo["mount_grid_top"][0]
    for _, y in sides:
        for dy in (-1, 1):
            drive(
                (far, y + dy * servo["mount_grid_top"][1] / 2, floor),
                (0, 0, -1),
                2,
                6,
                10,
                0.8,
            )
    shot("yaw_screws", 38, -32)

    part("P01_pelvis_base")
    parts(["l_yaw_servo", "r_yaw_servo"])
    for s, y in sides:
        part(f"{s}_P01c_yaw_servo_cap", (0, 0, 36), C_NEW_PRIMARY)
        arrow((-13, y, plate + 70), (-13, y, plate + 42), 2.2)
    shot("yaw_cap", 38, 30)
    parts(core)
    for s in "lr":
        c0, c1 = (
            (c - origin) * 1000 for c in _mesh_bounds(z[f"{s}_P01c_yaw_servo_cap"])
        )
        mid = (c0.y + c1.y) / 2
        sign = 1 if s == "l" else -1
        for x, y in ((-40, mid - sign * 6), (14, mid)):
            drive((x, y, plate + 40), (0, 0, 1), 3, 6, 12, 0.9)
    shot("yaw_cap_screws", 38, 34)

    marked = z["l_P02_hip_yaw_bracket"].copy()
    for color in (C_NEW_PRIMARY, C_INK):
        mat = bpy.data.materials.new("mark")
        mat.use_nodes = True
        bp.finish(mat, color)
        marked.materials.append(mat)
    inner = min(v.co.y for v in marked.vertices) * 1000
    arrow_w, arrow_h, deep = CFG["hip_yaw_bracket"]["arrow"]
    for face in marked.polygons:
        c = face.center * 1000 - origin * 1000
        y = face.center.y * 1000
        if (
            face.normal.y < -0.9
            and abs(y - inner - deep) < 0.1
            and abs(c.x) <= arrow_w / 2
            and abs(c.z - roll) <= arrow_h / 2 + 0.1
        ):
            face.material_index = 1
    add_mesh_obj(scene, marked, "marked", C_NEW_PRIMARY, -origin)
    lo4, hi4 = ((c - origin) * 1000 for c in _mesh_bounds(z["l_P02_hip_yaw_bracket"]))
    under = roll - 20
    arrow((lo4.x, lo4.y - 3, under), (hi4.x, lo4.y - 3, under), 1.8)
    shot("cage_arrow", -74, 8)
    for s, y in sides:
        sign = 1 if s == "l" else -1
        part(f"{s}_P02_hip_yaw_bracket")
        part(f"{s}_roll_servo", (0, sign * 55, 0))
        arrow((0, y + sign * 62, roll + 20), (0, y + sign * 24, roll + 20), 2.6)
    shot("cage_open", 22, 28)

    parts(core)
    for s, y in sides:
        part(f"{s}_P02_hip_yaw_bracket", (0, 0, -42), C_NEW_PRIMARY)
        arrow((30, y, floor - 46), (30, y, floor - 8), 2.4)
    shot("cage_join", 36, -14)
    parts(core)
    parts(cages[:2])
    for s, y in sides:
        for a, b in SQUARE:
            drive((a, y + b, floor - 6), (0, 0, -1), 3, 6, 22, 0.8)
    shot("cage_screws", 36, -34)

    parts(core)
    part("l_P02_hip_yaw_bracket")
    part("l_roll_servo", (0, 60, 0), C_SERVO)
    arrow((24, hip + 58, roll - 4), (24, hip + 24, roll - 4), 2)
    shot("roll_servo", 40, 10, (0, hip + 24, roll + 6), 190)
    parts(core)
    parts(["l_P02_hip_yaw_bracket", "l_roll_servo"])
    lo2, hi2 = ((c - origin) * 1000 for c in _mesh_bounds(z["l_P02_hip_yaw_bracket"]))
    for sign, grid, az in (
        (1, servo["mount_grid_top"], 28),
        (-1, servo["mount_grid_bottom"], 152),
    ):
        if sign == -1:
            parts(core)
            parts(["l_P02_hip_yaw_bracket", "l_roll_servo"])
        face = hi2.x if sign == 1 else lo2.x
        y = hip - near - grid[0]
        for dv in (-1, 1):
            drive((face, y, roll + dv * grid[1] / 2), (sign, 0, 0), 2, 6, 10, 0.6)
        shot(
            "roll_screws_front" if sign == 1 else "roll_screws_back",
            az,
            -6,
            (face, hip - 14, roll),
            110,
        )
    part("P01_pelvis_base")
    parts(["l_yaw_servo", "l_P01c_yaw_servo_cap"])
    px, span, _ = pelvis["cable_pass"]
    x = px + span / 2
    wire(
        [
            (x - 14, hip, floor - 44),
            (x, hip, floor - 26),
            (x, hip, floor - 6),
            (x, hip, floor + 15),
            (x, hip, floor + 34),
        ],
        1,
    )
    box((x, hip, floor + 37), (6, 8, 4), "#FAFAF9")
    arrow((x + 12, hip, floor + 6), (x + 12, hip, floor + 34), 1.4)
    shot("cable_pass", 40, 36, (x - 12, hip, floor + 8), 130)

    limbs = [
        k
        for k in z
        if k[:6] in {f"{s}_{p}" for s in "lr" for p in ("P03_", "P04_", "P05_", "P06_")}
        or k.endswith(("pitch_servo", "knee_servo", "ankle_servo"))
        or "_P15_" in k
    ]
    parts(core + cages)
    for key in limbs:
        part(key, (0, 0, -52), C_NEW_PRIMARY if "P03" in key else None)
    for _, y in sides:
        arrow((38, y, roll - 58), (38, y, roll - 18), 2.8)
    shot("legs_join", 34, 10, (0, 0, roll - 30), 330)
    hung = [
        *core,
        "l_P02_hip_yaw_bracket",
        "l_roll_servo",
        "l_P03_hip_roll_bracket",
        "l_pitch_servo",
        "l_P04_thigh",
    ]
    lo3, hi3 = ((c - origin) * 1000 for c in _mesh_bounds(z["l_P03_hip_roll_bracket"]))
    parts(hung)
    for a, b in SQUARE:
        drive((hi3.x, hip + a, roll + b), (1, 0, 0), 3, 6, 12, 0.6)
    shot("legs_screws", 38, 14, (hi3.x + 6, hip, roll), 105)
    parts(hung)
    bearing((lo3.x - 14, hip, roll), (-1, 0, 0))
    arrow((lo3.x - 10, hip, roll), (lo3.x + 8, hip, roll), 1.3)
    shot("legs_bearing", 142, 14, (lo3.x + 4, hip, roll), 105)

    # Torso, origin on the pelvis plate
    origin = deck
    part("P07_stack_carrier")
    for x in (-27, 23):
        for y in (-40, 40):
            insert((x, y, 52), (0, 0, 1))
    shot("carrier_inserts", 145, 50)
    leg_y = ears["bridge_leg_y"]
    part("P07b_ear_bridge")
    for sign in (-1, 1):
        insert((-4, sign * leg_y, 52), (0, 0, -1))
    shot("bridge_inserts", 67, -33)
    part("P14_tail")
    insert((-69.5, 0, 24), (1, 0, 0))
    shot("tail_insert", 43, 23)
    for key, x, az in (("P08a_shell_front", 48, 214), ("P08b_shell_rear", -48, 326)):
        part(key)
        for y in (-66, 66):
            insert((x, y, 8), (0, 0, -1))
        shot("inserts_" + key[:4], az, -38)
    part("P07_stack_carrier")
    part("P07b_ear_bridge", (0, 0, 26), C_NEW_PRIMARY)
    for sign in (-1, 1):
        arrow((8, sign * leg_y, 80), (8, sign * leg_y, 56), 1.8)
        drive((-4, sign * leg_y, 46), (0, 0, -1), 3, 6, 10, 0.9)
    shot("bridge_join", 149, 12)

    upper = ["P07_stack_carrier", "P07b_ear_bridge"]
    bay_edge, slot_w = pelvis["battery_bay"][1] / 2, pelvis["strap_slot"][2]
    slot_x, strap_w = -pelvis["strap_slot"][0], pelvis["strap_slot"][1] - 2
    slot_y = bay_edge + pelvis["strap_slot"][3] + slot_w / 2
    parts(core)
    under = -pelvis["thickness"] - 1
    low = under - 62
    box((slot_x, 0, low), (strap_w, 2 * slot_y + 2, 1.6), C_NEW_PRIMARY)
    for sign in (-1, 1):
        box((slot_x, sign * slot_y, low + 17), (strap_w, 1.6, 34), C_NEW_PRIMARY)
        arrow(
            (slot_x, sign * slot_y, low + 36), (slot_x, sign * slot_y, under - 2), 1.8
        )
    shot("strap", 150, 16)
    parts(core)
    parts(upper, (0, 0, 46), C_NEW_PRIMARY)
    for y in (-76, 76):
        arrow((0, y * 1.2, 100), (0, y * 1.2, 62), 2.6)
    shot("carrier_join", 38, 20)
    parts(core + upper[:1])
    for x, y in pelvis["inserts"][4:]:
        drive((x, y, 56), (0, 0, 1), 3, 6, 14, 1.2)
    shot("carrier_screws", 160, 48)
    parts(core + upper)
    part("mainboard", (0, 0, 34))
    for y in (-34, 34):
        arrow((-46, y, 92), (-46, y, 62), 2.2)
    shot("board_join", 150, 34)
    board_z = (_mesh_bounds(z["mainboard"])[0].z - origin.z) * 1000
    parts(core + upper[:1])
    part("mainboard")
    for x in (-27, 23):
        for y in (-40, 40):
            drive((x, y, board_z + 5), (0, 0, 1), 3, 6, 16, 1.2)
    shot("board_screws", 150, 40)

    def devkit(p):
        # Module over the display end of the mainboard, where pin A.1 sits.
        turned(lambda place: bp.devkit(place, (0, 0, 0)), (p[0], p[1] + 1.6, p[2]), 180)

    parts(core + upper[:1])
    part("mainboard")
    devkit((-2, 0, board_z + 46))
    for y in (-52, 52):
        arrow((-2, y, board_z + 48), (-2, y, board_z + 16), 2.2)
    shot("devkit_join", 150, 30)
    part("mainboard")
    devkit((-2, 0, board_z + 40))
    for y in (-50, 50):
        arrow((-2, y, board_z + 42), (-2, y, board_z + 12), 1.8)
    shot("devkit_align", 150, 26)
    devkit((0, 0, 0))
    shot("thumb_E02", -26, 42)

    face = face_material()

    shell = cfg["shell"]
    lcd_z = shell["visor_z"]
    glass = shell["depth_x"] / 2 - shell["visor_lip"] - lcd["gap"]
    rest = glass - lcd["depth"]

    def screen(dx=0, z=lcd_z):
        bp.screen(mm, (glass + dx, 0, z), lcd, face)

    def ear_servo(y, lift=0):
        turned(
            lambda place: bp.micro_servo(
                place,
                (0, 0, 0),
                ears["servo"],
                ears["servo_ear_pitch"],
                ears["servo_screw_d"],
            ),
            (-4, y, 86 + lift),
            90,
        )

    corners = [
        (
            lcd["mount_offset_y"] + a * lcd["mount_grid"][0] / 2,
            lcd_z + b * lcd["mount_grid"][1] / 2,
        )
        for a in (-1, 1)
        for b in (-1, 1)
    ]

    def ribbon(path, axis=1):
        for i in range(8):
            points = [Vector(p) for p in path]
            for p in points:
                p[axis] += (i - 3.5) * 1.8
            add_cable(scene, [mm(p) for p in points], "#B8496F", 0.00082)

    plug_x = glass - 6.8
    screen()
    box((plug_x, -46, lcd_z), (4.8, 7, 17), "#FAFAF9")
    ribbon(
        [
            (plug_x, -49, lcd_z),
            (plug_x, -58, lcd_z),
            (plug_x - 10, -68, lcd_z + 4),
            (plug_x - 24, -70, lcd_z + 12),
        ],
        2,
    )
    arrow((plug_x, -41, lcd_z), (plug_x, -25, lcd_z), 1.4)
    shot("lcd_plug", 215, 22)
    parts(upper[:1])
    screen(24)
    for y in (-34, 34):
        arrow((rest + 22, y, lcd_z), (rest + 2, y, lcd_z), 1.4)
    shot("lcd_join", 40, 24)
    parts(upper[:1])
    screen()
    for y, h in corners:
        drive((rest - lcd["plate"], y, h), (-1, 0, 0), 2, 8, 9, 0.7)
    shot("lcd_screws", 150, 34, (rest - 8, 0, lcd_z), 100)
    parts(core + upper[:1])
    part("mainboard")
    screen()
    ribbon(
        [
            (plug_x, -24, lcd_z),
            (plug_x, -34, lcd_z),
            (rest - 8, -40, lcd_z + 6),
            (30, -44, board_z + 28),
            (12, -43, board_z + 26),
            (3.5, -40.8, board_z + 8),
        ],
        2,
    )
    shot("lcd_cable", 235, 34, (28, -22, 60), 130)

    parts(core + upper)
    part("mainboard")
    screen()
    for y in (ears["y_offset"], -ears["y_offset"]):
        ear_servo(y, 40)
        arrow((10, y, 124), (10, y, 96), 1.6)
    shot("ear_servo", 40, 24)

    def electronics():
        screen()
        devkit((-2, 0, board_z + 12))
        for y in (ears["y_offset"], -ears["y_offset"]):
            ear_servo(y)

    torso = [*core, *upper, "mainboard"]
    parts(torso + cages + limbs)
    electronics()
    shot("robot_open", 38, 14)

    # Shell
    skin = ["P08a_shell_front", "P08b_shell_rear"]
    arms = [f"{s}_{k}" for k in ("P12_arm", "P24_arm_pin") for s in "lr"]
    shell_y = cfg["shell"]["width_y"] / 2
    lo_ear, hi_ear = ((c - origin) * 1000 for c in _mesh_bounds(z["l_P10_ear"]))
    middle = (lo_ear + hi_ear) / 2
    part("l_P10_ear")
    part("l_P10i_ear_inner", (34, 0, 0))
    arrow((hi_ear.x + 28, *middle.yz), (hi_ear.x + 4, *middle.yz), 1.6)
    shot("ear_inlay", 52, 14)
    pivot = Vector((6, shell_y, cfg["arms"]["z_mount"]))
    center = pivot + origin * 1000
    for side in skin:
        z[side + "_cut"] = trimmed(
            z[side],
            lambda c: (
                c.y > center.y - 12
                and max(abs(c.x - center.x), abs(c.z - center.z)) < 19
            ),
            [
                (center + sign * 19 * axis, axis)
                for axis in (Vector((1, 0, 0)), Vector((0, 0, 1)))
                for sign in (-1, 1)
            ],
        )
    part("P08a_shell_front_cut", color=C_PLA)
    part("l_P12_arm", (0, 34, 0), C_NEW_PRIMARY)
    part("l_P24_arm_pin", (0, 66, 0), C_NEW_ACCENT)
    arrow(pivot + Vector((0, 56, 0)), pivot + Vector((0, 47, 0)), 0.9)
    arrow(pivot + Vector((0, 20, 0)), pivot + Vector((0, 3, 0)), 0.9)
    shot("arm", 28, 20, margin=1.04)
    parts(torso)
    electronics()
    part("P08a_shell_front", (62, 0, 0), C_NEW_PRIMARY)
    parts(arms, (62, 0, 0))
    arrow((186, 0, 78), (138, 0, 78), 3)
    shot("shell_front", 48, 20)
    parts(["P08a_shell_front", *arms, *torso])
    electronics()
    part("P08b_shell_rear", (-62, 0, 0), C_NEW_PRIMARY)
    arrow((-186, 0, 78), (-138, 0, 78), 3)
    shot("shell_rear", 132, 20)
    parts(["P08a_shell_front", "P08b_shell_rear", *core])
    for x in (-48, 48):
        for y in (-66, 66):
            drive((x, y, -pelvis["thickness"] - 2), (0, 0, -1), 3, 6, 16, 1.5)
    shot("shell_screws", 38, -34)
    dowel = shell["dowel"]
    crown = 44 - dowel["inset"]
    corner_y = shell["width_y"] / 2 - 44 + crown * math.cos(math.pi / 4)
    corner_z = 70 + crown * math.cos(math.pi / 4)
    side_y = shell["width_y"] / 2 - dowel["inset"]
    part("P08a_shell_front")
    for y, h in (
        (0, shell["height"] - 6 - dowel["inset"]),
        (corner_y, corner_z),
        (-corner_y, corner_z),
        (side_y, dowel["side_z"]),
        (-side_y, dowel["side_z"]),
    ):
        add_marker_cyl(
            scene,
            mm((-22, y, h)),
            (1, 0, 0),
            0.0018,
            0.009,
            C_NEW_PRIMARY,
        )
        arrow((-16, y, h), (-1, y, h), 1.2)
    shot("dowels", 152, 16)
    part("P08c_rear_hatch")
    part("P14_tail", (-26, 0, 0), C_NEW_PRIMARY)
    drive((-60, 0, 24), (1, 0, 0), 3, 6, 12, 0.9)
    shot("tail_join", 40, 20)

    def moved(draw, move):
        before = set(scene.collection.objects)
        draw()
        bpy.context.view_layer.update()
        for obj in set(scene.collection.objects) - before:
            obj.matrix_world = move @ obj.matrix_world

    def nose_down():
        bp.battery(mm, (0, 0, 0))

    parts(["P01_pelvis_base", "P07_stack_carrier"])
    pivot = mm((-88, 0, 34))
    moved(
        nose_down,
        Matrix.Translation(pivot)
        @ Matrix.Rotation(math.radians(20), 4, "Y")
        @ Matrix.Rotation(math.pi, 4, "Z"),
    )
    arrow((-112, 0, 66), (-72, 0, 51), 2.4)
    shot("battery_in", 97, 14)

    hinge = mm(
        (-shell["depth_x"] / 2, 0, CFG["tail"]["z_mount"] - shell["hatch_rear"][1] / 2)
    )
    for key in ("P08b_shell_rear", "P08c_rear_hatch", "P14_tail"):
        z[key + "_cut"] = trimmed(
            z[key], lambda c: c.y < 0.01, [(Vector((0, 0, 0)), Vector((0, 1, 0)))]
        )
    for name, degrees, start_at, end_at in (
        ("hatch_hook", -26, (-104, 0, -10), (-78, 0, 1)),
        ("hatch_click", -9, (-112, 0, 56), (-86, 0, 47)),
    ):
        part("P08b_shell_rear_cut", color=C_PLA)

        def closing():
            part("P08c_rear_hatch_cut", color=C_NEW_PRIMARY)
            part("P14_tail_cut", (-0.2, 0, 0), C_NEW_PRIMARY)

        moved(
            closing,
            Matrix.Translation(hinge)
            @ Matrix.Rotation(math.radians(degrees), 4, "Y")
            @ Matrix.Translation(-hinge),
        )
        arrow(start_at, end_at, 1.8)
        shot(name, 112, 10, (-78, 0, 24), 118)

    # Finished robot in the neutral pose
    origin = Vector((0, 0, 0))
    for key in n:
        if not key.startswith("obs_") and key not in {
            "battery",
            "face_board",
            "l_ear_servo",
            "r_ear_servo",
        }:
            part(key, cache=n)
    lower, upper_z = (c.z * 1000 for c in _mesh_bounds(n["face_board"]))
    screen(z=(lower + upper_z) / 2)
    shot("robot", 32, 14, margin=1.06)

    # Thumbnails
    origin = Vector((0, 0, 0))
    for code, key in PART_MESHES.items():
        part(key)
        shot("thumb_" + code, 35, 25, margin=1.2)
    origin = leg
    motor()
    shot("thumb_E01", 63, 18)
    part("l_P05_shin")
    motor()
    routed()
    shot("thumb_A12", -58, 14)
    lower_leg()
    upper_leg()
    hip_unit()
    shot("thumb_A10", 38, 14)
    origin = deck
    screen()
    shot("thumb_E03", 28, 14)
    bearing((0, 0, 0))
    shot("thumb_H01", -48, 20)
    for code, diameter, length in (
        ("H02", 2, 8),
        ("H14", 3, 6),
        ("H15", 2, 6),
    ):
        bolt((0, length / 2, 0), (0, 1, 0), diameter, length)
        shot("thumb_" + code, 28, 18, (0, 0.6, 0), 26)
    horn((0, 0, 0), (0, -0.5, 1))
    shot("thumb_H10", -70, 30)
    for i, color in enumerate(("#D9A441", "#B9852B", "#D9A441")):
        ring((0, 0, 1.9 * (i - 1)), (0, 0, 1), 1.5, 2.3 - 0.25 * (i % 2), 1.9, color)
    shot("thumb_H13", -70, 38, (0, 0, 0), 14)
    wire([(-19, 0, 0), (-19, 0, 24), (-7, 0, 31), (10, 0, 30), (19, 0, 22), (19, 0, 0)])
    for x in (-19, 19):
        plug((x, 0, 0))
    shot("thumb_W01", -72, 22)
    ribbon([(-23, 0, 0), (-15, 0, 0), (-8, 0, 8), (9, 0, 8), (15, 0, 0), (23, 0, 0)])
    for x in (-24, 24):
        box((x, 0, 0), (6, 17, 5), "#FAFAF9")
    shot("thumb_W05", -122, 34)
    bp.micro_servo(
        mm,
        (0, 0, 0),
        ears["servo"],
        ears["servo_ear_pitch"],
        ears["servo_screw_d"],
    )
    shot("thumb_E04", -66, 30)
    bp.battery(mm, (0, 0, 0))
    shot("thumb_E05", 40, 28)
    for code in ("P11a_bench_clamp", "P11b_bench_leg_mount"):
        bpy.ops.wm.stl_import(filepath=str(ROOT / "track-a-cad/out" / f"{code}.stl"))
        obj = bpy.context.object
        obj.scale = (0.001,) * 3
        obj.color = hex_rgba(C_PETG)
        shot("thumb_" + code.split("_")[0], 37, 26)


def face_material():
    """The face the firmware draws, from the sheet its host test writes."""
    sheet = ROOT / "track-c-hw-fw/fw-app/build/faces.ppm"
    return bp.glowing(bp.face_image(sheet, 0, 0)) if sheet.exists() else None


PART_MESHES = {
    "P01": "P01_pelvis_base",
    "P01c": "l_P01c_yaw_servo_cap",
    "P02": "l_P02_hip_yaw_bracket",
    "P03": "l_P03_hip_roll_bracket",
    "P04": "l_P04_thigh",
    "P05": "l_P05_shin",
    "P06": "l_P06_foot",
    "P07": "P07_stack_carrier",
    "P07b": "P07b_ear_bridge",
    "P08a": "P08a_shell_front",
    "P08b": "P08b_shell_rear",
    "P08c": "P08c_rear_hatch",
    "P10": "l_P10_ear",
    "P10i": "l_P10i_ear_inner",
    "P12": "l_P12_arm",
    "P14": "P14_tail",
    "P24": "l_P24_arm_pin",
    "P15": "l_P15_shin_cover",
    "A40": "mainboard",
}


def option(name: str, default: str) -> str:
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main() -> None:
    if "--frames" not in sys.argv:
        render_tht()
        if "--tht-only" in sys.argv:
            return
    meshes = Path(option("--meshes", "/tmp/bunny_manual_meshes"))
    scene = setup_scene()
    z = load_all_meshes(meshes / "zero")
    n = load_all_meshes(meshes / "neutral")
    if not z or not n:
        sys.exit(f"ERROR: no manual meshes under {meshes}, see the module docstring")
    board = meshes / "mainboard.glb"
    if board.exists():
        for cache in (z, n):
            aligned = _aligned_board_mesh(board, cache["mainboard"])
            if aligned is not None:
                cache["mainboard"] = aligned
    else:
        print(f"WARN {board} missing, keeping the placeholder slab")
    for cache in (z, n):
        seat_inlays(cache)
    only = option("--frames", "all")
    index, count = map(int, option("--shard", "0/1").split("/"))
    names = set() if only == "all" else set(only.split(","))
    render_frames(scene, z, n, names, (index, count))


if __name__ == "__main__":
    main()
