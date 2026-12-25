"""Rebuild the Rev 3 mainboard layout from the schematic netlist (run with the Python inside KiCad 10).

    kicad-cli sch export netlist --format kicadxml -o net.xml bunny_mainboard.kicad_sch
    python3 mainboard_layout.py place net.xml route.dsn    # writes the DSN for the signal router
    java -jar freerouting-1.9.0.jar -de route.dsn -do mainboard_route.ses -mp 60 -mt 1
    python3 mainboard_layout.py finish net.xml mainboard_route.ses  # writes bunny_mainboard.kicad_pcb

Outline, stackup, design rules and the back artwork come from the existing board file. Coordinates are mm from the
upper left board corner, y down. Power copper, Kelvin taps and buck loops are drawn here; the router only gets signals.
"""

import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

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

# ref: (x, y, rotation)
PLACE = {
    "H1": (5, 5, 0), "H2": (55, 8, 0), "H3": (5, 85, 0), "H4": (55, 85, 0),
    "FID1": (9.5, 3.5, 0), "FID2": (50.5, 3.5, 0), "FID3": (9.8, 84.3, 0),
    "J_DEVKIT_A": (13.49, 8.5, 0), "J_DEVKIT_B": (46.51, 8.5, 0),
    "J_DISP": (24.5, 4.55, 0), "J_QWIIC": (42.5, 3.25, 0),
    # left column, top to bottom
    "J_EXT": (5.95, 23.0, 0), "J_EAR_L": (4.5, 40.4, 0), "F_EXT": (10.0, 41.2, 90), "R_EAR_L": (8.0, 45.2, 90),
    "J_BUS_L": (5.6, 54.3, -90), "PAD_L_HIP": (5, 66.9, 0), "PAD_L_KNEE": (5, 75.3, 0),
    # right column
    "SW_USR": (54.3, 14.6, 0), "R_SW_PU": (50.0, 19.5, 90), "J_DBG": (55.2, 23.9, -90), "J_EAR_R": (55.5, 31.4, 0),
    "R_EAR_R": (50.8, 34, 90), "J_BUS_R": (54.6, 43.7, 90), "C_BULK": (54, 56.6, 90),
    "PAD_R_HIP": (55, 67.4, 0), "PAD_R_KNEE": (55, 75.6, 0),
    # logic
    "C_DISP": (17, 9.8, 0), "C_TXBUF": (22, 13, 0), "C_RXBUF": (37, 13, 0), "U_TX_BUF": (22, 18, 0), "U_RX_BUF": (37, 18, 0),
    "R_BUS_L": (28.5, 14.5, 0), "R_BUS_R": (28.5, 17.5, 0), "R_PU_L": (28.5, 20.5, 0), "R_PU_R": (28.5, 23.5, 0),
    "R_TXEN_L": (17.2, 14, 90), "R_TXEN_R": (17.2, 18.5, 90), "R_TX_L_PU": (17.2, 23, 90), "R_TX_R_PU": (21.5, 23.5, 0),
    "R_RX_L": (42.8, 15.5, 90), "R_RX_R": (42.8, 20.5, 90),
    "U_IMU": (30, 30.5, 0), "C_IMU_VDD": (25, 28.5, 90), "C_IMU_1U": (25, 32.5, 90), "C_IMU_IO": (35, 28.5, 90), "R_IMU_CS": (35, 32.5, 90),
    "U_LDO3V3": (21.5, 40, 0), "C_LDO_IN": (17.2, 38, 90), "C_LDO_OUT": (17.2, 42.5, 90), "R_LDO_EN": (26, 38.5, 0), "R_LDO_PD": (26, 41.5, 0),
    "D_BUZ": (31, 38.5, 0), "R_BUZ_SER": (31, 42, 0), "BZ1": (37, 40.5, 0), "Q_BUZ": (42.2, 40.5, 0), "R_BUZ_PD": (42.2, 45, 0),
    "D_LED1": (18.5, 46.4, 0), "R_LED1": (22.5, 46.4, 0), "D_LED2": (27.5, 46.4, 0), "R_LED2": (31.5, 46.4, 0),
    # servo supply: PAD_SRV_IN -> R_SHUNT -> Q_LOAD -> VSERVO, bottom to top
    "PAD_SRV_IN": (18, 86, 0), "D_TVS": (23, 86, -90), "R_SHUNT": (27.85, 83.45, 90), "Q_LOAD": (24.8, 71.6, 90),
    "D_FREEWHEEL": (40.2, 74.4, 0), "R_G_PU": (18.8, 78.0, 90), "C_SS": (20.4, 78.0, 90), "D_GZ": (16.65, 78.85, 90),
    "U_INA226": (33.0, 84.8, 180), "C_INA": (31.4, 82, 0), "R_SDA": (31.5, 88.4, 0), "R_SCL": (34.8, 88.4, 0), "R_INA_PU": (38.1, 88.4, 0),
    "Q_EN": (31.85, 78.6, 0), "R_G_SER": (35.4, 77.05, 0), "R_EN_PD": (35.4, 78.75, 0), "D_OC": (35.6, 80.7, 0),
    "R_EN_SER": (38.7, 77.05, 0), "JP_OC": (42.0, 77.05, 0),
    "PAD_TAP": (42.6, 87.8, 0), "F2": (41.6, 83.9, 180), "D_REV": (41.0, 79.9, 180),
    "D_5V": (20, 62.9, 0), "JP_EAR5V": (30.0, 62.3, 180),
}  # fmt: skip
HOLES = [PLACE[f"H{i}"][:2] for i in range(1, 5)]
MECHANICAL = ("H", "FID")  # not in the schematic
# buck cell around the converter at (0, 0): input loop left, switch node below, feedback above
BUCK = {
    "C_IN{}_HF": (-2.5, 0.5, -90), "C_IN{}A": (-4.35, 0.5, -90), "C_IN{}B": (-6.45, 0.5, -90),
    "C_BST{}": (2.55, 1.65, 90), "L_{}V": (2.0, 6.6, -90), "C_OUT{}A": (-3.3, 8.8, 180), "C_OUT{}B": (-3.3, 6.7, 180),
    "R_FB{}_BOT": (0.05, -2.4, 180), "R_FB{}_TOP": (3.3, -2.4, 180), "C_SS{}": (3.7, -0.65, 0),
}  # fmt: skip
BUCKS = {"5": (23.0, 50.8), "4": (37.2, 50.8)}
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
    (SRV, F_Cu, [(15.6, 82.0), (27.3, 82.0), (27.3, 85.8), (29.7, 85.8), (29.7, 89.6), (24.6, 89.6), (24.6, 86.5), (22, 86.5), (21.4, 85.9), (15.6, 85.9)]),
    (SRV, B_Cu, [(15.4, 80.2), (29.7, 80.2), (29.7, 89.6), (22.2, 89.6), (22.2, 86.0), (15.4, 86.0)]),
    (LO, F_Cu, [(24.3, 75.6), (29.5, 75.6), (29.5, 81.1), (24.3, 81.1)]),
    # drain area, both arms through the DevKit rows, fingers to the + pads
    (VS, F_Cu, [
        (1.6, 63.4), (11.4, 63.4), (11.4, 65.4), (43.2, 65.4), (43.2, 68.2), (48.4, 68.2), (48.4, 59.0), (56, 59.0), (56, 62.6), (58.4, 62.6),
        (58.4, 67.0), (52.4, 67.0), (52.4, 72.2), (58.4, 72.2), (58.4, 75.2), (52.4, 75.2), (52.4, 77.6), (44.8, 77.6), (44.8, 75.9), (39.7, 75.9), (39.7, 75.2),
        (21.0, 75.2), (21.0, 76.0), (8, 76.0), (8, 75.0), (1.6, 75.0), (1.6, 72.1), (7.8, 72.1), (7.8, 66.7), (1.6, 66.7),
    ]),
    (VS, B_Cu, [
        (1.6, 63.4), (21, 63.4), (21, 65.4), (43.2, 65.4), (43.2, 68.2), (48.4, 68.2), (48.4, 59.0), (58.4, 59.0), (58.4, 82.0), (44.6, 82.0), (44.6, 75.2), (31.6, 75.2),
        (31.6, 76.6), (1.6, 76.6),
    ]),
    ("GND", F_Cu, rect(39.9, 72.8, 44.4, 75.9)),
    ("GND", F_Cu, rect(29.3, 83.5, 31.6, 84.5)),
    ("GND", F_Cu, [(8, 86.2), (21.2, 86.2), (21.8, 86.8), (24.4, 86.8), (24.4, 89.6), (8, 89.6)]),
    ("GND", F_Cu, rect(1.6, 66.9, 7.6, 71.8)),
    ("GND", F_Cu, rect(1.6, 75.3, 7.8, 80.0)),
    ("GND", F_Cu, rect(52.6, 67.2, 58.4, 72.0)),
    ("GND", F_Cu, rect(52.6, 75.4, 58.4, 80.6)),
    ("GND", F_Cu, rect(51.4, 50.2, 56.6, 54.9)),
]  # fmt: skip
CELL_ZONES = [
    (lambda n: LOGIC, [(-7.4, -1.4), (-1.6, -1.4), (-1.6, 0.05), (-0.45, 0.05), (-0.45, 0.45), (-7.4, 0.45)]),
    (lambda n: "GND", [(-7.4, 0.58), (-0.3, 0.58), (-0.3, 1.3), (-1.4, 2.2), (-7.4, 2.2)]),
    (SW.get, [(0.42, 0.6), (1.3, 0.6), (1.9, 1.75), (4.9, 1.75), (4.9, 5.2), (-0.8, 5.2), (-0.8, 3.4), (0.42, 2.0)]),
    (VOUT.get, [(-2.9, 6.0), (-1.75, 6.0), (-1.75, 7.9), (4.9, 7.9), (4.9, 9.9), (-2.9, 9.9)]),
]  # fmt: skip
for n, pos in BUCKS.items():
    ZONES += [(net(n), F_Cu, shift(pts, *pos)) for net, pts in CELL_ZONES]

# (net, layer, width, points)
TRACKS = [
    # Kelvin taps from the inner edges of the shunt pads
    (SRV, F_Cu, 0.2, [(28.5, 86.1), (28.5, 85.5), (29.6, 85.5), (29.9, 85.8), (30.8, 85.8)]),
    (LO, F_Cu, 0.2, [(28.5, 80.8), (28.5, 84.75), (30.8, 84.75), (31.3, 84.8), (31.3, 85.3), (30.8, 85.3)]),
    # gate network to the source copper
    (LO, F_Cu, 0.3, [(16.65, 80.55), (17.8, 80.55), (18.8, 79.6), (24.6, 79.6)]),
    (LO, F_Cu, 0.3, [(18.8, 78.83), (18.8, 79.6)]),
    (LO, F_Cu, 0.3, [(20.4, 78.83), (20.4, 79.6)]),
    ("/FET_GATE", F_Cu, 0.3, [(16.65, 77.18), (22.4, 77.18)]),
    # 5 V to the DevKit goes round the servo copper
    ("/V5_SYS", F_Cu, 0.5, [(18.0, 62.9), (15.3, 62.9), (15.1, 63.11), (12, 63.11), (11.3, 62.4)]),
    ("/V5_SYS", F_Cu, 0.8, [(11.3, 62.4), (1.6, 62.4), (0.8, 63.2), (0.8, 80.2), (1.5, 80.9), (10.8, 80.9), (12.1, 82.16), (13.49, 82.16)]),
    # crossings under the servo copper
    ("/SERVO_EN", In2_Cu, 0.25, [(13.49, 13.58), (15.0, 15.1), (15.0, 61.0), (18.4, 64.4), (32.4, 64.4), (32.4, 75.95)]),
    ("/BUS_L_TX_EN_N", In2_Cu, 0.25, [(46.51, 61.84), (45.0, 60.3), (45.0, 12.3), (44.0, 11.3), (19.6, 11.3)]),
    ("/3V3_BRD", F_Cu, 0.25, [(30.9, 83.8), (30.6, 82.9), (30.6, 82.0)]),
    ("/INA_ALERT", In2_Cu, 0.25, [(33.1, 64.4), (33.1, 81.8), (36.4, 85.1)]),
    ("/I2C_SDA", In2_Cu, 0.25, [(34.0, 64.4), (34.0, 81.95), (36.4, 84.35)]),
    ("/I2C_SCL", In2_Cu, 0.25, [(34.9, 64.4), (34.9, 82.1), (36.4, 83.6)]),
    ("/3V3_BRD", In2_Cu, 0.3, [(31.75, 65.05), (31.75, 79.65), (30.5, 80.9)]),
    ("/3V3_BRD", F_Cu, 0.3, [(30.5, 80.9), (30.6, 82.0)]),
    ("/3V3_BRD", In2_Cu, 0.3, [(30.5, 80.9), (32.3, 82.7), (32.3, 86.35), (33.15, 87.2)]),
    ("/3V3_BRD", F_Cu, 0.25, [(33.15, 87.2), (33.15, 88.4), (32.3, 88.4)]),
    ("/3V3_BRD", B_Cu, 0.3, [(31.75, 65.05), (31.75, 60.8)]),
    ("/3V3_BRD", F_Cu, 0.3, [(31.75, 60.8), (29.2, 58.25), (29.2, 43.3), (29.5, 42.6), (29.5, 42.0)]),
    ("/INA_ALERT", B_Cu, 0.2, [(36.4, 85.1), (38.0, 85.1), (43.9, 79.2), (43.9, 77.05)]),
    ("/INA_ALERT", F_Cu, 0.2, [(43.9, 77.05), (42.82, 77.05)]),
    ("/I2C_SCL", F_Cu, 0.2, [(35.1, 83.8), (36.2, 83.8), (36.4, 83.6)]),
    ("/I2C_SDA", F_Cu, 0.2, [(35.1, 84.3), (36.4, 84.35)]),
    ("/INA_ALERT", F_Cu, 0.2, [(35.1, 84.8), (36.1, 84.8), (36.4, 85.1)]),
    # converter outputs that leave the solid areas
    ("/V5_BUCK", F_Cu, 1.0, [(26.5, 61.7), (25.3, 62.9), (22, 62.9)]),
    ("/V5_BUCK", F_Cu, 0.5, [(27.3, 61.7), (28.6, 62.3), (29.18, 62.3)]),
    ("/V_EAR", F_Cu, 0.5, [(40.7, 61.7), (40.1, 62.3), (30.82, 62.3)]),
    ("/BUS_L_TX", F_Cu, 0.2, [(46.51, 66.92), (47.9, 65.5), (47.9, 57.96)]),
    ("/EAR_L_PWM", B_Cu, 0.2, [(46.51, 54.22), (45.2, 52.9), (45.2, 46.6), (43.9, 45.33), (10.0, 45.33)]),
    ("/EAR_L_PWM", F_Cu, 0.2, [(10.0, 45.33), (9.3, 46.03), (8.0, 46.03)]),
    ("/BUS_R_TX_EN_N", In2_Cu, 0.25, [(46.51, 74.54), (45.0, 73.0), (45.0, 67.8), (44.1, 66.9)]),
    (LOGIC, In2_Cu, 1.5, [(42.4, 78.45), (42.4, 66.6), (38.7, 62.9), (31.6, 62.9), (29.6, 60.9), (29.6, 48.9), (16.4, 48.9)]),
    (LOGIC, In2_Cu, 1.5, [(29.6, 48.9), (33.6, 48.9)]),
    (LOGIC, F_Cu, 1.5, [(42.4, 78.45), (42.4, 79.9)]),
    ("/VBAT_TAP", F_Cu, 1.5, [(43.74, 83.9), (43.74, 86.6)]),
    ("Net-(D_REV-A)", F_Cu, 1.1, [(39.46, 83.9), (39.0, 79.9)]),
]  # fmt: skip


def corridor(track, gap=0.17):
    """Outline of a track with clearance, as board coordinates."""
    (ax, ay), (bx, by) = (
        [pcbnew.ToMM(v) - ORIGIN for v in p] for p in (track.GetStart(), track.GetEnd())
    )
    length = math.dist((ax, ay), (bx, by))
    w = pcbnew.ToMM(track.GetWidth()) / 2 + gap
    ux, uy = (bx - ax) / length * w, (by - ay) / length * w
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
    VS: grid(18.6, 66.1, 21.0, 73.3) + grid(28.7, 66.1, 31.1, 73.3) + grid(8.6, 67.3, 11.0, 74.5) + grid(8.6, 64.1, 11.0, 64.9)
    + grid(48.9, 69.0, 51.3, 76.2) + grid(1.9, 64.3, 1.9, 65.9) + grid(1.9, 72.7, 1.9, 74.3) + grid(57.7, 63.2, 57.7, 66.4)
    + grid(57.7, 72.6, 57.7, 74.2) + grid(52.2, 63.0, 52.2, 66.2) + grid(52.2, 72.7, 52.2, 74.3),
    SRV: grid(15.9, 82.45, 19.9, 82.45) + grid(20.5, 82.4, 21.3, 85.6) + grid(24.7, 82.4, 26.3, 85.6) + grid(25.0, 87.6, 29.0, 89.2),
    "GND": grid(8.4, 86.8, 14.8, 89.2) + grid(20.8, 87.0, 21.6, 89.4) + grid(1.8, 70.4, 7.4, 71.2) + grid(2.6, 78.8, 11.4, 79.6)
    + grid(53.2, 70.9, 58.0, 71.7) + grid(48.9, 79.4, 58.1, 80.2) + [(29.5, 84.0)] + grid(43.95, 73.1, 43.95, 75.5) + grid(47.6, 86.2, 50.8, 89.4) + grid(51.9, 50.7, 51.9, 54.7) + grid(56.1, 50.7, 56.1, 54.7),
    LOGIC: [(41.6, 78.45), (42.4, 78.45), (43.2, 78.45)],
    "/SERVO_EN": [(32.4, 75.95)], "/BUS_L_TX_EN_N": [(19.6, 11.3)], "/INA_ALERT": [(33.1, 64.4), (36.4, 85.1), (43.9, 77.05)],
    "/I2C_SDA": [(34.0, 64.4), (36.4, 84.35)], "/I2C_SCL": [(34.9, 64.4), (36.4, 83.6)], "/3V3_BRD": [(31.75, 65.05), (30.5, 80.9), (33.15, 87.2), (31.75, 60.8)], "/BUS_R_TX_EN_N": [(44.1, 66.9)], "/EAR_L_PWM": [(10.0, 45.33)],
}  # fmt: skip
for n, (bx, by) in BUCKS.items():
    VIAS["GND"] += shift(
        [
            (-6.2, 2.7),
            (-4.8, 2.7),
            (-4.0, 2.7),
            (-2.9, 2.7),
            (-2.1, 2.7),
            (-5.6, 8.4),
            (-5.6, 7.1),
        ],
        bx,
        by,
    )
    ZONES.append(("GND", F_Cu, shift(rect(-7.4, 2.0, -1.6, 3.1), bx, by)))
    TRACKS.append((VOUT[n], F_Cu, 1.0, shift([(3.5, 9.5), (3.5, 10.9)], bx, by)))
    TRACKS.append((VOUT[n], F_Cu, 1.0, shift([(3.5, 10.9), (4.3, 10.9)], bx, by)))
    TRACKS.append(
        (VOUT[n], B_Cu, 0.8, shift([(4.3, 10.9), (5.3, 9.9), (5.3, -3.2)], bx, by))
    )
    TRACKS.append(
        (VOUT[n], F_Cu, 0.4, shift([(5.3, -3.2), (4.5, -2.4), (4.1, -2.4)], bx, by))
    )
    VIAS[VOUT[n]] = shift([(4.3, 10.9), (5.3, -3.2)], bx, by)
    VIAS[LOGIC] += shift(grid(-6.6, -1.9, -3.6, -1.9, 1.0), bx, by)
    ZONES.append((LOGIC, F_Cu, shift(rect(-7.4, -2.7, -1.7, -1.0), bx, by)))

SOLID = (
    "U_BUCK5.4",
    "U_BUCK4.4",
    "U_INA226.7",
)  # fine pitch GND pins, no room for thermal spokes
DRAWN = {SRV, LO, VS, LOGIC, *SW.values()}  # finished here, hidden from the router

# silkscreen: (text, x, y, size, rotation, layer)
F_S, B_S = pcbnew.F_SilkS, pcbnew.B_SilkS
LABELS = [
    ("BUNNY REV 3", 30, 35.7, 1.2, 0, F_S), ("REAR >", 32, 44.3, 1.0, 0, F_S),
    ("BATT +", 18, 81.95, 0.8, 0, F_S), ("BATT -", 12.6, 88.0, 1.0, 0, F_S), ("3S TAP +", 48.0, 87.8, 1.0, 0, F_S),
    ("+", 8.3, 65.1, 1.4, 0, F_S), ("-", 8.3, 68.7, 1.4, 0, F_S), ("+", 8.3, 73.5, 1.4, 0, F_S), ("-", 8.3, 77.1, 1.4, 0, F_S),
    ("+", 51.8, 65.6, 1.4, 0, F_S), ("-", 51.8, 69.2, 1.4, 0, F_S), ("+", 51.8, 73.8, 1.4, 0, F_S), ("-", 51.8, 77.4, 1.4, 0, F_S),
    ("L HIP", 1.7, 66.9, 1.0, 90, F_S), ("L KNEE", 1.7, 75.3, 1.0, 90, F_S), ("R HIP", 58.4, 67.4, 1.0, 90, F_S), ("R KNEE", 58.4, 75.6, 1.0, 90, F_S),
    ("EXT", 6.2, 38.0, 1.0, 0, F_S), ("EAR L", 2.0, 43.0, 1.0, 90, F_S), ("BUS L", 10.7, 49.6, 1.0, 90, F_S), ("D", 10.6, 56.8, 1.0, 0, F_S), ("G", 10.6, 54.3, 1.0, 0, F_S),
    ("USR", 50.3, 14.6, 1.0, 90, F_S), ("DBG", 50.8, 25.5, 1.0, 90, F_S), ("EAR R", 58.1, 33.7, 1.0, 90, F_S), ("BUS R", 50.6, 38.8, 1.0, 90, F_S), ("G", 49.5, 42.25, 1.0, 0, F_S), ("D", 49.5, 44.75, 1.0, 0, F_S),
    ("S", 6.6, 40.4, 0.8, 0, F_S), ("+", 6.6, 42.94, 0.8, 0, F_S), ("-", 6.6, 45.48, 0.8, 0, F_S),
    ("S", 53.4, 31.4, 0.8, 0, F_S), ("+", 53.4, 33.94, 0.8, 0, F_S), ("-", 53.4, 36.48, 0.8, 0, F_S),
    ("TX BUF", 22.2, 14.4, 0.8, 0, F_S), ("RX BUF", 37.2, 14.4, 0.8, 0, F_S), ("IMU", 30, 27.8, 0.8, 0, F_S), ("LDO 3V3", 22, 37.3, 0.8, 0, F_S),
    ("B.U.N.N.Y. MAINBOARD", 30, 48.0, 1.5, 0, B_S), ("REV 3   2026-12-25", 30, 53.5, 1.5, 0, B_S),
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
            if "LCSC" in props:
                fp.SetField("LCSC", props["LCSC"])
                field = fp.GetField("LCSC")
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

    def via(self, net, x, y):
        v = pcbnew.PCB_VIA(self.board)
        v.SetPosition(pt(x, y))
        v.SetWidth(pcbnew.FromMM(0.5))
        v.SetDrill(pcbnew.FromMM(0.3))
        v.SetNet(self.net(net))
        v.SetLocked(True)
        self.board.Add(v)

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
            self.zone("GND", layer, rect(0.4, 0.4, 59.6, 89.6), 0, pads)

    def free(self, x, y, margin=0.45):
        """True when a GND via fits: clear of foreign copper, SMD pads and holes on every layer."""
        spot = pcbnew.SHAPE_CIRCLE(pt(x, y), pcbnew.FromMM(margin))
        items = [*self.board.GetPads(), *self.board.GetTracks()]
        for layer in (F_Cu, In2_Cu, B_Cu):
            for i in items:
                if i.IsOnLayer(layer) and i.GetEffectiveShape(layer).Collide(spot, 0):
                    return False
        if any(math.dist((x, y), hole) < 3.5 for hole in HOLES):
            return False
        servo = [z for z in self.board.Zones() if z.GetNetname() != "GND"]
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
                (s for s in spots if self.free(*s) and self.clear(pad, s)), None
            )
            assert spot, (
                f"no room for a GND via at {pad.GetParentAsString()}.{pad.GetNumber()}"
            )
            self.via("GND", *spot)
            self.track("GND", F_Cu, 0.25, [(x, y), spot])

    def clear(self, pad, spot):
        way = pcbnew.SHAPE_SEGMENT(pad.GetPosition(), pt(*spot), pcbnew.FromMM(0.58))
        others = [
            i
            for i in [*self.board.GetPads(), *self.board.GetTracks()]
            if i.IsOnLayer(F_Cu)
        ]
        return not any(
            i.GetNetname() != "GND" and i.GetEffectiveShape(F_Cu).Collide(way, 0)
            for i in others
        )

    def stitch(self):
        for i in range(29):
            for j in range(44):
                x, y = 2 + 2 * i, 2 + 2 * j
                if self.free(x, y):
                    self.via("GND", x, y)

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
            self.zone("GND", layer, rect(0.4, 0.4, 59.6, 89.6), 0)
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
                self.track(name, layers[layer], int(width) * scale / 1e6, pts)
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
    layout.stitch()
    layout.planes()
    layout.labels()
    layout.board.BuildConnectivity()
    pcbnew.ZONE_FILLER(layout.board).Fill(layout.board.Zones())
    layout.board.Save(str(PCB))


main()
