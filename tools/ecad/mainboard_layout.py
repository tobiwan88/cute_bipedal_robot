"""Rebuild the Rev 3 mainboard layout from the schematic netlist (run with the Python inside KiCad 10).

    kicad-cli sch export netlist --format kicadxml -o net.xml bunny_mainboard.kicad_sch
    python3 mainboard_layout.py finish net.xml mainboard_route.ses  # writes bunny_mainboard.kicad_pcb

To try a new signal route, use a separate candidate session. The checked-in
session includes manual via cleanup and is paired with the power paths below.

    python3 mainboard_layout.py place net.xml route.dsn
    java -jar freerouting-2.5.0.jar -de route.dsn -do candidate.ses -mp 10 -mt 4

    freerouting 2.5.0 needs Java 25+ (class file 69).
    The session parser reads whatever (resolution um N) the SES declares.

Outline, stackup, design rules and the back artwork come from the existing board file. Coordinates are mm from the
upper left board corner, y down. Power copper, Kelvin taps and buck loops are drawn here; the router gets signals and 3V3.

Both inner layers are return planes: L1 refers to In1 and L4 to In2. Keep L4 routes off the copper that splits In2 and
run return_path_audit.py --check after a new session. freerouting treats a net called 3V3 as a plane and skips it, so
rename that net in the DSN and back in the session.
"""

import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import wx

# Keep the application alive for KiCad standard paths.
app = wx.GetApp() or wx.App(False)

import pcbnew
from pcbnew import VECTOR2I, B_Cu, F_Cu, In1_Cu, In2_Cu

ROOT = Path(__file__).resolve().parents[2]
KICAD = ROOT / "track-c-hw-fw/mainboard/kicad"
PCB = KICAD / "bunny_mainboard.kicad_pcb"
STOCK = Path(pcbnew.__file__).resolve()
LIBS = next(
    p / "SharedSupport/footprints" for p in STOCK.parents if p.name == "Contents"
)
ORIGIN = 100.0
WIDTH, HEIGHT = 70, 96  # outline in the board file

# ref: (x, y, rotation)
PLACE = {
    "H1": (9, 9, 0), "H2": (58, 11, 0), "H3": (9, 89, 0), "H4": (59, 89, 0),
    "FID1": (4, 4, 0), "FID2": (66, 4, 0), "FID3": (4, 92, 0),
    "J_DEVKIT_A": (17.49, 12.5, 0), "J_DEVKIT_B": (50.51, 12.5, 0),
    # front edge, clear of the DevKit
    "J_DISP": (28.5, 4.9, 0), "J_QWIIC": (49.5, 3.6, 180), "D_LED1": (42.4, 2.0, 0), "D_LED2": (42.4, 5.0, 0),
    # left column, top to bottom
    "J_EXT": (7.0, 27.0, 0), "J_EAR_L": (8.5, 43.95, 0), "F_EXT": (14.0, 45.2, 90), "R_EAR_L": (12.0, 49.6, 90),
    "J_BUS_L": (9.6, 58.4, -90), "PAD_L_HIP": (9, 70.9, 0), "PAD_L_KNEE": (9, 79.3, 0),
    # right column
    "SW_USR": (66.1, 12, 0), "R_SW_PU": (55.0, 20.0, 90), "J_DBG": (60.5, 22.6, -90), "J_EAR_R": (62.5, 31.2, 0),
    "R_EAR_R": (55.5, 37.0, 90), "J_BUS_R": (62.0, 46.3, 90), "C_BULK": (58.5, 60.6, 90), "D_FREEWHEEL": (66.3, 60.9, 90),
    "PAD_R_HIP": (59, 71.4, 0), "PAD_R_KNEE": (59, 79.6, 0),
    # logic
    "C_DISP": (21.3, 11.3, 0), "R_LED1": (40.0, 11.3, 0), "R_LED2": (44.5, 11.3, 0),
    "C_TXBUF": (27.2, 15.0, 0), "C_RXBUF": (40.6, 15.0, 0), "U_TX_BUF": (27.2, 20.0, 0), "U_RX_BUF": (40.6, 20.0, 0),
    "R_BUS_L": (33.9, 16.5, 0), "R_BUS_R": (33.9, 19.5, 0), "R_PU_L": (33.9, 22.5, 0), "R_PU_R": (33.9, 25.5, 0),
    "R_TXEN_L": (20.7, 16.0, 90), "R_TXEN_R": (20.7, 20.5, 90), "R_TX_L_PU": (20.7, 25.0, 90), "R_TX_R_PU": (25.5, 25.5, 0),
    "R_RX_L": (46.6, 17.5, 90), "R_RX_R": (46.6, 22.5, 90),
    "U_IMU": (34, 34.5, 0), "C_IMU_VDD": (29, 32.5, 90), "C_IMU_1U": (29, 36.5, 90), "C_IMU_IO": (39, 32.5, 90), "R_IMU_CS": (39, 36.5, 90),
    "U_LDO3V3": (25.5, 43.0, 0), "C_LDO_IN": (21.2, 41.0, 90), "C_LDO_OUT": (21.2, 45.0, 90), "R_LDO_EN": (30, 41.5, 0), "R_LDO_PD": (30, 44.5, 0),
    "D_BUZ": (34.5, 41.5, 0), "R_BUZ_SER": (34.5, 45.0, 0), "BZ1": (40.5, 43.3, 0), "Q_BUZ": (46.1, 43.3, 0), "R_BUZ_PD": (46.1, 47.0, 0),
    # servo supply: PAD_SRV_IN -> R_SHUNT -> Q_LOAD -> VSERVO, bottom to top
    "PAD_SRV_IN": (22.4, 90, 0), "D_TVS": (27.8, 90, -90), "R_SHUNT": (32.5, 88.65, 90), "Q_LOAD": (30.0, 75.6, 90),
    "D_GZ": (20.9, 82.85, 90), "R_G_PU": (23.3, 82.0, 90), "C_SS": (25.3, 82.0, 90),
    "R_G_SER": (36.45, 80.4, 0), "R_EN_PD": (39.89, 80.4, 0), "R_EN_SER": (43.33, 80.4, 0), "JP_OC": (46.77, 80.4, 0),
    "Q_EN": (36.9, 83.35, 0), "C_INA": (36.5, 86.6, 0), "U_INA226": (38.1, 90.0, 180), "D_OC": (43.3, 91.5, 0),
    "R_SDA": (35.5, 94.0, 0), "R_SCL": (39.0, 94.0, 0), "R_INA_PU": (42.5, 94.0, 0),
    "PAD_TAP": (47.4, 92.9, 0), "F2": (45.3, 87.9, 180), "D_REV": (44.7, 83.5, 180),
    "D_5V": (24, 66.1, 0), "JP_EAR5V": (34.0, 66.1, 180),
}  # fmt: skip
HOLES = [PLACE[f"H{i}"][:2] for i in range(1, 5)]
MECHANICAL = ("H", "FID")  # not in the schematic
# buck cell around the converter at (0, 0): input loop left, switch node below, feedback above
BUCK = {
    "C_IN{}_HF": (-2.55, 0.5, -90), "C_IN{}A": (-4.75, 0.5, -90), "C_IN{}B": (-7.19, 0.5, -90),
    "C_BST{}": (2.55, 1.65, 90), "L_{}V": (2.0, 6.98, -90), "C_OUT{}A": (-3.45, 9.2, 180), "C_OUT{}B": (-3.45, 6.75, 180),
    "R_FB{}_BOT": (0.05, -3.02, 180), "R_FB{}_TOP": (3.5, -3.02, 180), "C_SS{}": (3.7, -1.06, 0),
}  # fmt: skip
BUCKS = {"5": (28.0, 53.0), "4": (42.9, 53.0)}
for n, (bx, by) in BUCKS.items():
    PLACE[f"U_BUCK{n}"] = (bx, by, 0)
    PLACE |= {k.format(n): (bx + x, by + y, r) for k, (x, y, r) in BUCK.items()}

SRV, LO, VS, LOGIC = "/VBAT_SRV_IN", "/VBAT_SHUNT_LO", "/VSERVO", "/VBAT_LOGIC"
SW = {n: f"Net-(U_BUCK{n}-SW)" for n in BUCKS}
VOUT = {"5": "/V5_BUCK", "4": "/V_EAR"}


def rect(x1, y1, x2, y2):
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


def shift(points, dx, dy):
    return [(x + dx, y + dy) for x, y in points]


# (net, layer, outline)
ZONES: list = [
    (SRV, F_Cu, [
        (19.6, 86.0), (28.9, 86.0), (28.9, 86.7), (31.9, 86.7), (31.9, 91.0), (34.2, 91.0), (34.2, 94.6), (29.4, 94.6), (29.4, 90.5), (26.6, 90.5),
        (26.0, 89.9), (19.6, 89.9),
    ]),
    (SRV, B_Cu, [(19.4, 84.2), (34.2, 84.2), (34.2, 94.6), (26.9, 94.6), (26.9, 90.0), (19.4, 90.0)]),
    (LO, F_Cu, rect(29.2, 79.6, 34.2, 86.4)),
    # drain area, both arms through the DevKit rows, fingers to the + pads
    (VS, F_Cu, [
        (5.6, 67.4), (15.4, 67.4), (15.4, 69.4), (47.2, 69.4), (47.2, 72.2), (52.4, 72.2), (52.4, 63.0), (64.6, 63.0), (64.6, 61.4), (67.9, 61.4),
        (67.9, 66.6), (62.4, 71.0), (56.4, 71.0), (56.4, 76.2), (62.4, 76.2), (62.4, 79.2), (56.4, 79.2), (56.4, 81.6), (48.8, 81.6), (48.8, 79.2),
        (25.0, 79.2), (25.0, 80.0), (12, 80.0), (12, 79.0), (5.6, 79.0), (5.6, 76.1), (11.8, 76.1), (11.8, 70.7), (5.6, 70.7),
    ]),
    (VS, B_Cu, [
        (5.6, 67.4), (25, 67.4), (25, 69.4), (47.2, 69.4), (47.2, 72.2), (52.4, 72.2), (52.4, 63.0), (62.4, 63.0), (62.4, 86.0), (48.6, 86.0), (48.6, 79.2),
        (35.6, 79.2), (35.6, 80.6), (5.6, 80.6),
    ]),
    ("GND", F_Cu, rect(34.1, 88.7, 36.4, 89.7)),
    ("GND", F_Cu, [(12, 90.2), (25.8, 90.2), (26.4, 90.8), (29.1, 90.8), (29.1, 94.9), (12, 94.9)]),
    ("GND", F_Cu, rect(5.6, 70.9, 11.6, 75.8)),
    ("GND", F_Cu, rect(5.6, 79.3, 11.8, 84.0)),
    ("GND", F_Cu, rect(56.6, 71.2, 62.4, 76.0)),
    ("GND", F_Cu, rect(56.6, 79.4, 62.4, 84.6)),
    ("GND", F_Cu, rect(55.9, 54.2, 61.1, 58.9)),
    ("GND", F_Cu, rect(64.7, 56.3, 67.9, 60.4)),
]  # fmt: skip
CELL_ZONES = [
    (lambda n: LOGIC, [(-8.3, -1.4), (-1.6, -1.4), (-1.6, 0.05), (-0.45, 0.05), (-0.45, 0.45), (-8.3, 0.45)]),
    (lambda n: "GND", [(-8.3, 0.58), (-0.3, 0.58), (-0.3, 1.3), (-1.4, 2.2), (-8.3, 2.2)]),
    (SW.get, [(0.42, 0.6), (1.3, 0.6), (1.9, 1.75), (4.9, 1.75), (4.9, 5.6), (-0.8, 5.6), (-0.8, 3.4), (0.42, 2.0)]),
    (VOUT.get, [(-3.05, 6.0), (-1.75, 6.0), (-1.75, 8.3), (4.9, 8.3), (4.9, 10.3), (-3.05, 10.3)]),
]  # fmt: skip
for n, pos in BUCKS.items():
    ZONES += [(net(n), F_Cu, shift(pts, *pos)) for net, pts in CELL_ZONES]

# (net, layer, width, points)
TRACKS = [
    # Kelvin taps from the inner edges of the shunt pads
    (SRV, F_Cu, 0.2, [(33.2, 91.3), (33.2, 90.7), (34.7, 90.7), (35.0, 91.0), (35.9, 91.0)]),
    (LO, F_Cu, 0.2, [(33.2, 86.0), (33.2, 89.95), (35.9, 89.95), (36.4, 90.0), (36.4, 90.5), (35.9, 90.5)]),
    # gate network to the source copper
    (LO, F_Cu, 0.3, [(20.9, 84.5), (22.4, 84.5), (23.3, 83.6), (29.5, 83.6)]),
    (LO, F_Cu, 0.3, [(23.3, 82.83), (23.3, 83.6)]),
    (LO, F_Cu, 0.3, [(25.3, 82.83), (25.3, 83.6)]),
    ("/FET_GATE", F_Cu, 0.3, [(20.9, 81.18), (27.3, 81.18)]),
    # 5 V to the DevKit goes round the servo copper
    ("/V5_SYS", F_Cu, 0.5, [(22.0, 66.1), (20.11, 66.1), (19.1, 67.11), (16, 67.11), (15.3, 66.4)]),
    ("/V5_SYS", F_Cu, 0.8, [(15.3, 66.4), (5.6, 66.4), (4.8, 67.2), (4.8, 84.2), (5.5, 84.9), (14.8, 84.9), (16.1, 86.16), (17.49, 86.16)]),
    # crossings under the servo copper
    ("/SERVO_EN", In2_Cu, 0.25, [(39.8, 68.4), (39.8, 81.6)]),
    ("/INA_ALERT", In2_Cu, 0.25, [(37.1, 68.4), (37.1, 86.1), (41.4, 90.4)]),
    ("/I2C_SDA", In2_Cu, 0.25, [(38.0, 68.4), (38.0, 86.0), (41.5, 89.5)]),
    ("/I2C_SCL", In2_Cu, 0.25, [(38.9, 68.4), (38.9, 86.0), (41.6, 88.7)]),
    ("/3V3_BRD", In2_Cu, 0.3, [(35.7, 68.8), (35.7, 87.75), (37.2, 89.2), (37.2, 92.6)]),
    ("/3V3_BRD", F_Cu, 0.3, [(35.7, 86.6), (35.7, 87.75), (35.75, 89.0)]),
    ("/3V3_BRD", F_Cu, 0.25, [(37.2, 92.6), (36.4, 93.4), (36.4, 94.0)]),
    ("/INA_ALERT", B_Cu, 0.2, [(41.4, 90.4), (42.1, 90.4), (48.0, 84.5), (48.0, 81.5)]),
    ("/INA_ALERT", F_Cu, 0.2, [(48.0, 81.5), (47.6, 81.1), (47.6, 80.4)]),
    ("/I2C_SCL", F_Cu, 0.2, [(40.2, 89.0), (41.3, 89.0), (41.6, 88.7)]),
    ("/I2C_SDA", F_Cu, 0.2, [(40.2, 89.5), (41.5, 89.5)]),
    ("/INA_ALERT", F_Cu, 0.2, [(40.2, 90.0), (41.0, 90.0), (41.4, 90.4)]),
    # converter outputs that leave the solid areas
    ("/V5_BUCK", F_Cu, 1.0, [(31.5, 64.3), (29.7, 66.1), (26, 66.1)]),
    ("/V5_BUCK", F_Cu, 0.5, [(32.3, 64.3), (32.3, 65.4), (33.0, 66.1), (33.18, 66.1)]),
    ("/V_EAR", F_Cu, 0.5, [(46.4, 64.3), (44.6, 66.1), (34.82, 66.1)]),
    ("/BUS_R_TX_EN_N", In2_Cu, 0.25, [(50.51, 78.54), (49.0, 77.0), (49.0, 71.8), (48.1, 70.9)]),
    (LOGIC, In2_Cu, 1.5, [(45.9, 82.0), (45.9, 70.6), (41.7, 66.4), (36.0, 66.4), (34.5, 64.9), (34.5, 51.1), (20.8, 51.1)]),
    (LOGIC, In2_Cu, 1.5, [(34.5, 51.1), (39.7, 51.1)]),
    (LOGIC, F_Cu, 1.5, [(45.9, 82.0), (45.9, 83.5)]),
    ("/VBAT_TAP", F_Cu, 1.5, [(47.44, 87.9), (47.44, 92.9)]),
    ("Net-(D_REV-A)", F_Cu, 1.1, [(43.16, 87.9), (42.7, 83.5)]),
    # Cross the DevKit headers between pads. Keep In1 continuous for returns.
    ("/V5_BUCK", F_Cu, 0.4, [(14,46.6),(14,48.4)]),
    ("/V5_BUCK", B_Cu, 0.4, [(14,48.4),(14,63.9),(16.1,66),(16.1,66.7),(16.5,67.1),(20.2,67.1),(20.7,67.6)]),
    ("/V5_BUCK", F_Cu, 0.4, [(20.7,67.6),(24.5,67.6),(26,66.1)]),
    ("/V_EAR", F_Cu, 0.4, [(34.82,66.1),(34.6,66.1),(31.3,69.4),(18.7,69.4),(18.5,69.6),(16.5,69.6),(15.7,68.8),(15.7,67.9)]),
    ("/V_EAR", B_Cu, 0.4, [(15.7,67.9),(12.7,64.9),(12.7,50.69),(8.5,46.49)]),
    ("/V_EAR", B_Cu, 0.4, [(48.0,49.2),(48.0,38.2),(49.6,36.6),(59.64,36.6),(62.5,33.74)]),
    # bottom 3V3 tail: R_SCL/R_INA_PU pull-ups onto the INA sense spine
    ("/3V3_BRD", F_Cu, 0.25, [(37.2, 92.6), (37.2, 95.2), (43.325, 95.2), (43.325, 94.0)]),
    ("/3V3_BRD", F_Cu, 0.25, [(39.825, 94.0), (39.825, 95.2)]),
]  # fmt: skip


def corridor(track, gap=0.17, trim=0.0):
    """Outline of a track with clearance, as board coordinates, shortened by `trim` at both ends."""
    (ax, ay), (bx, by) = (
        [pcbnew.ToMM(v) - ORIGIN for v in p] for p in (track.GetStart(), track.GetEnd())
    )
    length = math.dist((ax, ay), (bx, by))
    w = pcbnew.ToMM(track.GetWidth()) / 2 + gap
    ux, uy = (bx - ax) / length * w, (by - ay) / length * w
    k = trim / w
    ax, ay, bx, by = ax + ux * k, ay + uy * k, bx - ux * k, by - uy * k
    return [
        (ax - ux - uy, ay - uy + ux),
        (bx + ux - uy, by + uy + ux),
        (bx + ux + uy, by + uy - ux),
        (ax - ux + uy, ay - uy - ux),
    ]


def grid(x1, y1, x2, y2, step=0.8):
    nx, ny = round((x2 - x1) / step), round((y2 - y1) / step)
    return [
        (x1 + i * step, y1 + j * step) for i in range(nx + 1) for j in range(ny + 1)
    ]


VIAS = {
    VS: grid(22.6, 70.1, 25.8, 77.3) + grid(34.0, 70.1, 34.8, 77.3) + grid(12.6, 71.3, 15.0, 78.5) + grid(12.6, 68.1, 15.0, 68.9)
    + grid(52.9, 73.0, 55.3, 80.2) + grid(5.9, 68.3, 5.9, 69.9) + grid(5.9, 76.7, 5.9, 78.3) + grid(61.7, 67.2, 61.7, 70.4)
    + grid(61.7, 76.6, 61.7, 78.2) + grid(56.2, 67.0, 56.2, 70.2) + grid(56.2, 76.7, 56.2, 78.3),
    SRV: grid(20.3, 86.45, 24.3, 86.45) + grid(25.0, 86.4, 25.8, 89.6) + grid(29.5, 87.1, 31.1, 89.5) + grid(29.9, 93.0, 33.2, 94.2),
    "GND": grid(12.4, 90.8, 18.8, 93.2) + grid(25.2, 91.0, 26.0, 93.4) + grid(5.8, 74.4, 11.4, 75.2) + grid(6.6, 82.8, 15.4, 83.6)
    + grid(57.2, 74.9, 62.0, 75.7) + grid(52.9, 83.4, 62.1, 84.2) + [(34.4, 89.2), (37.5, 67.6), (39.4, 67.6), (34.8, 68.7), (19.3, 68.3)]
    # return vias between the DevKit pins, placed before the router fills the columns
    + [(x, 16.31 + 5.08 * i) for x in (15.9, 52.1) for i in range(10) if (x, i) != (52.1, 4)] + grid(51.6, 90.2, 54.8, 93.4) + grid(56.4, 54.7, 56.4, 58.7)
    + grid(60.6, 54.7, 60.6, 58.7) + grid(65.1, 56.8, 67.5, 56.8),
    LOGIC: [(45.1, 82.0), (45.9, 82.0), (46.7, 82.0)],
    "/SERVO_EN": [(39.8, 68.4), (39.8, 81.6)], "/INA_ALERT": [(37.1, 68.4), (41.4, 90.4), (48.0, 81.5)],
    "/I2C_SDA": [(38.0, 68.4), (41.5, 89.5)], "/I2C_SCL": [(38.9, 68.4), (41.6, 88.7)],
    "/3V3_BRD": [(35.7, 68.8), (35.7, 87.75), (37.2, 92.6)], "/BUS_R_TX_EN_N": [(48.1, 70.9)],
    "/V_EAR": [(15.7,67.9)],
}  # fmt: skip
VIAS["/V5_BUCK"] = [(14, 48.4), (20.7, 67.6)]
CELL_VIAS = [(x, 2.7) for x in (-7.2, -6.2, -5.2, -4.2, -3.2, -2.2)] + [(-5.75, 9.2), (-5.75, 6.75)]  # fmt: skip
for n, pos in BUCKS.items():
    out = VOUT[n]
    ZONES.append(("GND", F_Cu, shift(rect(-8.3, 2.0, -1.6, 3.1), *pos)))
    ZONES.append((LOGIC, F_Cu, shift(rect(-8.3, -2.7, -1.7, -1.0), *pos)))
    for layer, width, points in (
        (F_Cu, 1.0, [(3.5, 9.8), (3.5, 11.3), (4.3, 11.3)]),
        (B_Cu, 0.8, [(4.3, 11.3), (5.1, 10.5), (5.1, -3.8)]),
        (F_Cu, 0.4, [(5.1, -3.8), (4.6, -3.05), (4.3, -3.02)]),
    ):
        TRACKS.append((out, layer, width, shift(points, *pos)))
    VIAS[out] += shift([(4.3, 11.3), (5.1, -3.8)], *pos)
    VIAS["GND"] += shift(CELL_VIAS, *pos)
    VIAS[LOGIC] += shift(grid(-7.2, -1.9, -3.2, -1.9, 1.0), *pos)

SOLID = (
    "U_BUCK5.4",
    "U_BUCK4.4",
    "U_INA226.7",
)  # fine pitch GND pins, no room for thermal spokes
DRAWN = {SRV, LO, VS, LOGIC, *SW.values()}  # finished here, hidden from the router

# silkscreen: (text, x, y, size, rotation, layer)
F_S, B_S = pcbnew.F_SilkS, pcbnew.B_SilkS
LABELS = [
    ("BUNNY REV 3", 34, 39.7, 1.2, 0, F_S), ("REAR >", 36, 48.3, 1.0, 0, F_S),
    ("BATT +", 22, 85.95, 0.8, 0, F_S), ("BATT -", 16.6, 92, 1.0, 0, F_S), ("3S TAP +", 53, 94.2, 1.0, 0, F_S),
    ("+", 12.3, 69.1, 1.4, 0, F_S), ("-", 12.3, 72.7, 1.4, 0, F_S), ("+", 12.3, 77.5, 1.4, 0, F_S), ("-", 12.3, 81.1, 1.4, 0, F_S),
    ("+", 55.8, 69.6, 1.4, 0, F_S), ("-", 55.8, 73.2, 1.4, 0, F_S), ("+", 55.8, 77.8, 1.4, 0, F_S), ("-", 55.8, 81.4, 1.4, 0, F_S),
    ("L HIP", 5.7, 70.9, 1.0, 90, F_S), ("L KNEE", 5.7, 79.3, 1.0, 90, F_S), ("R HIP", 62.4, 71.4, 1.0, 90, F_S), ("R KNEE", 62.4, 79.6, 1.0, 90, F_S),
    ("EXT", 10.2, 42, 1.0, 0, F_S), ("EAR L", 6, 47, 1.0, 90, F_S), ("BUS L", 14.7, 53.6, 1.0, 90, F_S), ("D", 14.6, 60.8, 1.0, 0, F_S), ("G", 14.6, 58.3, 1.0, 0, F_S),
    ("USR", 62, 12, 1.0, 90, F_S), ("DBG", 54.8, 29.5, 1.0, 90, F_S), ("EAR R", 58.5, 33.7, 1.0, 90, F_S), ("BUS R", 54.6, 42.8, 1.0, 90, F_S), ("G", 53.5, 46.25, 1.0, 0, F_S), ("D", 53.5, 48.75, 1.0, 0, F_S),
    ("S", 10.6, 44.4, 0.8, 0, F_S), ("+", 10.6, 46.94, 0.8, 0, F_S), ("-", 10.6, 49.48, 0.8, 0, F_S),
    ("S", 57.4, 35.4, 0.8, 0, F_S), ("+", 57.4, 37.94, 0.8, 0, F_S), ("-", 57.4, 40.48, 0.8, 0, F_S),
    ("TX BUF", 27, 12.2, 0.8, 0, F_S), ("RX BUF", 44, 13.5, 0.8, 0, F_S), ("IMU", 34, 31.8, 0.8, 0, F_S), ("LDO 3V3", 24, 38.5, 0.8, 0, F_S),
    ("B.U.N.N.Y. MAINBOARD", 34, 52, 1.5, 0, B_S), ("REV 3   2026-12-25", 34, 57.5, 1.5, 0, B_S),
]  # fmt: skip


def pt(x, y):
    return VECTOR2I(pcbnew.FromMM(x + ORIGIN), pcbnew.FromMM(y + ORIGIN))


class Layout:
    def __init__(self, netlist):
        self.board = b = pcbnew.LoadBoard(str(PCB))
        for item in [*b.GetTracks(), *b.Zones()]:
            b.Delete(item)
        for item in list(b.GetDrawings()):
            if item.GetClass() == "PCB_TEXT":
                b.Delete(item)
        for fp in list(b.GetFootprints()):
            if fp.GetReference().startswith(MECHANICAL):
                new = pcbnew.FootprintLoad(
                    str(KICAD / "BUNNY.pretty"), str(fp.GetFPID().GetLibItemName())
                )
                new.SetFPID(fp.GetFPID())
                new.SetReference(fp.GetReference())
                new.SetValue(fp.GetValue())
                new.SetAttributes(fp.GetAttributes())
                new.Reference().SetLayer(pcbnew.F_Fab)
                new.SetPosition(pt(*PLACE.pop(fp.GetReference())[:2]))
                b.Add(new)
            b.Delete(fp)
        self.parts(ET.parse(netlist).getroot())

    def net(self, name):
        found = self.board.FindNet(name)
        if not found:
            found = pcbnew.NETINFO_ITEM(self.board, name)
            self.board.Add(found)
        return found

    def parts(self, xml):
        pads = {
            (n.get("ref"), n.get("pin")): net.get("name")
            for net in xml.iter("net")
            for n in net.iter("node")
        }
        for comp in xml.iter("comp"):
            ref = comp.get("ref")
            lib, name = comp.findtext("footprint").split(":")
            folder = (KICAD if lib == "BUNNY" else LIBS) / f"{lib}.pretty"
            fp = pcbnew.FootprintLoad(str(folder), name)
            fp.SetFPID(pcbnew.LIB_ID(lib, name))
            fp.SetReference(ref)
            fp.SetValue(comp.findtext("value"))
            fp.SetPath(pcbnew.KIID_PATH(f"/{comp.findtext('tstamps')}"))
            props = {p.get("name"): p.get("value") for p in comp.iter("property")}
            fp.SetSheetname("/")
            fp.SetSheetfile(props["Sheetfile"])
            for name, val in (
                ("LCSC", props.get("LCSC")),
                ("Datasheet", comp.findtext("datasheet")),
            ):
                if not val:
                    continue
                fp.SetField(name, val)
                field = fp.GetField(name)
                field.SetVisible(False)
                field.SetLayer(pcbnew.F_Fab)
            fp.SetDNP("dnp" in props)
            fp.SetExcludedFromBOM("exclude_from_bom" in props)
            x, y, rot = PLACE.pop(ref)
            self.board.Add(fp)
            fp.SetPosition(pt(x, y))
            fp.SetOrientationDegrees(rot)
            for pad in fp.Pads():
                if (ref, pad.GetNumber()) in pads:
                    pad.SetNet(self.net(pads[ref, pad.GetNumber()]))
                if f"{ref}.{pad.GetNumber()}" in SOLID:
                    pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
            fp.Reference().SetLayer(F_S if ref == "Q_LOAD" else pcbnew.F_Fab)
        assert not PLACE, PLACE

    def zone(
        self, net, layer, points, priority, pads=pcbnew.ZONE_CONNECTION_THT_THERMAL
    ):
        z = pcbnew.ZONE(self.board)
        z.SetLayer(layer)
        z.SetNet(self.net(net))
        for p in points:
            z.AppendCorner(pt(*p), -1)
        z.SetAssignedPriority(priority)
        z.SetLocalClearance(pcbnew.FromMM(0.2))
        z.SetMinThickness(pcbnew.FromMM(0.2))
        z.SetPadConnection(pads)
        z.SetThermalReliefGap(pcbnew.FromMM(0.3))
        z.SetThermalReliefSpokeWidth(pcbnew.FromMM(1.0 if net == VS else 0.4))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        self.board.Add(z)
        return z

    def track(self, net, layer, width, points):
        for a, b in ((points[i - 1], points[i]) for i in range(1, len(points))):
            t = pcbnew.PCB_TRACK(self.board)
            t.SetStart(pt(*a))
            t.SetEnd(pt(*b))
            t.SetLayer(layer)
            t.SetWidth(pcbnew.FromMM(width))
            t.SetNet(self.net(net))
            t.SetLocked(True)
            self.board.Add(t)
            if hasattr(self, "_obstacles"):
                self._obstacles.append(t.GetEffectiveShape(layer))

    def via(self, net, x, y):
        v = pcbnew.PCB_VIA(self.board)
        v.SetPosition(pt(x, y))
        v.SetWidth(pcbnew.FromMM(0.5))
        v.SetDrill(pcbnew.FromMM(0.3))
        v.SetNet(self.net(net))
        v.SetLocked(True)
        self.board.Add(v)
        if hasattr(self, "_obstacles"):
            self._obstacles.append(v.GetEffectiveShape(F_Cu))

    def copper(self):
        for i, (net, layer, points) in enumerate(ZONES):
            self.zone(
                net,
                layer,
                points,
                10 + i,
                pcbnew.ZONE_CONNECTION_THT_THERMAL
                if net == VS
                else pcbnew.ZONE_CONNECTION_FULL,
            )
        for args in TRACKS:
            self.track(*args)
        for net, points in VIAS.items():
            for p in points:
                self.via(net, *p)

    def planes(self):
        # every GND pad has its own via or solid area, so the outer pours stay off the pads
        for layer, pads in (
            (In1_Cu, pcbnew.ZONE_CONNECTION_THERMAL),
            (In2_Cu, pcbnew.ZONE_CONNECTION_THERMAL),
            (F_Cu, pcbnew.ZONE_CONNECTION_NONE),
            (B_Cu, pcbnew.ZONE_CONNECTION_NONE),
        ):
            self.zone("GND", layer, rect(0.4, 0.4, WIDTH - 0.4, HEIGHT - 0.4), 0, pads)

    def free(self, x, y, margin=0.45, net="GND", allow=()):
        """True when a via of `net` fits: clear of foreign copper, SMD pads and holes.

        Zones of foreign nets are avoided, except those in `allow` (the GND fanout
        stitches straight through the In2 3V3 pocket; the fill clears around it).
        """
        spot = pcbnew.SHAPE_CIRCLE(pt(x, y), pcbnew.FromMM(margin))
        if not hasattr(self, "_obstacles"):
            self._obstacles = [
                i.GetEffectiveShape(layer)
                for i in [*self.board.GetPads(), *self.board.GetTracks()]
                for layer in (F_Cu, In2_Cu, B_Cu)
                if i.IsOnLayer(layer)
            ]
        if any(shape.Collide(spot, 0) for shape in self._obstacles):
            return False
        if any(math.dist((x, y), hole) < 3.5 for hole in HOLES):
            return False
        servo = [
            z
            for z in self.board.Zones()
            if z.GetNetname() != net and z.GetNetname() not in allow
        ]
        return not any(z.Outline().Collide(spot, 0) for z in servo)

    def fanout(self):
        """Own via for every GND pad outside the solid areas, fine pitch first."""
        solid = [z for z in self.board.Zones() if z.GetNetname() == "GND"]
        pads = [
            p
            for p in self.board.GetPads()
            if p.GetNetname() == "GND"
            and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
            and not any(z.Outline().Contains(p.GetPosition()) for z in solid)
        ]
        for pad in sorted(pads, key=lambda p: min(p.GetSizeX(), p.GetSizeY())):
            x, y = (pcbnew.ToMM(v) - ORIGIN for v in pad.GetPosition())
            spots = [
                (
                    x + d / 20 * math.cos(a * math.pi / 8),
                    y + d / 20 * math.sin(a * math.pi / 8),
                )
                for d in range(12, 60)
                for a in range(16)
            ]
            spot = next(
                (
                    s
                    for s in spots
                    if self.free(*s, allow=("/3V3_BRD",)) and self.clear(pad, s)
                ),
                None,
            )
            assert spot, (
                f"no room for a GND via at {pad.GetParentAsString()}.{pad.GetNumber()}"
            )
            self.via("GND", *spot)
            self.track("GND", F_Cu, 0.25, [(x, y), spot])

    def clear(self, pad, spot, net="GND"):
        way = pcbnew.SHAPE_SEGMENT(pad.GetPosition(), pt(*spot), pcbnew.FromMM(0.58))
        others = [
            i
            for i in [*self.board.GetPads(), *self.board.GetTracks()]
            if i.IsOnLayer(F_Cu)
        ]
        return not any(
            i.GetNetname() != net and i.GetEffectiveShape(F_Cu).Collide(way, 0)
            for i in others
        )

    def stitch(self):
        for i in range(WIDTH // 2 - 1):
            for j in range(HEIGHT // 2 - 1):
                x, y = 2 + 2 * i, 2 + 2 * j
                if self.free(x, y):
                    self.via("GND", x, y)

    def returns(self):
        """GND via next to every signal and 3V3 layer change, so the return current can follow it between In1 and In2."""
        ground = [
            tuple(pcbnew.ToMM(v) - ORIGIN for v in i.GetPosition())
            for i in [*self.board.GetPads(), *self.board.GetTracks()]
            if i.GetNetname() == "GND" and i.HasHole()
        ]
        spots = [
            tuple(pcbnew.ToMM(v) - ORIGIN for v in t.GetPosition())
            for t in [*self.board.GetTracks(), *self.board.GetPads()]
            if t.HasHole()
            and t.GetNetname() not in {"GND", "", *DRAWN}
            and not t.GetNetname().startswith("unconnected")
        ]
        for x, y in spots:
            if any(math.dist((x, y), g) < 1.0 for g in ground):
                continue
            ring = (
                (
                    x + d / 20 * math.cos(a * math.pi / 12),
                    y + d / 20 * math.sin(a * math.pi / 12),
                )
                for d in range(13, 41)
                for a in range(24)
            )
            spot = next((s for s in ring if self.free(*s, margin=0.42)), None)
            if spot:
                self.via("GND", *spot)
                ground.append(spot)

    def widen(self, net="/3V3_BRD", widths=(1.0, 0.8, 0.6, 0.5)):
        """Grow every top and bottom track of the rail to the widest size its neighbours allow."""
        items = [*self.board.GetPads(), *self.board.GetTracks()]
        gap = pcbnew.FromMM(0.2)
        antipad = pcbnew.FromMM(0.35)
        self.__dict__.pop("_obstacles", None)
        for layer in (F_Cu, B_Cu):
            foreign = [
                (i.GetEffectiveShape(layer), antipad if i.HasHole() else gap)
                for i in items
                if i.IsOnLayer(layer) and i.GetNetname() != net
            ] + [
                (z.Outline(), gap)
                for z in self.board.Zones()
                if z.IsOnLayer(layer) and z.GetNetname() != net
            ]
            if layer == B_Cu:
                foreign += [
                    (i.GetEffectiveShape(In2_Cu), antipad)
                    for i in items
                    if i.GetLayer() == In2_Cu
                ]
            for t in items:
                if (
                    t.GetClass() != "PCB_TRACK"
                    or t.GetNetname() != net
                    or t.GetLayer() != layer
                ):
                    continue
                ends = [
                    [pcbnew.ToMM(v) - ORIGIN for v in p]
                    for p in (t.GetStart(), t.GetEnd())
                ]
                edge = min(min(x, y, WIDTH - x, HEIGHT - y) for x, y in ends)
                for width in widths:
                    if edge - width / 2 < 0.5:
                        continue
                    way = pcbnew.SHAPE_SEGMENT(
                        t.GetStart(), t.GetEnd(), pcbnew.FromMM(width)
                    )
                    if not any(shape.Collide(way, g) for shape, g in foreign):
                        t.SetWidth(pcbnew.FromMM(width))
                        break

    def labels(self):
        for text, x, y, size, rot, layer in LABELS:
            t = pcbnew.PCB_TEXT(self.board)
            t.SetText(text)
            t.SetPosition(pt(x, y))
            t.SetTextSize(VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
            t.SetTextThickness(pcbnew.FromMM(max(0.15, size * 0.15)))
            t.SetTextAngleDegrees(rot)
            t.SetLayer(layer)
            t.SetMirrored(layer == B_S)
            self.board.Add(t)
            if hasattr(self, "_obstacles"):
                self._obstacles.append(t.GetEffectiveShape(layer))

    def dsn(self, path):
        """Router view: servo copper becomes keepout, finished nets disappear."""
        b = self.board
        heads = [
            ("", layer, rect(x - 3.2, y - 3.2, x + 3.2, y + 3.2))
            for x, y in HOLES
            for layer in (F_Cu, B_Cu)
        ]
        wires = [
            ("", t.GetLayer(), corridor(t))
            for t in b.GetTracks()
            if t.GetNetname() in DRAWN and t.GetClass() == "PCB_TRACK"
        ]
        # L4 returns through In2: keep the router off the copper that splits it
        wires += [
            ("", B_Cu, corridor(t, 0.3, 0.0 if t.GetNetname() in DRAWN else 0.4))
            for t in b.GetTracks()
            if t.GetLayer() == In2_Cu and t.GetLength() > pcbnew.FromMM(1.2)
        ]
        spots = [
            ("", layer, rect(x - 0.4, y - 0.4, x + 0.4, y + 0.4))
            for x, y in VIAS[LOGIC]
            for layer in (F_Cu, B_Cu)
        ]
        areas = list(b.Zones())
        for pad in b.GetPads():
            for z in areas:
                if (
                    z.GetNet() == pad.GetNet()
                    and z.IsOnLayer(F_Cu)
                    and z.Outline().Contains(pad.GetPosition())
                ):
                    pad.SetNetCode(0)
        for _, layer, points in ZONES + heads + wires + spots:
            if layer == In2_Cu:
                continue
            k = self.zone("GND", layer, points, 0)
            k.SetIsRuleArea(True)
            k.SetDoNotAllowTracks(True)
            k.SetDoNotAllowVias(True)
            k.SetDoNotAllowPads(False)
            k.SetDoNotAllowZoneFills(False)
            k.SetDoNotAllowFootprints(False)
        done = [z for z in areas if z.GetNetname() in VOUT.values()]
        for item in [*b.GetPads(), *b.GetTracks()]:
            if item.GetNetname() in DRAWN or any(
                z.Outline().Contains(item.GetPosition()) for z in done
            ):
                item.SetNetCode(0)
        for layer in (In1_Cu, In2_Cu):
            self.zone("GND", layer, rect(0.4, 0.4, WIDTH - 0.4, HEIGHT - 0.4), 0)
            b.SetLayerType(layer, pcbnew.LT_POWER)
        assert pcbnew.ExportSpecctraDSN(b, str(path))

    def signals(self, ses):
        """Tracks and vias of the router session (units: tenths of a micrometre)."""
        text = Path(ses).read_text()
        scale = 1e3 / float(re.findall(r"\(resolution um (\d+)\)", text)[0])
        text = text[text.index("(network_out") :]
        layers = {"F.Cu": F_Cu, "B.Cu": B_Cu, "In1.Cu": In1_Cu, "In2.Cu": In2_Cu}
        for chunk in re.split(r"\(net ", text)[1:]:
            name = chunk.split('"')[1] if chunk[0] == '"' else chunk.split()[0]
            for layer, width, coords in re.findall(
                r"\(path (\S+) (\d+)\s+([-\d\s]+)\)", chunk
            ):
                v = [int(c) * scale / 1e6 for c in coords.split()]
                pts = [(x - ORIGIN, -y - ORIGIN) for x, y in zip(v[::2], v[1::2])]
                self.track(
                    name, layers[layer], max(0.15, int(width) * scale / 1e6), pts
                )
            for x, y in re.findall(r'\(via "?Via\S+\s+(-?\d+) (-?\d+)', chunk):
                self.via(
                    name, int(x) * scale / 1e6 - ORIGIN, -int(y) * scale / 1e6 - ORIGIN
                )


def main():
    mode, netlist, path = sys.argv[1:]
    layout = Layout(netlist)
    layout.copper()
    layout.fanout()
    if mode == "place":
        layout.dsn(path)
        layout.board.Save(str(Path(path).with_suffix(".kicad_pcb")))
        return
    layout.signals(path)
    if mode != "finish":
        raise ValueError(mode)
    layout.returns()
    layout.widen()
    layout.stitch()
    layout.planes()
    layout.labels()
    layout.board.BuildConnectivity()
    pcbnew.ZONE_FILLER(layout.board).Fill(layout.board.Zones())
    # leave the project file alone: only the board is generated
    pcbnew.SaveBoard(str(PCB), layout.board, True)


main()
