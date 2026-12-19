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
            "-(servo_body_0 - servo_axis_from_shaft_end) - print_clearance",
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
    ]
    params += [k for k in pocket_params() if k not in params]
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
    # inserts[0..3]: P08 shell tabs; inserts[4..7]: P07 deck standoffs (main board envelope), board mounting open (PD-4)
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
        for gx, xexp in (
            ("A", "-servo_mount_grid_axis_offset"),
            ("B", "-servo_mount_grid_axis_offset - servo_mount_grid_top_0"),
        ):
            for gy, yexp in (
                ("p", "+ servo_mount_grid_top_1/2"),
                ("m", "- servo_mount_grid_top_1/2"),
            ):
                st.append(
                    cyl(
                        f"YawM2{gx}{gy}{n}",
                        "print_m2_clear",
                        "T + 2 mm",
                        [xexp, f"{y0} {yexp}", "-1 mm"],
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
    for i in range(8):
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
            "name": "yaw servo body fits each pocket",
            "kind": "clear",
            "steps": [
                {
                    "command": "solid.box",
                    "params": {
                        "length": "servo_body_0",
                        "width": "servo_body_1",
                        "height": "servo_main_body_height",
                        "center": [
                            "(xa + xb)/2",
                            f"{y}",
                            "T + servo_main_body_height/2",
                        ],
                        "operation": "cut",
                        "targets": ["Part"],
                    },
                }
                for y in ("hs", "-hs")
            ],
        },
        {
            "name": "spline boss passes the horn holes",
            "kind": "clear",
            "steps": [
                {
                    "command": "solid.cylinder",
                    "params": {
                        "diameter": "servo_spline_boss_d",
                        "height": "T + 2 mm",
                        "base": [0, y, "-1 mm"],
                        "operation": "cut",
                        "targets": ["Part"],
                    },
                }
                for y in ("hs", "-hs")
            ],
        },
    ]
    rec = {
        "part": "P01_pelvis_base",
        "doc": "P01 pelvis base (DFM 2026-12-03 B9-B11). Frame: plate underside z = 0, +X forward, yaw axes vertical at (0, +-legs_hip_spacing/2). Yaw servos stand shaft-down in pockets whose walls rise to main_body_height + clearance and carry the P01c cap (2 M3 inserts per pocket). Ribs along Y from the battery rails to the pocket walls. Horn hole only clears the spline boss: fit the horn after the servo is in. Deck standoff bosses inserts[4..7]: main board envelope, board mounting open (PD-4).",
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
        "pelvis.cap_rib[0]",
        "pelvis.cap_rib[1]",
    ]
    cparams += [k for k in pocket_params() if k not in cparams]
    cder = pocket_derived() + [["t", "pelvis_cap_thickness", "cap thickness"]]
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
            "xb - xa - 2*pelvis_cap_rim",
            "2*(hw - pelvis_cap_rim)",
            "t + 2 mm",
            ["(xa + xb)/2", 0, "t/2"],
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
        "doc": "P01c yaw servo cap (DFM B9): plate + two ribs along X (bending stiffness between the two screws), bolts onto the two P01 boss columns of a pocket (2 x M3 into inserts) and takes the leg load in compression on the servo's upper face. Frame: yaw axis at the origin, cap underside z = 0 = boss column top = P01 plate top + servo main_body_height + print.clearance (the seat sits print.clearance above the servo top until the screws pull it down; the pocket walls end lower, at plate top + yaw_wall_height, and only locate the servo). Window for the connectors (pending servo #1). Drawn for the left (+Y) pocket; print one as is and one mirrored in Y for the right pocket.",
        "params": cparams,
        "derived": cder,
        "steps": cst,
    }
    with open(R + "P01c_yaw_servo_cap.json", "w") as out:
        json.dump(crec, out, indent=1)


if __name__ == "__main__":
    main()
