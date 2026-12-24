#!/usr/bin/env python3
"""Build the picture manual (index.html) and the parts list (parts.html).

Every step is a row of numbered frames with a caption of at most six words. Parts and
quantities come from the BOM, frame images from render_assembly_manual.py.
"""

from __future__ import annotations

import argparse
import re
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "parts"))
from bom import ROBOT, Bom, cost_text, first_offer, maker, spec_text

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
        "extra": [("E01", 10)],
        "frames": [
            (ONE_SERVO, "Immer nur ein Servo anschließen"),
            (id_map(), "ID vergeben, Etikett aufkleben"),
            (
                "servo_horn",
                "Mitte 2048 anfahren, Horn aufschrauben",
                {"H10": 10, "H14": 10},
            ),
        ],
        "warn": [
            ("stop", "Port, EEPROM, Bewegung: jeweils erst freigeben lassen"),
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
        "frames": [("sole", "Sohle in die Tasche kleben")],
        "warn": [("info", "Rechtes Bein: gespiegelte Druckteile nehmen")],
        "tools": ["Sekundenkleber"],
    },
    {
        "chapter": "legs",
        "title": "Servo in Unter- und Oberschenkel",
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
        "frames": [
            ("cover_shin", "Kabel durchfädeln, Hülse einrasten"),
            ("cover_thigh", "Oberschenkel genauso"),
        ],
        "warn": [("info", "Hülsen passen nur vor dem Gelenk darüber")],
    },
    {
        "chapter": "legs",
        "title": "Knie",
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
            ("cage_join", "Leere Käfige von unten ansetzen"),
            ("cage_screws", "Vier Schrauben je Seite", {"H14": 8}),
        ],
    },
    {
        "chapter": "pelvis",
        "title": "Rollservos",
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
            ("carrier_join", "Träger aufsetzen, Rahmen vorn"),
            ("carrier_screws", "Schrauben durch die Öffnungen", {"H14": 4}),
        ],
        "tools": ["Langer Kreuz PH1"],
        "warn": [("info", "Passt nur in einer Richtung")],
    },
    {
        "chapter": "torso",
        "title": "Platine",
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
        "stop": "Ohraufnahme erst am Originalservo prüfen",
        "frames": [("ear_servo", "Servos von oben einsetzen")],
        "warn": [("info", "J_DBG ist kein Servoanschluss")],
    },
    {
        "chapter": "torso",
        "title": "Kabel",
        "stop": "Kabelbaum nicht freigegeben, nichts anlöten",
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
        "stop": "Ständer fehlt, Roboter stromlos lassen",
        "frames": [("robot_open", "Hier endet der Aufbau")],
        "warn": [("info", "P11 trägt nur ein einzelnes Bein")],
    },
    {
        "chapter": "shell",
        "title": "Ohren",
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
        "stop": "Erst nach bestandenem Test schließen",
        "carry": ["P08b", "A51"],
        "frames": [
            ("shell_front", "Frontschale aufsetzen"),
            ("shell_rear", "Heckschale aufsetzen"),
            ("shell_screws", "Vier Schrauben von unten", {"H14": 4}),
            ("ears_join", "Ohren aufstecken"),
        ],
    },
    {
        "chapter": "shell",
        "title": "Schwanz und Klappe",
        "stop": "Akku und Loop-Key bleiben draußen",
        "carry": ["P14"],
        "frames": [
            ("tail_join", "Schwanz von innen anschrauben", {"H14": 1}),
            ("hatch_join", "Klappe hinten aufsetzen"),
        ],
        "warn": [("battery", "Akku nicht kurzschließen, quetschen oder anstechen")],
    },
]
for index, item in enumerate(STEPS, 1):
    item["num"] = str(index)

DRIVERS = {"H02": "Inbus 1,5", "H14": "Kreuz PH1", "H15": "Kreuz PH0"}
ICONS = {
    "stop": f'<path d="M15 3H33L45 15V33L33 45H15L3 33V15Z" fill="{RED}"/><path d="M24 12V27M24 34V36" stroke="#fff" stroke-width="5" stroke-linecap="round"/>',
    "heat": f'<path d="M24 3L46 43H2Z" fill="{GOLD}" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/><path d="M17 36C13 31 21 28 17 22M25 36C21 31 29 28 25 20M33 36C29 31 35 29 32 25" stroke="{INK}" stroke-width="3" fill="none"/>',
    "battery": f'<rect x="4" y="13" width="36" height="24" rx="4" fill="#fff" stroke="{RED}" stroke-width="4"/><path d="M43 20V30" stroke="{RED}" stroke-width="5"/><path d="M12 25H20M16 21V29M26 25H34" stroke="{INK}" stroke-width="3"/><path d="M5 45L43 5" stroke="{RED}" stroke-width="5"/>',
    "info": f'<circle cx="24" cy="24" r="21" fill="{BLUE}"/><path d="M24 22V35M24 13V14" stroke="#fff" stroke-width="5" stroke-linecap="round"/>',
}


def icon(kind: str) -> str:
    return (
        f'<svg class="icon" viewBox="0 0 48 48" aria-hidden="true">{ICONS[kind]}</svg>'
    )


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


def shown(frame: tuple) -> dict[str, int]:
    return frame[2] if len(frame) > 2 else {}


def lint() -> list[str]:
    """Text stays short, BOM and frames agree on every fastener and step."""
    issues = []
    known = {s["num"] for s in STEPS}
    for line, _ in [*BOM.usage(ROBOT), *BOM.usage("A90")]:
        if line.get("step", "1") not in known:
            issues.append(f"{line['pn']}: unknown step {line['step']}")
    for s in STEPS:
        where = f"step {s['num']}"
        texts = [(f[1], 6) for f in s["frames"]]
        texts += [(text, 8) for _, text in s.get("warn", [])]
        texts += [(s["stop"], 8)] if "stop" in s else []
        issues += [
            f"{where}: more than {limit} words in {text!r}"
            for text, limit in texts
            if len(text.split()) > limit
        ]
        need = {pn: qty for pn, qty in step_parts(s) if pn[0] == "H"}
        drawn: dict[str, int] = {}
        for frame in s["frames"]:
            for pn, qty in shown(frame).items():
                drawn[pn] = drawn.get(pn, 0) + qty * s.get("times", 1)
        if need != drawn:
            issues.append(f"{where}: BOM has {need}, frames show {drawn}")
    return issues


def picture(source: str, label: str) -> str:
    if source.startswith("<svg"):
        return source
    return f'<img src="img/{source}.png" alt="{escape(label)}" loading="lazy">'


def render_step(s: dict) -> str:
    num = s["num"]
    parts = "".join(
        f"""<li><a href="parts.html#{pn}">{f'<img src="{src}" alt="">' if (src := image(pn)) else f"<i>{escape(BOM.parts[pn]['name'])}</i>"}</a>
        <b>{qty}×</b><span>{pn}{f"<br>{escape(size)}" if (size := BOM.parts[pn]["name"]) and size.startswith("M") and pn[0] == "H" else ""}{f"<br>{escape(s['notes'][pn])}" if pn in s.get("notes", {}) else ""}</span></li>"""
        for pn, qty in step_parts(s)
    )
    tools = dict.fromkeys(
        [DRIVERS[pn] for f in s["frames"] for pn in shown(f) if pn in DRIVERS]
        + s.get("tools", [])
    )
    tool_row = (
        f'<p class="tools">{"".join(f"<span>{t}</span>" for t in tools)}</p>'
        if tools
        else ""
    )
    frames = "".join(
        f"""<figure><span class="n">{i}</span>{picture(f[0], f[1])}
        {"".join(f'<span class="use"><img src="{image(pn)}" alt="{pn}">{qty}×</span>' for pn, qty in shown(f).items())}
        <figcaption>{escape(f[1])}</figcaption></figure>"""
        for i, f in enumerate(s["frames"], 1)
    )
    stop = (
        f'<p class="stop">{icon("stop")}{escape(s["stop"])}</p>' if "stop" in s else ""
    )
    warn = "".join(f"<li>{icon(k)}{escape(t)}</li>" for k, t in s.get("warn", []))
    legs = s["chapter"] == "legs"
    repeat = '<b class="twice">2×<small>links + rechts</small></b>' if legs else ""
    if s.get("times"):
        repeat += f'<b class="twice blue">{s["times"]}×<small>je Bein</small></b>'
    checks = "".join(
        f'<label><input type="checkbox" data-key="{num}{side[:1]}">{side or "Fertig"}</label>'
        for side in (("links", "rechts") if legs else ("",))
    )
    count = len(s["frames"])
    return f"""<article class="step{" halt" if stop else ""}" id="step-{num}">
      <header><strong>{num}</strong><h3>{escape(s["title"])}</h3>{repeat}</header>
      {stop}{f'<ul class="parts">{parts}</ul>' if parts else ""}
      <div class="frames c{count}{" tall" if s["frames"][0][0].startswith("<svg") else ""}">{frames}</div>
      <footer>{f'<ul class="warn">{warn}</ul>' if warn else ""}{tool_row}<div class="done">{checks}</div></footer>
    </article>"""


STYLE = """
:root{--ink:#22182C;--gold:#FFB703;--blue:#0077E6;--red:#D7263D;--line:#DDD8D0;--bg:#F1EEE8}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:18px/1.35 Sora,system-ui,sans-serif;-webkit-print-color-adjust:exact;print-color-adjust:exact}
a{color:inherit} img,svg{display:block;max-width:100%} ul{list-style:none;margin:0;padding:0} p{margin:0}
.bar{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:20px;padding:10px 20px;background:#fff;border-bottom:3px solid var(--ink)}
.bar svg{height:26px;width:auto} .bar nav{display:flex;gap:6px;flex:1;overflow-x:auto} .bar a{white-space:nowrap;text-decoration:none;font-weight:700;font-size:15px;padding:6px 10px}
.bar output{font-weight:800;white-space:nowrap}
main{max-width:1180px;margin:0 auto;padding:20px}
.cover,.step,.sheet{background:#fff;border-radius:20px;padding:28px;margin:0 0 24px;scroll-margin-top:70px}
.cover{display:grid;grid-template-columns:1fr 1fr;gap:28px;align-items:center}
.cover h1{font-size:clamp(38px,6vw,68px);line-height:1;margin:0 0 6px;letter-spacing:-.03em}
.cover>img{width:100%;max-height:800px;object-fit:contain}
.cover h2{font-size:18px;margin:22px 0 8px}
.kit{display:flex;flex-wrap:wrap;gap:10px} .kit li{width:104px;text-align:center;font-size:13px;font-weight:700} .kit svg{width:72px;height:72px;margin:0 auto 4px}
.go{display:inline-block;margin-top:24px;background:var(--gold);padding:14px 26px;border-radius:40px;font-weight:800;text-decoration:none}
.halts a{display:flex;align-items:center;gap:10px;padding:5px 0;text-decoration:none;font-size:16px;font-weight:600}
.icon{width:38px;height:38px;flex:none}
.chapter{font-size:40px;margin:44px 0 16px;letter-spacing:-.02em}
.step{position:relative} .step.halt{box-shadow:inset 0 0 0 5px var(--red)}
.step header{display:flex;align-items:center;gap:20px;margin-bottom:14px}
.step header strong{font-size:76px;line-height:1;font-weight:800;letter-spacing:-.04em} .step h3{font-size:24px;margin:0;flex:1}
.twice{background:var(--gold);border-radius:14px;padding:6px 14px;font-size:32px;line-height:1;text-align:center} .twice small{display:block;font-size:12px;margin-top:3px} .twice.blue{background:var(--blue);color:#fff}
.stop{display:flex;align-items:center;gap:12px;background:var(--red);color:#fff;font-weight:800;font-size:21px;padding:10px 16px;border-radius:12px;margin-bottom:14px} .stop .icon path:first-child{stroke:#fff;stroke-width:3}
.parts{display:inline-flex;flex-wrap:wrap;gap:6px 18px;border:3px solid var(--ink);border-radius:14px;padding:12px 16px;margin-bottom:18px;background:#EAF3FC}
.parts li{display:grid;grid-template-columns:auto auto;column-gap:6px;align-items:end;justify-content:start} .parts a{grid-column:1/3} .parts img{width:104px;height:84px;object-fit:contain;mix-blend-mode:multiply}
.parts i{display:flex;align-items:center;justify-content:center;width:104px;height:84px;font:700 13px/1.2 Sora,sans-serif;text-align:center;overflow-wrap:anywhere}
.parts b{font-size:24px;line-height:1;align-self:start} .parts span{font-size:12px;line-height:1.25;font-weight:600;color:#5A4F64}
.frames{display:grid;grid-template-columns:1fr 1fr;gap:18px} .frames.c1{grid-template-columns:1fr} .frames.c1 :is(figure>img,figure>svg){height:min(620px,72vw)}
.frames.c3 figure:first-child,.frames.c5 figure:first-child{grid-column:1/3}
figure{position:relative;margin:0;border:2px solid var(--line);border-radius:14px;overflow:hidden;background:#fff}
figure>img,figure>svg{width:100%;height:min(410px,60vw);object-fit:contain;cursor:zoom-in;padding:6px}
figcaption{padding:10px 16px 14px;font-weight:700;font-size:19px;text-align:center}
.n{position:absolute;left:10px;top:10px;z-index:1;width:42px;height:42px;border-radius:50%;background:var(--ink);color:#fff;font-weight:800;font-size:22px;display:grid;place-items:center}
.use{position:absolute;right:10px;top:10px;z-index:1;display:flex;align-items:center;background:#EAF3FC;border:2px solid var(--ink);border-radius:10px;padding:2px 10px 2px 2px;font-weight:800;font-size:22px} .use~.use{top:72px} .use~.use~.use{top:134px} .use img{width:64px;height:50px;object-fit:contain;mix-blend-mode:multiply}
.step footer{display:flex;flex-wrap:wrap;gap:12px 22px;align-items:center;margin-top:18px}
.warn{display:flex;flex-wrap:wrap;gap:8px 22px} .warn li{display:flex;align-items:center;gap:10px;font-weight:700;font-size:17px}
.tools{display:flex;gap:6px;flex-wrap:wrap} .tools span{border:2px solid var(--ink);border-radius:8px;padding:3px 10px;font-size:14px;font-weight:700}
.done{margin-left:auto;display:flex;gap:18px} .done label{display:flex;align-items:center;gap:8px;font-weight:700;font-size:16px;cursor:pointer} .done input{width:30px;height:30px;accent-color:#00A859}
dialog{border:0;border-radius:16px;padding:12px;max-width:96vw;max-height:96vh;background:#fff} dialog::backdrop{background:#22182Ccc} dialog :is(img,svg){width:min(92vw,1200px);height:88vh;object-fit:contain}
@media(max-width:700px){main{padding:10px}.cover,.step,.sheet{padding:16px;border-radius:14px}.cover,.frames{grid-template-columns:1fr}.frames figure:first-child{grid-column:auto!important}.cover>img{order:-1;max-height:60vh}
 .step header strong{font-size:58px}.step h3{font-size:19px}.step header{gap:12px}.frames :is(figure>img,figure>svg){height:74vw!important}.bar nav{display:none}.bar{justify-content:space-between}}
@media print{@page{size:A4;margin:9mm}body{background:#fff;font-size:12pt}.bar,.done,.go,.chapter{display:none}main{max-width:none;padding:0}
 .cover,.step{height:277mm;margin:0;padding:0;border-radius:0;break-after:page;break-inside:avoid;overflow:hidden}.step{display:flex;flex-direction:column}.step.halt{box-shadow:none}.parts{align-self:flex-start}
 .step:last-of-type{break-after:auto}.frames{flex:1;min-height:0;grid-auto-rows:minmax(0,1fr)}.frames.c2:not(.tall){grid-template-columns:1fr}figure{display:flex;flex-direction:column;min-height:0}figure>img,figure>svg,.frames.c1 :is(figure>img,figure>svg){flex:1;min-height:0;height:0}}
"""

PARTS_STYLE = """
.sheet h2{font-size:28px;margin:0 0 14px} .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.card{border:2px solid var(--line);border-radius:12px;padding:10px;font-size:14px;scroll-margin-top:80px} .card:target{border-color:var(--blue);background:#EAF3FC} .card img{width:100%;height:100px;object-fit:contain} .card b{font-size:22px} .card a{display:inline-block;background:var(--ink);color:#fff;border-radius:6px;padding:1px 8px;margin:4px 4px 0 0;font-weight:700;text-decoration:none}
.register{font:14px/1.4 system-ui,sans-serif} details{border:1px solid var(--line);border-radius:10px;margin:8px 0;background:#fff} summary{cursor:pointer;padding:10px;font-weight:700} .fit-scroll{overflow-x:auto} table{border-collapse:collapse;width:100%;font-size:13px} td,th{text-align:left;padding:6px 9px;border-top:1px solid var(--line)}
.tree{margin:0;border:0} .tree-row{display:grid;grid-template-columns:40px 44px minmax(0,1fr) 160px 200px;gap:10px;padding:7px 10px;border-top:1px solid var(--line);font-weight:400;font-size:13px} summary.tree-row{background:#EAF3FC} summary.tree-row b::after{content:" ▸"} .tree[open]>summary b::after{content:" ▾"} .tree-body{margin-left:20px;border-left:3px solid #BCD2E8} .tree-row small{display:block;color:#5A4F64;overflow-wrap:anywhere}
.kind{font-size:11px;padding:1px 7px;border-radius:9px;background:#E6E6EA} .kind-generic{background:#D5F2E2} .kind-exact{background:#FFE7AD}
@media(max-width:760px){.tree-row{grid-template-columns:32px 40px minmax(0,1fr)} :is(.tree-cost,.tree-links){grid-column:3} .tree-body{margin-left:6px}}
@media print{.sheet{break-inside:auto}.card{break-inside:avoid}}
"""

SCRIPT = """
const KEY='bunny_manual_done',boxes=[...document.querySelectorAll('.done input')],steps=[...document.querySelectorAll('.step')];
let done;try{done=new Set(JSON.parse(localStorage.getItem(KEY)||'[]'))}catch{done=new Set()}
function sync(){boxes.forEach(b=>b.checked=done.has(b.dataset.key));
 const open=steps.filter(s=>[...s.querySelectorAll('.done input')].some(b=>!b.checked));
 document.querySelector('output').textContent=(steps.length-open.length)+' / '+steps.length;
 if(open.length)document.querySelector('.go').href='#'+open[0].id}
boxes.forEach(b=>b.onchange=()=>{b.checked?done.add(b.dataset.key):done.delete(b.dataset.key);try{localStorage.setItem(KEY,JSON.stringify([...done]))}catch{}sync()});sync();
const zoom=document.querySelector('dialog');
document.querySelectorAll('figure>img,figure>svg').forEach(e=>{e.tabIndex=0;e.onclick=()=>{const c=e.cloneNode(true);c.removeAttribute('tabindex');zoom.replaceChildren(c);zoom.showModal()};e.onkeydown=k=>{if(k.key==='Enter')e.onclick()}});
zoom.onclick=()=>zoom.close();
addEventListener('beforeprint',()=>document.querySelectorAll('img').forEach(i=>i.loading='eager'));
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
    return f"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<link href="https://fonts.googleapis.com/css2?family=Sora:wght@600;700;800&display=swap" rel="stylesheet">
<style>{style}</style></head><body>{body}</body></html>
"""


def build_manual() -> str:
    sections = []
    for key, title in CHAPTERS.items():
        cards = "\n".join(render_step(s) for s in STEPS if s["chapter"] == key)
        sections.append(f'<h2 class="chapter" id="{key}">{title}</h2>{cards}')
    kit = "".join(
        f'<li><svg viewBox="0 0 72 72" stroke="{INK}" stroke-linecap="round" stroke-linejoin="round">{shape}</svg>{name}</li>'
        for name, shape in KIT
    )
    halts = "".join(
        f'<li><a href="#step-{s["num"]}">{icon("stop")}<b>{s["num"]}</b>{escape(s["stop"])}</a></li>'
        for s in STEPS
        if "stop" in s
    )
    nav = "".join(f'<a href="#{k}">{t}</a>' for k, t in CHAPTERS.items())
    return page(
        "B.U.N.N.Y. Bauanleitung",
        STYLE,
        f"""<div class="bar"><a href="#top">{TRMK_WORDMARK_SVG}</a><nav>{nav}<a href="parts.html">Teile</a></nav><output></output></div>
<main id="top"><section class="cover"><div><h1>B.U.N.N.Y.</h1><p>{len(STEPS)} Schritte</p>
<h2>Werkzeug</h2><ul class="kit">{kit}</ul><h2>Hier noch anhalten</h2><ul class="halts">{halts}</ul>
<a class="go" href="#step-1">Los geht’s</a></div><img src="img/robot.png" alt="Fertiger Roboter"></section>
{"".join(sections)}</main><dialog></dialog><script>{SCRIPT}</script>""",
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
    ids = {name: re.findall(r' id="([^"]+)"', html) for name, html in pages.items()}
    for name, html in pages.items():
        if len(set(ids[name])) != len(ids[name]):
            parser.error(f"{name}: duplicate HTML ids")
        for src in set(re.findall(r'(?:src|href)="(img/[^"]+)"', html)):
            if not (OUT_DIR / src).is_file():
                parser.error(f"{name}: missing {src}")
        for target, key in re.findall(r'href="([a-z.]*)#([^"]+)"', html):
            if key not in ids[target or name] and key != "top":
                parser.error(f"{name}: dead link {target}#{key}")
        path = OUT_DIR / name
        if not args.check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(html, encoding="utf-8")
        elif not path.is_file() or path.read_text(encoding="utf-8") != html:
            parser.error(f"outdated {path}")
    print(f"{'checked' if args.check else 'wrote'} {len(STEPS)} steps in {OUT_DIR}")


if __name__ == "__main__":
    main()
