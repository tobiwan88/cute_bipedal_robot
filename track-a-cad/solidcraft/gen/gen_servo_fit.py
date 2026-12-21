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
        "part": "P16_servo_fit",
        "doc": "End slice of the link pocket. Print closed ring face down, open notch up. Slide over the servo tail.",
        "params": ["legs.thigh", *link["params"]],
        "derived": [
            ["length", "legs_thigh", "parent link length"],
            *link["derived"],
            [
                "coupon_start",
                "min(zm2_top, zm2_bot) - link_cheek_wall",
                "one wall before the first hole centre",
            ],
        ],
        "steps": steps,
        "checks": [c for c in link["checks"] if c["name"].startswith("servo slides")],
    }
    (RECIPES / "P16_servo_fit.json").write_text(json.dumps(recipe, indent=2) + "\n")


if __name__ == "__main__":
    main()
