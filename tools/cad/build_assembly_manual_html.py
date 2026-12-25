#!/usr/bin/env python3
"""Build the picture manual (index.html) and the parts list (parts.html).

Every step is a row of numbered frames with a caption of at most six words. Parts and
quantities come from the BOM, frame images from render_assembly_manual.py.
"""

from __future__ import annotations

import argparse
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "parts"))
from bom import ROBOT, Bom, cost_text, first_offer, maker, spec_text

sys.path.insert(0, str(ROOT / ".agents/skills/assembly-instructions/scripts"))
import manual_kit as mk

BOM = Bom.load()
QTY = BOM.totals(ROBOT)
OUT_DIR = ROOT / "docs" / "assembly-manual"

TRMK_WORDMARK_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 160" role="img" aria-label="TRMK Wordmark">
  <defs>
    <filter id="nodeGlowTop" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="3.5" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <path fill="#22182C" d="M 24 28 H 136 V 54 H 94 V 132 H 66 V 54 H 24 Z"/>
  <path fill="#22182C" d="M 156 28 H 222 C 246 28 260 41 260 61 C 260 76 251 86 236 90 L 264 132 H 231 L 207 94 H 184 V 132 H 156 Z M 184 52 V 72 H 217 C 227 72 232 68 232 62 C 232 56 227 52 217 52 Z"/>
  <path fill="#22182C" d="M 284 28 H 318 L 352 88 L 386 28 H 420 V 132 H 393 V 73 L 361 126 H 343 L 311 73 V 132 H 284 Z"/>
  <path fill="#22182C" d="M 446 28 H 474 V 132 H 446 Z"/>
  <path fill="#22182C" d="M 474 72 L 512 42 L 528 60 L 492 80 Z"/>
  <path fill="#22182C" d="M 474 88 L 492 80 L 528 100 L 512 118 Z"/>
  <path stroke="#FFB703" d="M 520 51 L 552 30 H 584" fill="none" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
  <circle fill="#FFB703" cx="592" cy="30" r="10" filter="url(#nodeGlowTop)"/>
  <circle cx="592" cy="30" r="4" fill="#F7F6F2"/>
  <path stroke="#00A859" d="M 510 80 H 584" fill="none" stroke-width="5" stroke-linecap="round"/>
  <circle fill="#00A859" cx="592" cy="80" r="10" filter="url(#nodeGlowTop)"/>
  <circle cx="592" cy="80" r="4" fill="#F7F6F2"/>
  <path stroke="#0077E6" d="M 520 109 L 552 130 H 584" fill="none" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
  <circle fill="#0077E6" cx="592" cy="130" r="10" filter="url(#nodeGlowTop)"/>
  <circle cx="592" cy="130" r="4" fill="#F7F6F2"/>
</svg>"""

TRMK_CHIP_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" role="img" aria-label="TRMK Chip Icon">
  <defs>
    <linearGradient id="chipWaveFooter" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#FFB703"/>
      <stop offset="50%" stop-color="#00A859"/>
      <stop offset="100%" stop-color="#0077E6"/>
    </linearGradient>
  </defs>
  <g fill="#22182C">
    <rect x="52" y="14" width="10" height="22" rx="3"/><rect x="78" y="14" width="10" height="22" rx="3"/>
    <rect x="112" y="14" width="10" height="22" rx="3"/><rect x="138" y="14" width="10" height="22" rx="3"/>
    <rect x="52" y="164" width="10" height="22" rx="3"/><rect x="78" y="164" width="10" height="22" rx="3"/>
    <rect x="112" y="164" width="10" height="22" rx="3"/><rect x="138" y="164" width="10" height="22" rx="3"/>
    <rect x="14" y="52" width="22" height="10" rx="3"/><rect x="14" y="78" width="22" height="10" rx="3"/>
    <rect x="14" y="112" width="22" height="10" rx="3"/><rect x="14" y="138" width="22" height="10" rx="3"/>
    <rect x="164" y="52" width="22" height="10" rx="3"/><rect x="164" y="78" width="22" height="10" rx="3"/>
    <rect x="164" y="112" width="22" height="10" rx="3"/><rect x="164" y="138" width="22" height="10" rx="3"/>
  </g>
  <rect x="34" y="34" width="132" height="132" rx="24" fill="#22182C"/>
  <rect x="48" y="48" width="104" height="104" rx="14" fill="#2F233B" stroke="#F7F6F2" stroke-opacity="0.16" stroke-width="1.5"/>
  <path d="M 56 100 H 68 L 76 74 L 88 128 L 100 58 L 112 134 L 124 78 L 132 100 H 144"
        fill="none" stroke="url(#chipWaveFooter)" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""

THEME = mk.Theme(
    lang="de",
    storage_key="bunny_manual_done",
    labels={"per_side": "je Bein"},
)
STYLE = (
    mk.base_style(THEME)
    + """
.halts li{display:flex;align-items:center;gap:8px;padding:2px 0;font-size:13px;font-weight:600}
.halts a{display:inline-block;margin:0 0 0 7px;font-weight:800}
.halts .icon{width:22px;height:22px}
.stop+.stop{margin-top:-8px}
@media print{.cover .kit svg{width:52px;height:52px}.parts{margin-bottom:8px;padding:6px 12px}.parts img,.parts i{width:78px;height:56px}
 .stop{font-size:15px;padding:5px 12px;margin-bottom:6px}.stop+.stop{margin-top:0}.stop .icon{width:24px;height:24px}}
"""
)

WIRING_SVG = """<svg viewBox="0 0 820 416" class="diagram-svg" role="img" aria-label="Bestückungsseite mit H1 oben links. Pin 1 liegt links unten und rechts oben.">
  <rect width="820" height="416" rx="18" fill="#22182c"/>
  <g font-family="sans-serif" font-size="19" fill="white">
    <text x="32" y="38" font-weight="bold">Bestückungsseite · H1 oben links · nur Platinenbelegung</text>
    <g fill="#f3f7fd"><rect x="30" y="61" width="370" height="161" rx="14"/><rect x="420" y="61" width="370" height="161" rx="14"/></g>
    <g fill="#22182c" font-weight="bold">
      <text x="52" y="99">J_BUS_L</text><text x="444" y="99">J_BUS_R</text>
      <text x="52" y="140">Pin 1 unten ↓</text><text x="444" y="140">Pin 1 oben ↑</text>
      <text x="280" y="104">3   NC</text><text x="280" y="151">2   GND</text><text x="280" y="198">1   DATA</text>
      <text x="670" y="104">1   DATA</text><text x="670" y="151">2   GND</text><text x="670" y="198">3   NC</text>
      <circle cx="250" cy="97" r="13" fill="#a2aab5"/><circle cx="250" cy="144" r="13"/><rect x="237" y="178" width="26" height="26" fill="#0077e6"/>
      <rect x="627" y="84" width="26" height="26" fill="#0077e6"/><circle cx="640" cy="144" r="13"/><circle cx="640" cy="191" r="13" fill="#a2aab5"/>
    </g>
    <text x="32" y="259" fill="#ffcd45" font-weight="bold">NC = unbeschaltet · keine Servospannung an den Busbuchsen</text>
    <g font-family="monospace" font-size="18">
      <text x="32" y="300">PAD_L_HIP / PAD_R_HIP</text><text x="435" y="300">1 VSERVO       2 GND</text>
      <text x="32" y="330">PAD_L_KNEE / PAD_R_KNEE</text><text x="435" y="330">1 VSERVO       2 GND</text>
      <text x="32" y="360">PAD_SRV_IN</text><text x="435" y="360">1 VBAT_SRV_IN  2 GND</text>
      <text x="32" y="390">PAD_TAP</text><text x="435" y="390">1 VBAT_TAP</text>
    </g>
  </g>
</svg>"""


def price_label(price: str | None, currency: str) -> str:
    return f"{price.replace('.', ',')} {currency}" if price else "offen"


def table(title: str, header: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{h}</th>" for h in header)
    body = "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows
    )
    return f"""<details><summary>{title} · {len(rows)} Positionen</summary>
          <div class="fit-scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></details>"""


def anchor(url: str, label: str) -> str:
    return f'<a href="{escape(url)}">{escape(label)}</a>' if url else ""


KIND_LABELS = {
    "assembly": "Baugruppe",
    "printed": "Druckteil",
    "exact": "exakt",
    "generic": "generisch",
}


def part_links(pn: str) -> str:
    part = BOM.parts[pn]
    offer = first_offer(part)
    model = BOM.models.get(pn, "")
    if model and not model.startswith("http"):
        model = f"../../{model}"
    links = (
        anchor(offer.get("url", ""), offer.get("supplier", "")),
        anchor(part.get("datasheet", ""), "Datenblatt"),
        anchor(model, "3D-Modell"),
    )
    return " · ".join(link for link in links if link)


def tree_row(line: dict) -> str:
    pn = line["pn"]
    part = BOM.parts[pn]
    facts = [maker(part), spec_text(part), " ".join(line.get("refdes", []))]
    if source := part.get("included_with"):
        facts.append(f"liegt {source['pn']} bei")
    cost = cost_text(BOM.piece_cost(pn)).replace(".", ",")
    row = f"""<span class="tree-qty">{line["qty"]}×</span><span class="mono bom-id">{pn}</span>
      <span><b>{escape(part["name"])}</b> <span class="kind kind-{part["kind"]}">{KIND_LABELS[part["kind"]]}</span>
      <small>{escape(" · ".join(f for f in facts if f))}</small></span>
      <span class="tree-cost">{cost}</span><span class="tree-links">{part_links(pn)}</span>"""
    if "bom" not in part:
        return f'<div class="tree-row">{row}</div>'
    return f"""<details class="tree"><summary class="tree-row">{row}</summary>
      <div class="tree-body">{"".join(tree_row(child) for child in part["bom"])}</div></details>"""


def structure_tree() -> str:
    top = tree_row({"pn": ROBOT, "qty": 1}).replace("<details", "<details open", 1)
    return f"""<h3>Aufbau · Baugruppen zum Aufklappen</h3>
      <p>Kosten je Stück oder Baugruppe, ohne Filament und Packungsreste. Generisch heißt, jedes Teil mit diesen Daten passt. Exakt heißt, genau dieser Typ.</p>
      {top}"""


def material_register() -> str:
    order = [
        [
            row["pn"],
            escape(row["name"]),
            KIND_LABELS[row["kind"]],
            escape(row["spec"] or row["maker"] or row["sku"]),
            f"{row['need']} + {row['spare']}" if row["spare"] else str(row["need"]),
            f"{row['packs']} × {row['pack_qty']}",
            price_label(row["price"], row["currency"]),
            price_label(row["total"], row["currency"]),
            anchor(row["url"], row["supplier"]) or "offen",
            escape(row["note"]),
        ]
        for row in BOM.order()
    ]
    header = [
        "Nr.",
        "Artikel",
        "Art",
        "Anforderung oder MPN",
        "Bedarf",
        "Packungen",
        "Preis",
        "Summe",
        "Bestellen",
        "Hinweis",
    ]
    total = cost_text(BOM.cost()).replace(".", ",")
    return (
        table("Einkauf", header, order)
        + f"<p>Summe der Positionen mit Preis · {total} · ohne Versand.</p>"
    )


INK, GOLD, BLUE, RED = "#22182C", "#FFB703", "#0077E6", "#D7263D"

THUMBS = {
    "A11": "thumb_P06",
    "A13": "thumb_P04",
    "A14": "thumb_P03",
    "A51": "thumb_P10",
    "B17": "thumb_C_BULK",
    "B21": "thumb_J_BUS_L",
    "B22": "thumb_J_EAR_L",
    "B23": "thumb_J_EXT",
    "B24": "thumb_J_DEVKIT_A",
    "E06": "tht_pcba",
    "W02": "thumb_W01",
    "W03": "thumb_W01",
    "W04": "thumb_W01",
}
DRAWN = {
    *("A10", "A12", "A40", "E01", "E02", "E03", "E04", "E05", "M03", "W01", "W05"),
    *("H01", "H02", "H10", "H14", "H15"),
    *("H13", "P11a", "P11b"),
}
GAUGES = {line["pn"] for line, _ in BOM.usage("A91")}


def image(pn: str) -> str | None:
    if pn in THUMBS:
        return f"img/{THUMBS[pn]}.png"
    if pn in DRAWN or pn[0] == "P" and pn not in GAUGES:
        return f"img/thumb_{pn}.png"
    return None


def svg(box: str, label: str, body: str) -> str:
    return f'<svg viewBox="{box}" role="img" aria-label="{escape(label)}">{body}</svg>'


# Pixel boxes in the KiCad top render, 15 px per mm.
SPOTS = {
    "J_EAR_L": (88, 600, 42, 118),
    "J_EAR_R": (853, 652, 42, 118),
    "J_DBG": (853, 510, 42, 118),
    "J_EXT": (80, 188, 80, 307),
    "J_BUS_L": (72, 732, 90, 152),
    "J_BUS_R": (820, 797, 92, 151),
    "J_DEVKIT_A": (223, 121, 41, 1182),
    "J_DEVKIT_B": (718, 121, 41, 1182),
    "C_BULK": (775, 190, 154, 155),
    "PAD_L_HIP": (82, 952, 69, 102),
    "PAD_L_KNEE": (82, 1087, 69, 101),
    "PAD_R_HIP": (832, 967, 69, 103),
    "PAD_R_KNEE": (832, 1100, 69, 101),
    "PAD_SRV_IN": (340, 1252, 69, 102),
    "PAD_TAP": (277, 1292, 45, 46),
}
# Pad 1 x/y in mm, row count, pitch along Y, column count.
PADS = {
    "J_EAR_L": (104.5, 140.5, 3, 2.54, 1),
    "J_EAR_R": (155.5, 144, 3, 2.54, 1),
    "J_DBG": (155.5, 134.5, 3, 2.54, 1),
    "J_EXT": (104, 113, 8, 2.54, 2),
    "J_BUS_L": (104.5, 155.5, 3, -2.5, 1),
    "J_BUS_R": (155.5, 154.8, 3, 2.5, 1),
    "J_DEVKIT_A": (113.49, 108.5, 31, 2.54, 1),
    "J_DEVKIT_B": (146.51, 108.5, 31, 2.54, 1),
    "C_BULK": (154, 119.5, 2, -5, 1),
}
PIN_COUNT = sum(n * cols for _, _, n, _, cols in PADS.values())


def top(stage: str, refs: tuple[str, ...], extra: str = "", color: str = GOLD) -> str:
    """Board from above, everything but `refs` dimmed."""
    boxes = [
        (x - 14, y - 14, w + 28, h + 28) for x, y, w, h in (SPOTS[ref] for ref in refs)
    ]
    holes = "".join(f"M{x} {y}v{h}h{w}v{-h}z" for x, y, w, h in boxes)
    rings = "".join(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="none" stroke="{color}" stroke-width="12"/>'
        for x, y, w, h in boxes
    )
    dim = (
        f'<path fill="#fff" fill-opacity=".6" fill-rule="evenodd" d="M42 13H942V1363H42z{holes}"/>'
        if boxes
        else ""
    )
    return svg(
        "0 0 984 1376",
        "Platine von oben, H1 oben links",
        f'<image href="img/tht_{stage}.png" width="984" height="1376"/>{dim}{rings}{extra}',
    )


def bottom(refs: tuple[str, ...]) -> str:
    """Solder side after turning the board over sideways, H1 at the upper right."""
    marks = []
    for ref, (x, y, count, pitch, columns) in PADS.items():
        active = ref in refs
        for i in range(count):
            for j in range(columns):
                px, py = 160 - x - j * 2.54, y - 100 + i * pitch
                r = 1.05 if active else 0.8
                corner = 0.2 if i == j == 0 else r
                marks.append(
                    f'<rect x="{px - r:.2f}" y="{py - r:.2f}" width="{2 * r}" height="{2 * r}" rx="{corner}" fill="{GOLD if active else "#54716D"}"/>'
                )
    return svg(
        "-2.8 -.87 65.6 91.7",
        "Platine von unten, H1 oben rechts, zu lötende Pins in Gold",
        f"""<rect width="60" height="90" rx="3" fill="#183E38"/>
        <path d="M5 5h.01M55 5h.01M5 85h.01M55 85h.01" stroke="#fff" stroke-width="3.2" stroke-linecap="round"/>
        <g fill="#fff" font-size="2.4" text-anchor="middle"><text x="9.5" y="5.9">H2</text><text x="50.5" y="5.9">H1</text></g>
        {"".join(marks)}""",
    )


def both(stage: str, refs: tuple[str, ...], insert: str, solder: str) -> list[tuple]:
    return [(top(stage, refs), insert), (bottom(refs), solder)]


METER = f"""<g fill="none" stroke-width="13" stroke-linecap="round">
  <path d="M660 1010C660 1130 460 1130 385 1272" stroke="{RED}"/><path d="M730 1010C730 1250 500 1250 385 1325" stroke="{INK}"/></g>
  <rect x="520" y="560" width="350" height="450" rx="36" fill="{GOLD}" stroke="{INK}" stroke-width="10"/>
  <rect x="560" y="604" width="270" height="120" rx="14" fill="#E4EFE6" stroke="{INK}" stroke-width="6"/>
  <text x="805" y="692" font-size="84" font-weight="700" text-anchor="end" fill="{INK}">? Ω</text>
  <circle cx="695" cy="850" r="84" fill="#fff" stroke="{INK}" stroke-width="10"/>
  <path d="M695 850L738 792" stroke="{INK}" stroke-width="16" stroke-linecap="round"/>"""


def solder(kind: str) -> str:
    board = f"""<path d="M30 250H610" stroke="#31946A" stroke-width="44"/>
      <path d="M210 230H430" stroke="{GOLD}" stroke-width="14"/>
      <path d="M320 90V320" stroke="#9AA5B1" stroke-width="28"/>"""
    iron = '<path d="M20 40L70 20L286 176L306 226L232 216Z" fill="#6F7E90"/>'
    joint = '<path d="M236 226Q300 210 303 130H337Q340 210 404 226Z" fill="#C9D3DC" stroke="#8793A0" stroke-width="3"/>'
    if kind == "heat":
        body = board + iron
    elif kind == "feed":
        body = (
            board
            + joint
            + iron
            + f'<path d="M600 40Q440 70 356 196" stroke="#8793A0" stroke-width="16" fill="none"/><path d="M560 110L470 150" stroke="{BLUE}" stroke-width="12"/><path d="M448 160L484 122L496 158Z" fill="{BLUE}"/>'
        )
    else:
        good = '<path d="M50 226Q100 212 103 130H137Q140 212 190 226Z" fill="#C9D3DC"/><circle cx="120" cy="60" r="34" fill="#00A859"/><path d="M104 60L116 73L138 46" stroke="#fff" stroke-width="9" fill="none"/>'
        cross = '<circle cx="{0}" cy="60" r="34" fill="#D7263D"/><path d="M{1} 47L{2} 73M{2} 47L{1} 73" stroke="#fff" stroke-width="9"/>'
        body = f"""<path d="M20 250H620" stroke="#31946A" stroke-width="44"/>
          <path d="M50 230H190M250 230H370M430 230H600" stroke="{GOLD}" stroke-width="12"/>
          <path d="M120 120V320M310 120V320M475 120V320M555 120V320" stroke="#9AA5B1" stroke-width="22"/>{good}
          <circle cx="310" cy="190" r="36" fill="#C9D3DC"/>{cross.format(310, 297, 323)}
          <path d="M435 224Q475 150 515 180Q555 150 595 224Z" fill="#C9D3DC"/>{cross.format(515, 502, 528)}"""
    return svg("0 0 640 360", "Lötstelle im Schnitt", body)


def id_map() -> str:
    rows = []
    for x, first, color, side in ((190, 6, "#007A40", "R"), (450, 1, BLUE, "L")):
        rows.append(
            f'<path d="M{x} 96V452" stroke="#C9C4BD" stroke-width="54" stroke-linecap="round"/><rect x="{x - 62}" y="466" width="124" height="30" rx="14" fill="#C9C4BD"/>'
        )
        for i in range(5):
            y = 112 + i * 82
            rows.append(
                f'<circle cx="{x}" cy="{y}" r="33" fill="{color}"/><text x="{x}" y="{y + 12}" fill="#fff">{first + i}</text>'
            )
        rows.append(f'<text x="{x}" y="50" fill="{color}">{side}</text>')
    return svg(
        "0 0 640 510",
        "Roboter von vorn, links im Bild ist rechts am Roboter. Rechts ID 6 bis 10, links ID 1 bis 5, jeweils von der Hüfte zum Fuß",
        f'<g font-size="34" font-weight="800" text-anchor="middle"><rect x="110" y="62" width="420" height="26" rx="13" fill="{INK}"/>{"".join(rows)}</g>',
    )


ONE_SERVO = svg(
    "0 0 640 480",
    "Ein Servo am USB-Adapter, zwei Servos gleichzeitig sind verboten",
    f"""<g stroke="{INK}" stroke-width="6"><rect x="30" y="80" width="130" height="90" rx="10" fill="#fff"/>
    <rect x="240" y="92" width="110" height="66" rx="10" fill="{GOLD}"/><rect x="450" y="60" width="90" height="130" rx="10" fill="#3B4051"/></g>
    <path d="M160 125H240M350 125H450" stroke="{BLUE}" stroke-width="10"/>
    <g font-size="24" font-weight="700" text-anchor="middle" fill="{INK}"><text x="95" y="133">USB</text><text x="295" y="133">TTL</text></g>
    <text x="495" y="136" font-size="36" font-weight="800" fill="#fff" text-anchor="middle">1×</text>
    <circle cx="595" cy="125" r="30" fill="#00A859"/><path d="M581 125L591 137L611 113" stroke="#fff" stroke-width="8" fill="none"/>
    <path d="M20 240H620" stroke="#D9D4CC" stroke-width="4"/>
    <g stroke="{INK}" stroke-width="6"><rect x="240" y="322" width="110" height="66" rx="10" fill="{GOLD}"/><rect x="430" y="262" width="70" height="94" rx="10" fill="#3B4051"/><rect x="430" y="370" width="70" height="94" rx="10" fill="#3B4051"/></g>
    <path d="M350 345L430 310M350 365L430 416" stroke="{BLUE}" stroke-width="10"/>
    <circle cx="595" cy="360" r="30" fill="{RED}"/><path d="M583 348L607 372M607 348L583 372" stroke="#fff" stroke-width="8"/>""",
)

LABELS = "".join(
    f'<text x="{x}" y="{y}" font-size="110" font-weight="800" text-anchor="middle" fill="{INK}" stroke="#fff" stroke-width="16" paint-order="stroke">{t}</text>'
    for x, y, t in ((250, 850, "L"), (735, 915, "R"))
)
POWER = ("PAD_L_HIP", "PAD_L_KNEE", "PAD_R_HIP", "PAD_R_KNEE", "PAD_SRV_IN", "PAD_TAP")
NO_POWER = f'<circle cx="492" cy="640" r="190" fill="#fff" stroke="{RED}" stroke-width="44"/><path d="M365 510L620 770" stroke="{RED}" stroke-width="44"/><path d="M520 520L430 655H492L462 765L562 620H498Z" fill="{INK}"/>'

REV2 = "Rev 2 nicht bestellen, nicht bestromen"
TRACKS = "Servoleiterbahnen auf Rev 2 nur 0,25 mm"
LEG = "P03–P06 nicht freigegeben: P17-Nachtest offen"
DEPTH = "Lochtiefe ungemessen: 2 × 6 ragt 3 mm"
EARS = "Ohren nicht montierbar: Hornschnittstelle fehlt"

CHAPTERS = {
    "board": "Platine",
    "prep": "Vorbereiten",
    "legs": "Beine",
    "pelvis": "Hüfte",
    "torso": "Rumpf",
    "shell": "Hülle",
}

# Frames are (image name or inline SVG, caption, {part: count shown in the frame}).
STEPS: list[dict] = [
    {
        "chapter": "board",
        "title": "Platine prüfen",
        "stops": [REV2, TRACKS],
        "frames": [
            (top("pcba", ()), "Nur am Rand anfassen"),
            (top("pcba", ("PAD_SRV_IN",), METER), "Widerstand messen, Wert notieren"),
        ],
        "warn": [("stop", "Dauerhaft nahe null Ohm: nicht einschalten")],
        "tools": ["Multimeter"],
    },
    {
        "chapter": "board",
        "title": "Richtig löten",
        "frames": [
            (solder("heat"), "Pin und Pad erwärmen"),
            (solder("feed"), "Lot von gegenüber zuführen"),
            (solder("check"), "Nur links ist richtig"),
        ],
        "warn": [("heat", "Heiß: Schutzbrille tragen, Dämpfe absaugen")],
        "tools": ["Lötkolben", "Lot", "Seitenschneider"],
    },
    {
        "chapter": "board",
        "title": "Drei Stiftleisten",
        "frames": both(
            "J_EAR_L",
            ("J_EAR_L", "J_EAR_R", "J_DBG"),
            "Von oben einstecken",
            "Wenden, neun Pins löten",
        ),
    },
    {
        "chapter": "board",
        "title": "Doppelreihe",
        "frames": both(
            "J_EXT", ("J_EXT",), "Gerade einstecken", "Ecken zuerst, dann alle 16"
        ),
    },
    {
        "chapter": "board",
        "title": "Busstecker",
        "frames": both(
            "J_BUS_L",
            ("J_BUS_L", "J_BUS_R"),
            "Gehäuse wie Aufdruck drehen",
            "Sechs Pins löten",
        ),
    },
    {
        "chapter": "board",
        "title": "Buchsenleisten",
        "frames": [
            (
                top("J_DEVKIT_A", ("J_DEVKIT_A", "J_DEVKIT_B")),
                "Beide Leisten einstecken",
            ),
            ("devkit_align", "DevKit hält beide Leisten parallel"),
            (bottom(("J_DEVKIT_A", "J_DEVKIT_B")), "62 Pins löten"),
        ],
        "warn": [("info", "DevKit nach dem Löten wieder abziehen")],
    },
    {
        "chapter": "board",
        "title": "Elko",
        "frames": both(
            "C_BULK", ("C_BULK",), "Heller Streifen nach oben", "Zwei Pins löten"
        ),
        "warn": [("stop", "Minusstreifen zum oberen Loch")],
    },
    {
        "chapter": "board",
        "title": "Platine nachmessen",
        "carry": ["A40"],
        "frames": [
            (bottom(tuple(PADS)), f"Alle {PIN_COUNT} Lötstellen ansehen"),
            (
                top("C_BULK", ("PAD_SRV_IN",), METER),
                "Messen, mit Schritt 1 vergleichen",
            ),
        ],
        "warn": [("stop", "Dauerhaft nahe null Ohm: nicht einschalten")],
        "tools": ["Multimeter", "Lupe"],
    },
    {
        "chapter": "prep",
        "title": "Servos nummerieren",
        "stops": ["Port, EEPROM, Bewegung: erst freigeben lassen"],
        "extra": [("E01", 10)],
        "frames": [
            (ONE_SERVO, "Immer nur ein Servo anschließen"),
            (id_map(), "ID vergeben, Etikett aufkleben"),
            (
                "servo_horn",
                "Mitte 2048 anfahren, Horn aufstecken",
                {"H10": 10},
            ),
        ],
        "tools": ["USB-TTL-Adapter", "12-V-Netzteil", "Etiketten"],
    },
    {
        "chapter": "prep",
        "title": "Einsätze im Becken",
        "frames": [("pelvis_inserts", "Acht Einsätze bündig einschmelzen", {"H13": 8})],
        "warn": [("heat", "Heiß: Schutzbrille tragen, Dämpfe absaugen")],
        "tools": ["Lötkolben mit M3-Spitze"],
    },
    {
        "chapter": "prep",
        "title": "Einsätze in Träger und Schale",
        "frames": [
            ("carrier_inserts", "Vier Einsätze von oben", {"H13": 4}),
            ("bridge_inserts", "Zwei Einsätze von unten", {"H13": 2}),
            ("tail_insert", "Ein Einsatz, flache Seite", {"H13": 1}),
            ("inserts_P08a", "Frontschale: zwei Einsätze von unten", {"H13": 2}),
            ("inserts_P08b", "Heckschale: zwei Einsätze von unten", {"H13": 2}),
        ],
        "warn": [("heat", "Heiß: Schutzbrille tragen, Dämpfe absaugen")],
        "tools": ["Lötkolben mit M3-Spitze"],
    },
    {
        "chapter": "legs",
        "title": "Sohle",
        "stops": [LEG],
        "frames": [("sole", "Sohle in die Tasche kleben")],
        "warn": [("info", "Rechtes Bein: gespiegelte Druckteile nehmen")],
        "tools": ["Sekundenkleber"],
    },
    {
        "chapter": "legs",
        "title": "Servo in Unter- und Oberschenkel",
        "stops": [LEG, DEPTH],
        "times": 2,
        "notes": {"E01": "ID 4, 5 · rechts 9, 10"},
        "frames": [
            ("servo_plug", "Kabel einstecken"),
            ("servo_slide", "Kabel durchs Fenster, Servo hochschieben"),
            ("servo_m2_window", "Zwei Schrauben, Fensterseite", {"H15": 2}),
            ("servo_m2_horn", "Zwei Schrauben, Hornseite", {"H15": 2}),
            ("servo_cable", "Kabel seitlich hochlegen"),
        ],
    },
    {
        "chapter": "legs",
        "title": "Fuß",
        "stops": [LEG],
        "carry": ["A12"],
        "frames": [
            ("ankle_join", "Fuß von unten ansetzen"),
            ("ankle_screws", "Vier Schrauben über Kreuz", {"H14": 4}),
            ("ankle_bearing", "Lager von außen, Flansch außen", {"H01": 1}),
        ],
    },
    {
        "chapter": "legs",
        "title": "Hülsen",
        "stops": [LEG],
        "frames": [
            ("cover_shin", "Kabel durchfädeln, Hülse einrasten"),
            ("cover_thigh", "Oberschenkel genauso"),
        ],
        "warn": [("info", "Hülsen passen nur vor dem Gelenk darüber")],
    },
    {
        "chapter": "legs",
        "title": "Knie",
        "stops": [LEG],
        "frames": [
            ("knee_plug", "Unteres Kabel zuerst einstecken"),
            ("knee_join", "Oberschenkel in die Gabel setzen"),
            ("knee_screws", "Vier Schrauben über Kreuz", {"H14": 4}),
            ("knee_bearing", "Lager von außen, Flansch außen", {"H01": 1}),
        ],
    },
    {
        "chapter": "legs",
        "title": "Hüftservo",
        "stops": [LEG, DEPTH],
        "notes": {"E01": "ID 3 · rechts 8"},
        "frames": [
            ("hip_servo", "Servo unter den Sattel"),
            ("hip_m2_window", "Zwei Schrauben, Steckerseite", {"H15": 2}),
            ("hip_m2_horn", "Zwei Schrauben, Hornseite", {"H15": 2}),
        ],
    },
    {
        "chapter": "legs",
        "title": "Hüfte ans Bein",
        "stops": [LEG],
        "carry": ["A14"],
        "frames": [
            ("hip_plug", "Beide Kabel einstecken"),
            ("hip_join", "Hüfte in die Gabel setzen"),
            ("hip_screws", "Vier Schrauben über Kreuz", {"H14": 4}),
            ("hip_bearing", "Lager von außen, Flansch außen", {"H01": 1}),
        ],
    },
    {
        "chapter": "pelvis",
        "title": "Drehservos",
        "stops": [DEPTH],
        "carry": ["P01"],
        "notes": {"E01": "ID 1 links · 6 rechts"},
        "frames": [
            ("yaw_servo", "Servos einsetzen, Horn unten"),
            ("yaw_screws", "Zwei Schrauben je Servo", {"H15": 4}),
        ],
    },
    {
        "chapter": "pelvis",
        "title": "Kappen",
        "frames": [
            ("yaw_cap", "Kappen auflegen"),
            ("yaw_cap_screws", "Vier Schrauben", {"H14": 4}),
        ],
    },
    {
        "chapter": "pelvis",
        "title": "Hüftkäfige",
        "frames": [
            ("cage_arrow", "Pfeil innen zeigt nach vorn"),
            ("cage_open", "Servoöffnungen zeigen nach außen"),
            ("cage_join", "Leere Käfige von unten ansetzen"),
            ("cage_screws", "Vier Schrauben je Seite", {"H14": 8}),
        ],
    },
    {
        "chapter": "pelvis",
        "title": "Rollservos",
        "stops": [DEPTH],
        "notes": {"E01": "ID 2 links · 7 rechts"},
        "frames": [
            ("roll_servo", "Kabel einstecken, Servo einschieben"),
            ("roll_screws_front", "Je zwei Schrauben vorn", {"H15": 4}),
            ("roll_screws_back", "Je zwei Schrauben hinten", {"H15": 4}),
            ("cable_pass", "Buskabel durch den Schlitz"),
        ],
    },
    {
        "chapter": "pelvis",
        "title": "Beine ans Becken",
        "stops": [LEG],
        "carry": ["A10"],
        "frames": [
            ("legs_join", "Beine ansetzen, Zehen vorn"),
            ("legs_screws", "Vier Schrauben je Seite", {"H14": 8}),
            ("legs_bearing", "Lager von hinten, Flansch außen", {"H01": 2}),
        ],
    },
    {
        "chapter": "torso",
        "title": "Ohrenbrücke",
        "carry": ["P07", "P07b"],
        "frames": [("bridge_join", "Brücke aufsetzen, zwei Schrauben", {"H14": 2})],
        "warn": [("info", "Später kommst du nicht mehr heran")],
    },
    {
        "chapter": "torso",
        "title": "Träger",
        "frames": [
            ("strap", "Akkugurt zuerst einfädeln"),
            ("carrier_join", "Träger aufsetzen, Rahmen vorn"),
            ("carrier_screws", "Schrauben durch die Öffnungen", {"H14": 4}),
        ],
        "tools": ["Langer Kreuz PH1"],
        "warn": [
            ("info", "Passt nur in einer Richtung"),
            ("info", "Platine verdeckt diese Schrauben später"),
        ],
    },
    {
        "chapter": "torso",
        "title": "Platine",
        "stops": [REV2],
        "carry": ["A40"],
        "frames": [
            ("board_join", "Blauer Elko zeigt nach hinten"),
            ("board_screws", "Vier Schrauben", {"H14": 4}),
            ("devkit_join", "DevKit gerade eindrücken"),
        ],
        "warn": [("stop", "3V3 auf A.1, sonst DevKit defekt")],
    },
    {
        "chapter": "torso",
        "title": "Display",
        "frames": [
            ("lcd_plug", "Kabel hinten einstecken"),
            ("lcd_join", "Display von vorn ansetzen"),
            ("lcd_screws", "Vier Schrauben von hinten", {"H02": 4}),
            ("lcd_cable", "Kabel seitlich zur Platine führen"),
        ],
        "warn": [("info", "Pin 1 an beiden Enden vergleichen")],
    },
    {
        "chapter": "torso",
        "title": "Ohrservos",
        "stops": ["Ohraufnahme erst am Originalservo prüfen"],
        "frames": [("ear_servo", "Servos von oben einsetzen")],
        "warn": [("info", "J_DBG ist kein Servoanschluss")],
    },
    {
        "chapter": "torso",
        "title": "Kabel",
        "stops": ["Kabelbaum nicht freigegeben, nichts anlöten", REV2],
        "frames": [
            (
                top("C_BULK", ("J_BUS_L", "J_BUS_R"), LABELS),
                "Links BUS_L, rechts BUS_R",
            ),
            (top("C_BULK", POWER, NO_POWER, RED), "Diese Flächen bleiben frei"),
        ],
        "warn": [("battery", "Akku getrennt lassen, nicht quetschen oder anstechen")],
    },
    {
        "chapter": "torso",
        "title": "Rohbau",
        "stops": ["Ständer fehlt, Roboter stromlos lassen", REV2],
        "frames": [("robot_open", "Hier endet der Aufbau")],
        "warn": [("info", "P11 trägt nur ein einzelnes Bein")],
    },
    {
        "chapter": "shell",
        "title": "Ohren",
        "stops": [EARS],
        "frames": [("ear_inlay", "Rosa Inlay eindrücken, zweimal")],
        "tools": ["Sekundenkleber"],
    },
    {
        "chapter": "shell",
        "title": "Arme",
        "carry": ["P08a"],
        "frames": [("arm", "Zapfen durchstecken bis Klick, zweimal")],
        "warn": [("info", "Lösen: Zapfen innen zusammendrücken")],
    },
    {
        "chapter": "shell",
        "title": "Schale",
        "warn": [("info", "Stifte: 1,75-mm-Filament, je 9 mm")],
        "stops": ["Erst nach bestandenem Test schließen"],
        "carry": ["P08b"],
        "frames": [
            ("dowels", "Fünf 9-mm-Stifte in Frontschale stecken"),
            ("shell_front", "Frontschale aufsetzen"),
            ("shell_rear", "Heckschale aufsetzen"),
            ("shell_screws", "Vier Schrauben von unten", {"H14": 4}),
        ],
    },
    {
        "chapter": "shell",
        "title": "Schwanz und Klappe",
        "stops": ["Akku noch nicht einsetzen, Loop-Key draußen"],
        "carry": ["P14"],
        "frames": [
            ("battery_in", "Später: Akku mit Nase nach unten"),
            ("tail_join", "Schwanz von innen anschrauben", {"H14": 1}),
            ("hatch_hook", "Untere Zunge einhaken"),
            ("hatch_click", "Oben drücken bis Klick"),
        ],
        "warn": [
            ("battery", "Akku nicht kurzschließen, quetschen oder anstechen"),
            ("info", "Öffnen: am Schwanz ziehen"),
        ],
    },
]
for index, item in enumerate(STEPS, 1):
    item["num"] = str(index)

DRIVERS = {"H02": "Inbus 1,5", "H14": "Kreuz PH1", "H15": "Kreuz PH0"}


def step_parts(s: dict) -> list[tuple[str, int]]:
    """New parts from the BOM, then parts carried over from earlier steps."""
    sides = 2 if s["chapter"] == "legs" else 1
    items = s.get("extra", [])[:]
    for pn, total in BOM.step(s["num"]):
        qty, rest = divmod(total, sides)
        if rest:
            raise ValueError(f"step {s['num']}: {pn} is not even per leg")
        items.append((pn, qty))
    carried = [
        (pn, QTY[pn] // (2 if s["chapter"] == "legs" else 1))
        for pn in s.get("carry", [])
    ]
    items.sort(key=lambda item: item[0][0] == "H")
    return carried + items


def icon(kind: str) -> str:
    return mk.icon(kind, THEME)


def lint() -> list[str]:
    """Text stays short, BOM and frames agree on every fastener and step."""
    refs = [
        (line["pn"], line["step"])
        for root in (ROBOT, "A90")
        for line, _ in BOM.usage(root)
        if "step" in line
    ]
    banners_as_notes = [
        s | {"warn": s.get("warn", []) + [("stop", x) for x in s.get("stops", [])]}
        for s in STEPS
    ]
    return mk.lint_steps(banners_as_notes, step_parts, bom_step_refs=refs)


def render_step(s: dict) -> str:
    sizes = {
        pn: BOM.parts[pn]["name"]
        for pn, _ in step_parts(s)
        if pn in ("H13", "H14", "H15", "H02")
    }
    card = mk.render_step_card(
        {k: v for k, v in s.items() if k != "notes"}
        | {"notes": sizes | s.get("notes", {})},
        parts=step_parts(s),
        part_name_fn=lambda pn: BOM.parts[pn]["name"],
        part_image_fn=image,
        drivers=DRIVERS,
        mirrored=s["chapter"] == "legs",
        theme=THEME,
    )
    if "stops" not in s:
        return card
    banners = "".join(
        f'<p class="stop">{icon("stop")}{escape(x)}</p>' for x in s["stops"]
    )
    card = card.replace('<article class="step"', '<article class="step halt"', 1)
    return card.replace("</header>", f"</header>{banners}", 1)


PARTS_STYLE = """
.sheet h2{font-size:28px;margin:0 0 14px} .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.card{border:2px solid var(--line);border-radius:12px;padding:10px;font-size:14px;scroll-margin-top:80px} .card:target{border-color:var(--blue);background:#EAF3FC} .card img{width:100%;height:100px;object-fit:contain} .card b{font-size:22px} .card a{display:inline-block;background:var(--ink);color:#fff;border-radius:6px;padding:1px 8px;margin:4px 4px 0 0;font-weight:700;text-decoration:none}
.register{font:14px/1.4 system-ui,sans-serif} details{border:1px solid var(--line);border-radius:10px;margin:8px 0;background:#fff} summary{cursor:pointer;padding:10px;font-weight:700} .fit-scroll{overflow-x:auto} table{border-collapse:collapse;width:100%;font-size:13px} td,th{text-align:left;padding:6px 9px;border-top:1px solid var(--line)}
.tree{margin:0;border:0} .tree-row{display:grid;grid-template-columns:40px 44px minmax(0,1fr) 160px 200px;gap:10px;padding:7px 10px;border-top:1px solid var(--line);font-weight:400;font-size:13px} summary.tree-row{background:#EAF3FC} summary.tree-row b::after{content:" ▸"} .tree[open]>summary b::after{content:" ▾"} .tree-body{margin-left:20px;border-left:3px solid #BCD2E8} .tree-row small{display:block;color:#5A4F64;overflow-wrap:anywhere}
.kind{font-size:11px;padding:1px 7px;border-radius:9px;background:#E6E6EA} .kind-generic{background:#D5F2E2} .kind-exact{background:#FFE7AD}
@media(max-width:760px){.tree-row{grid-template-columns:32px 40px minmax(0,1fr)} :is(.tree-cost,.tree-links){grid-column:3} .tree-body{margin-left:6px}}
@media print{.sheet{break-inside:auto}.card{break-inside:avoid}}
"""

KIT = [
    (
        "Inbus 1,5 · 2 · 2,5",
        '<path d="M20 12V50Q20 60 30 60H60" fill="none" stroke-width="8"/>',
    ),
    (
        "Lötkolben",
        '<path d="M8 64L26 46M26 46L34 38L42 46L34 54ZM40 40L64 16" fill="none" stroke-width="7"/>',
    ),
    (
        "Multimeter",
        '<rect x="18" y="8" width="36" height="56" rx="6" fill="none" stroke-width="5"/><path d="M26 20H46M36 50L42 40" stroke-width="6"/>',
    ),
    (
        "Seitenschneider",
        '<path d="M26 8L38 32L50 64M46 8L34 32L22 64" fill="none" stroke-width="7"/>',
    ),
    (
        "USB-TTL-Adapter",
        '<rect x="22" y="26" width="28" height="36" rx="4" fill="none" stroke-width="5"/><path d="M28 26V10H44V26" fill="none" stroke-width="5"/>',
    ),
    (
        "Kleber",
        '<path d="M28 64V34L34 22V10H38V22L44 34V64Z" fill="none" stroke-width="5"/>',
    ),
]


def page(title: str, style: str, body: str) -> str:
    return mk.wrap_page(title, style, body, THEME)


def build_manual() -> str:
    sections = []
    for key, title in CHAPTERS.items():
        cards = "\n".join(render_step(s) for s in STEPS if s["chapter"] == key)
        sections.append(f'<h2 class="chapter" id="{key}">{title}</h2>{cards}')
    kit = "".join(
        f'<li><svg viewBox="0 0 72 72" stroke="{INK}" stroke-linecap="round" stroke-linejoin="round">{shape}</svg>{name}</li>'
        for name, shape in KIT
    )
    blocked: dict[str, list[str]] = {}
    for s in STEPS:
        for text in s.get("stops", []):
            blocked.setdefault(text, []).append(s["num"])
    halts = "".join(
        f"<li>{icon('stop')}<span>{escape(text)}"
        + "".join(f'<a href="#step-{n}">{n}</a>' for n in nums)
        + "</span></li>"
        for text, nums in blocked.items()
    )
    nav = "".join(f'<a href="#{k}">{t}</a>' for k, t in CHAPTERS.items())
    return page(
        "B.U.N.N.Y. Bauanleitung",
        STYLE,
        f"""<div class="bar"><a href="#top">{TRMK_WORDMARK_SVG}</a><nav>{nav}<a href="parts.html">Teile</a></nav><output></output></div>
<main id="top"><section class="cover"><div><h1>B.U.N.N.Y.</h1><p>{len(STEPS)} Schritte</p>
<h2>Werkzeug</h2><ul class="kit">{kit}</ul><h2>Hier noch anhalten</h2><ul class="halts">{halts}</ul>
<a class="go" href="#step-1">Los geht’s</a></div><img src="img/robot.png" alt="Fertiger Roboter"></section>
{"".join(sections)}</main><dialog></dialog><script>{mk.manual_script(THEME)}</script>""",
    )


def part_card(pn: str, qty: int) -> str:
    steps = dict.fromkeys(
        line["step"]
        for root in (ROBOT, "A90")
        for line, _ in BOM.usage(root)
        if line["pn"] == pn and "step" in line
    )
    links = "".join(f'<a href="index.html#step-{n}">{n}</a>' for n in steps)
    src = image(pn)
    return f"""<div class="card" id="{pn}">{f'<img src="{src}" alt="" loading="lazy">' if src else ""}<b>{qty}×</b> {pn}<br>{escape(BOM.parts[pn]["name"])}<br>{links}</div>"""


def build_parts() -> str:
    bench = BOM.totals("A90")
    groups = {
        "Baugruppen": [pn for pn in QTY if pn[0] == "A" and pn != ROBOT],
        "Druckteile": [pn for pn in QTY if pn[0] == "P"],
        "Schrauben und Kleinteile": [pn for pn in QTY if pn[0] in "HM"],
        "Elektronik": [pn for pn in QTY if pn[0] == "E"],
        "Platine, von Hand gelötet": [pn for pn, _ in BOARD_PARTS],
        "Kabel und Strom": [pn for pn in QTY if pn[0] == "W"],
    }
    sheets = "".join(
        f'<section class="sheet"><h2>{title}</h2><div class="grid">{"".join(part_card(pn, QTY[pn]) for pn in sorted(pns))}</div></section>'
        for title, pns in groups.items()
    )
    bench_cards = "".join(
        part_card(pn, qty) for pn, qty in sorted(bench.items()) if pn not in QTY
    )
    return page(
        "B.U.N.N.Y. Teile",
        STYLE + PARTS_STYLE,
        f"""<div class="bar"><a href="index.html">{TRMK_WORDMARK_SVG}</a><nav><a href="index.html">Bauanleitung</a><a href="#order">Einkauf</a></nav></div>
<main>{sheets}<section class="sheet"><h2>Prüfstand für ein Bein</h2><div class="grid">{bench_cards}</div></section>
<section class="sheet register" id="order"><h2>Stückliste und Einkauf</h2>{structure_tree()}{material_register()}</section>
<section class="sheet"><h2>Platinenbelegung</h2>{WIRING_SVG}</section></main>""",
    )


BOARD_PARTS = [
    item
    for s in STEPS
    if s["chapter"] == "board"
    for item in BOM.step(s["num"])
    if item[0][0] == "B"
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="compare the pages on disk, write nothing"
    )
    args = parser.parse_args()
    if issues := lint():
        parser.error("\n".join(issues))
    pages = {"index.html": build_manual(), "parts.html": build_parts()}
    if issues := mk.check_or_write(pages, OUT_DIR, check_only=args.check):
        parser.error("\n".join(issues))
    print(f"{'checked' if args.check else 'wrote'} {len(STEPS)} steps in {OUT_DIR}")


if __name__ == "__main__":
    main()
