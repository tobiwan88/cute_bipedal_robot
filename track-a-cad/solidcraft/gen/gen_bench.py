"""Writes ../P11a_bench_clamp.json and ../P11b_bench_leg_mount.json (DFM 2026-12-03 A4, B13, B14, C4)."""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(HERE, "..") + "/"
sys.path.insert(0, HERE)
from gen_pelvis import (
    PAD_PARAMS,
    pad_relief,
    pocket_derived,
    pocket_params,
    servo_seat_check,
)


def box(name, L, W, H, c, op="join", **kw):
    p = {
        "length": L,
        "width": W,
        "height": H,
        "center": c,
        "operation": op,
        "name": name,
    }
    p.update(kw)
    return {"command": "solid.box", "params": p}


def cyl(name, d, h, base, op, axis=(0, 0, 1)):
    return {
        "command": "solid.cylinder",
        "params": {
            "diameter": d,
            "height": h,
            "base": base,
            "axis": list(axis),
            "operation": op,
            "name": name,
        },
    }


# ---------------- P11a clamp. Frame: jaw tip +X, desk edge between the jaws, post socket at -X opening up.
pa = [
    "bench.post",
    "bench.socket_clearance",
    "bench.clamp_jaw[0]",
    "bench.clamp_jaw[1]",
    "bench.clamp_jaw[2]",
    "bench.clamp_spine",
    "bench.clamp_desk_max",
    "bench.clamp_socket_block[0]",
    "bench.clamp_socket_block[1]",
    "bench.clamp_screw_x",
    "print.m8_clear",
    "print.m8_nut_af",
    "print.m8_nut_h",
    "print.m5_clear",
]
da = [
    ["jl", "bench_clamp_jaw_0", "jaw length"],
    ["jw", "bench_clamp_jaw_1", "jaw width (y)"],
    ["jt", "bench_clamp_jaw_2", "jaw thickness"],
    ["zu", "jt + bench_clamp_desk_max", "upper jaw underside"],
    ["ztop", "zu + jt", "top"],
    ["sb", "bench_clamp_socket_block_0", "socket block length (x)"],
    ["zs", "ztop - bench_clamp_socket_block_1", "socket block bottom"],
    ["sk", "bench_post + 2*bench_socket_clearance", "socket width"],
    ["xs", "-sb/2", "socket centre x"],
]
sa = [
    box("LowerJaw", "jl", "jw", "jt", ["jl/2", 0, "jt/2"], op="new", body_name="Part"),
    box(
        "Spine",
        "bench_clamp_spine",
        "jw",
        "zu - jt + 2 mm",
        ["bench_clamp_spine/2", 0, "(jt + zu)/2"],
    ),
    box("UpperJaw", "jl", "jw", "jt", ["jl/2", 0, "zu + jt/2"]),
    box(
        "SocketBlock",
        "sb + 1 mm",
        "jw",
        "ztop - zs",
        ["-sb/2 + 0.5 mm", 0, "(zs + ztop)/2"],
    ),
    box(
        "Socket",
        "sk",
        "sk",
        "ztop - zs - (sb - sk)/2 + 1 mm",
        ["xs", 0, "ztop - (ztop - zs - (sb - sk)/2)/2 + 0.5 mm"],
        op="cut",
    ),
    cyl(
        "ClampScrew",
        "print_m8_clear",
        "jt + 2 mm",
        ["bench_clamp_screw_x", 0, "-1 mm"],
        "cut",
    ),
    {
        "command": "sketch.create",
        "params": {
            "plane": {
                "origin": ["bench_clamp_screw_x", 0, "jt - print_m8_nut_h"],
                "x_dir": [1, 0, 0],
                "y_dir": [0, 1, 0],
            },
            "name": "NutTrapSk",
        },
    },
    {
        "command": "sketch.polygon.circumscribed",
        "params": {
            "center": [0, 0],
            "diameter": "print_m8_nut_af",
            "sides": 6,
            "angle": 0,
        },
    },
    {"command": "sketch.finish", "params": {}},
    {
        "command": "solid.extrude",
        "params": {
            "sketch": "NutTrapSk",
            "distance": "print_m8_nut_h + 1 mm",
            "operation": "cut",
            "name": "NutTrap",
        },
    },
    cyl(
        "TNutScrew",
        "print_m5_clear",
        "(jw - sk)/2 + 2 mm",
        ["xs", "-jw/2 - 1 mm", "ztop - 12 mm"],
        "cut",
        axis=(0, 1, 0),
    ),
]
ca = [
    {
        "name": "nut trap opens on the jaw top (material under the nut)",
        "steps": [
            box(
                "ko",
                "print_m8_nut_af",
                "print_m8_nut_af",
                "jt - print_m8_nut_h - 0.1 mm",
                ["bench_clamp_screw_x", 0, "(jt - print_m8_nut_h - 0.1 mm)/2"],
                op="cut",
                targets=["Part"],
            )
        ],
        "kind": "hits",
        "min_mm3": 500,
    },
    {
        "name": "2020 post fits the socket",
        "kind": "clear",
        "steps": [
            box(
                "ko",
                "bench_post",
                "bench_post",
                "25 mm",
                ["xs", 0, "ztop - 12.5 mm + 0.01 mm"],
                op="cut",
                targets=["Part"],
            )
        ],
    },
]
with open(R + "P11a_bench_clamp.json", "w") as stream:
    json.dump(
        {
            "part": "P11a_bench_clamp",
            "doc": "P11a desk clamp (bench, PETG). Desk edge between the jaws (up to bench.clamp_desk_max), M8 clamp screw up through the lower jaw with the nut trap opening on the jaw top face so jaw material carries the nut (DFM A4); 2020 post socket opening up, held by one M5 through one wall into a drop-in T-nut (DFM B13). Print Y-down.",
            "params": pa,
            "derived": da,
            "steps": sa,
            "checks": ca,
        },
        stream,
        indent=1,
    )

# ---------------- P11b leg mount. Frame: yaw axis vertical at the origin, plate underside z = 0.
pb = [
    "bench.post",
    "bench.socket_clearance",
    "bench.mount_plate[0]",
    "bench.mount_plate[1]",
    "bench.mount_plate[2]",
    "bench.mount_plate_x0",
    "bench.mount_block[0]",
    "bench.mount_block[1]",
    "bench.mount_block[2]",
    "bench.mount_block_x0",
    "bench.mount_socket_depth",
    "print.m5_clear",
    "print.clearance",
    "print.m2_clear",
    "fasteners.m2_grip",
    "fasteners.m2_head_d",
    "servo_sts3215.body[0]",
    "servo_sts3215.body[1]",
    "servo_sts3215.axis_from_shaft_end",
    "servo_sts3215.spline_boss_d",
    "servo_sts3215.mount_grid_top[0]",
    "servo_sts3215.mount_grid_top[1]",
    "servo_sts3215.mount_grid_axis_offset",
    "pelvis.horn_hole_d",
    "pelvis.yaw_wall",
    "pelvis.yaw_wall_height",
]
pb += [k for k in pocket_params(cap_boss=False) + PAD_PARAMS if k not in pb]
db = [
    ["T", "bench_mount_plate_2", "plate thickness"],
    ["py", "bench_mount_plate_1/2", "plate half width"],
    *pocket_derived(cap_boss=False),
    ["sk", "bench_post + 2*bench_socket_clearance", "socket width"],
    ["bxc", "bench_mount_block_x0 + bench_mount_block_0/2", "block centre x"],
    ["byc", "py + bench_mount_block_1/2", "block / socket centre y"],
]
sb = [
    box(
        "Plate",
        "bench_mount_plate_0",
        "bench_mount_plate_1",
        "T",
        ["bench_mount_plate_x0 + bench_mount_plate_0/2", 0, "T/2"],
        op="new",
        body_name="Part",
    ),
    box(
        "YawWalls",
        "xb - xa + 2*pelvis_yaw_wall",
        "2*(hw + pelvis_yaw_wall)",
        "pelvis_yaw_wall_height",
        ["(xa + xb)/2", 0, "T + pelvis_yaw_wall_height/2"],
    ),
    box(
        "PostBlock",
        "bench_mount_block_0",
        "bench_mount_block_1 + 1 mm",
        "bench_mount_block_2",
        ["bxc", "byc - 0.5 mm", "bench_mount_block_2/2"],
    ),
    box(
        "YawPocket",
        "xb - xa",
        "2*hw",
        "pelvis_yaw_wall_height + 1 mm",
        ["(xa + xb)/2", 0, "T + pelvis_yaw_wall_height/2 + 0.5 mm"],
        op="cut",
    ),
    cyl("HornHole", "pelvis_horn_hole_d", "T + 2 mm", [0, 0, "-1 mm"], "cut"),
]
sb.append(pad_relief("HornPadRelief", 0))
for gy, yexp in (
    ("p", "servo_mount_grid_top_1/2"),
    ("m", "-servo_mount_grid_top_1/2"),
):
    xexp = "-servo_mount_grid_axis_offset - servo_mount_grid_top_0"
    sb.append(
        cyl(f"YawM2{gy}", "print_m2_clear", "T + 2 mm", [xexp, yexp, "-1 mm"], "cut")
    )
    sb.append(
        cyl(
            f"YawM2Head{gy}",
            "fasteners_m2_head_d",
            "T - fasteners_m2_grip + 1 mm",
            [xexp, yexp, "-1 mm"],
            "cut",
        )
    )
# The plate is as thin as P01 so that P02 turns below it; two ribs carry the leg moment into the post block.
for k, sx in (("Rear", "-"), ("Front", "+")):
    sb.append(
        box(
            f"Rib{k}",
            "pelvis_yaw_wall",
            "py - hw",
            "pelvis_yaw_wall_height",
            [
                f"bxc {sx} (bench_mount_block_0 - pelvis_yaw_wall)/2",
                "(py + hw + pelvis_yaw_wall)/2",
                "T + pelvis_yaw_wall_height/2",
            ],
        )
    )
sb += [
    box(
        "Socket",
        "sk",
        "sk",
        "bench_mount_socket_depth + 1 mm",
        ["bxc", "byc", "(bench_mount_socket_depth - 1 mm)/2"],
        op="cut",
    ),
    cyl(
        "TNutScrew",
        "print_m5_clear",
        "(bench_mount_block_1 - sk)/2 + 2 mm",
        ["bxc", "py - 1 mm", "bench_mount_socket_depth/2"],
        "cut",
        axis=(0, 1, 0),
    ),
]
cb = [
    {
        "name": "yaw servo with horn drops into the pocket onto its lands",
        "kind": "clear",
        "steps": servo_seat_check(0),
    },
    {
        "name": "2020 post enters from below",
        "kind": "clear",
        "steps": [
            box(
                "ko",
                "bench_post",
                "bench_post",
                "bench_mount_socket_depth + 40 mm",
                ["bxc", "byc", "(bench_mount_socket_depth - 40 mm)/2 - 0.01 mm"],
                op="cut",
                targets=["Part"],
            )
        ],
    },
]
with open(R + "P11b_bench_leg_mount.json", "w") as stream:
    json.dump(
        {
            "part": "P11b_bench_leg_mount",
            "doc": "P11b bench leg mount (PETG). Holds one yaw servo shaft-down like P01 so a single leg hangs free; post block beside it standing on the bed (z 0..mount_block[2]) with the 2020 socket opening at z = 0, one M5 through one wall into a drop-in T-nut (DFM B13). Print flat.",
            "params": pb,
            "derived": db,
            "steps": sb,
            "checks": cb,
        },
        stream,
        indent=1,
    )
