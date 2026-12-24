"""Writes ../P01_pelvis_base.json and ../P01c_yaw_servo_cap.json (generated, not in git; sc_build.py runs this script first).

Also the one definition of the yaw pocket and cap boss positions (`pocket_params`, `pocket_derived`), imported by
gen_shell.py (P08 keep-outs) and gen_bench.py (P11b), so the formulas exist once.
"""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(HERE, "..") + "/"
CONFIG = os.path.join(HERE, "..", "..", "..", "config", "bunny.json")


def pocket_params(cap_boss=True):
    """Config keys that pocket_derived() reads (add the ones a recipe does not list yet)."""
    p = [
        "servo_sts3215.body[0]",
        "servo_sts3215.body[1]",
        "servo_sts3215.axis_from_shaft_end",
        "servo_sts3215.measured.axis_from_end_approx",
        "print.clearance",
    ]
    return p + (
        ["pelvis.yaw_wall", "pelvis.cap_boss[0]", "pelvis.cap_boss_wall_overlap"]
        if cap_boss
        else []
    )


def pocket_derived(cap_boss=True):
    """Yaw servo pocket (servo shaft-down, yaw axis at x 0) and the two cap boss column x positions, as derived
    SolidCraft parameters: hw, xa, xb [, cbx0, cbx1]. Shared by P01, P01c, P08 and P11b."""
    d = [
        ["hw", "servo_body_1/2 + print_clearance", "yaw pocket half width (y)"],
        [
            "xa",
            "-(servo_body_0 - servo_measured_axis_from_end_approx) - print_clearance",
            "yaw pocket -X end",
        ],
        ["xb", "servo_axis_from_shaft_end + print_clearance", "yaw pocket +X end"],
    ]
    if cap_boss:
        d += [
            [
                "cbx0",
                "xa - pelvis_yaw_wall - pelvis_cap_boss_0/2 + pelvis_cap_boss_wall_overlap",
                "cap boss column x, rear (overlaps the pocket wall)",
            ],
            [
                "cbx1",
                "xb + pelvis_yaw_wall + pelvis_cap_boss_0/2 - pelvis_cap_boss_wall_overlap",
                "cap boss column x, front (overlaps the pocket wall)",
            ],
        ]
    return d


PAD_PARAMS = [
    "servo_sts3215.horn_diameter",
    "servo_sts3215.measured.mount_land_span",
    "servo_sts3215.measured.max_housing_thickness",
    "servo_sts3215.measured.front_pad_width",
]


def pad_relief(name, y):
    """Recess for the raised pad beside the horn, so the servo sits on its mounting lands (plate top z = T)."""
    depth = "(servo_measured_max_housing_thickness - servo_measured_mount_land_span)/2 + print_clearance"
    return box(
        name,
        "-xa",
        "servo_measured_front_pad_width + 2*print_clearance",
        f"{depth} + 1 mm",
        ["xa/2", y, f"T + (1 mm - ({depth}))/2"],
        op="cut",
    )


def servo_seat_check(y):
    """Servo dropped from above: case on its lands, raised pad below them, horn through the plate."""
    pad = "(servo_measured_max_housing_thickness - servo_measured_mount_land_span)/2"
    return [
        box(
            "koCase",
            "servo_body_0",
            "servo_body_1",
            "40 mm",
            ["(xa + xb)/2", y, "T + 20 mm"],
            op="cut",
            targets=["Part"],
        ),
        box(
            "koPad",
            "-xa - print_clearance",
            "servo_measured_front_pad_width",
            "40 mm",
            ["(xa + print_clearance)/2", y, f"T - {pad} + 20 mm"],
            op="cut",
            targets=["Part"],
        ),
        cyl(
            "koHorn",
            "servo_horn_diameter",
            "T + 40 mm",
            [0, y, "-1 mm"],
            "cut",
        ),
    ]


def num(v):
    """JSON number for a pick: integral floats as int (keeps the recipe text stable)."""
    return int(v) if float(v).is_integer() else v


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


def cyl(name, d, h, base, op, axis=None):
    if axis is None:
        axis = [0, 0, 1]
    return {
        "command": "solid.cylinder",
        "params": {
            "diameter": d,
            "height": h,
            "base": base,
            "axis": axis,
            "operation": op,
            "name": name,
        },
    }


def main():
    with open(CONFIG) as config_file:
        PV = json.load(config_file)["pelvis"]
    params = [
        "legs.hip_spacing",
        "pelvis.width_y",
        "pelvis.depth_x",
        "pelvis.thickness",
        "pelvis.corner_r",
        "pelvis.horn_hole_d",
        "pelvis.battery_bay[0]",
        "pelvis.battery_bay[1]",
        "pelvis.yaw_wall",
        "pelvis.yaw_wall_height",
        "pelvis.rail_height",
        "pelvis.rail_wall",
        "pelvis.insert_boss[0]",
        "pelvis.insert_boss[1]",
        "pelvis.rib[0]",
        "pelvis.rib[1]",
        "pelvis.rib_x[0]",
        "pelvis.rib_x[1]",
        "pelvis.edge_rib.x",
        "pelvis.edge_rib.width",
        "pelvis.edge_rib.length_y",
        "pelvis.edge_rib.front_h",
        "pelvis.edge_rib.rear_h",
        "pelvis.cap_boss[0]",
        "pelvis.cap_boss[1]",
        "pelvis.cap_boss_dy[0]",
        "pelvis.cap_boss_dy[1]",
        "pelvis.cable_pass[0]",
        "pelvis.cable_pass[1]",
        "pelvis.cable_pass[2]",
        "pelvis.strap_slot[0]",
        "pelvis.strap_slot[1]",
        "pelvis.strap_slot[2]",
        "pelvis.strap_slot[3]",
        "servo_sts3215.body[0]",
        "servo_sts3215.body[1]",
        "servo_sts3215.main_body_height",
        "servo_sts3215.axis_from_shaft_end",
        "servo_sts3215.mount_grid_top[0]",
        "servo_sts3215.mount_grid_top[1]",
        "servo_sts3215.mount_grid_axis_offset",
        "servo_sts3215.spline_boss_d",
        "print.clearance",
        "print.insert_hole_m3",
        "print.m2_clear",
        "print.m3_clear",
        "fasteners.m2_grip",
        "fasteners.m2_head_d",
        "fasteners.m3_grip",
        "fasteners.m3_head_d",
    ]
    params += [k for k in pocket_params() + PAD_PARAMS if k not in params]
    params += [f"pelvis.inserts[{i}][{j}]" for i in range(8) for j in range(2)]
    derived = (
        [
            ["T", "pelvis_thickness", "plate thickness, plate top z"],
            ["hs", "legs_hip_spacing/2", "yaw axis |y|"],
        ]
        + pocket_derived()
        + [
            [
                "wh",
                "servo_main_body_height + print_clearance",
                "pocket wall height above the plate (cap seat)",
            ],
            [
                "yrail",
                "pelvis_battery_bay_1/2 + pelvis_rail_wall",
                "rail outer face |y|",
            ],
            ["yin", "hs - hw - pelvis_yaw_wall", "pocket inner wall face |y|"],
            [
                "ys0",
                "pelvis_battery_bay_1/2 + pelvis_strap_slot_3",
                "strap slot inner |y|",
            ],
        ]
    )
    st = [
        box(
            "Plate",
            "pelvis_depth_x",
            "pelvis_width_y",
            "T",
            [0, 0, "T/2"],
            op="new",
            body_name="Part",
        )
    ]
    # corner fillet picks: one point on each vertical plate corner edge, evaluated from config at generation time
    # (a pick snaps to the nearest edge; rerun this script after a plate size change)
    px, py, pz = (
        num(PV["depth_x"] / 2),
        num(PV["width_y"] / 2),
        num(PV["thickness"] / 2),
    )
    st.append(
        {
            "command": "solid.fillet",
            "params": {
                "edges": [[px, py, pz], [-px, py, pz], [px, -py, pz], [-px, -py, pz]],
                "radius": "pelvis_corner_r",
                "name": "PlateCorners",
            },
        }
    )
    for s, n in ((1, "L"), (-1, "R")):
        y0 = f"{'' if s > 0 else '-'}hs"
        st.append(
            box(
                f"YawWalls{n}",
                "xb - xa + 2*pelvis_yaw_wall",
                "2*(hw + pelvis_yaw_wall)",
                "pelvis_yaw_wall_height",
                ["(xa + xb)/2", y0, "T + pelvis_yaw_wall_height/2"],
            )
        )
        # the rear outer pocket corner would touch the curved shell
        st.append(
            {
                "command": "solid.fillet",
                "params": {
                    "edges": [
                        [
                            "xa - pelvis_yaw_wall",
                            f"{'' if s > 0 else '-'}(hs + hw + pelvis_yaw_wall)",
                            "T + pelvis_yaw_wall_height/2",
                        ]
                    ],
                    "radius": "pelvis_yaw_wall",
                    "name": f"YawCorner{n}",
                },
            }
        )
        for k, x, dy in (
            ("Rear", "cbx0", "pelvis_cap_boss_dy_0"),
            ("Front", "cbx1", "pelvis_cap_boss_dy_1"),
        ):
            st.append(
                cyl(
                    f"CapBoss{k}{n}",
                    "pelvis_cap_boss_0",
                    "wh",
                    [x, f"{'' if s > 0 else '-'}(hs + {dy})", "T"],
                    "join",
                )
            )
    for s, n in ((1, "L"), (-1, "R")):
        sg = "" if s > 0 else "-"
        st.append(
            box(
                f"Rail{n}",
                "pelvis_battery_bay_0",
                "pelvis_rail_wall",
                "pelvis_rail_height",
                [
                    0,
                    f"{sg}(pelvis_battery_bay_1/2 + pelvis_rail_wall/2)",
                    "T + pelvis_rail_height/2",
                ],
            )
        )
        for i in (0, 1):
            # + 1 mm: the rib runs 1 mm into the rail (hidden in the union, construction overlap)
            st.append(
                box(
                    f"Rib{i}{n}",
                    "pelvis_rib_0",
                    "yin - yrail + 1 mm",
                    "pelvis_rib_1",
                    [f"pelvis_rib_x_{i}", f"{sg}(yrail + yin)/2", "T + pelvis_rib_1/2"],
                )
            )
    for n, sg in (("Front", ""), ("Rear", "-")):
        h = f"pelvis_edge_rib_{n.lower()}_h"
        st.append(
            box(
                f"EdgeRib{n}",
                "pelvis_edge_rib_width",
                "pelvis_edge_rib_length_y",
                h,
                [f"{sg}pelvis_edge_rib_x", 0, f"T + {h}/2"],
            )
        )
    # inserts[0..3]: shell screws from below, the inserts sit in the P08 tabs; inserts[4..7]: P07 feet
    for i in range(8):
        st.append(
            cyl(
                f"InsertBoss{i}",
                "pelvis_insert_boss_0",
                "pelvis_insert_boss_1",
                [f"pelvis_inserts_{i}_0", f"pelvis_inserts_{i}_1", "T"],
                "join",
            )
        )
    # cuts (+ 1 mm / + 2 mm / - 1 mm on through cuts: overshoot past the faces, construction only)
    for s, n in ((1, "L"), (-1, "R")):
        y0 = f"{'' if s > 0 else '-'}hs"
        sg = "" if s > 0 else "-"
        st.append(
            box(
                f"YawPocket{n}",
                "xb - xa",
                "2*hw",
                "pelvis_yaw_wall_height + 1 mm",
                ["(xa + xb)/2", y0, "T + pelvis_yaw_wall_height/2 + 0.5 mm"],
                op="cut",
            )
        )
        st.append(
            cyl(
                f"HornHole{n}",
                "pelvis_horn_hole_d",
                "T + 2 mm",
                [0, y0, "-1 mm"],
                "cut",
            )
        )
        st.append(pad_relief(f"HornPadRelief{n}", y0))
        for gy, yexp in (
            ("p", "+ servo_mount_grid_top_1/2"),
            ("m", "- servo_mount_grid_top_1/2"),
        ):
            st.append(
                cyl(
                    f"YawM2{gy}{n}",
                    "print_m2_clear",
                    "T + 2 mm",
                    [
                        "-servo_mount_grid_axis_offset - servo_mount_grid_top_0",
                        f"{y0} {yexp}",
                        "-1 mm",
                    ],
                    "cut",
                )
            )
            st.append(
                cyl(
                    f"YawM2Head{gy}{n}",
                    "fasteners_m2_head_d",
                    "T - fasteners_m2_grip + 1 mm",
                    [
                        "-servo_mount_grid_axis_offset - servo_mount_grid_top_0",
                        f"{y0} {yexp}",
                        "-1 mm",
                    ],
                    "cut",
                )
            )
        st.append(
            box(
                f"CablePass{n}",
                "pelvis_cable_pass_1",
                "pelvis_cable_pass_2",
                "T + 2 mm",
                ["pelvis_cable_pass_0 + pelvis_cable_pass_1/2", y0, "T/2"],
                op="cut",
            )
        )
        for k, x, dy in (
            ("Rear", "cbx0", "pelvis_cap_boss_dy_0"),
            ("Front", "cbx1", "pelvis_cap_boss_dy_1"),
        ):
            st.append(
                cyl(
                    f"CapInsert{k}{n}",
                    "print_insert_hole_m3",
                    "pelvis_cap_boss_1 + 1 mm",
                    [
                        x,
                        f"{'' if s > 0 else '-'}(hs + {dy})",
                        "T + wh - pelvis_cap_boss_1",
                    ],
                    "cut",
                )
            )
        for sx, k in (("", "F"), ("-", "B")):
            st.append(
                box(
                    f"StrapSlot{k}{n}",
                    "pelvis_strap_slot_1",
                    "pelvis_strap_slot_2",
                    "T + 2 mm",
                    [
                        f"{sx}pelvis_strap_slot_0",
                        f"{sg}(ys0 + pelvis_strap_slot_2/2)",
                        "T/2",
                    ],
                    op="cut",
                )
            )
    top = "T + pelvis_insert_boss_1"
    for i in range(4):
        at = [f"pelvis_inserts_{i}_0", f"pelvis_inserts_{i}_1", "-1 mm"]
        st += [
            cyl(f"ShellScrew{i}", "print_m3_clear", f"{top} + 2 mm", at, "cut"),
            cyl(
                f"ShellHead{i}",
                "fasteners_m3_head_d",
                f"{top} - fasteners_m3_grip + 1 mm",
                at,
                "cut",
            ),
        ]
    for i in range(4, 8):
        st.append(
            cyl(
                f"InsertHole{i}",
                "print_insert_hole_m3",
                "pelvis_insert_boss_1 + 1 mm",
                [f"pelvis_inserts_{i}_0", f"pelvis_inserts_{i}_1", "T"],
                "cut",
            )
        )
    checks = [
        {
            "name": "yaw servo with horn drops into each pocket onto its lands",
            "kind": "clear",
            "steps": [step for y in ("hs", "-hs") for step in servo_seat_check(y)],
        },
        {
            "name": "shell screws reach the shell tabs from below",
            "kind": "clear",
            "steps": [
                {
                    "command": "solid.cylinder",
                    "params": {
                        "diameter": d,
                        "height": h,
                        "base": [f"pelvis_inserts_{i}_0", f"pelvis_inserts_{i}_1", 0],
                        "axis": [0, 0, 1],
                        "operation": "cut",
                        "targets": ["Part"],
                    },
                }
                for i in range(4)
                for d, h in (
                    ("3 mm", top),
                    ("5.6 mm", f"{top} - fasteners_m3_grip"),
                )
            ],
        },
    ]
    rec = {
        "part": "P01_pelvis_base",
        "doc": "P01 pelvis base (DFM 2026-12-03 B9-B11). Frame: plate underside z = 0, +X forward, yaw axes vertical at (0, +-legs_hip_spacing/2). Yaw servos stand shaft-down in pockets whose walls rise to main_body_height + clearance and carry the P01c cap (2 M3 inserts per pocket). Ribs along Y from the battery rails to the pocket walls. The servo sits on its mounting lands; the horn is fitted before and passes the plate together with the P02 seat boss. Far M2 pair only. Deck standoff bosses inserts[4..7]: main board envelope, board mounting open (PD-4).",
        "params": params,
        "derived": derived,
        "steps": st,
        "checks": checks,
    }
    with open(R + "P01_pelvis_base.json", "w") as out:
        json.dump(rec, out, indent=1)
    # cap
    cparams = [
        "servo_sts3215.body[0]",
        "servo_sts3215.body[1]",
        "servo_sts3215.axis_from_shaft_end",
        "print.clearance",
        "print.m3_clear",
        "pelvis.yaw_wall",
        "pelvis.cap_boss[0]",
        "pelvis.cap_boss_dy[0]",
        "pelvis.cap_boss_dy[1]",
        "pelvis.cap_thickness",
        "pelvis.cap_rim",
        "servo_sts3215.connector_socket[1]",
        "servo_sts3215.connector_socket_z",
        "servo_sts3215.measured.rear_pad[0]",
        "servo_sts3215.measured.rear_pad[1]",
        "pelvis.cap_rib[0]",
        "pelvis.cap_rib[1]",
    ]
    cparams += [k for k in pocket_params() if k not in cparams]
    cder = pocket_derived() + [
        ["t", "pelvis_cap_thickness", "cap thickness"],
        [
            "wx0",
            "-(servo_connector_socket_z + servo_connector_socket_1/2 + servo_measured_rear_pad_1) - print_clearance",
            "window end behind the raised rear pad",
        ],
        ["wx1", "xb - pelvis_cap_rim", "window end past the rear pin"],
    ]
    cst = [
        box(
            "CapPlate",
            "xb - xa + 2*pelvis_yaw_wall",
            "2*(hw + pelvis_yaw_wall)",
            "t",
            ["(xa + xb)/2", 0, "t/2"],
            op="new",
            body_name="Part",
        ),
        cyl(
            "EarRear",
            "pelvis_cap_boss_0",
            "t",
            ["cbx0", "pelvis_cap_boss_dy_0", 0],
            "join",
        ),
        cyl(
            "EarFront",
            "pelvis_cap_boss_0",
            "t",
            ["cbx1", "pelvis_cap_boss_dy_1", 0],
            "join",
        ),
        box(
            "RibL",
            "xb - xa + 2*pelvis_yaw_wall",
            "pelvis_cap_rib_0",
            "pelvis_cap_rib_1",
            [
                "(xa + xb)/2",
                "hw + pelvis_yaw_wall - pelvis_cap_rib_0/2",
                "t + pelvis_cap_rib_1/2",
            ],
        ),
        box(
            "RibR",
            "xb - xa + 2*pelvis_yaw_wall",
            "pelvis_cap_rib_0",
            "pelvis_cap_rib_1",
            [
                "(xa + xb)/2",
                "-(hw + pelvis_yaw_wall - pelvis_cap_rib_0/2)",
                "t + pelvis_cap_rib_1/2",
            ],
        ),
        box(
            "ConnectorWindow",
            "wx1 - wx0",
            "servo_measured_rear_pad_0 + 2*print_clearance",
            "t + 2 mm",
            ["(wx0 + wx1)/2", 0, "t/2"],
            op="cut",
        ),
        cyl(
            "ScrewRear",
            "print_m3_clear",
            "t + 2 mm",
            ["cbx0", "pelvis_cap_boss_dy_0", "-1 mm"],
            "cut",
        ),
        cyl(
            "ScrewFront",
            "print_m3_clear",
            "t + 2 mm",
            ["cbx1", "pelvis_cap_boss_dy_1", "-1 mm"],
            "cut",
        ),
    ]
    crec = {
        "part": "P01c_yaw_servo_cap",
        "doc": "P01c yaw servo cap (DFM B9): plate + two ribs along X (bending stiffness between the two screws), bolts onto the two P01 boss columns of a pocket (2 x M3 into inserts) and takes the leg load in compression on the servo's upper face. Frame: yaw axis at the origin, cap underside z = 0 = boss column top = P01 plate top + servo main_body_height + print.clearance (the seat sits print.clearance above the servo top until the screws pull it down; the pocket walls end lower, at plate top + yaw_wall_height, and only locate the servo). The window clears the raised rear pad and the connectors, so the cap presses on the mounting lands. Drawn for the left (+Y) pocket; print one as is and one mirrored in Y for the right pocket.",
        "params": cparams,
        "derived": cder,
        "steps": cst,
    }
    with open(R + "P01c_yaw_servo_cap.json", "w") as out:
        json.dump(crec, out, indent=1)


if __name__ == "__main__":
    main()
