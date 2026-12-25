#!/usr/bin/env python3
"""Full CAD assembly viewer and exporter (single responsibility: assemble, pose, view/export).

Reads track-a-cad/assembly.json (groups, colors, placeholders) + config/bunny.json + track-b-sim/gen_mjcf.py
and mounts available SolidCraft STLs onto the kinematic tree. Writes track-b-sim/bunny_assembly.xml and
optionally renders PNGs, exports GLB, launches the MuJoCo viewer, or runs assembly_checks.py.

Usage:
    .venv/bin/python tools/cad/assembly_view.py [--view | --selftest]
    .venv/bin/python tools/cad/assembly_view.py --only legs
    .venv/bin/python tools/cad/assembly_view.py --exclude head placeholders --no-png --no-glb
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SIM_DIR = ROOT / "track-b-sim"
CAD_DIR = ROOT / "track-a-cad"
OUT_DIR = CAD_DIR / "out"
XML_OUT = SIM_DIR / "bunny_assembly.xml"
GLB_OUT = OUT_DIR / "assembly.glb"
PNG_DIR = OUT_DIR / "renders"
CFG_PATH = ROOT / "config" / "bunny.json"
MANIFEST_PATH = CAD_DIR / "assembly.json"
GLB_MAX_MB = 15.0

sys.path.insert(0, str(ROOT / ".agents/skills/solidcraft-cad/scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import assembly_checks
import verdict as V


def mm_to_m(val: float) -> float:
    return val / 1000.0


def fmt_vec(*vals: float) -> str:
    return " ".join(f"{v:.6g}" for v in vals)


def span(lo: float, hi: float) -> tuple[float, float]:
    """Return (centre, length) of an interval [lo, hi]."""
    return (lo + hi) / 2.0, abs(hi - lo)


def stl_relpath(part: str) -> str:
    """Use coarse view copy (MuJoCo face limit) when present, else out/<part>.stl."""
    return (
        f"view/{part}.stl"
        if (OUT_DIR / "view" / f"{part}.stl").exists()
        else f"{part}.stl"
    )


def resolve_colors(manifest: dict, cfg: dict, shell_alpha: float) -> dict[str, str]:
    """Build RGBA strings from manifest defaults overridden by config cmf."""
    rgba = {k: list(v) for k, v in manifest["colors"].items()}
    cmf = cfg.get("cmf", {})
    for cmf_key, part_prefixes in manifest.get("cmf_map", {}).items():
        rgb = cmf.get(cmf_key)
        if not rgb:
            continue
        for prefix in part_prefixes:
            alpha = rgba.get(prefix, [0, 0, 0, 1.0])[3]
            rgba[prefix] = [rgb[0], rgb[1], rgb[2], alpha]
    for key in ("P08", "P08a", "P08b"):
        if key in rgba:
            rgba[key][3] = shell_alpha
    return {k: fmt_vec(*v) for k, v in rgba.items()}


def resolve_selection(
    manifest: dict, only: list[str] | None, exclude: list[str] | None
) -> set[str]:
    """Expand group names and individual part names into the active set of items."""
    groups = manifest["groups"]

    def expand(tokens: list[str]) -> set[str]:
        items: set[str] = set()
        for tok in tokens:
            if tok in groups:
                items.update(groups[tok])
            else:
                items.add(tok)
        return items

    active = (
        expand(only)
        if only
        else expand(manifest.get("default_enabled", list(groups.keys())))
    )
    if exclude:
        active -= expand(exclude)
    return active


def shell_inner_wall_x(
    shell_stl: Path, z_samples: tuple[float, ...], y_samples: tuple[float, ...]
) -> float:
    """Find inner front-wall x coordinate of the shell across sampled horizontal lines."""
    import trimesh

    mesh = trimesh.load(shell_stl)
    hits: list[float] = []
    for z in z_samples:
        seg = trimesh.intersections.mesh_plane(
            mesh, plane_normal=[0, 0, 1], plane_origin=[0, 0, z]
        )
        if len(seg) == 0:
            continue
        p0, p1 = seg[:, 0, :], seg[:, 1, :]
        for y in y_samples:
            dy0, dy1 = p0[:, 1] - y, p1[:, 1] - y
            cross = (dy0 * dy1 <= 0) & (dy0 != dy1)
            if not np.any(cross):
                continue
            t = dy0[cross] / (dy0[cross] - dy1[cross])
            xs = np.sort(p0[cross, 0] + t * (p1[cross, 0] - p0[cross, 0]))
            pos_xs = xs[xs > 0]
            if len(pos_xs) >= 2:
                hits.append(float(pos_xs[-2]))
    return min(hits) if hits else 0.0


class AssemblyBuilder:
    """Mounts configured CAD STLs and placeholder boxes onto the MuJoCo kinematic tree."""

    def __init__(
        self,
        cfg: dict,
        manifest: dict,
        active: set[str],
        shell_alpha: float,
        mirror_right_leg: bool,
    ):
        self.cfg = cfg
        self.manifest = manifest
        self.active = active
        self.mirror_right_leg = mirror_right_leg
        self.rgba = resolve_colors(manifest, cfg, shell_alpha)
        self.placements: dict[str, tuple[str, np.ndarray, bool]] = {}
        self.loaded_parts: set[str] = set()
        self.missing_parts: list[str] = []
        self._mesh_assets: set[str] = set()

        sys.path.insert(0, str(SIM_DIR))
        import gen_mjcf

        self.root = ET.fromstring(gen_mjcf.build())
        self._prepare_scene()
        self.bodies = {b.get("name"): b for b in self.root.iter("body")}

    def _prepare_scene(self) -> None:
        model_name = self.root.get("model")
        assert model_name is not None
        self.root.set("model", model_name + "_assembly")
        self.root.insert(
            0,
            ET.Comment(" generated by tools/cad/assembly_view.py - do not hand-edit "),
        )
        comp = self.root.find("compiler")
        assert comp is not None
        comp.set("meshdir", "../track-a-cad/out")

        vis = ET.Element("visual")
        ET.SubElement(vis, "global", offwidth="1600", offheight="1600")
        ET.SubElement(vis, "headlight", ambient="0.35 0.35 0.35", diffuse="0.5 0.5 0.5")
        self.root.insert(list(self.root).index(comp) + 2, vis)

        dflt = self.root.find("default")
        assert dflt is not None
        cad_cls = ET.SubElement(dflt, "default", {"class": "cad"})
        ET.SubElement(
            cad_cls,
            "geom",
            contype="0",
            conaffinity="0",
            group="1",
            mass="0",
            density="0",
        )

        self.asset = ET.Element("asset")
        self.root.insert(list(self.root).index(dflt) + 1, self.asset)
        ET.SubElement(
            self.asset,
            "texture",
            type="skybox",
            builtin="gradient",
            rgb1="0.95 0.96 0.98",
            rgb2="0.70 0.76 0.84",
            width="256",
            height="256",
        )
        ET.SubElement(
            self.asset,
            "texture",
            name="grid",
            type="2d",
            builtin="checker",
            rgb1="0.86 0.86 0.84",
            rgb2="0.78 0.78 0.76",
            width="256",
            height="256",
        )
        ET.SubElement(
            self.asset,
            "material",
            name="grid",
            texture="grid",
            texrepeat="20 20",
            texuniform="true",
        )

        for body in self.root.iter("body"):
            for geom in list(body.findall("geom")):
                if geom.get("class") in ("link", "vis_srv"):
                    body.remove(geom)
                else:
                    geom.set("group", "3")
        worldbody = self.root.find("worldbody")
        assert worldbody is not None
        floor = worldbody.find("geom")
        assert floor is not None
        # Parked simulation obstacles coincide below the floor. They are not
        # components of the robot and would produce spurious overlap reports.
        for geom in worldbody.findall("geom"):
            if geom.get("name", "").startswith("obs_"):
                geom.set("group", "3")
        floor.set("material", "grid")
        floor.attrib.pop("rgba", None)

    def _ensure_mesh_asset(self, part: str, mirror: bool) -> str | None:
        if not (OUT_DIR / f"{part}.stl").exists():
            if part not in self.missing_parts:
                self.missing_parts.append(part)
            return None
        mesh_name = f"{part}_m" if mirror else part
        if mesh_name not in self._mesh_assets:
            scale = mm_to_m(1.0)
            ET.SubElement(
                self.asset,
                "mesh",
                name=mesh_name,
                file=stl_relpath(part),
                scale=fmt_vec(scale, -scale if mirror else scale, scale),
            )
            self._mesh_assets.add(mesh_name)
        self.loaded_parts.add(part)
        return mesh_name

    def add_mesh(
        self,
        body: str,
        geom_name: str,
        part: str,
        pos_mm: list[float],
        mirror: bool = False,
        xyaxes: str | None = None,
    ) -> None:
        if part not in self.active or body not in self.bodies:
            return
        mesh_name = self._ensure_mesh_asset(part, mirror)
        if mesh_name is None:
            return
        attrs = {
            "class": "cad",
            "name": geom_name,
            "type": "mesh",
            "mesh": mesh_name,
            "pos": fmt_vec(*[mm_to_m(v) for v in pos_mm]),
            "rgba": self.rgba.get(part.split("_")[0], "0.7 0.7 0.7 1"),
        }
        if xyaxes:
            attrs["xyaxes"] = xyaxes
        ET.SubElement(self.bodies[body], "geom", attrs)
        self.placements[geom_name] = (body, np.array(pos_mm, float), mirror)

    def add_servo(
        self,
        body: str,
        geom_name: str,
        pos_mm: list[float],
        fallback_centre_mm: list[float],
        fallback_size_mm: list[float],
        mirror: bool = False,
        xyaxes: str | None = None,
    ) -> None:
        if "servos" not in self.active or body not in self.bodies:
            return
        mesh_name = self._ensure_mesh_asset("ST3215_servo", mirror)
        if mesh_name is None:
            self.add_box(
                body, geom_name, fallback_centre_mm, fallback_size_mm, "servo", "servos"
            )
            return
        attrs = {
            "class": "cad",
            "name": geom_name,
            "type": "mesh",
            "mesh": mesh_name,
            "pos": fmt_vec(*[mm_to_m(v) for v in pos_mm]),
            "rgba": self.rgba.get("servo", "0.14 0.14 0.16 1"),
        }
        if xyaxes:
            attrs["xyaxes"] = xyaxes
        ET.SubElement(self.bodies[body], "geom", attrs)

    def add_box(
        self,
        body: str,
        geom_name: str,
        centre_mm: list[float],
        size_mm: list[float],
        color_key: str,
        placeholder_tag: str,
        xyaxes: str | None = None,
    ) -> None:
        if placeholder_tag not in self.active or body not in self.bodies:
            return
        attrs = {
            "class": "cad",
            "name": geom_name,
            "type": "box",
            "pos": fmt_vec(*[mm_to_m(v) for v in centre_mm]),
            "size": fmt_vec(*[mm_to_m(v) / 2.0 for v in size_mm]),
            "rgba": self.rgba.get(color_key, "0.5 0.5 0.5 1"),
        }
        if xyaxes:
            attrs["xyaxes"] = xyaxes
        ET.SubElement(self.bodies[body], "geom", attrs)

    def add_cylinder(
        self,
        body: str,
        geom_name: str,
        centre_mm: list[float],
        radius_mm: float,
        half_len_mm: float,
        color_key: str,
        placeholder_tag: str,
        zaxis: str | None = None,
    ) -> None:
        if placeholder_tag not in self.active or body not in self.bodies:
            return
        attrs = {
            "class": "cad",
            "name": geom_name,
            "type": "cylinder",
            "pos": fmt_vec(*[mm_to_m(v) for v in centre_mm]),
            "size": fmt_vec(mm_to_m(radius_mm), mm_to_m(half_len_mm)),
            "rgba": self.rgba.get(color_key, "0.5 0.5 0.5 1"),
        }
        if zaxis:
            attrs["zaxis"] = zaxis
        ET.SubElement(self.bodies[body], "geom", attrs)

    def add_torso(self) -> None:
        legs, servo, prt = (
            self.cfg["legs"],
            self.cfg["servo_sts3215"],
            self.cfg["print"],
        )
        pelvis, deck = self.cfg["pelvis"], self.cfg["deck"]
        ph = self.manifest["placeholders_mm"]

        plate_t = pelvis["thickness"]
        half_hip = legs["hip_spacing"] / 2.0
        body_len, body_wid, _ = servo["body"]
        main_h = servo["main_body_height"]
        axis_off = servo["axis_from_shaft_end"]
        cap_z = main_h + prt["clearance"]
        servo_xc, servo_xl = span(-(body_len - axis_off), axis_off)

        self.add_mesh("torso", "P01_pelvis_base", "P01_pelvis_base", [0, 0, -plate_t])
        self.add_mesh("torso", "P07_stack_carrier", "P07_stack_carrier", [0, 0, 0])
        self.add_mesh("torso", "P07b_ear_bridge", "P07b_ear_bridge", [0, 0, 0])
        self.add_mesh("torso", "P08a_shell_front", "P08a_shell_front", [0, 0, 0])
        self.add_mesh("torso", "P08b_shell_rear", "P08b_shell_rear", [0, 0, 0])
        self.add_mesh("torso", "P08c_rear_hatch", "P08c_rear_hatch", [0, 0, 0])

        for side, prefix in ((1, "l"), (-1, "r")):
            self.add_mesh(
                "torso",
                f"{prefix}_P01c_yaw_servo_cap",
                "P01c_yaw_servo_cap",
                [0, side * half_hip, cap_z],
                mirror=side < 0,
            )
            self.add_servo(
                "torso",
                f"{prefix}_yaw_servo",
                [0, side * half_hip, servo["measured"]["mount_land_span"] / 2.0],
                [servo_xc, side * half_hip, main_h / 2.0],
                [servo_xl, body_wid, main_h],
                xyaxes="0 1 0 0 0 -1",
            )

        bat_l, bat_w, bat_h = ph["battery"]
        bay = pelvis["battery_bay"]
        self.add_box(
            "torso",
            "battery",
            [0, 0, bat_h / 2.0],
            [min(bat_l, bay[0]), min(bat_w, bay[1]), bat_h],
            "battery",
            "battery",
        )

        mb_z, mb_t = deck["height_above_pelvis"], ph.get("mainboard_thickness", 1.6)
        self.add_box(
            "torso",
            "mainboard",
            [-2.0, 0, mb_z + mb_t / 2.0],
            [deck["size"][0], deck["size"][1], mb_t],
            "mainboard",
            "mainboard",
        )

        shell, lcd = self.cfg["shell"], self.cfg["display"]
        glass = shell["depth_x"] / 2 - shell["visor_lip"] - lcd["gap"]
        self.add_box(
            "torso",
            "face_board",
            [glass - lcd["depth"] / 2, lcd["mount_offset_y"], shell["visor_z"]],
            [lcd["depth"], *lcd["size"]],
            "face",
            "face_board",
        )

    def add_head(self) -> None:
        ears = self.cfg.get("ears", {})
        arms = self.cfg.get("arms", {})
        tail = self.cfg.get("tail", {})
        shell = self.cfg["shell"]
        if ears.get("enabled"):
            y_off = ears.get("y_offset", 28.0)
            z_m = 115.0
            tilt = math.radians(ears.get("tilt_out_deg", 12.0))
            sv = ears["servo"]
            dm = self.cfg.get("servo_dm_s0020", {})
            shaft_off = dm.get("shaft_offset_y", 0.0)
            ear_z = dm.get("ear_z_from_base", 10.3)
            for side, prefix in ((1, "l"), (-1, "r")):
                # P10_ear is built flat on XY (+Y = ear length, +Z = front); stand upright (+Z up, +X front) and tilt out
                c, s = math.cos(side * tilt), math.sin(side * tilt)
                xyaxes = fmt_vec(0.0, c, -s, 0.0, s, c)
                self.add_mesh(
                    "torso",
                    f"{prefix}_P10_ear",
                    "P10_ear",
                    [-11.0, side * y_off, z_m],
                    xyaxes=xyaxes,
                )
                self.add_mesh(
                    "torso",
                    f"{prefix}_P10i_ear_inner",
                    "P10i_ear_inner",
                    [0.5, side * y_off, z_m],
                    xyaxes=xyaxes,
                )
                y_pkt = side * (y_off - shaft_off)
                if "ear_servos" in self.active and "torso" in self.bodies:
                    ear_mesh = self._ensure_mesh_asset("DM_S0020_servo", False)
                    if ear_mesh is not None:
                        attrs = {
                            "class": "cad",
                            "name": f"{prefix}_ear_servo",
                            "type": "mesh",
                            "mesh": ear_mesh,
                            "pos": fmt_vec(
                                mm_to_m(-4.0), mm_to_m(y_pkt), mm_to_m(82.0)
                            ),
                            "rgba": self.rgba.get("ear_servo", "0.22 0.22 0.28 1"),
                        }
                        if side < 0:
                            attrs["xyaxes"] = fmt_vec(-1.0, 0.0, 0.0, 0.0, -1.0, 0.0)
                        ET.SubElement(self.bodies["torso"], "geom", attrs)
                    else:
                        self.add_box(
                            "torso",
                            f"{prefix}_ear_servo",
                            [-4.0, y_pkt, 82.0 - ear_z + sv[2] / 2],
                            [sv[1], sv[0], sv[2]],
                            "ear_servo",
                            "ear_servos",
                        )
        if arms.get("enabled"):
            z_a = arms.get("z_mount", 22.0)
            fwd = math.radians(arms.get("rest_fwd_deg", 28.0))
            cf, sf = math.cos(fwd), math.sin(fwd)
            half = arms["pin"]["thickness"] / 2
            for side, prefix in ((1, "l"), (-1, "r")):
                # P12_arm is built flat on XY (-Y = paw down, +Z = outer dome); z_local must point outward (+Y left, -Y right)
                along = fmt_vec(-side * cf, 0.0, side * sf)
                xyaxes = f"{along} {fmt_vec(sf, 0.0, cf)}"
                self.add_mesh(
                    "torso",
                    f"{prefix}_P12_arm",
                    "P12_arm",
                    [6.0, side * 89.0, z_a],
                    xyaxes=xyaxes,
                )
                # The pin's +Y is the head, pointing outward; its prongs spread along the arm's x.
                self.add_mesh(
                    "torso",
                    f"{prefix}_P24_arm_pin",
                    "P24_arm_pin",
                    [
                        6.0 + half * sf,
                        side * (89.0 + arms["pin"]["seat"]),
                        z_a + half * cf,
                    ],
                    xyaxes=f"{along} 0 {side} 0",
                )
        if tail.get("enabled"):
            z_t = tail.get("z_mount", 24.0)
            # P14_tail flat base on z = 0, puff toward +Z -> z_local = (-1, 0, 0) pointing outward (-X)
            self.add_mesh(
                "torso",
                "P14_tail",
                "P14_tail",
                [-shell["depth_x"] / 2 - shell["hatch"]["flange"][1], 0.0, z_t],
                xyaxes=fmt_vec(0.0, -1.0, 0.0, 0.0, 0.0, 1.0),
            )

    def add_legs(self) -> None:
        legs, servo = self.cfg["legs"], self.cfg["servo_sts3215"]

        body_len, body_wid, _ = servo["body"]
        main_h, axis_off = servo["main_body_height"], servo["axis_from_shaft_end"]
        servo_xc, servo_xl = span(-(body_len - axis_off), axis_off)
        link_zc, link_zl = span(-axis_off, body_len - axis_off)

        yaw_to_roll = legs["yaw_horn_above_roll"]
        roll_to_pitch = legs["roll_above_pitch"]

        for side, prefix in ((1, "l"), (-1, "r")):
            mir = self.mirror_right_leg and side < 0
            roll_yc, roll_yl = span(side * axis_off, -side * (body_len - axis_off))
            self.add_mesh(
                f"{prefix}_hip_yaw",
                f"{prefix}_P02_hip_yaw_bracket",
                "P02_hip_yaw_bracket",
                [0, 0, 0],
                mirror=side < 0,
            )
            self.add_servo(
                f"{prefix}_hip_yaw",
                f"{prefix}_roll_servo",
                [0, 0, -yaw_to_roll],
                [0, roll_yc, -yaw_to_roll],
                [main_h, roll_yl, body_wid],
                xyaxes="0 0 -1 1 0 0" if side > 0 else "0 0 1 1 0 0",
            )

            self.add_mesh(
                f"{prefix}_hip_roll",
                f"{prefix}_P03_hip_roll_bracket",
                "P03_hip_roll_bracket",
                [0, 0, 0],
                mirror=side < 0,
            )
            self.add_servo(
                f"{prefix}_hip_roll",
                f"{prefix}_pitch_servo",
                [0, 0, -roll_to_pitch],
                [servo_xc, 0, -roll_to_pitch],
                [servo_xl, main_h, body_wid],
                mirror=side < 0,
                xyaxes="0 0 1 0 1 0",
            )

            self.add_mesh(
                f"{prefix}_thigh",
                f"{prefix}_P04_thigh",
                "P04_thigh",
                [0, 0, -legs["thigh"]],
                mirror=mir,
            )
            self.add_mesh(
                f"{prefix}_thigh",
                f"{prefix}_P15_thigh_cover",
                "P15_leg_cover",
                [0, 0, -legs["thigh"]],
                mirror=mir,
            )
            self.add_servo(
                f"{prefix}_thigh",
                f"{prefix}_knee_servo",
                [0, 0, -legs["thigh"]],
                [0, 0, -legs["thigh"] + link_zc],
                [body_wid, main_h, link_zl],
                mirror=mir,
            )
            self.add_mesh(
                f"{prefix}_shin",
                f"{prefix}_P05_shin",
                "P05_shin",
                [0, 0, -legs["shin"]],
                mirror=mir,
            )
            self.add_mesh(
                f"{prefix}_shin",
                f"{prefix}_P15_shin_cover",
                "P15_leg_cover",
                [0, 0, -legs["shin"]],
                mirror=mir,
            )
            self.add_servo(
                f"{prefix}_shin",
                f"{prefix}_ankle_servo",
                [0, 0, -legs["shin"]],
                [0, 0, -legs["shin"] + link_zc],
                [body_wid, main_h, link_zl],
                mirror=mir,
            )
            self.add_mesh(
                f"{prefix}_foot",
                f"{prefix}_P06_foot",
                "P06_foot",
                [0, 0, -legs["ankle_height"]],
                mirror=mir,
            )

    def build(self) -> ET.Element:
        self.add_torso()
        self.add_head()
        self.add_legs()
        ET.indent(self.root, space="  ")
        return self.root


def set_pose(model, data, cfg: dict, pose: str) -> None:
    import mujoco

    key_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_KEY, "stand")
    data.qpos[:] = model.key_qpos[key_id]
    data.ctrl[:] = model.key_ctrl[key_id]
    mujoco.mj_forward(model, data)
    if pose == "neutral":
        return
    sole_z0 = min(
        data.site_xpos[
            mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SITE, f"{s}_foot_site")
        ][2]
        for s in "lr"
    )
    limits = cfg["joint_limits_deg"]
    neutral = cfg["legs"]["neutral_pose_deg"]
    scale = 0.0 if pose == "zero" else 2.0
    for side, roll in (("l", limits["hip_roll"][0]), ("r", -limits["hip_roll"][1])):
        angles = {j: scale * neutral[j] for j in ("hip_pitch", "knee", "ankle")}
        if pose == "hip_limits":
            # left leg fully in, right leg fully out: the parts are mirrored, one pose covers both ends
            angles = {
                "hip_roll": roll,
                "hip_pitch": limits["hip_pitch"][1],
                "knee": 0,
                "ankle": 0,
            }
        for joint, deg in angles.items():
            jid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, f"{side}_{joint}")
            data.qpos[model.jnt_qposadr[jid]] = math.radians(deg)
    mujoco.mj_forward(model, data)
    low_z = min(
        data.site_xpos[
            mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SITE, f"{s}_foot_site")
        ][2]
        for s in "lr"
    )
    data.qpos[2] += sole_z0 - low_z
    mujoco.mj_forward(model, data)


def extract_world_meshes(model, data) -> dict:
    """Return {geom_name: (trimesh in metres, rgba)} for visible non-plane geoms."""
    import mujoco
    import trimesh

    meshes = {}
    for gid in range(model.ngeom):
        if (
            model.geom_group[gid] >= 3
            or model.geom_type[gid] == mujoco.mjtGeom.mjGEOM_PLANE
        ):
            continue
        name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_GEOM, gid) or f"geom{gid}"
        gtype = model.geom_type[gid]
        size = model.geom_size[gid]
        if gtype == mujoco.mjtGeom.mjGEOM_MESH:
            mid = model.geom_dataid[gid]
            va, vn = model.mesh_vertadr[mid], model.mesh_vertnum[mid]
            fa, fn = model.mesh_faceadr[mid], model.mesh_facenum[mid]
            tm = trimesh.Trimesh(
                model.mesh_vert[va : va + vn].copy(),
                model.mesh_face[fa : fa + fn].copy(),
                process=True,
            )
        elif gtype == mujoco.mjtGeom.mjGEOM_BOX:
            tm = trimesh.creation.box(extents=2 * size[:3])
        elif gtype == mujoco.mjtGeom.mjGEOM_CYLINDER:
            tm = trimesh.creation.cylinder(
                radius=size[0], height=2 * size[1], sections=32
            )
        else:
            continue
        tf = np.eye(4)
        tf[:3, :3] = data.geom_xmat[gid].reshape(3, 3)
        tf[:3, 3] = data.geom_xpos[gid]
        tm.apply_transform(tf)
        meshes[name] = (tm, model.geom_rgba[gid].copy())
    return meshes


def render_pngs(model, data, world_meshes: dict, png_dir: Path, prefix: str) -> bool:
    """Render front, side, and iso PNGs. Returns True on success."""
    import mujoco
    from PIL import Image

    png_dir.mkdir(parents=True, exist_ok=True)
    top_m = max((tm.bounds[1][2] for tm, _ in world_meshes.values()), default=0.38)
    try:
        renderer = mujoco.Renderer(model, 1200, 1200)
        cam = mujoco.MjvCamera()
        cam.lookat[:] = (0.0, 0.0, top_m / 2.0)
        cam.distance = 1.7 * top_m
        for view, az, el in (("front", 180, -5), ("side", 270, -5), ("iso", 140, -22)):
            cam.azimuth, cam.elevation = az, el
            renderer.update_scene(data, cam)
            out_path = png_dir / f"{prefix}_{view}.png"
            Image.fromarray(renderer.render()).save(out_path, optimize=True)
            print(f"wrote {out_path.relative_to(ROOT)}")
        renderer.close()
        return True
    except Exception as exc:  # noqa: BLE001 - offscreen render failure is non-fatal; GLB is the fallback
        print(f"WARN offscreen render failed: {exc!r} (open the GLB or use --view)")
        return False


def export_glb(world_meshes: dict, out_path: Path) -> None:
    import trimesh.visual

    scene = trimesh.Scene()
    y_up = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], float)
    for name, (tm, rgba) in world_meshes.items():
        mesh = tm.copy()
        mesh.apply_transform(y_up)
        mat = trimesh.visual.material.PBRMaterial(
            name=name,
            baseColorFactor=(rgba * 255).astype(np.uint8),
            metallicFactor=0.0,
            roughnessFactor=0.7,
            alphaMode="BLEND" if rgba[3] < 1 else "OPAQUE",
            doubleSided=rgba[3] < 1,
        )
        mesh.visual = trimesh.visual.TextureVisuals(material=mat)
        scene.add_geometry(mesh, node_name=name, geom_name=name)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(scene.export(file_type="glb"))
    mb = out_path.stat().st_size / 1e6
    note = f", over {GLB_MAX_MB} MB: do not commit" if mb > GLB_MAX_MB else ""
    print(f"wrote {out_path.relative_to(ROOT)} ({mb:.1f} MB{note})")


def export_manual_meshes(model, data, cfg: dict, out_dir: Path) -> None:
    """Dump per-geom world STLs in zero + neutral pose for render_assembly_manual.py.

    File stems are the MJCF geom names (e.g. l_P05_shin, mainboard); the Blender
    manual renderer loads them as its mesh caches. Re-pose afterwards is the
    caller's problem (main re-applies args.pose via set_pose before checks).
    """
    for pose in ("zero", "neutral"):
        set_pose(model, data, cfg, pose)
        meshes = extract_world_meshes(model, data)
        pose_dir = out_dir / pose
        pose_dir.mkdir(parents=True, exist_ok=True)
        for name, (tm, _rgba) in meshes.items():
            tm.export(pose_dir / f"{name}.stl")
        print(f"wrote {len(meshes)} manual meshes ({pose}) to {pose_dir}")


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--manifest", type=Path, default=MANIFEST_PATH, help="assembly manifest JSON"
    )
    ap.add_argument(
        "--only",
        nargs="+",
        help="load only these groups or parts (e.g. legs P01_pelvis_base)",
    )
    ap.add_argument(
        "--exclude",
        nargs="+",
        help="exclude these groups or parts (e.g. head placeholders)",
    )
    ap.add_argument(
        "--strict", action="store_true", help="fail if any selected STL is missing"
    )
    ap.add_argument(
        "--view",
        action="store_true",
        help="interactive viewer (macOS: run with mjpython)",
    )
    ap.add_argument(
        "--pose",
        choices=("neutral", "zero", "crouch", "hip_limits"),
        default="neutral",
    )
    ap.add_argument(
        "--mirror-right-leg",
        action="store_true",
        help="mirror P04/P05/P06 on the right leg",
    )
    ap.add_argument("--shell-alpha", type=float, default=0.35)
    ap.add_argument(
        "--no-checks",
        action="store_true",
        help="skip geometric checks (fast XML/view build)",
    )
    ap.add_argument("--no-glb", action="store_true")
    ap.add_argument("--no-png", action="store_true")
    ap.add_argument(
        "--png-dir",
        type=Path,
        default=None,
        help="PNG output dir (default track-a-cad/out/renders)",
    )
    ap.add_argument("--png-prefix", default="assembly", help="PNG filename prefix")
    ap.add_argument(
        "--manual-meshes",
        type=Path,
        default=None,
        help="also dump per-geom world STLs for the assembly manual renders "
        "(<DIR>/zero/*.stl and <DIR>/neutral/*.stl, consumed by render_assembly_manual.py)",
    )
    ap.add_argument(
        "--pitch", type=float, default=0.5, help="grid pitch (mm) for overlap checks"
    )
    ap.add_argument(
        "--selftest", action="store_true", help="run assembly_checks selftest"
    )
    return ap.parse_args()


def main() -> int:
    args = parse_args()
    if args.selftest:
        return assembly_checks.selftest()

    import mujoco

    cfg = json.loads(CFG_PATH.read_text())
    manifest = json.loads(args.manifest.read_text())
    active = resolve_selection(manifest, args.only, args.exclude)

    builder = AssemblyBuilder(
        cfg, manifest, active, args.shell_alpha, args.mirror_right_leg
    )
    xml_root = builder.build()

    if builder.missing_parts:
        print(
            f"{'ERROR' if args.strict else 'WARN '} missing STL(s) skipped: {', '.join(builder.missing_parts)}"
        )
        if args.strict:
            return 2

    XML_OUT.write_text(ET.tostring(xml_root, encoding="unicode") + "\n")
    print(
        f"wrote {XML_OUT.relative_to(ROOT)} ({len(builder.loaded_parts)} CAD part(s))"
    )

    model = mujoco.MjModel.from_xml_path(str(XML_OUT))
    data = mujoco.MjData(model)
    set_pose(model, data, cfg, args.pose)

    if args.manual_meshes:
        export_manual_meshes(model, data, cfg, args.manual_meshes)
        set_pose(model, data, cfg, args.pose)

    if args.view:
        import mujoco.viewer

        try:
            with mujoco.viewer.launch_passive(model, data) as viewer:
                while viewer.is_running():
                    viewer.sync()
                    time.sleep(0.02)
        except RuntimeError as exc:
            print(f"launch_passive: {exc}; falling back to mujoco.viewer.launch")
            mujoco.viewer.launch(model, data)
        return 0

    world_meshes = extract_world_meshes(model, data)
    warn = False
    gate: list[dict] = []

    if not args.no_checks:
        gate = assembly_checks.run_all_checks(
            model,
            data,
            cfg,
            world_meshes,
            builder.placements,
            sorted(builder.loaded_parts),
            args.pose,
            args.pitch,
        )

    if not args.no_png:
        png_dir = (ROOT / args.png_dir) if args.png_dir else PNG_DIR
        if not render_pngs(model, data, world_meshes, png_dir, args.png_prefix):
            warn = True

    if not args.no_glb:
        export_glb(world_meshes, GLB_OUT)

    if not args.no_checks:
        doc = V.write(
            OUT_DIR / "assembly_gate.json",
            gate,
            tool="assembly_view",
            pose=args.pose,
            mirror_right_leg=args.mirror_right_leg,
            pitch_mm=args.pitch,
        )
        print("verdicts: " + ", ".join(f"{k} {c}" for k, c in doc["counts"].items()))
        print(
            f"assembly_view: {'FAILED' if doc['failed'] else 'WARN' if warn else 'OK'}"
        )
        return 1 if doc["failed"] else 0

    print("assembly_view: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
