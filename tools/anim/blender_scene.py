"""Blender scene for the B.U.N.N.Y. preview animation. Run headless:

    blender -b -P tools/anim/blender_scene.py -- <motion.npz> <out_dir> [--still N] [--res 1280x720] [--samples 24]
                                                 [--save scene.blend]

Input: motion.npz from tools/anim/record_motion.py (compiled meshes + world pose per frame; Blender needs no CAD file).
Pipeline: tools/cad/assembly_view.py --no-png --no-glb, then record_motion.py, then this script, then encode:
    ffmpeg -framerate 30 -i <out_dir>/f_%04d.png -c:v libx264 -pix_fmt yuv420p -crf 20 bunny_preview.mp4
Output: PNG frames <out_dir>/f_0001.png ..., or one PNG with --still N.
Look: pastel shell, ASA-grey structure, dark servos, soft floor, key + fill light, camera orbiting the robot.
Colours are a first guess for rating the proportions and the motion; they are not a material decision (print material: ASA).
Needs Blender 4.2 or newer (tested 5.3). Standard library + numpy + bpy only.
"""

import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
if len(argv) < 2:
    sys.exit(
        "usage: blender -b -P blender_scene.py -- motion.npz out_dir [--still N] [--res WxH] [--samples S] [--save f.blend]"
    )
npz, out_dir = Path(argv[0]), Path(argv[1])


def opt(name, default):
    return argv[argv.index(name) + 1] if name in argv else default


still = int(opt("--still", -1))
res_x, res_y = (int(v) for v in opt("--res", "1280x720").split("x"))
samples = int(opt("--samples", "24"))
save = opt("--save", "")

D = np.load(npz)
names, rgba = [str(n) for n in D["names"]], D["rgba"]
verts, faces, vc, fc = D["verts"], D["faces"], D["vcount"], D["fcount"]
pos, mat, fps = D["pos"], D["mat"], int(D["fps"])
n_frames = pos.shape[0]

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def material(name, color, rough=0.5, metal=0.0, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = color
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = color
        b.inputs["Emission Strength"].default_value = emit
    return m


MATS = {
    "shell": material("shell", (0.93, 0.90, 0.95, 1), 0.35),
    "struct": material("struct", (0.62, 0.64, 0.68, 1), 0.55),
    "foot": material("foot", (0.10, 0.10, 0.12, 1), 0.7),
    "servo": material("servo", (0.05, 0.05, 0.06, 1), 0.45),
    "ear": material("ear", (1.0, 0.62, 0.74, 1), 0.5),
    "screen": material("screen", (0.2, 0.9, 1.0, 1), 0.3, emit=2.5),
    "other": material("other", (0.45, 0.45, 0.5, 1), 0.6),
    "floor": material("floor", (0.52, 0.55, 0.62, 1), 0.9),
}


def pick(name):
    n = name.lower()
    if "shell" in n:
        return MATS["shell"]
    if "foot" in n and "p06" in n:
        return MATS["foot"]
    if "servo" in n and "cap" not in n:
        return MATS["servo"]
    if "ear" in n or "flap" in n:
        return MATS["ear"]
    if "face" in n:
        return MATS["screen"]
    if n.startswith(("p0", "l_p0", "r_p0")):
        return MATS["struct"]
    return MATS["other"]


objs, v0, f0 = [], 0, 0
for i, nm in enumerate(names):
    me = bpy.data.meshes.new(nm)
    me.from_pydata(verts[v0 : v0 + vc[i]].tolist(), [], faces[f0 : f0 + fc[i]].tolist())
    me.update()
    v0 += vc[i]
    f0 += fc[i]
    ob = bpy.data.objects.new(nm, me)
    scene.collection.objects.link(ob)
    ob.rotation_mode = "QUATERNION"
    ob.data.materials.append(pick(nm))
    if "face" not in nm.lower():
        for p in me.polygons:
            p.use_smooth = False
    objs.append(ob)

# consistent outward normals (mirrored meshes arrive with flipped winding)
import bmesh

for ob in objs:
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()

# animation: one keyframe per frame per object, linear
for k in range(n_frames):
    for i, ob in enumerate(objs):
        M = (
            Matrix.Translation(Vector(pos[k, i].tolist()))
            @ Matrix(mat[k, i].reshape(3, 3).tolist()).to_4x4()
        )
        ob.location = M.to_translation()
        ob.rotation_quaternion = M.to_quaternion()
        ob.keyframe_insert("location", frame=k + 1)
        ob.keyframe_insert("rotation_quaternion", frame=k + 1)
for ob in objs:
    if ob.animation_data and ob.animation_data.action:
        for layer in getattr(ob.animation_data.action, "layers", []):
            for strip in layer.strips:
                for cb in getattr(strip, "channelbags", []):
                    for fcu in cb.fcurves:
                        for kp in fcu.keyframe_points:
                            kp.interpolation = "LINEAR"

# floor, light, camera
bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, -0.0005))
floor = bpy.context.object
floor.data.materials.append(MATS["floor"])
sun_d = bpy.data.lights.new("key", "SUN")
sun_d.energy, sun_d.angle = 1.5, math.radians(8)
sun = bpy.data.objects.new("key", sun_d)
sun.rotation_euler = (math.radians(50), math.radians(10), math.radians(-35))
scene.collection.objects.link(sun)
fill_d = bpy.data.lights.new("fill", "AREA")
fill_d.energy, fill_d.size = 60, 1.5
fill = bpy.data.objects.new("fill", fill_d)
fill.location = (-0.9, -0.6, 0.7)
fill.rotation_euler = (math.radians(65), 0, math.radians(-55))
scene.collection.objects.link(fill)
world = bpy.data.worlds.new("w")
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (0.86, 0.88, 0.93, 1)
bg.inputs["Strength"].default_value = 0.7
scene.world = world

target = bpy.data.objects.new("target", None)
target.location = (0.0, 0.0, 0.19)
scene.collection.objects.link(target)
cam_d = bpy.data.cameras.new("cam")
cam_d.lens = 55
cam = bpy.data.objects.new("cam", cam_d)
scene.collection.objects.link(cam)
tr = cam.constraints.new("TRACK_TO")
tr.target, tr.track_axis, tr.up_axis = target, "TRACK_NEGATIVE_Z", "UP_Y"
scene.camera = cam
R, H = 1.35, 0.26
for k in range(n_frames):
    ang = math.radians(
        -35 + 100 * k / max(n_frames - 1, 1)
    )  # front three-quarter view sweeping to the side
    cam.location = (R * math.cos(ang), R * math.sin(ang), H)
    cam.keyframe_insert("location", frame=k + 1)

scene.frame_start, scene.frame_end = 1, n_frames
scene.render.fps = fps
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y = res_x, res_y
scene.render.image_settings.file_format = "PNG"
try:
    scene.eevee.taa_render_samples = samples
except AttributeError:
    pass
scene.view_settings.view_transform = (
    "AgX"
    if "AgX"
    in [
        e.identifier
        for e in bpy.types.ColorManagedViewSettings.bl_rna.properties[
            "view_transform"
        ].enum_items
    ]
    else "Standard"
)
scene.view_settings.exposure = -0.4
out_dir.mkdir(parents=True, exist_ok=True)
if save:
    bpy.ops.wm.save_as_mainfile(filepath=save)
if still >= 0:
    scene.frame_set(still + 1)
    scene.render.filepath = str(out_dir / f"still_{still:04d}.png")
    bpy.ops.render.render(write_still=True)
else:
    scene.render.filepath = str(out_dir / "f_")
    bpy.ops.render.render(animation=True)
print("blender_scene: OK", n_frames, "frames")
