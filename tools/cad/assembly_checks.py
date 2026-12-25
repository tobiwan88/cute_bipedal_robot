#!/usr/bin/env python3
"""Assembly verification checks (single responsibility: validate assembled CAD vs config & overlaps).

Checks:
  1. STL build parameters vs current config/bunny.json (stale_params)
  2. Leg assembly URDF joint offsets vs config lengths (urdf_rows)
  3. Placed CAD part features vs MuJoCo joint anchors (placement_checks)
  4. P07 cannot be bolted on turned by 180 deg (dfa_checks)
  5. Mainboard against the KiCad file: holes, one-way fit, plugs, cables, DevKit and screwdriver (board_checks)
  6. CAD-CAD mesh interpenetration via column ray parity (overlap_checks)

Usage:
    .venv/bin/python tools/cad/assembly_checks.py --selftest
"""

from __future__ import annotations

import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from itertools import combinations, permutations
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "track-a-cad" / "out"

sys.path.insert(0, str(ROOT / ".agents/skills/solidcraft-cad/scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import board_data
import dfa_checks
import verdict as V

OVERLAP_MAX_MM3 = 1.0
WARN_OVERLAPS: dict[tuple[str, str], str] = {
    (f"{s}_{link}", f"{s}_P15_{cover}_cover"): "snap fit, leg_cover.grip"
    for s in "lr"
    for link, cover in (("P04_thigh", "thigh"), ("P05_shin", "shin"))
}


def cfg_get(cfg: dict, key: str):
    """Resolve dotted config paths with optional list indices, e.g. 'servo_sts3215.body[1]'."""
    cur = cfg
    for part in key.split("."):
        match = re.fullmatch(r"([A-Za-z0-9_]+)((?:\[\d+\])*)", part)
        assert match is not None, part
        cur = cur[match.group(1)]
        for idx in re.findall(r"\[(\d+)\]", match.group(2)):
            cur = cur[int(idx)]
    return cur


def judge_overlap(name_a: str, name_b: str, vol_mm3: float) -> dict:
    """Return a PASS/WARN/FAIL verdict for a CAD-CAD overlap volume."""
    known = WARN_OVERLAPS.get((name_a, name_b)) or WARN_OVERLAPS.get((name_b, name_a))
    return V.judge(
        f"overlap {name_a} x {name_b}",
        vol_mm3 <= OVERLAP_MAX_MM3,
        round(vol_mm3, 1),
        f"<= {OVERLAP_MAX_MM3} mm3",
        "assembly_checks column ray parity",
        known=known,
    )


def stale_params(cfg: dict, parts: list[str]) -> list[tuple[str, str, str]]:
    """Compare parameters baked into out/sc_scripts/<part>.json against current config."""
    rows: list[tuple[str, str, str]] = []
    for part in parts:
        script_path = OUT / "sc_scripts" / f"{part}.json"
        if not script_path.exists():
            rows.append((part, "MISSING", "no out/sc_scripts file"))
            continue
        cmds = json.loads(script_path.read_text()).get("commands", [])
        mismatches = []
        for cmd in cmds:
            if cmd.get("command") != "parameters.add":
                continue
            pr = cmd["params"]
            match = re.match(r"config (\S+)", pr.get("comment", ""))
            if not match:
                continue
            try:
                want = float(cfg_get(cfg, match.group(1)))
            except (KeyError, TypeError, ValueError, IndexError):
                continue
            expr_match = re.match(r"\s*(-?[\d.eE+-]+)", pr["expression"])
            assert expr_match is not None, pr["expression"]
            got = float(expr_match.group(1))
            if abs(got - want) > 1e-6:
                mismatches.append(f"{match.group(1)} built {got:g} config {want:g}")
        stl = OUT / f"{part}.stl"
        older = stl.exists() and stl.stat().st_mtime + 1 < script_path.stat().st_mtime
        if mismatches or older:
            detail = "; ".join(mismatches) + (
                " STL older than its script" if older else ""
            )
            rows.append((part, "WARN", detail))
        else:
            rows.append((part, "OK", "STL params = config"))
    return rows


def urdf_rows(cfg: dict) -> list[tuple[str, str, str]]:
    """Compare SolidCraft leg_assembly URDF joint offsets against config leg lengths."""
    urdf_path = OUT / "leg_assembly" / "leg_assembly.urdf"
    if not urdf_path.exists():
        return [("leg_assembly URDF", "MISSING", str(urdf_path.relative_to(ROOT)))]
    root = ET.parse(urdf_path).getroot()
    joints = {}
    for el in root.findall("joint"):
        origin = el.find("origin")
        assert origin is not None, el.get("name")
        xyz = origin.get("xyz")
        assert xyz is not None, el.get("name")
        joints[el.get("name")] = [float(v) * 1000 for v in xyz.split()]
    legs = cfg["legs"]
    checks = (
        ("URDF knee-ankle vs legs.shin", joints["ankle"][0], legs["shin"]),
        (
            "URDF sole-knee vs ankle_height + shin",
            joints["P04_thigh_fixed"][2],
            legs["ankle_height"] + legs["shin"],
        ),
    )
    return [
        (
            name,
            "OK" if abs(got - want) < 0.01 else "WARN",
            f"{got:.2f} vs {want:.2f} mm",
        )
        for name, got, want in checks
    ]


def _columns(tris: np.ndarray, gx: np.ndarray, gy: np.ndarray) -> dict[int, np.ndarray]:
    """Compute sorted z-crossings of vertical grid lines (gx, gy) with triangles (n, 3, 3)."""
    p0 = gx[1] - gx[0] if len(gx) > 1 else 1.0
    p1 = gy[1] - gy[0] if len(gy) > 1 else 1.0
    ny = len(gy)
    mn, mx = tris[:, :, :2].min(1), tris[:, :, :2].max(1)
    ix0 = np.clip(np.ceil((mn[:, 0] - gx[0]) / p0), 0, len(gx)).astype(int)
    ix1 = np.clip(np.floor((mx[:, 0] - gx[0]) / p0), -1, len(gx) - 1).astype(int)
    iy0 = np.clip(np.ceil((mn[:, 1] - gy[0]) / p1), 0, ny).astype(int)
    iy1 = np.clip(np.floor((mx[:, 1] - gy[0]) / p1), -1, ny - 1).astype(int)
    nxs, nys = np.maximum(ix1 - ix0 + 1, 0), np.maximum(iy1 - iy0 + 1, 0)
    cnt = nxs * nys
    ti = np.repeat(np.arange(len(tris)), cnt)
    k = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt)
    ix = ix0[ti] + k // np.maximum(nys[ti], 1)
    iy = iy0[ti] + k % np.maximum(nys[ti], 1)
    px, py = gx[ix], gy[iy]
    a, b, c = tris[ti, 0], tris[ti, 1], tris[ti, 2]
    den = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (
        a[:, 1] - c[:, 1]
    )
    ok = np.abs(den) > 1e-12
    den = np.where(ok, den, 1.0)
    w0 = (
        (b[:, 1] - c[:, 1]) * (px - c[:, 0]) + (c[:, 0] - b[:, 0]) * (py - c[:, 1])
    ) / den
    w1 = (
        (c[:, 1] - a[:, 1]) * (px - c[:, 0]) + (a[:, 0] - c[:, 0]) * (py - c[:, 1])
    ) / den
    w2 = 1.0 - w0 - w1
    hit = ok & (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
    z = (w0 * a[:, 2] + w1 * b[:, 2] + w2 * c[:, 2])[hit]
    col = (ix * ny + iy)[hit]
    order = np.lexsort((z, col))
    col, z = col[order], z[order]
    cols, starts = np.unique(col, return_index=True)
    return dict(zip(cols.tolist(), np.split(z, starts[1:])))


def overlap_volume(mesh_a, mesh_b, pitch: float) -> tuple[float, int]:
    """Volume (mm3) inside both closed meshes A and B (mm) via column ray parity."""
    lo = np.maximum(mesh_a.bounds[0], mesh_b.bounds[0])
    hi = np.minimum(mesh_a.bounds[1], mesh_b.bounds[1])
    if np.any(hi <= lo):
        return 0.0, 0
    jitter = pitch * np.array([0.1234567, 0.3456789])
    gx = np.arange(lo[0] + pitch / 2, hi[0], pitch) + jitter[0]
    gy = np.arange(lo[1] + pitch / 2, hi[1], pitch) + jitter[1]
    if len(gx) == 0 or len(gy) == 0:
        return 0.0, 0
    cols = []
    for mesh in (mesh_a, mesh_b):
        tris = mesh.triangles
        mn, mx = tris[:, :, :2].min(1), tris[:, :, :2].max(1)
        keep = np.all(mx >= lo[:2], 1) & np.all(mn <= hi[:2], 1)
        cols.append(_columns(tris[keep], gx, gy))
    vol, odd = 0.0, 0
    ca, cb = cols
    for col in ca.keys() & cb.keys():
        za, zb = ca[col], cb[col]
        if len(za) % 2 or len(zb) % 2:
            odd += 1
            continue
        ia, ib = za.reshape(-1, 2), zb.reshape(-1, 2)
        ov = np.minimum(ia[:, None, 1], ib[None, :, 1]) - np.maximum(
            ia[:, None, 0], ib[None, :, 0]
        )
        vol += ov[ov > 0].sum()
    return float(vol * pitch * pitch), odd


def wrong_way_miss(holes: list[list[float]]) -> float:
    """Least hole error (mm) of the pattern turned by 180 deg or put on upside down, shifted to fit best."""
    worst = math.inf
    for sx, sy in ((-1, -1), (-1, 1), (1, -1)):
        for order in permutations(holes):
            shift = [(sx * x - u, sy * y - v) for (x, y), (u, v) in zip(holes, order)]
            spread = max(math.dist(a, b) for a, b in combinations(shift, 2))
            worst = min(worst, spread / 2)
    return worst


def board_checks(cfg: dict, to_world, meshes_mm: dict) -> list[dict]:
    """Mainboard as drawn in KiCad inside the robot; to_world maps torso millimetres to world millimetres."""
    import trimesh

    deck = cfg["deck"]
    parts = board_data.parts()
    size_x, size_y = deck["size"]
    top = deck["height_above_pelvis"] + 1.6
    method = "assembly_checks KiCad file vs CAD"
    gate = []

    def judge(name: str, ok: bool, got, want: str) -> None:
        gate.append(V.judge(f"mainboard: {name}", bool(ok), got, want, method))

    holes = [parts[f"H{i}"] for i in range(1, 5)]
    off = max(
        math.dist((size_x / 2 - h.x, h.y - size_y / 2), want)
        for h, want in zip(holes, deck["mount_holes"], strict=True)
    )
    judge("holes H1..H4 match the board file", off < 0.01, round(off, 3), "< 0.01 mm")
    miss = wrong_way_miss(deck["mount_holes"])
    least = deck["mount_miss_min"]
    judge("fits one way only", miss >= least, round(miss, 2), f">= {least} mm")

    head = cfg["fasteners"]["m3_driver_d"] / 2
    height = deck["part_height"] | deck["plug_height"]
    solid = {
        k: p.courtyard
        for k, p in parts.items()
        if p.courtyard and not k.startswith(("H", "FID"))
    }
    free, ref = min((b.distance(h.x, h.y), k) for h in holes for k, b in solid.items())
    judge(f"screwdriver beside {ref}", free >= head, round(free, 2), f">= {head} mm")

    kit = deck["devkit"]
    mx, my = size_x / 2, size_y / 2 + kit["offset_y"]
    w, h = kit["size"]
    module = board_data.Box(mx - w / 2, my - h / 2, mx + w / 2, my + h / 2)
    unknown = [k for k in parts if k.startswith("J_") and k not in height]
    judge("every connector has a height", not unknown, unknown, "none missing")
    under = {
        k: v
        for k, v in height.items()
        if (box := parts[k].body or parts[k].courtyard) and box.overlaps(module)
    }
    tall = max(under, key=under.__getitem__)
    judge(
        f"{tall} stays below the DevKit",
        under[tall] <= kit["underside"],
        under[tall],
        f"<= {kit['underside']} mm",
    )

    # part or plug with the cable bend above it, and the DevKit, against every mesh around the board
    boxes = {
        k: (b, v + deck["cable_bend"] * (k in deck["plug_height"]))
        for k, v in height.items()
        if (b := parts[k].courtyard)
    }
    boxes["DevKit"] = (module, kit["height"])
    for name, (b, tallness) in boxes.items():
        corners = [
            to_world([deck["center_x"] + size_x / 2 - x, y - size_y / 2, z])
            for x in (b.x0, b.x1)
            for y in (b.y0, b.y1)
            for z in (top, top + tallness)
        ]
        hull = trimesh.convex.convex_hull(np.array(corners))
        hits = {
            n: vol
            for n, mesh in meshes_mm.items()
            if n != "mainboard" and (vol := overlap_volume(hull, mesh, 0.5)[0]) > 0
        }
        worst = max(hits.values(), default=0.0)
        judge(
            f"space for {name}" + "".join(f", hits {n}" for n in hits),
            worst <= OVERLAP_MAX_MM3,
            round(worst, 1),
            f"<= {OVERLAP_MAX_MM3} mm3",
        )
    return gate


def run_all_checks(
    model,
    data,
    cfg: dict,
    world_meshes: dict,
    placements: dict,
    loaded_cad_parts: list[str],
    pose: str,
    pitch: float = 0.5,
) -> list[dict]:
    """Run all applicable checks for whichever parts are loaded in the assembly."""
    import mujoco

    gate: list[dict] = []

    print(f"\n== STL build parameters vs config (pose {pose})")
    for name, status, detail in stale_params(cfg, loaded_cad_parts) + urdf_rows(cfg):
        ok = status == "OK"
        gate.append(
            V.verdict(
                f"stl/urdf {name}",
                V.PASS if ok else V.FAIL,
                detail=f"{status} {detail}",
                method="assembly_checks parameters vs config",
            )
        )
        print(f"{'OK' if ok else 'FAIL':7s} {name:40s} {detail}")

    if {"P01_pelvis_base", "P07_stack_carrier"} <= set(loaded_cad_parts):
        gate.append(
            dfa_checks.check_hole_pattern_poka_yoke(
                "P07 on P01",
                cfg["pelvis"]["inserts"][4:],
                cfg["print"]["m3_clear"],
                "z",
            )
        )
        print(f"{gate[-1]['status']:5s} {gate[-1]['check']}")

    bid = lambda n: mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, n)
    meshes_mm = {n: world_meshes[n][0].copy().apply_scale(1000.0) for n in world_meshes}

    if "P07_stack_carrier" in loaded_cad_parts:
        torso, turn = data.xpos[bid("torso")] * 1000, data.xmat[bid("torso")]
        rows = board_checks(
            cfg, lambda p: torso + turn.reshape(3, 3) @ np.array(p), meshes_mm
        )
        gate += rows
        print("\n== mainboard from KiCad in the robot")
        for row in rows:
            print(f"{row['status']:5s} {row['check']}: {row['measured']}")

    print("\n== placement (world mm): CAD part feature vs MJCF")
    anchor = lambda n: (
        data.xanchor[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, n)] * 1000
    )

    def feat(geom: str, local_mm: list[float]) -> np.ndarray:
        body, pos_mm, mirror = placements[geom]
        local = np.array(local_mm, float) * (1, -1 if mirror else 1, 1) + pos_mm
        return data.xpos[bid(body)] * 1000 + data.xmat[bid(body)].reshape(3, 3) @ local

    legs, pelvis = cfg["legs"], cfg["pelvis"]
    placement_rows = []
    if "P01_pelvis_base" in placements:
        placement_rows.append(
            (
                "P01 plate top",
                feat("P01_pelvis_base", [0, 0, pelvis["thickness"]]),
                data.xpos[bid("torso")] * 1000,
                "torso origin",
            )
        )
    for side, sign in (("l", 1), ("r", -1)):
        if "P01_pelvis_base" in placements:
            placement_rows.append(
                (
                    f"P01 yaw axis {side}",
                    feat(
                        "P01_pelvis_base",
                        [0, sign * legs["hip_spacing"] / 2, pelvis["thickness"]],
                    ),
                    anchor(f"{side}_hip_yaw"),
                    f"{side}_hip_yaw anchor",
                )
            )
        if f"{side}_P04_thigh" in placements:
            placement_rows.append(
                (
                    f"P04 {side} upper axis",
                    feat(f"{side}_P04_thigh", [0, 0, legs["thigh"]]),
                    anchor(f"{side}_hip_pitch"),
                    f"{side}_hip_pitch anchor",
                )
            )
            placement_rows.append(
                (
                    f"P04 {side} lower axis",
                    feat(f"{side}_P04_thigh", [0, 0, 0]),
                    anchor(f"{side}_knee"),
                    f"{side}_knee anchor",
                )
            )
        if f"{side}_P05_shin" in placements:
            placement_rows.append(
                (
                    f"P05 {side} upper axis",
                    feat(f"{side}_P05_shin", [0, 0, legs["shin"]]),
                    anchor(f"{side}_knee"),
                    f"{side}_knee anchor",
                )
            )
            placement_rows.append(
                (
                    f"P05 {side} lower axis",
                    feat(f"{side}_P05_shin", [0, 0, 0]),
                    anchor(f"{side}_ankle"),
                    f"{side}_ankle anchor",
                )
            )
        if f"{side}_P06_foot" in placements:
            placement_rows.append(
                (
                    f"P06 {side} ankle axis",
                    feat(f"{side}_P06_foot", [0, 0, legs["ankle_height"]]),
                    anchor(f"{side}_ankle"),
                    f"{side}_ankle anchor",
                )
            )

    for label, got, want, target in placement_rows:
        dist = float(np.linalg.norm(got - want))
        ok = dist < 0.01
        gate.append(
            V.verdict(
                f"placement {label}",
                V.PASS if ok else V.FAIL,
                round(dist, 3),
                "< 0.01 mm",
                "assembly_checks feature vs MJCF anchor",
            )
        )
        print(f"{'OK' if ok else 'FAIL':5s} {label:24s} d {dist:.3f} mm ({target})")

    print(
        f"\n== interpenetration, pose {pose} (column ray parity, pitch {pitch} mm; mm3)"
    )
    cad_names = [n for n in world_meshes if n in placements]
    other_names = [n for n in world_meshes if n not in placements]

    part_group = lambda n: re.sub(r"_(plate|cheek[fb]|bridge|rear)$", "", n)
    all_names = cad_names + other_names
    for i, name_a in enumerate(all_names):
        for name_b in all_names[i + 1 :]:
            if part_group(name_a) == part_group(name_b):
                continue
            if name_a.startswith("standoff") and name_b in (
                "P07_deck",
                "P01_pelvis_base",
            ):
                continue
            mesh_a, mesh_b = meshes_mm[name_a], meshes_mm[name_b]
            if not (
                np.all(mesh_a.bounds[1] > mesh_b.bounds[0])
                and np.all(mesh_b.bounds[1] > mesh_a.bounds[0])
            ):
                continue
            vol, odd = overlap_volume(mesh_a, mesh_b, pitch)
            both_cad = name_a in cad_names and name_b in cad_names
            if both_cad:
                verdict = judge_overlap(name_a, name_b, vol)
                if odd and verdict["status"] == V.PASS:
                    verdict = dict(
                        verdict, status=V.WARN, detail=f"{odd} odd columns skipped"
                    )
                gate.append(verdict)
                status = "OK" if verdict["status"] == V.PASS else verdict["status"]
                note = f"  {verdict['detail']}" if verdict["detail"] else ""
            elif vol > OVERLAP_MAX_MM3 and any(
                n.endswith("_servo") for n in (name_a, name_b)
            ):
                # Without the local reference mesh the servo is a rough box: flag only.
                boxed = min(len(mesh_a.faces), len(mesh_b.faces)) <= 12
                status = V.WARN if boxed else V.FAIL
                note = f"  ({odd} odd columns skipped)"
                gate.append(
                    V.verdict(
                        f"overlap {name_a} x {name_b}",
                        status,
                        round(vol, 1),
                        f"<= {OVERLAP_MAX_MM3} mm3",
                        "assembly_checks column ray parity",
                        note.strip(),
                    )
                )
            else:
                status = "info" if vol > 1.0 else "clear"
                note = f"  ({odd} odd columns skipped)" if odd else ""
            print(f"{status:5s} {name_a:24s} x {name_b:24s} {vol:9.1f}{note}")

    return gate


def selftest() -> int:
    """Known-answer test of the ray-parity overlap integrator and verdict rules."""
    import trimesh

    cube_a = trimesh.creation.box(extents=[10, 10, 10])
    cube_b = cube_a.copy().apply_translation([5, 0, 0])
    cube_c = cube_a.copy().apply_translation([10.5, 0, 0])
    sphere = trimesh.creation.icosphere(subdivisions=4, radius=10)
    outer = trimesh.creation.box(extents=[20, 20, 20])

    ok = True
    cases = (
        ("cubes 5 mm offset", (cube_a, cube_b), 500.0, 0.01),
        ("sphere in cube", (sphere, outer), sphere.volume, 0.01),
        ("disjoint cubes", (cube_a, cube_c), 0.0, 0.0),
    )
    for label, (mesh_a, mesh_b), want, tol in cases:
        vol, odd = overlap_volume(mesh_a, mesh_b, 0.25)
        good = abs(vol - want) <= tol * max(want, 1.0) and odd == 0
        ok &= good
        print(
            f"{'OK' if good else 'FAIL':4s} {label:20s} {vol:9.1f} mm3 (want {want:.1f})"
        )

    square = [[25.0, -40.0], [-25.0, -40.0], [25.0, 40.0], [-25.0, 40.0]]
    keyed = [[25.0, -40.0], [-25.0, -37.0], [25.0, 40.0], [-25.0, 40.0]]
    for holes, want in ((square, 0.0), (keyed, 1.5)):
        got = wrong_way_miss(holes)
        ok &= abs(got - want) < 1e-6
        print(f"{'OK' if abs(got - want) < 1e-6 else 'FAIL':4s} wrong way miss {got}")

    WARN_OVERLAPS[("ta", "tb")] = "Oxx"
    for args, want in (
        (("x", "y", 0.4), V.PASS),
        (("x", "y", 5.0), V.FAIL),
        (("tb", "ta", 93.0), V.WARN),
        (("ta", "tb", 0.0), V.PASS),
    ):
        got = judge_overlap(*args)["status"]
        ok &= got == want
        print(
            f"{'OK' if got == want else 'FAIL':4s} overlap verdict {args} -> {got} (want {want})"
        )
    del WARN_OVERLAPS[("ta", "tb")]

    print(f"assembly_checks selftest: {'OK' if ok else 'FAILED'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else 0)
