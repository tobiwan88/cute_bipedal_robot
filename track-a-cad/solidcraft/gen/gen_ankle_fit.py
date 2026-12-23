"""Derive the two-disc ankle test fork from the P06 foot."""

import json
from pathlib import Path

RECIPES = Path(__file__).resolve().parents[1]


def cylinder(name, size, base, height, axis=(0, 1, 0)):
    return {
        "command": "solid.cylinder",
        "params": {
            "name": name,
            "diameter": size,
            "height": height,
            "base": base,
            "axis": list(axis),
            "operation": "cut",
        },
    }


def check(name, kind, size, y, height, x=0, z="az", **extra):
    probe = cylinder("Probe", size, [x, y, z], height)
    del probe["params"]["name"]
    probe["params"]["targets"] = ["Part"]
    return {"name": name, "kind": kind, **extra, "steps": [probe]}


def index_of(steps, name):
    return next(i for i, s in enumerate(steps) if s["params"].get("name") == name)


def main():
    foot = json.loads((RECIPES / "P06_foot.json").read_text())
    steps = foot["steps"]
    horn = steps[index_of(steps, "TabHornBox") : index_of(steps, "BearingBoss")]
    drive_cuts = steps[
        index_of(steps, "HornBolt") : index_of(steps, "HornHeadRecess") + 1
    ]
    drive_cuts[-1]["params"]["height"] = "py1 - bolt_face + 1 mm"

    override = {
        "horn_seat_y": "servo_measured_mount_land_span/2 + servo_measured_drive_disc_over_land",
        "bolt_face": "horn_seat_y + disc_fork_drive_grip",
    }
    for row in foot["derived"]:
        row[1] = override.get(row[0], row[1])
    foot["derived"] += [
        [
            "idler_face",
            "horn_seat_y - servo_measured_disc_span",
            "idler disc outer face y",
        ],
        ["idler_bolt_face", "idler_face - disc_fork_idler_grip", "idler screw heads"],
        ["fork_floor", "az - sweep - foot_sweep_clear - print_wall", "flat underside"],
    ]

    bridge = {
        "command": "solid.box",
        "params": {
            "length": "2*foot_tab_half_x",
            "width": "foot_width",
            "height": "foot_thickness - fork_floor",
            "center": [0, 0, "(foot_thickness + fork_floor)/2"],
            "name": "ForkBridge",
            "body_name": "Part",
        },
    }
    bolt = ["hbc", "-py1 - 1 mm", "az + hbc"]
    idler_cuts = [
        cylinder("IdlerBolt", "print_m3_clear", bolt, "py1 - py0 + 2 mm"),
        cylinder(
            "IdlerHead",
            "joint_fork_screw_head_d",
            bolt,
            "py1 + idler_bolt_face + 1 mm",
        ),
    ]
    idler_cuts.append(
        {
            "command": "solid.pattern.circular",
            "params": {
                "features": ["IdlerBolt", "IdlerHead"],
                "axis": {"origin": [0, 0, "az"], "dir": [0, 1, 0]},
                "count": 4,
                "name": "IdlerBolts",
            },
        }
    )
    idler_cuts.append(
        cylinder(
            "IdlerCentre",
            "servo_horn_relief_diameter",
            [0, "-py1 - 1 mm", "az"],
            "py1 - py0 + 2 mm",
        )
    )

    checks = [
        check(
            "drive disc clear",
            "clear",
            "disc_fork_disc_d",
            "horn_seat_y - 2.5 mm",
            "2.45 mm",
        ),
        check(
            "drive boss touches the disc face",
            "hits",
            "disc_fork_disc_d",
            "horn_seat_y + 0.02 mm",
            "py0 - horn_seat_y",
            min_mm3=300,
        ),
        check(
            "idler disc and spacer ring fit between face and cheek",
            "clear",
            "disc_fork_disc_d",
            "-py0 + 0.02 mm",
            "py0 + idler_face + 2 mm",
        ),
        check(
            "idler screw passes",
            "clear",
            "3 mm",
            "idler_bolt_face",
            "idler_face - idler_bolt_face",
            x="hbc",
            z="az - hbc",
        ),
        check(
            "idler screw head clear",
            "clear",
            "5.5 mm",
            "-py1",
            "py1 + idler_bolt_face - 0.02 mm",
            x="hbc",
            z="az - hbc",
        ),
        check(
            "drive screw head clear",
            "clear",
            "5.5 mm",
            "bolt_face + 0.02 mm",
            "3 mm",
            x="hbc",
            z="az - hbc",
        ),
        check(
            "drive centre screw access",
            "clear",
            "servo_horn_relief_diameter - 0.2 mm",
            "horn_seat_y",
            "py1 - horn_seat_y",
        ),
        check(
            "idler centre screw access",
            "clear",
            "servo_horn_relief_diameter - 0.2 mm",
            "-py1",
            "py1 - py0",
        ),
        next(c for c in foot["checks"] if c["name"].startswith("ankle servo main")),
    ]
    foot.update(
        part="P17_ankle_fit",
        doc="Two-disc ankle joint fit. Fork screwed to both servo discs, P23 ring on the idler side. Print bridge down.",
        steps=[bridge, *horn, *drive_cuts, *idler_cuts],
        checks=checks,
    )
    foot.pop("probes", None)
    extra = [
        "print.wall",
        "joint_fork.screw_head_d",
        "disc_fork.disc_d",
        "disc_fork.drive_grip",
        "disc_fork.idler_grip",
        "servo_sts3215.measured.drive_disc_over_land",
        "servo_sts3215.measured.disc_span",
    ]
    foot["params"] = list(dict.fromkeys(foot["params"] + extra))
    (RECIPES / "P17_ankle_fit.json").write_text(json.dumps(foot, indent=2) + "\n")


if __name__ == "__main__":
    main()
