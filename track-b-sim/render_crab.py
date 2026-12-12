"""Replay the simulated poses on the CAD assembly. Ears and face are visual cues."""

import math
import subprocess
from pathlib import Path
from typing import Any

import mujoco as _mujoco_mod
import numpy as np
from gen_mjcf import CFG, mm

mujoco: Any = _mujoco_mod
HERE = Path(__file__).resolve().parent
SIZE = 960


def expression(scene, torso, joy):
    # Draw the display in torso coordinates, behind the visor opening.
    def dot(y, z, w, h, color):
        g = scene.geoms[scene.ngeom]
        scene.ngeom += 1
        pos = torso.xpos + torso.xmat.reshape(3, 3) @ np.array([0.064, mm(y), mm(z)])
        mujoco.mjv_initGeom(
            g,
            mujoco.mjtGeom.mjGEOM_ELLIPSOID,
            np.array([0.0005, mm(w), mm(h)]),
            pos,
            torso.xmat,
            np.array([*color, 1], np.float32),
        )
        g.emission = 0.8
        g.specular = 0

    white = (0.78, 0.97, 1)
    pink = (1, 0.40, 0.54)
    for side in (-1, 1):
        for u in np.linspace(-1, 1, 13):
            dot(
                side * 17 + 6 * u * joy,
                54 + joy * (4 - 6 * u * u),
                3.6 - 1.8 * joy,
                6 - 4.2 * joy,
                white,
            )
        dot(side * 23, 44, 4, 2, pink)
    for u in np.linspace(-1, 1, 13):
        dot(u * 5.5, 42 + (2 + joy * 2) * u * u, 1.25, 1.25, pink)


def render(poses, ears, dt, path):
    m = mujoco.MjModel.from_xml_path(str(HERE / "bunny_assembly.xml"))
    d = mujoco.MjData(m)
    opt = mujoco.MjvOption()
    opt.geomgroup[3] = 0
    cam = mujoco.MjvCamera()
    cam.lookat[:] = [0, 0.015, 0.225]
    cam.distance, cam.elevation, cam.azimuth = 0.70, -10, 169
    for name in ("P08a_shell_front", "P08b_shell_rear"):
        m.geom(name).rgba[3] = 1
    m.geom("floor").matid[0] = -1
    m.geom("floor").rgba[:] = [0.80, 0.74, 0.91, 1]
    m.vis.headlight.ambient[:] = 0.46
    m.vis.headlight.diffuse[:] = 0.38
    m.light_diffuse[:] = 0.45
    # Cover the assembly's electronics placeholder with the dark display background.
    panel = m.geom("face_board")
    panel.pos[:] = [0.058, 0, 0.050]
    panel.size[:] = [0.005, 0.042, 0.026]
    panel.rgba[:] = [0.045, 0.044, 0.09, 1]
    groups = []
    for side, prefix in ((1, "l"), (-1, "r")):
        ids = [m.geom(f"{prefix}_{name}").id for name in ("P10_ear", "P10i_ear_inner")]
        pivot = np.array(
            [
                0,
                side * mm(CFG["ears"]["y_offset"]),
                mm(CFG["shell"]["height"] - CFG["shell"]["bottom_below_pelvis_floor"]),
            ]
        )
        groups.append((ids, pivot, m.geom_pos[ids] - pivot, m.geom_quat[ids].copy()))
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{SIZE}x{SIZE}",
        "-r",
        str(1 / dt),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-crf",
        "17",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(path),
    ]
    with (
        mujoco.Renderer(m, height=SIZE, width=SIZE) as renderer,
        subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc,
    ):
        assert proc.stdin is not None
        with proc.stdin:
            for pose, offsets in zip(poses, ears):
                d.qpos[:] = pose
                for angle, (ids, pivot, base, quats) in zip(
                    (-offsets[0], offsets[1]), groups
                ):
                    half = math.radians(angle) / 2
                    q = np.array([math.cos(half), math.sin(half), 0, 0])
                    for i, p, q0 in zip(ids, base, quats):
                        mujoco.mju_rotVecQuat(m.geom_pos[i], p, q)
                        m.geom_pos[i] += pivot
                        mujoco.mju_mulQuat(m.geom_quat[i], q, q0)
                mujoco.mj_forward(m, d)
                renderer.update_scene(d, cam, opt)
                joy = min(1.0, max(0.0, max(offsets) / 9))
                expression(renderer.scene, d.body("torso"), joy)
                proc.stdin.write(renderer.render().tobytes())
        if proc.wait():
            raise RuntimeError("ffmpeg failed")
