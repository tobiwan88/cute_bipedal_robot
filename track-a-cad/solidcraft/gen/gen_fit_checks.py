"""Small trial prints for the MF106ZZ, screw fits, display, mainboard and plugs."""

import json
from pathlib import Path

RECIPES = Path(__file__).resolve().parents[1]


def write(part, doc, params, derived, steps):
    data = {
        "part": part,
        "doc": doc,
        "params": params,
        "derived": derived,
        "steps": steps,
    }
    (RECIPES / f"{part}.json").write_text(json.dumps(data, indent=2) + "\n")


def box(name, dims, center, cut=False):
    params = {
        "name": name,
        "length": dims[0],
        "width": dims[1],
        "height": dims[2],
        "center": center,
    }
    if cut:
        params["operation"] = "cut"
    else:
        params["body_name"] = "Part"
    return {"command": "solid.box", "params": params}


def drill(name, diameter, base, height, axis=(0, 0, 1)):
    return {
        "command": "solid.cylinder",
        "params": {
            "name": name,
            "diameter": diameter,
            "base": base,
            "height": height,
            "axis": axis,
            "operation": "cut",
        },
    }


def bearings():
    params = [
        "print.wall",
        "print.clearance",
        "print.bearing_seat_d",
        "fit.increment",
        "idler_bearing.width",
        "idler_bearing.flange_thickness",
        "idler_bearing.flange_d",
        "servo_sts3215.rear_pin_d",
        "servo_sts3215.measured.pin_to_horn",
        "servo_sts3215.rear_boss_h",
        "foot.bearing_servo_gap",
        "foot.tab_wall",
        "link.clevis_inner",
    ]
    derived = [
        ["pitch", "idler_bearing_flange_d + 2*print_clearance + print_wall"],
        ["seat", "idler_bearing_width - idler_bearing_flange_thickness"],
        ["guide", "servo_rear_boss_h - foot_bearing_servo_gap + 2*print_clearance"],
        [
            "depth",
            "link_clevis_inner/2 + foot_tab_wall - servo_measured_pin_to_horn/2 + guide - 2*print_clearance",
        ],
    ]
    # Same horizontal bore direction, flange stop and open pin guide as P17.
    steps = [box("Strip", ["5*pitch", "depth", "pitch"], [0, "-depth/2", "pitch/2"])]
    for i in range(-2, 3):
        x = f"{i}*pitch"
        steps.extend(
            [
                drill(
                    f"Seat{i + 3}",
                    f"print_bearing_seat_d + ({i})*fit_increment",
                    [x, "-depth - 1 mm", "pitch/2"],
                    "depth + 2 mm",
                    (0, 1, 0),
                ),
                drill(
                    f"Flange{i + 3}",
                    "idler_bearing_flange_d + 2*print_clearance",
                    [x, "-depth - 1 mm", "pitch/2"],
                    "depth - seat + 1 mm",
                    (0, 1, 0),
                ),
                box(
                    f"Guide{i + 3}",
                    ["servo_rear_pin_d + 2*print_clearance", "guide + 1 mm", "pitch"],
                    [x, "(1 mm - guide)/2", "pitch"],
                    True,
                ),
            ]
        )
    steps.append(
        box(
            "LargestEnd",
            ["print_wall", "depth + 2 mm", "print_wall"],
            ["5*pitch/2", "-depth/2", "pitch"],
            True,
        )
    )
    write(
        "P18_bearing_fit",
        "Horizontal seats ascending to notched end. Flange faces the larger opening. Remove a sample before testing the next.",
        params,
        derived,
        steps,
    )


def fasteners():
    params = [
        "print.insert_hole_m3",
        "print.m2_clear",
        "print.m3_clear",
        "print.wall",
        "fit.increment",
        "pelvis.insert_boss[0]",
        "pelvis.insert_boss[1]",
    ]
    derived = [["pitch", "pelvis_insert_boss_0 + print_wall"], ["base_t", "print_wall"]]
    steps = [box("Strip", ["5*pitch", "pitch", "base_t"], [0, 0, "base_t/2"])]
    for i in range(-1, 2):
        x = f"{i}*pitch"
        steps.append(
            {
                "command": "solid.cylinder",
                "params": {
                    "name": f"Boss{i + 2}",
                    "diameter": "pelvis_insert_boss_0",
                    "height": "pelvis_insert_boss_1",
                    "base": [x, 0, "base_t"],
                    "axis": [0, 0, 1],
                    "operation": "join",
                },
            }
        )
        steps.append(
            drill(
                f"Insert{i + 2}",
                f"print_insert_hole_m3 + ({i})*fit_increment",
                [x, 0, "base_t"],
                "pelvis_insert_boss_1 + 1 mm",
            )
        )
    for d, sign in [("m2", "-"), ("m3", "")]:
        steps.append(
            drill(
                d.upper(),
                f"print_{d}_clear",
                [sign + "2*pitch", 0, "-1 mm"],
                "base_t + 2 mm",
            )
        )
    write(
        "P22_fastener_fit",
        "M2 end to M3 end: three ascending M3 insert pilot holes. End holes are screw clearances.",
        params,
        derived,
        steps,
    )


def spacers():
    params = [
        "disc_fork.disc_d",
        "disc_fork.ring_min",
        "disc_fork.ring_step",
        "disc_fork.sprue",
        "servo_sts3215.rear_pin_d",
        "servo_sts3215.horn_bolt_circle",
        "print.clearance",
        "print.m3_clear",
    ]
    derived = [
        ["pitch", "disc_fork_disc_d + disc_fork_sprue"],
        ["hbc", "servo_horn_bolt_circle/2 * cos(45 deg)"],
    ]
    steps = []
    for i in range(5):
        x = f"{i}*pitch"
        t = f"disc_fork_ring_min + {i}*disc_fork_ring_step"
        # sprue first: each join must already touch the body
        if i:
            sprue = box(
                f"Sprue{i}",
                ["disc_fork_sprue + 2 mm", "2 mm", "0.6 mm"],
                [f"{i}*pitch - pitch/2", 0, "0.3 mm"],
            )
            sprue["params"].pop("body_name")
            sprue["params"]["operation"] = "join"
            steps.append(sprue)
        ring = drill(f"Ring{i}", "disc_fork_disc_d", [x, 0, 0], t)
        ring["params"]["operation"] = "join" if i else "new"
        if not i:
            ring["params"]["body_name"] = "Part"
        steps.append(ring)
    for i in range(5):
        x = f"{i}*pitch"
        steps.append(
            drill(
                f"Pin{i}",
                "servo_rear_pin_d + 2*print_clearance",
                [x, 0, "-1 mm"],
                "8 mm",
            )
        )
        for j, (sx, sy) in enumerate([(1, 1), (1, -1), (-1, 1), (-1, -1)]):
            steps.append(
                drill(
                    f"Bolt{i}_{j}",
                    "print_m3_clear",
                    [f"{x} + ({sx})*hbc", f"({sy})*hbc", "-1 mm"],
                    "8 mm",
                )
            )
        # notch count identifies the ring after it is cut off: 1 = thinnest
        for n in range(i + 1):
            steps.append(
                drill(
                    f"Mark{i}_{n}",
                    "1.2 mm",
                    [f"{x} + ({n - i / 2})*1.6 mm", "disc_fork_disc_d/2", "-1 mm"],
                    "8 mm",
                )
            )
    write(
        "P23_disc_spacers",
        "Spacer rings between idler disc and fork cheek, 1 to 5 notches ascending. Use the thickest that leaves slight play.",
        params,
        derived,
        steps,
    )


def carrier():
    src = json.loads((RECIPES / "P07_stack_carrier.json").read_text())
    for name, prefixes in [
        ("P19_display_fit", ("LcdPlate", "LcdWindow", "LcdHole")),
        (
            "P20_board_fit",
            (
                "BoardDeck",
                "DeckWireCutout",
                "PcbBoss",
                "PcbHole",
                "EarBridgeHole",
                "ToolAccess",
            ),
        ),
    ]:
        steps = [
            step
            for step in src["steps"]
            if step["params"].get("name", "").startswith(prefixes)
        ]
        steps[0]["params"].pop("targets", None)
        steps[0]["params"].update(operation="new", body_name="Part")
        write(
            name,
            "P07 carrier features in their original coordinate frame. Check hole alignment and plug access without power.",
            src["params"],
            src["derived"],
            steps,
        )


def ear_servo():
    params = [
        "print.wall",
        "fit.increment",
        "ears.servo[0]",
        "ears.servo[1]",
        "ears.servo_press_clearance",
        "ears.servo_ear_pitch",
        "ears.servo_screw_d",
        "servo_dm_s0020.ear_span",
    ]
    derived = [
        [
            "pitch",
            "ears_servo_1 + 2*ears_servo_press_clearance + fit_increment + 2*print_wall",
        ],
        ["strip_y", "servo_dm_s0020_ear_span + 2*print_wall"],
        ["bar_t", "4 mm"],
        ["ear_hp", "ears_servo_ear_pitch / 2"],
    ]
    steps = [box("Strip", ["3*pitch", "strip_y", "bar_t"], [0, 0, "bar_t/2"])]
    for i in range(-1, 2):
        x = f"{i}*pitch"
        px = f"ears_servo_1 + 2*ears_servo_press_clearance + ({i})*fit_increment"
        py = f"ears_servo_0 + 2*ears_servo_press_clearance + ({i})*fit_increment"
        steps.extend(
            [
                box(
                    f"Pocket{i + 2}", [px, py, "bar_t + 2 mm"], [x, 0, "bar_t/2"], True
                ),
                drill(
                    f"ScrewP{i + 2}",
                    "ears_servo_screw_d",
                    [x, "ear_hp", "-1 mm"],
                    "bar_t + 2 mm",
                ),
                drill(
                    f"ScrewN{i + 2}",
                    "ears_servo_screw_d",
                    [x, "-ear_hp", "-1 mm"],
                    "bar_t + 2 mm",
                ),
            ]
        )
    steps.append(
        box(
            "LargestEnd",
            ["print_wall", "print_wall", "bar_t + 2 mm"],
            ["3*pitch/2", "strip_y/2", "bar_t/2"],
            True,
        )
    )
    write(
        "P25_ear_servo_fit",
        "Three ascending DM-S0020 press-fit pockets (-0.1, 0, +0.1 mm total around P07b nominal) with M1.4 pilot holes at 18.5 mm pitch. Notch marks the loosest pocket.",
        params,
        derived,
        steps,
    )


if __name__ == "__main__":
    bearings()
    spacers()
    fasteners()
    carrier()
    ear_servo()
