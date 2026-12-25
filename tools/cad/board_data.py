"""Mainboard geometry from the KiCad file, in board mm: origin upper left corner, x right, y down.

For pictures, parts without a KiCad 3D model get a similar body (STAND_INS).
    python3 tools/cad/board_data.py glb|top <out.glb|out.png>
"""

from __future__ import annotations

import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

PCB = (
    Path(__file__).resolve().parents[2]
    / "track-c-hw-fw/mainboard/kicad/bunny_mainboard.kicad_pcb"
)
CLI = (
    shutil.which("kicad-cli")
    or "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
)
ORIGIN = 100.0
SPLIT = "\n\t(footprint "

# footprint: (KiCad model, offset x/y of the model origin in mm, y up)
STAND_INS = {
    "JST_PH_B8B-PH-SM4-TB_1x08-1MP_P2.00mm_Vertical": (
        "Connector_JST.3dshapes/JST_PH_B8B-PH-K_1x08_P2.00mm_Vertical.step",
        (-7, 2.3),
    ),
    "JST_PH_B3B-PH-SM4-TB_1x03-1MP_P2.00mm_Vertical": (
        "Connector_JST.3dshapes/JST_PH_B3B-PH-K_1x03_P2.00mm_Vertical.step",
        (-2, 2.3),
    ),
    "XH_SMD_1x03": (
        "Connector_JST.3dshapes/JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical.step",
        (-2.5, -1.3),
    ),
    "XH_SMD_1x02": (
        "Connector_JST.3dshapes/JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical.step",
        (-1.25, -1.3),
    ),
    "SW_SPST_TS1187A_5.1x5.1mm": (
        "Button_Switch_SMD.3dshapes/SW_SPST_SKQG_WithStem.step",
        (0, 0),
    ),
    "Fuse_1812_4532Metric": ("Resistor_SMD.3dshapes/R_1812_4532Metric.step", (0, 0)),
}


class Box(NamedTuple):
    x0: float
    y0: float
    x1: float
    y1: float

    def distance(self, x: float, y: float) -> float:
        """Distance of a point outside the box, 0 inside."""
        return math.hypot(
            max(self.x0 - x, x - self.x1, 0), max(self.y0 - y, y - self.y1, 0)
        )

    def overlaps(self, other: Box) -> bool:
        return (
            self.x0 < other.x1
            and other.x0 < self.x1
            and self.y0 < other.y1
            and other.y0 < self.y1
        )


class Part(NamedTuple):
    x: float
    y: float
    courtyard: Box | None
    body: Box | None
    pads: list[tuple[str, float, float]]


def parts() -> dict[str, Part]:
    found = {}
    for block in PCB.read_text().split(SPLIT)[1:]:
        ref = re.findall(r'"Reference" "([^"]*)"', block)[0]
        at = [float(v) for v in re.findall(r"\n\t\t\(at ([^)]*)\)", block)[0].split()]
        px, py = at[0] - ORIGIN, at[1] - ORIGIN
        turn = math.radians(at[2] if len(at) > 2 else 0)
        c, s = math.cos(turn), math.sin(turn)

        def board(
            x: str, y: str, px: float = px, py: float = py, c: float = c, s: float = s
        ) -> tuple[float, float]:
            u, v = float(x), float(y)
            return round(px + u * c + v * s, 3), round(py - u * s + v * c, 3)

        def outline(layer: str, block: str = block) -> Box | None:
            points = []
            for body in re.findall(r"\n\t\t\(fp_(.*?)\n\t\t\)", block, re.DOTALL):
                if layer not in body or body.startswith("text"):
                    continue
                pairs = re.findall(
                    r"\((?:start|mid|end|xy|center) (\S+) ([^)]*)\)", body
                )
                if body.startswith("circle"):
                    (cx, cy), (ex, ey) = [[float(v) for v in p] for p in pairs]
                    r = math.hypot(ex - cx, ey - cy)
                    mx, my = board(str(cx), str(cy))
                    points += [(mx - r, my - r), (mx + r, my + r)]
                elif body.startswith("rect"):
                    (ax, ay), (bx, by) = pairs
                    points += [board(x, y) for x in (ax, bx) for y in (ay, by)]
                else:
                    points += [board(*p) for p in pairs]
            if not points:
                return None
            xs, ys = zip(*points, strict=True)
            return Box(min(xs), min(ys), max(xs), max(ys))

        pads = [
            (name, *board(*xy.split()[:2]))
            for name, xy in re.findall(
                r'\n\t\t\(pad "([^"]*)".*?\n\t\t\t\(at ([^)]*)\)', block, re.DOTALL
            )
        ]
        found[ref] = Part(px, py, outline("F.CrtYd"), outline("F.Fab"), pads)
    return found


def with_models(folder: Path) -> Path:
    """Board copy with stand-in bodies for the parts KiCad ships no model for."""
    blocks = PCB.read_text().split(SPLIT)
    for i, block in enumerate(blocks[1:], 1):
        name = block.split('"')[1].split(":")[-1]
        if name not in STAND_INS:
            continue
        model, (dx, dy) = STAND_INS[name]
        block = re.sub(r"\n\t\t\(model .*?\n\t\t\)", "", block, flags=re.DOTALL)
        body = f"""
\t\t(model "${{KICAD10_3DMODEL_DIR}}/{model}"
\t\t\t(offset (xyz {dx} {dy} 0))
\t\t\t(scale (xyz 1 1 1))
\t\t\t(rotate (xyz 0 0 0))
\t\t)"""
        head, tail = block.split("\n\t)", 1)
        blocks[i] = f"{head}{body}\n\t){tail}"
    copy = folder / PCB.name
    copy.write_text(SPLIT.join(blocks).replace("${KIPRJMOD}", str(PCB.parent)))
    return copy


def kicad(*args: str | Path) -> None:
    """Run a kicad-cli pcb command on the board copy with all bodies."""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(
            [CLI, "pcb", *map(str, args), str(with_models(Path(tmp)))], check=True
        )


def render_top(out: Path) -> None:
    kicad("render", "--width", "1000", "--height", "1400", "-o", out)


def export_glb(out: Path) -> None:
    kicad("export", "glb", "-f", "-o", out)


if __name__ == "__main__":
    {"glb": export_glb, "top": render_top}[sys.argv[1]](Path(sys.argv[2]))
