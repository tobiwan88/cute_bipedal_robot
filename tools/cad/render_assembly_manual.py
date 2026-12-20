#!/usr/bin/env python3
"""Render the assembly step illustrations and part thumbnails for docs/assembly-manual via Blender 5.x.

Prerequisite (per-geom world STLs in zero + neutral pose):
    .venv/bin/python tools/cad/assembly_view.py --no-checks --no-png --no-glb \\
        --manual-meshes /tmp/bunny_manual_meshes

Optional, real mainboard instead of the placeholder slab (KiCad 10):
    kicad-cli pcb export glb -f -o /tmp/bunny_manual_meshes/mainboard.glb \\
        track-c-hw-fw/mainboard/kicad/bunny_mainboard.kicad_pcb

Usage (append -- --tht-only to render only Part 1, requiring KiCad but no STLs):
    blender --background --python tools/cad/render_assembly_manual.py
"""

from __future__ import annotations

import math
import sys
from importlib import import_module
from pathlib import Path

bpy = import_module("bpy")
Vector = import_module("mathutils").Vector
Matrix = import_module("mathutils").Matrix

ROOT = Path(__file__).resolve().parents[2]
MESH_ZERO = Path("/tmp/bunny_manual_meshes/zero")
MESH_NEUT = Path("/tmp/bunny_manual_meshes/neutral")
OUT_IMG = ROOT / "docs" / "assembly-manual" / "img"
OUT_IMG.mkdir(parents=True, exist_ok=True)

C_BG = "#F7F6F2"
C_INK = "#22182C"
C_PETG = "#D5D2CA"
C_PLA = "#F2EEE5"
C_PINK = "#F7B4C2"
C_SERVO = "#342A40"
C_PCB = "#1D7A4C"
C_BATT = "#DFB938"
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
    if "servo" in name:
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
    world.color = hex_rgba(C_BG)[:3]
    return scene


def load_all_meshes(mesh_dir: Path) -> dict[str, bpy.types.Mesh]:
    cache: dict[str, bpy.types.Mesh] = {}
    for stl in sorted(mesh_dir.glob("*.stl")):
        bpy.ops.wm.stl_import(filepath=str(stl))
        obj = bpy.context.active_object
        mesh = obj.data
        mesh.name = f"m_{mesh_dir.name}_{stl.stem}"
        mesh.use_fake_user = True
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
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(vertices=36, radius=radius, depth=depth)
    obj = bpy.context.active_object
    obj.location = Vector(pos)
    obj.rotation_euler = Vector(axis).normalized().to_track_quat("Z", "Y").to_euler()
    obj.color = hex_rgba(color_hex)
    return obj


def frame_and_render(
    scene: bpy.types.Scene,
    out_path: Path,
    az_deg: float = 36.0,
    el_deg: float = 24.0,
    margin: float = 1.18,
) -> None:
    bpy.context.view_layer.update()
    targets = [o for o in scene.collection.objects if o.type in ("MESH", "CURVE")]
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
    cam_data.ortho_scale = ortho_scale
    cam_data.clip_start = 0.001
    cam_data.clip_end = 20.0
    cam_obj = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    cam_obj.location = center + cam_dir * 2.0
    cam_obj.rotation_euler = rot_q.to_euler()

    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def render_step(
    scene: bpy.types.Scene,
    cache: dict[str, bpy.types.Mesh],
    filename: str,
    base_parts: list[str],
    new_parts: list[tuple[str, str, tuple[float, float, float]]],
    arrows: list[
        tuple[tuple[float, float, float], tuple[float, float, float], str, float]
    ]
    | None = None,
    markers: list[
        tuple[tuple[float, float, float], tuple[float, float, float], float, float, str]
    ]
    | None = None,
    cables: list[tuple[list[tuple[float, float, float]], str, float]] | None = None,
    az: float = 36.0,
    el: float = 24.0,
    margin: float = 1.18,
) -> None:
    clear_scene_objects(scene)
    for p in base_parts:
        if p in cache:
            add_mesh_obj(scene, cache[p], p, default_color(p))
    for p, col, off in new_parts:
        if p in cache:
            add_mesh_obj(scene, cache[p], f"new_{p}", col, off)
    for p0, p1, col, rad in arrows or []:
        add_arrow(scene, p0, p1, col, rad)
    for pos, axis, rad, dep, col in markers or []:
        add_marker_cyl(scene, pos, axis, rad, dep, col)
    for pts, col, rad in cables or []:
        add_cable(scene, pts, col, rad)
    frame_and_render(scene, OUT_IMG / filename, az_deg=az, el_deg=el, margin=margin)
    print(f"OK {filename}")


BOARD_GLB = Path("/tmp/bunny_manual_meshes/mainboard.glb")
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


def _aligned_board_mesh(placeholder: bpy.types.Mesh) -> bpy.types.Mesh | None:
    """Import the KiCad GLB board, bbox-align it onto the placeholder slab
    (60x90 mm footprint, per-pose centre) and return one joined mesh."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(BOARD_GLB))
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


def main() -> None:
    render_tht()
    if "--tht-only" in sys.argv:
        return
    scene = setup_scene(1280, 800)
    z = load_all_meshes(MESH_ZERO)
    n = load_all_meshes(MESH_NEUT)
    if not z or not n:
        print(
            f"ERROR: no manual meshes found under {MESH_ZERO} and {MESH_NEUT}.\n"
            "Generate them first (also builds P04/P05 STLs if missing):\n"
            "  .venv/bin/python .agents/skills/solidcraft-cad/scripts/sc_build.py P04 P05\n"
            "  .venv/bin/python tools/cad/assembly_view.py --no-checks --no-png --no-glb"
            " --manual-meshes /tmp/bunny_manual_meshes"
        )
        sys.exit(1)

    # Real KiCad board instead of the placeholder slab, when the GLB exists.
    if BOARD_GLB.exists():
        for cache_name, cache in (("zero", z), ("neutral", n)):
            aligned = _aligned_board_mesh(cache["mainboard"])
            if aligned is not None:
                cache["mainboard"] = aligned
                print(f"OK mainboard ({cache_name}) replaced by KiCad GLB board")
    else:
        print(
            f"WARN {BOARD_GLB} missing: keeping placeholder mainboard slab"
            " (export it via kicad-cli, see module docstring)"
        )

    # HERO RENDER (neutral pose, full robot; obs_* are keep-out volumes, not parts)
    render_step(
        scene,
        n,
        "hero_bunny.png",
        [k for k in n if not k.startswith("obs_")],
        [],
        az=32,
        el=16,
        margin=1.14,
    )

    # ------------------------------------------------------------------
    # STEP 02: P01_pelvis_base — clean staggered arrows, zero overlap!
    # ------------------------------------------------------------------
    clear_scene_objects(scene)
    add_mesh_obj(scene, z["P01_pelvis_base"], "P01", C_PETG, (0, 0, -0.2625))
    # 4x Central P07 Carrier bosses (Marigold, z_boss_top = 0.012)
    for x, y in ((-0.028, 0.030), (0.028, 0.030), (-0.028, -0.030), (0.028, -0.030)):
        add_marker_cyl(scene, (x, y, 0.017), (0, 0, 1), 0.0025, 0.005, C_NEW_PRIMARY)
        add_arrow(scene, (x, y, 0.033), (x, y, 0.021), C_NEW_PRIMARY, 0.0013)
    # 4x High Yaw-Cap boss columns (Cobalt, z_col_top = 0.0362)
    for x, y in ((-0.040, 0.054), (0.014, 0.060), (-0.040, -0.054), (0.014, -0.060)):
        add_marker_cyl(scene, (x, y, 0.042), (0, 0, 1), 0.0025, 0.005, C_ARROW)
        add_arrow(scene, (x, y, 0.058), (x, y, 0.046), C_ARROW, 0.0013)
    # 4x Outer Shell bosses (+-48, +-66) (Coral, z_boss_top = 0.012)
    for x, y in ((-0.048, 0.066), (0.048, 0.066), (-0.048, -0.066), (0.048, -0.066)):
        add_marker_cyl(scene, (x, y, 0.017), (0, 0, 1), 0.0025, 0.005, C_NEW_ACCENT)
        add_arrow(scene, (x, y, 0.032), (x, y, 0.021), C_NEW_ACCENT, 0.0012)
    frame_and_render(scene, OUT_IMG / "step_02.png", az_deg=26, el_deg=42, margin=1.15)
    print("OK step_02.png")

    # ------------------------------------------------------------------
    # STEP 08: P15 Leg Covers — cable routed cleanly along -Y cheek (NOT bearing bore!)
    # ------------------------------------------------------------------
    clear_scene_objects(scene)
    add_mesh_obj(scene, z["l_P05_shin"], "s8_p05", C_PETG, (0, -0.045, 0))
    add_mesh_obj(scene, z["l_ankle_servo"], "s8_ank", C_SERVO, (0, -0.045, 0))
    add_mesh_obj(scene, z["l_P06_foot"], "s8_foot", C_PLA, (0, -0.045, 0))
    add_mesh_obj(
        scene, z["l_P15_shin_cover"], "s8_c05", C_NEW_PRIMARY, (0, -0.045, 0.110)
    )
    add_arrow(scene, (0.0, 0.015, 0.165), (0.0, 0.015, 0.135), C_ARROW, 0.0020)
    # Cable runs along -Y cheek outside/aft of bearing bore (x = -0.015)
    add_cable(
        scene,
        [(-0.015, -0.007, 0.048), (-0.017, -0.009, 0.080), (-0.016, -0.006, 0.120)],
        C_CABLE,
        0.0018,
    )

    add_mesh_obj(scene, z["l_P04_thigh"], "s8_p04", C_PETG, (0, 0.045, -0.095))
    add_mesh_obj(scene, z["l_knee_servo"], "s8_kne", C_SERVO, (0, 0.045, -0.095))
    add_mesh_obj(
        scene, z["l_P15_thigh_cover"], "s8_c04", C_NEW_PRIMARY, (0, 0.045, 0.015)
    )
    add_arrow(scene, (0.0, 0.105, 0.165), (0.0, 0.105, 0.135), C_ARROW, 0.0020)
    add_cable(
        scene,
        [(-0.015, 0.083, 0.048), (-0.017, 0.081, 0.080), (-0.016, 0.084, 0.120)],
        C_CABLE,
        0.0018,
    )

    frame_and_render(scene, OUT_IMG / "step_08.png", az_deg=38, el_deg=20, margin=1.18)
    print("OK step_08.png")

    # ------------------------------------------------------------------
    # STEP 12: Leg Cable Routing Check (up through P03 Hip Pitch!)
    # ------------------------------------------------------------------
    leg_p03 = [
        "l_P03_hip_roll_bracket",
        "l_pitch_servo",
        "l_P04_thigh",
        "l_P15_thigh_cover",
        "l_knee_servo",
        "l_P05_shin",
        "l_P15_shin_cover",
        "l_ankle_servo",
        "l_P06_foot",
    ]
    render_step(
        scene,
        z,
        "step_12.png",
        base_parts=leg_p03,
        new_parts=[],
        cables=[
            (
                [
                    (-0.014, 0.036, 0.044),  # Ankle servo exit
                    (-0.015, 0.028, 0.075),  # Shin -Y cheek
                    (-0.020, 0.026, 0.115),  # Knee service loop
                    (-0.014, 0.036, 0.142),  # Knee servo port
                    (-0.015, 0.028, 0.178),  # Thigh -Y cheek
                    (-0.022, 0.028, 0.214),  # Hip pitch service loop
                    (-0.022, 0.040, 0.232),  # Pitch servo port
                    (-0.014, 0.038, 0.268),  # Free tail ready for Roll Servo (Step 16)
                ],
                C_CABLE,
                0.0026,
            ),
        ],
        arrows=[
            ((-0.014, 0.038, 0.270), (-0.014, 0.038, 0.296), C_NEW_ACCENT, 0.0020),
        ],
        az=-44,
        el=18,
        margin=1.18,
    )

    # ------------------------------------------------------------------
    # STEP 13: Pelvis P01 + 2x Hip Yaw Servos (ID 1 & 6)
    # ------------------------------------------------------------------
    render_step(
        scene,
        z,
        "step_13.png",
        base_parts=["P01_pelvis_base"],
        new_parts=[
            ("l_yaw_servo", C_NEW_PRIMARY, (0, 0, 0.038)),
            ("r_yaw_servo", C_NEW_PRIMARY, (0, 0, 0.038)),
        ],
        arrows=[
            ((-0.012, 0.060, 0.340), (-0.012, 0.060, 0.304), C_ARROW, 0.0020),
            ((-0.012, -0.060, 0.340), (-0.012, -0.060, 0.304), C_ARROW, 0.0020),
        ],
        az=38,
        el=28,
        margin=1.20,
    )

    # ------------------------------------------------------------------
    # STEP 14: Pelvis + 2x P01c Yaw Servo Compression Caps
    # ------------------------------------------------------------------
    render_step(
        scene,
        z,
        "step_14.png",
        base_parts=["P01_pelvis_base", "l_yaw_servo", "r_yaw_servo"],
        new_parts=[
            ("l_P01c_yaw_servo_cap", C_NEW_PRIMARY, (0, 0, 0.034)),
            ("r_P01c_yaw_servo_cap", C_NEW_PRIMARY, (0, 0, 0.034)),
        ],
        arrows=[
            ((-0.012, 0.060, 0.338), (-0.012, 0.060, 0.306), C_ARROW, 0.0020),
            ((-0.012, -0.060, 0.338), (-0.012, -0.060, 0.306), C_ARROW, 0.0020),
        ],
        az=38,
        el=28,
        margin=1.20,
    )

    # ------------------------------------------------------------------
    # STEP 15: Bolt EMPTY P02 Brackets to P01 Yaw Horns FIRST (Full bolt access!)
    # ------------------------------------------------------------------
    pelvis_core = [
        "P01_pelvis_base",
        "l_yaw_servo",
        "r_yaw_servo",
        "l_P01c_yaw_servo_cap",
        "r_P01c_yaw_servo_cap",
    ]
    render_step(
        scene,
        z,
        "step_15.png",
        base_parts=pelvis_core,
        new_parts=[
            ("l_P02_hip_yaw_bracket", C_NEW_PRIMARY, (0, 0, -0.032)),
            ("r_P02_hip_yaw_bracket", C_NEW_PRIMARY, (0, 0, -0.032)),
        ],
        arrows=[
            ((0.0, 0.060, 0.224), (0.0, 0.060, 0.256), C_ARROW, 0.0022),
            ((0.0, -0.060, 0.224), (0.0, -0.060, 0.256), C_ARROW, 0.0022),
        ],
        az=36,
        el=20,
        margin=1.18,
    )

    # ------------------------------------------------------------------
    # STEP 16: Marriage — Roll Servos into P02 + Both Legs (P03..P06) + Cable Pass!
    # ------------------------------------------------------------------
    right_leg_p03 = [p.replace("l_", "r_", 1) for p in leg_p03]
    render_step(
        scene,
        z,
        "step_16.png",
        base_parts=pelvis_core + ["l_P02_hip_yaw_bracket", "r_P02_hip_yaw_bracket"],
        new_parts=[
            ("l_roll_servo", C_NEW_PRIMARY, (0, 0, -0.022)),
            ("r_roll_servo", C_NEW_PRIMARY, (0, 0, -0.022)),
            *[
                (p, C_NEW_PRIMARY if "P03" in p else default_color(p), (0, 0, -0.044))
                for p in leg_p03 + right_leg_p03
            ],
        ],
        arrows=[
            ((0.0, 0.060, 0.205), (0.0, 0.060, 0.236), C_ARROW, 0.0026),
            ((0.0, -0.060, 0.205), (0.0, -0.060, 0.236), C_ARROW, 0.0026),
        ],
        cables=[
            # Left (sky blue) and Right (emerald) bus leads passing UP through P01 cable_pass at (x=0.030, y=+-0.056)
            (
                [(0.022, 0.052, 0.228), (0.030, 0.056, 0.265), (0.030, 0.056, 0.312)],
                C_CABLE,
                0.0026,
            ),
            (
                [
                    (0.022, -0.052, 0.228),
                    (0.030, -0.056, 0.265),
                    (0.030, -0.056, 0.312),
                ],
                C_NEW_SECOND,
                0.0026,
            ),
        ],
        az=34,
        el=18,
        margin=1.15,
    )

    # ------------------------------------------------------------------
    # STEP 19: Display -> P07 Front Frame + PH2.0 Cable OVER top edge (NOT through window!) + Visible Blue Arrow!
    # ------------------------------------------------------------------
    render_step(
        scene,
        z,
        "step_19.png",
        base_parts=pelvis_core + ["P07_stack_carrier", "mainboard"],
        new_parts=[
            ("face_board", C_NEW_PRIMARY, (0.042, 0, 0)),
        ],
        arrows=[
            ((0.125, 0.0, 0.328), (0.100, 0.0, 0.328), C_ARROW, 0.0024),
        ],
        cables=[
            # Coral PH2.0 cable arcing cleanly OVER the top edge of P07 front frame to mainboard!
            (
                [
                    (0.095, 0.014, 0.344),
                    (0.068, 0.016, 0.358),
                    (0.042, 0.018, 0.352),
                    (0.024, 0.018, 0.324),
                ],
                C_PWR_CABLE,
                0.0022,
            ),
        ],
        az=40,
        el=24,
        margin=1.20,
    )

    # ------------------------------------------------------------------
    # STEP 24: Clamshell P08a + P08b + Ears — VISIBLE blue closure arrows outside shell!
    # ------------------------------------------------------------------
    render_step(
        scene,
        z,
        "step_24.png",
        base_parts=pelvis_core
        + [
            "P07_stack_carrier",
            "mainboard",
            "face_board",
            "P07b_ear_bridge",
            "l_ear_servo",
            "r_ear_servo",
        ],
        new_parts=[
            ("P08a_shell_front", C_NEW_PRIMARY, (0.048, 0, 0)),
            ("P08b_shell_rear", C_PLA, (-0.048, 0, 0)),
            ("l_P10_ear", C_PLA, (0, 0, 0.038)),
            ("r_P10_ear", C_PLA, (0, 0, 0.038)),
            ("l_P10i_ear_inner", C_PINK, (0, 0, 0.038)),
            ("r_P10i_ear_inner", C_PINK, (0, 0, 0.038)),
        ],
        arrows=[
            # Clearly visible OUTSIDE front & rear shell halves!
            ((0.145, 0.0, 0.318), (0.118, 0.0, 0.318), C_ARROW, 0.0026),
            ((-0.145, 0.0, 0.318), (-0.118, 0.0, 0.318), C_ARROW, 0.0026),
            ((-0.012, 0.036, 0.416), (-0.012, 0.036, 0.382), C_NEW_SECOND, 0.0022),
            ((-0.012, -0.036, 0.416), (-0.012, -0.036, 0.382), C_NEW_SECOND, 0.0022),
        ],
        az=44,
        el=20,
        margin=1.16,
    )

    # ------------------------------------------------------------------
    # REMAINING STEPS: assembled sub-state in zero-pose world coordinates
    # (new part of the step highlighted marigold, context in default colors)
    # ------------------------------------------------------------------
    torso_core = pelvis_core + [
        "P07_stack_carrier",
        "mainboard",
        "face_board",
        "P07b_ear_bridge",
        "l_ear_servo",
        "r_ear_servo",
    ]
    leg_lower = [
        "l_P15_shin_cover",
        "l_ankle_servo",
        "l_P06_foot",
    ]
    leg_upper = ["l_P04_thigh", "l_knee_servo", "l_P15_thigh_cover"]

    # STEP 03: Heat-set inserts into P07 / P07b / P14
    render_step(
        scene,
        z,
        "step_03.png",
        base_parts=["P07_stack_carrier"],
        new_parts=[
            ("P07b_ear_bridge", C_NEW_PRIMARY, (0, 0, 0)),
            ("P14_tail", C_NEW_PRIMARY, (0, 0, 0)),
        ],
        az=38,
        el=28,
        margin=1.2,
    )
    # STEP 04: Foot P06 prep (bearing seat + EPDM sole pocket)
    render_step(
        scene,
        z,
        "step_04.png",
        base_parts=[],
        new_parts=[("l_P06_foot", C_NEW_PRIMARY, (0, 0, 0))],
        az=35,
        el=20,
        margin=1.25,
    )
    # STEP 05: Shin P05 + ankle servo
    render_step(
        scene,
        z,
        "step_05.png",
        base_parts=["l_ankle_servo"],
        new_parts=[("l_P05_shin", C_NEW_PRIMARY, (0, 0, 0))],
        az=38,
        el=20,
        margin=1.2,
    )
    # STEP 06: Foot P06 coupled to shin P05 (ankle joint)
    render_step(
        scene,
        z,
        "step_06.png",
        base_parts=["l_P05_shin", "l_ankle_servo"],
        new_parts=[("l_P06_foot", C_NEW_PRIMARY, (0, 0, 0))],
        az=38,
        el=20,
        margin=1.2,
    )
    # STEP 07: Thigh P04 + knee servo
    render_step(
        scene,
        z,
        "step_07.png",
        base_parts=["l_knee_servo"],
        new_parts=[("l_P04_thigh", C_NEW_PRIMARY, (0, 0, 0))],
        az=38,
        el=20,
        margin=1.2,
    )
    # STEP 09: Knee joint coupled (P05 -> P04)
    render_step(
        scene,
        z,
        "step_09.png",
        base_parts=leg_upper + leg_lower,
        new_parts=[("l_P05_shin", C_NEW_PRIMARY, (0, 0, 0))],
        az=38,
        el=20,
        margin=1.18,
    )
    # STEP 10: Hip-pitch saddle P03 + pitch servo
    render_step(
        scene,
        z,
        "step_10.png",
        base_parts=["l_pitch_servo"],
        new_parts=[("l_P03_hip_roll_bracket", C_NEW_PRIMARY, (0, 0, 0))],
        az=40,
        el=22,
        margin=1.25,
    )
    # STEP 11: Leg coupled to P03 saddle
    render_step(
        scene,
        z,
        "step_11.png",
        base_parts=leg_upper + leg_lower + ["l_P05_shin"],
        new_parts=[
            ("l_P03_hip_roll_bracket", C_NEW_PRIMARY, (0, 0, 0)),
            ("l_pitch_servo", C_NEW_PRIMARY, (0, 0, 0)),
        ],
        az=38,
        el=20,
        margin=1.18,
    )
    # STEP 17: Stack carrier P07 onto pelvis P01
    render_step(
        scene,
        z,
        "step_17.png",
        base_parts=pelvis_core,
        new_parts=[("P07_stack_carrier", C_NEW_PRIMARY, (0, 0, 0))],
        az=38,
        el=28,
        margin=1.2,
    )
    # STEP 18: Mainboard onto P07 (THT parts soldered in Part 1, steps 1.3–1.7)
    render_step(
        scene,
        z,
        "step_18.png",
        base_parts=pelvis_core + ["P07_stack_carrier"],
        new_parts=[("mainboard", C_NEW_PRIMARY, (0, 0, 0))],
        az=40,
        el=26,
        margin=1.2,
    )
    # STEP 20: Ear bridge P07b + ear servos
    render_step(
        scene,
        z,
        "step_20.png",
        base_parts=pelvis_core + ["P07_stack_carrier", "mainboard", "face_board"],
        new_parts=[
            ("P07b_ear_bridge", C_NEW_PRIMARY, (0, 0, 0)),
            ("l_ear_servo", C_NEW_PRIMARY, (0, 0, 0)),
            ("r_ear_servo", C_NEW_PRIMARY, (0, 0, 0)),
        ],
        az=40,
        el=24,
        margin=1.2,
    )
    # STEP 22: Open-core bench test (full robot without shells, legs built)
    render_step(
        scene,
        z,
        "step_22.png",
        base_parts=pelvis_core
        + [
            "l_P02_hip_yaw_bracket",
            "r_P02_hip_yaw_bracket",
            "l_roll_servo",
            "r_roll_servo",
            "P07_stack_carrier",
            "mainboard",
            "face_board",
            "P07b_ear_bridge",
            "l_ear_servo",
            "r_ear_servo",
        ]
        + leg_p03
        + right_leg_p03,
        new_parts=[],
        az=38,
        el=18,
        margin=1.18,
    )
    # STEP 23: Two-tone ears P10 + P10i (inlays shown approaching from front)
    render_step(
        scene,
        z,
        "step_23.png",
        base_parts=[],
        new_parts=[
            ("l_P10_ear", C_PLA, (0, 0, 0)),
            ("r_P10_ear", C_PLA, (0, 0, 0)),
            ("l_P10i_ear_inner", C_PINK, (0.03, 0, 0)),
            ("r_P10i_ear_inner", C_PINK, (0.03, 0, 0)),
        ],
        az=38,
        el=22,
        margin=1.25,
    )
    # STEP 25: Passive paw arms P12 (shown slightly outboard)
    shell_core = torso_core + [
        "P08a_shell_front",
        "P08b_shell_rear",
        "l_P10_ear",
        "r_P10_ear",
        "l_P10i_ear_inner",
        "r_P10i_ear_inner",
    ]
    render_step(
        scene,
        z,
        "step_25.png",
        base_parts=shell_core,
        new_parts=[
            ("l_P12_arm", C_NEW_PRIMARY, (0, 0.015, 0)),
            ("r_P12_arm", C_NEW_PRIMARY, (0, -0.015, 0)),
        ],
        az=44,
        el=20,
        margin=1.18,
    )
    # STEP 26: Battery, rear hatch + tail (shown exploded rearward, rear view)
    render_step(
        scene,
        z,
        "step_26.png",
        base_parts=shell_core + ["l_P12_arm", "r_P12_arm"],
        new_parts=[
            ("battery", C_BATT, (-0.09, 0, 0)),
            ("P08c_rear_hatch", C_NEW_PRIMARY, (-0.09, 0, 0)),
            ("P14_tail", C_NEW_PRIMARY, (-0.09, 0, 0)),
        ],
        az=140,
        el=18,
        margin=1.2,
    )

    # ------------------------------------------------------------------
    # PART THUMBNAILS: one isolated render per manual part code
    # (BOM cards + step parts trays reference img/thumb_<CODE>.png).
    # Zero-pose world meshes, one representative instance per code.
    # ------------------------------------------------------------------
    thumbs = {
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
        "P15": "l_P15_shin_cover",
        "servo": "l_yaw_servo",
        "mainboard": "mainboard",
        "battery": "battery",
    }
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    for code, mesh_name in thumbs.items():
        if mesh_name not in z:
            print(f"WARN thumb_{code}: mesh {mesh_name} missing from zero cache")
            continue
        if code == "mainboard":
            # true KiCad board colours (materials ride along in the GLB)
            scene.display.shading.color_type = "MATERIAL"
        render_step(
            scene,
            z,
            f"thumb_{code}.png",
            [],
            [(mesh_name, default_color(mesh_name), (0, 0, 0))],
            az=35,
            el=25,
            margin=1.3,
        )
        if code == "mainboard":
            scene.display.shading.color_type = "OBJECT"

    print("ALL REVIEW-UPDATED RENDERS COMPLETE!")


if __name__ == "__main__":
    main()
