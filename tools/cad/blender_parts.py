"""Shared Blender materials and purchased-part models for the manual and the showcase.

Purchased parts are drawn from outline dimensions, they are no mechanical reference.
Dimensions in millimetres, `place` maps them to world metres.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from typing import Any

bpy = import_module("bpy")
Vector = import_module("mathutils").Vector

Place = Callable[..., Any]


def linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def rgba(color: str) -> tuple[float, float, float, float]:
    r, g, b = (int(color.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return linear(r), linear(g), linear(b), 1.0


METALS = {"#DCE7EC", "#A6B7C7", "#75889E", "#9DAEC1", "#C5CFD8", "#C9CED3", "#E5BB63"}
GLOSSY = {"#0B0D12", "#243848"}


def finish(mat, color: str) -> None:
    """Plastic by default, metal and glass by colour."""
    shader = mat.node_tree.nodes["Principled BSDF"].inputs
    mat.diffuse_color = shader["Base Color"].default_value = rgba(color)
    shader["Metallic"].default_value = 1.0 if color in METALS else 0.0
    shader["Roughness"].default_value = (
        0.32 if color in METALS else 0.12 if color in GLOSSY else 0.5
    )


def material(color: str):
    name = f"finish {color}"
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        finish(mat, color)
    return mat


def smooth(mesh, degrees: float = 32) -> None:
    """Round surfaces shade round, real edges stay sharp."""
    mesh.shade_smooth()
    mesh.set_sharp_from_angle(angle=math.radians(degrees))


def block(place: Place, center, size, color: str, radius=0.0, axis=None):
    """Box with rounded edges, only those along `axis` if given."""
    bpy.ops.mesh.primitive_cube_add(size=1)
    obj = bpy.context.object
    obj.data.transform(
        import_module("mathutils").Matrix.Diagonal((*(s / 1000 for s in size), 1))
    )
    obj.location = place(center)
    if radius:
        mod = obj.modifiers.new("round", "BEVEL")
        mod.width, mod.segments = radius / 1000, 5
        if axis is not None:
            mod.limit_method = "WEIGHT"
            weight = obj.data.attributes.new("bevel_weight_edge", "FLOAT", "EDGE")
            for edge in obj.data.edges:
                a, b = (obj.data.vertices[i].co for i in edge.vertices)
                along = abs((b - a).normalized()[axis]) > 0.9
                weight.data[edge.index].value = float(along)
        bpy.ops.object.modifier_apply(modifier="round")
    smooth(obj.data)
    obj.data.materials.append(material(color))
    return obj


def rod(place: Place, center, axis, radius, length, color: str, sides=48):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=sides, radius=radius / 1000, depth=length / 1000
    )
    obj = bpy.context.object
    obj.location = place(center)
    obj.rotation_euler = Vector(axis).to_track_quat("Z", "Y").to_euler()
    smooth(obj.data)
    obj.data.materials.append(material(color))
    return obj


def lead(place: Place, points, radius, color: str):
    curve = bpy.data.curves.new("lead", "CURVE")
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution = "3D", radius / 1000, 6
    line = curve.splines.new("NURBS")
    line.points.add(len(points) - 1)
    for target, p in zip(line.points, points, strict=True):
        target.co = (*place(p), 1)
    line.use_endpoint_u, line.order_u = True, min(4, len(points))
    obj = bpy.data.objects.new("lead", curve)
    bpy.context.scene.collection.objects.link(obj)
    curve.materials.append(material(color))
    return obj


def devkit(place: Place, center) -> None:
    """Module, two USB-C sockets, two buttons and 2 x 31 pins on a 38 x 84 board."""
    x, y, z = center

    def at(dx, dy, dz):
        return x + dx, y + dy, z + dz

    block(place, center, (38, 84, 1.6), "#1B2A33", 2, 2)
    block(place, at(0, 25.5, 1.2), (18, 31, 0.8), "#22313A", 0.4, 2)
    block(place, at(0, 21.5, 2.9), (15.6, 18.5, 2.6), "#C9CED3", 0.6)
    for i in range(5):
        block(place, at(-6 + 3 * i, 37, 1.75), (0.7, 5, 0.12), "#E5BB63")
    block(place, at(0, -9, 1.5), (7, 7, 1.4), "#15171B", 0.3)
    for dx in (-8.5, 8.5):
        block(place, at(dx, -39.5, 2.4), (9, 7.5, 3.2), "#C9CED3", 1.4, 1)
        block(place, at(dx, -43.2, 2.4), (6.6, 0.3, 1.2), "#0B0D12")
        block(place, at(dx, -27, 1.7), (4, 3.2, 1.8), "#C9CED3", 0.3)
        rod(place, at(dx, -27, 2.9), (0, 0, 1), 1, 0.8, "#15171B")
    for dx, dy in ((-9, -17), (-6, -19), (6, -17), (9, -20), (-10, -3), (10, 2)):
        block(place, at(dx, dy, 1.2), (1.6, 0.9, 0.7), "#A98B62", 0.1)
    for dx in (-16.51, 16.51):
        block(place, at(dx, 0, -2), (2.54, 31 * 2.54, 2.4), "#15171B", 0.2)
        for i in range(-15, 16):
            block(place, at(dx, 2.54 * i, -3), (0.65, 0.65, 11), "#E5BB63")


def screen(place: Place, glass, lcd: dict, face=None) -> None:
    """Waveshare 2inch module facing +X; glass = centre of the lit area, connector at -Y."""
    x, _, z = glass
    y = lcd["mount_offset_y"]
    w, h = lcd["size"]
    block(place, (x - 3.2, y, z), (1.6, w, h), "#1C4F8C", 2, 0)
    for a in (-1, 1):
        for b in (-1, 1):
            hole = Vector(
                (0, y + a * lcd["mount_grid"][0] / 2, z + b * lcd["mount_grid"][1] / 2)
            )
            rod(place, hole + Vector((x - 2, 0, 0)), (1, 0, 0), 1.7, 0.9, "#C9CED3")
            rod(place, hole + Vector((x - 7, 0, 0)), (1, 0, 0), 2, 6, "#E5BB63", 6)
            rod(place, hole + Vector((x - 9.95, 0, 0)), (1, 0, 0), 1, 0.15, "#0B0D12")
    block(place, (x - 1.25, y, z), (2.4, 47.83, 34.6), "#0B0D12", 0.6, 0)
    block(place, (x - 6.8, -18.8, z), (5.6, 8.5, 19.9), "#F1EEE6", 0.4)
    if face is not None:
        glass = panel(place, (x + 0.01, 0, z), *lcd["active"])
        glass.data.materials.append(face)


def panel(place: Place, center, width, height):
    """Upright rectangle facing +X with a 0..1 image mapping."""
    x, y, z = center
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    mesh = bpy.data.meshes.new("panel")
    mesh.from_pydata(
        [place((x, y + a * width / 2, z + b * height / 2)) for a, b in corners],
        [],
        [(0, 1, 2, 3)],
    )
    uv = mesh.uv_layers.new()
    for loop, (a, b) in zip(uv.data, corners, strict=True):
        loop.uv = ((a + 1) / 2, (b + 1) / 2)
    obj = bpy.data.objects.new("panel", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def face_image(sheet: Path, column: int, row: int, size=(320, 240)):
    """One expression from the PPM sheet written by the firmware face test."""
    raw = sheet.read_bytes()
    _, dims, _, pixels = raw.split(b"\n", 3)
    width = int(dims.split()[0])
    w, h = size
    image = bpy.data.images.new(f"face {column}{row}", w, h)
    values: list[float] = []
    for line in range(h - 1, -1, -1):
        start = ((row * h + line) * width + column * w) * 3
        for i in range(start, start + w * 3, 3):
            values += [*(c / 255 for c in pixels[i : i + 3]), 1.0]
    image.pixels = values
    image.pack()
    return image


def glowing(image, strength=1.0):
    mat = bpy.data.materials.new("screen")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = image
    shader = nodes["Principled BSDF"].inputs
    shader["Base Color"].default_value = (0, 0, 0, 1)
    shader["Roughness"].default_value = 0.15
    shader["Emission Strength"].default_value = strength
    links.new(texture.outputs["Color"], shader["Emission Color"])
    return mat


def battery(place: Place, center) -> None:
    """Shrink-wrapped 3S pack, 105 x 34 x 26, with main and balance leads."""
    x, y, z = center
    block(place, center, (105, 34, 26), "#2B2D42", 4)
    block(place, (x, y, z), (62, 34.3, 26.3), "#FFB703", 4)
    for dy, color in ((-5, "#C1121F"), (5, "#15171B")):
        lead(
            place,
            [(x + 51, y + dy, z), (x + 62, y + dy, z), (x + 68, y + dy * 0.6, z - 6)],
            1.7,
            color,
        )
    block(place, (x + 73, y, z - 7), (12, 16, 8), "#E9B824", 1.5)


def micro_servo(place: Place, center, size, pitch, hole_d, up=1) -> None:
    """Sub-micro servo, shaft towards +Z, wide side along X."""
    length, width, height = size
    x, y, z = center
    case = "#2A5CAA"
    block(place, center, (length, width, height * 0.72), case, 0.5)
    block(
        place, (x, y, z - height * 0.4), (length, width, height * 0.2), "#1E4684", 0.5
    )
    block(place, (x, y, z + height * 0.4), (length, width, height * 0.2), case, 0.5)
    ear_z = z + height * 0.24
    block(place, (x, y, ear_z), (pitch + 5, width, 1.2), case, 1.5, 2)
    for sign in (-1, 1):
        rod(
            place,
            (x + sign * pitch / 2, y, ear_z),
            (0, 0, 1),
            hole_d / 2,
            1.4,
            "#0B0D12",
        )
    top = z + height / 2
    rod(place, (x - length / 4, y, top + 0.6), (0, 0, 1), width * 0.42, 1.4, case)
    rod(place, (x - length / 4, y, top + 1.9), (0, 0, 1), 1.9, 2.4, "#F1EEE6", 21)
    for i, color in enumerate(("#8A4B2A", "#C1121F", "#E9862E")):
        dy = (i - 1) * 1.2
        lead(
            place,
            [
                (x + length / 2 - 1, y + dy, z - height * 0.4),
                (x + length / 2 + 4, y + dy, z - height * 0.4),
                (x + length / 2 + 8, y + dy, z - height * 0.3),
            ],
            0.55,
            color,
        )
