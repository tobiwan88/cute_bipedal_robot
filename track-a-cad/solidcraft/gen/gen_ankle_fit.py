"""Derive the ankle test fork from P06, keeping the complete joint and its checks."""

import json
from pathlib import Path

RECIPES = Path(__file__).resolve().parents[1]


def main():
    foot = json.loads((RECIPES / "P06_foot.json").read_text())
    steps = foot["steps"]
    first_tab = next(
        i for i, step in enumerate(steps) if step["params"].get("name") == "TabHornBox"
    )
    if "print.wall" not in foot["params"]:
        foot["params"].append("print.wall")
    foot["derived"].append(
        ["fork_floor", "az - sweep - foot_sweep_clear - print_wall", "flat underside"]
    )
    # Leave one wall under the deepest point of the ankle sweep. Keep the
    # original ankle coordinate frame so that P06 check tools apply unchanged.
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
    foot.update(
        part="P17_ankle_fit",
        doc="P06 joint fit only. Print bridge down. No sole, toe, heel or pad.",
        steps=[bridge, *steps[first_tab:]],
    )
    foot.pop("probes", None)
    (RECIPES / "P17_ankle_fit.json").write_text(json.dumps(foot, indent=2) + "\n")


if __name__ == "__main__":
    main()
