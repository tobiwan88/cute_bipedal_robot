"""Generate a short section of the P04/P05 pocket around both far M2 pairs."""

import json
from pathlib import Path

RECIPES = Path(__file__).resolve().parents[1]


def main():
    link = json.loads((RECIPES / "_link.json").read_text())
    # Keep the actual cradle operations, including the connector opening and holes.
    steps = [
        step
        for step in link["steps"]
        if step["params"]
        .get("name", "")
        .startswith(
            ("CradleWall", "Cheek", "ConnectorWindow", "HornPadRelief", "RearPadRelief")
        )
    ]
    for name, lo, hi in (
        ("TrimBelow", "zw - print_wall", "coupon_start"),
        ("TrimAbove", "z_hi", "zs0 + print_wall"),
    ):
        steps.append(
            {
                "command": "solid.box",
                "params": {
                    "length": "2*(xo + print_wall)",
                    "width": "2*(hco + print_wall)",
                    "height": f"({hi}) - ({lo})",
                    "center": [0, 0, f"(({lo}) + ({hi}))/2"],
                    "operation": "cut",
                    "name": name,
                },
            }
        )
    recipe = {
        "params": ["legs.thigh", *link["params"]],
        "derived": [
            ["length", "legs_thigh", "parent link length"],
            *link["derived"],
        ],
        "steps": steps,
        "checks": [c for c in link["checks"] if c["name"].startswith("servo slides")],
    }
    for name, start, doc in (
        (
            "P16_servo_fit",
            "min(zm2_top, zm2_bot) - link_cheek_wall",
            "Short M2 fit ring",
        ),
        (
            "P21_plug_fit",
            "servo_mount_grid_axis_offset",
            "Extended ring includes the complete open connector window",
        ),
    ):
        part = {
            **recipe,
            "part": name,
            "doc": doc
            + ". Print closed face down. Slide over servo tail, notch toward sockets.",
            "derived": [
                *recipe["derived"],
                ["coupon_start", start, "lower trim plane"],
            ],
        }
        (RECIPES / f"{name}.json").write_text(json.dumps(part, indent=2) + "\n")


if __name__ == "__main__":
    main()
