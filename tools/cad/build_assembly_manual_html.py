#!/usr/bin/env python3
"""Generate the HTML assembly manual (docs/assembly-manual/index.html) for B.U.N.N.Y.

Structure: Part 1 (PCBA acceptance + hand-soldered THT parts, steps 1.1-1.8)
followed by the 26 mechanical/electrical build steps (01-26).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CFG = json.loads((ROOT / "config/bunny.json").read_text())
OUT_HTML = ROOT / "docs" / "assembly-manual" / "index.html"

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

SERVO_ID_MAP_SVG = """<svg viewBox="0 0 920 500" class="diagram-svg" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="B.U.N.N.Y. Servo ID Map 1-10">
  <rect width="920" height="500" rx="16" fill="#F7F6F2"/>
  <line x1="460" y1="24" x2="460" y2="466" stroke-dasharray="6 6" stroke="rgba(34,24,44,0.22)" stroke-width="1.5"/>
  <text x="230" y="40" text-anchor="middle" font-family="Sora,sans-serif" font-weight="800" font-size="16" fill="#0077E6">LINKES BEIN (+Y) · BUS_L · ID 1–5</text>
  <text x="690" y="40" text-anchor="middle" font-family="Sora,sans-serif" font-weight="800" font-size="16" fill="#007A40">RECHTES BEIN (-Y) · BUS_R · ID 6–10</text>
  <text x="460" y="484" text-anchor="middle" font-family="Fira Code,monospace" font-size="12" fill="#554A61">Blick von vorn (+X zu dir) · Alle 10 Servos vor Einbau einzeln konfigurieren &amp; auf 2048 zentrieren</text>

  <rect x="190" y="70" width="540" height="44" rx="14" fill="#FFFFFF" stroke="#22182C" stroke-width="2.5"/>
  <text x="460" y="97" text-anchor="middle" font-family="Fira Code,monospace" font-weight="600" font-size="13" fill="#22182C">P01 PELVIS BASE · 120 mm Hüftabstand · Dual 1 Mbps Bus</text>

  <line x1="265" y1="114" x2="265" y2="424" stroke="#0077E6" stroke-width="4" stroke-dasharray="8 4"/>
  <line x1="655" y1="114" x2="655" y2="424" stroke="#00A859" stroke-width="4" stroke-dasharray="8 4"/>

  <g font-family="Fira Code,monospace">
    <!-- Left leg (high contrast white on #0077E6) -->
    <rect x="115" y="128" width="295" height="48" rx="12" fill="#FFFFFF" stroke="#22182C" stroke-width="2"/>
    <circle cx="143" cy="152" r="16" fill="#0077E6"/><text x="143" y="157" text-anchor="middle" font-weight="700" font-size="14" fill="#FFFFFF">1</text>
    <text x="171" y="148" font-family="Sora,sans-serif" font-weight="700" font-size="13" fill="#22182C">Hip Yaw (Z-Achse)</text>
    <text x="171" y="166" font-size="11" fill="#554A61">in P01 · -20° / +35° · Horn erst Schritt 13</text>

    <rect x="115" y="190" width="295" height="48" rx="12" fill="#FFFFFF" stroke="#22182C" stroke-width="2"/>
    <circle cx="143" cy="214" r="16" fill="#0077E6"/><text x="143" y="219" text-anchor="middle" font-weight="700" font-size="14" fill="#FFFFFF">2</text>
    <text x="171" y="210" font-family="Sora,sans-serif" font-weight="700" font-size="13" fill="#22182C">Hip Roll (X-Achse)</text>
    <text x="171" y="228" font-size="11" fill="#554A61">in P02 · -25° / +35° · Pos 2048</text>

    <rect x="115" y="252" width="295" height="48" rx="12" fill="#FFFFFF" stroke="#22182C" stroke-width="2"/>
    <circle cx="143" cy="276" r="16" fill="#0077E6"/><text x="143" y="281" text-anchor="middle" font-weight="700" font-size="14" fill="#FFFFFF">3</text>
    <text x="171" y="272" font-family="Sora,sans-serif" font-weight="700" font-size="13" fill="#22182C">Hip Pitch (Y-Achse)</text>
    <text x="171" y="290" font-size="11" fill="#554A61">in P03 · -60° / +60° · Pos 2048</text>

    <rect x="115" y="314" width="295" height="48" rx="12" fill="#FFFFFF" stroke="#22182C" stroke-width="2"/>
    <circle cx="143" cy="338" r="16" fill="#0077E6"/><text x="143" y="343" text-anchor="middle" font-weight="700" font-size="14" fill="#FFFFFF">4</text>
    <text x="171" y="334" font-family="Sora,sans-serif" font-weight="700" font-size="13" fill="#22182C">Knee Pitch (Y-Achse)</text>
    <text x="171" y="352" font-size="11" fill="#554A61">in P04 · 0° / +110° · Pos 2048</text>

    <rect x="115" y="376" width="295" height="48" rx="12" fill="#FFFFFF" stroke="#22182C" stroke-width="2"/>
    <circle cx="143" cy="400" r="16" fill="#0077E6"/><text x="143" y="405" text-anchor="middle" font-weight="700" font-size="14" fill="#FFFFFF">5</text>
    <text x="171" y="396" font-family="Sora,sans-serif" font-weight="700" font-size="13" fill="#22182C">Ankle Pitch (Y-Achse)</text>
    <text x="171" y="414" font-size="11" fill="#554A61">in P05 · -45° / +45° · Pos 2048</text>

    <!-- Right leg (high contrast #22182C ink on #00A859 emerald!) -->
    <rect x="510" y="128" width="295" height="48" rx="12" fill="#FFFFFF" stroke="#22182C" stroke-width="2"/>
    <circle cx="538" cy="152" r="16" fill="#00A859"/><text x="538" y="157" text-anchor="middle" font-weight="700" font-size="14" fill="#22182C">6</text>
    <text x="566" y="148" font-family="Sora,sans-serif" font-weight="700" font-size="13" fill="#22182C">Hip Yaw (Z-Achse)</text>
    <text x="566" y="166" font-size="11" fill="#554A61">in P01 · -20° / +35° · Horn erst Schritt 13</text>

    <rect x="510" y="190" width="295" height="48" rx="12" fill="#FFFFFF" stroke="#22182C" stroke-width="2"/>
    <circle cx="538" cy="214" r="16" fill="#00A859"/><text x="538" y="219" text-anchor="middle" font-weight="700" font-size="14" fill="#22182C">7</text>
    <text x="566" y="210" font-family="Sora,sans-serif" font-weight="700" font-size="13" fill="#22182C">Hip Roll (X-Achse)</text>
    <text x="566" y="228" font-size="11" fill="#554A61">in P02 · -25° / +35° · Pos 2048</text>

    <rect x="510" y="252" width="295" height="48" rx="12" fill="#FFFFFF" stroke="#22182C" stroke-width="2"/>
    <circle cx="538" cy="276" r="16" fill="#00A859"/><text x="538" y="281" text-anchor="middle" font-weight="700" font-size="14" fill="#22182C">8</text>
    <text x="566" y="272" font-family="Sora,sans-serif" font-weight="700" font-size="13" fill="#22182C">Hip Pitch (Y-Achse)</text>
    <text x="566" y="290" font-size="11" fill="#554A61">in P03 · -60° / +60° · Pos 2048</text>

    <rect x="510" y="314" width="295" height="48" rx="12" fill="#FFFFFF" stroke="#22182C" stroke-width="2"/>
    <circle cx="538" cy="338" r="16" fill="#00A859"/><text x="538" y="343" text-anchor="middle" font-weight="700" font-size="14" fill="#22182C">9</text>
    <text x="566" y="334" font-family="Sora,sans-serif" font-weight="700" font-size="13" fill="#22182C">Knee Pitch (Y-Achse)</text>
    <text x="566" y="352" font-size="11" fill="#554A61">in P04 · 0° / +110° · Pos 2048</text>

    <rect x="510" y="376" width="295" height="48" rx="12" fill="#FFFFFF" stroke="#22182C" stroke-width="2"/>
    <circle cx="538" cy="400" r="16" fill="#00A859"/><text x="538" y="405" text-anchor="middle" font-weight="700" font-size="14" fill="#22182C">10</text>
    <text x="566" y="396" font-family="Sora,sans-serif" font-weight="700" font-size="13" fill="#22182C">Ankle Pitch (Y-Achse)</text>
    <text x="566" y="414" font-size="11" fill="#554A61">in P05 · -45° / +45° · Pos 2048</text>
  </g>

  <rect x="421" y="220" width="78" height="60" rx="14" fill="#FFB703" stroke="#22182C" stroke-width="2.5"/>
  <text x="460" y="247" text-anchor="middle" font-family="Fira Code,monospace" font-weight="700" font-size="16" fill="#22182C">2048</text>
  <text x="460" y="266" text-anchor="middle" font-family="Inter,sans-serif" font-weight="600" font-size="10" fill="#22182C">MITTE 0°</text>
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

THT_PARTS = [
    ("J_EAR_L", "3×", "Stiftleiste 1×3 · 2,54 mm"),
    ("J_EXT", "1×", "Stiftleiste 2×8 · 2,54 mm"),
    ("J_BUS_L", "2×", "JST XH B3B-XH-A · 2,50 mm"),
    ("J_DEVKIT_A", "2×", "Buchsenleiste 1×31 · 2,54 mm"),
    ("C_BULK", "1×", "EEU-FM1E471 · 470 µF / 25 V · Raster 5 mm"),
]

SOLDER_SVG = """<svg viewBox="0 0 640 410" class="diagram-svg" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Lötseite im Schnitt. Spitze an Pin und Pad, Lot von gegenüber zuführen. Sollform und Fehlerbilder.">
  <rect width="640" height="410" rx="18" fill="#22182C"/>
  <g font-family="sans-serif" font-size="18" fill="white" text-anchor="middle">
    <text x="320" y="34" fill="#FFB703" font-weight="bold">Lötseite · Schnitt durch eine Bohrung</text>
    <text x="105" y="78">Lötspitze</text><text x="320" y="78">Pin</text><text x="526" y="78">Lötdraht</text>
    <path d="M92 101 L130 91 L291 172 L312 199 L265 192Z" fill="#9BA9BA"/>
    <path d="M528 100 Q391 110 341 196" stroke="#E1E9EB" stroke-width="10" fill="none"/>
    <path d="M60 206H580" stroke="#31946A" stroke-width="25"/>
    <path d="M242 196H398" stroke="#FFB703" stroke-width="8"/>
    <path d="M320 95V236" stroke="#D3DAE0" stroke-width="16"/>
    <text x="181" y="184" fill="#FFB703">Kupferpad</text>
    <path d="M70 261H570" stroke="#62566B"/>
    <path d="M65 346H185 M260 346H380 M455 346H575" stroke="#FFB703" stroke-width="6"/>
    <path d="M125 286V352 M320 286V352 M490 286V352 M540 286V352" stroke="#AAB4C0" stroke-width="12"/>
    <g fill="#E1E9EB">
      <path d="M78 343 Q118 338 119 304 H131 Q132 338 172 343Z"/>
      <circle cx="320" cy="320" r="20"/>
      <path d="M465 343 Q490 300 515 324 Q540 300 565 343Z"/>
    </g>
    <text x="125" y="386" fill="#70EAC1">Gut benetzt</text>
    <text x="320" y="386" fill="#FFA1BB">Lotperle</text>
    <text x="515" y="386" fill="#FFA1BB">Lötbrücke</text>
  </g>
</svg>"""


def solder_view(stage: str, overview: bool) -> str:
    """Mirror KiCad top coordinates about the long axis, H1 at upper right."""
    # Reference, pad 1 x/y in mm, row count, pitch along Y, column count.
    rows = [
        ("J_EAR_L", 104.5, 140.5, 3, 2.54, 1),
        ("J_EAR_R", 155.5, 144, 3, 2.54, 1),
        ("J_DBG", 155.5, 134.5, 3, 2.54, 1),
        ("J_EXT", 104, 113, 8, 2.54, 2),
        ("J_BUS_L", 104.5, 155.5, 3, -2.5, 1),
        ("J_BUS_R", 155.5, 154.8, 3, 2.5, 1),
        ("J_DEVKIT_A", 113.49, 108.5, 31, 2.54, 1),
        ("J_DEVKIT_B", 146.51, 108.5, 31, 2.54, 1),
        ("C_BULK", 154, 119.5, 2, -5, 1),
    ]
    active = {
        "J_EAR_L": {"J_EAR_L", "J_EAR_R", "J_DBG"},
        "J_BUS_L": {"J_BUS_L", "J_BUS_R"},
        "J_DEVKIT_A": {"J_DEVKIT_A", "J_DEVKIT_B"},
    }.get(stage, {stage})
    marks = []
    for ref, x, y, count, pitch, columns in rows:
        selected = overview or ref in active
        for i in range(count):
            for j in range(columns):
                px, py = 160 - x - j * 2.54, y - 100 + i * pitch
                color = "#FFCA43" if selected else "#54716D"
                if i == j == 0:
                    marks.append(
                        f'<rect x="{px - 1}" y="{py - 1}" width="2" height="2" fill="{color}"/>'
                    )
                else:
                    marks.append(
                        f'<circle cx="{px}" cy="{py}" r="0.94" fill="{color}"/>'
                    )
        if selected and not overview:
            if ref == "C_BULK":
                marks.append(
                    '<g fill="white"><text x="9" y="15.3">−</text><text x="9" y="20.3">+</text></g>'
                )
            left = x > 130
            label = ref.removeprefix("J_")
            marks.append(
                f'<text x="{22 if left else 38}" y="{y - 100 + pitch * (count - 1) / 2 + 0.8}" fill="white">{label}</text>'
            )
    return f"""<div class="tht-pair">
      <a href="img/tht_{stage}.png"><strong>Oberseite · vergrößern</strong>
        <img src="img/tht_{stage}.png" alt="KiCad-Bestückung nach diesem Schritt, H1 oben links"></a>
      <div><strong>Unterseite · THT-Pads</strong>
        <svg viewBox="0 0 60 90" role="img" aria-label="Lötseite mit H1 rechts oben, aktive Pads in Gold" font-size="2.4" text-anchor="middle">
          <rect width="60" height="90" rx="3" fill="#183E38"/>
          <path d="M5 5h.01 M55 5h.01 M5 85h.01 M55 85h.01" stroke="#F7F6F2" stroke-width="3.2" stroke-linecap="round"/>
          <g fill="white"><text x="10" y="6">H2</text><text x="50" y="6">H1</text></g>
          {"".join(marks)}
        </svg>
      </div>
      <small>Seitlich wenden, H1 wandert nach rechts. Gold zeigt {"alle THT-Pads" if overview else "die jetzt zu lötenden Pins"}. Quadrat = Pad 1.</small>
    </div>"""


SCREW_GAUGE_SVG = """<svg viewBox="0 0 920 130" class="gauge-svg" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Hardware & Screw Gauge">
  <rect width="920" height="130" rx="14" fill="#FFFFFF" stroke="rgba(34,24,44,0.14)" stroke-width="1.5"/>
  <text x="20" y="26" font-family="Sora,sans-serif" font-weight="700" font-size="12" fill="#554A61">PLANMENGEN · P03 OFFEN · LÄNGE OHNE KOPF · NICHT MASSSTÄBLICH</text>
  <g transform="translate(24, 48)">
    <rect x="0" y="10" width="12" height="16" rx="2" fill="#22182C"/>
    <rect x="12" y="14" width="30" height="8" rx="1" fill="#554A61"/>
    <text x="0" y="54" font-family="Fira Code,monospace" font-weight="600" font-size="11.5" fill="#22182C">M2 × 8</text>
    <text x="0" y="70" font-family="Inter,sans-serif" font-size="10.5" fill="#554A61">32× ohne P03</text>
  </g>
  <g transform="translate(150, 48)">
    <rect x="0" y="7" width="15" height="22" rx="2.5" fill="#22182C"/>
    <rect x="15" y="12" width="30" height="12" rx="1.5" fill="#0077E6"/>
    <text x="0" y="54" font-family="Fira Code,monospace" font-weight="600" font-size="11.5" fill="#22182C">M3 × 8</text>
    <text x="0" y="70" font-family="Inter,sans-serif" font-size="10.5" fill="#554A61">48× inkl. Schale</text>
  </g>
  <g transform="translate(278, 48)">
    <rect x="0" y="7" width="15" height="22" rx="2.5" fill="#22182C"/>
    <rect x="15" y="12" width="38" height="12" rx="1.5" fill="#00A859"/>
    <text x="0" y="54" font-family="Fira Code,monospace" font-weight="600" font-size="11.5" fill="#22182C">M3 × 10</text>
    <text x="0" y="70" font-family="Inter,sans-serif" font-size="10.5" fill="#554A61">3× P07b &amp; P14</text>
  </g>
  <g transform="translate(406, 48)">
    <rect x="0" y="7" width="15" height="22" rx="2.5" fill="#22182C"/>
    <rect x="15" y="12" width="46" height="12" rx="1.5" fill="#FFB703"/>
    <text x="0" y="54" font-family="Fira Code,monospace" font-weight="600" font-size="11.5" fill="#22182C">M3 × 12</text>
    <text x="0" y="70" font-family="Inter,sans-serif" font-size="10.5" fill="#554A61">8× P01c &amp; P07</text>
  </g>
  <g transform="translate(534, 48)">
    <rect x="0" y="7" width="15" height="22" rx="2.5" fill="#22182C"/>
    <rect x="15" y="12" width="60" height="12" rx="1.5" fill="#FF5D8F"/>
    <text x="0" y="54" font-family="Fira Code,monospace" font-weight="600" font-size="11.5" fill="#22182C">M3 × 16</text>
    <text x="0" y="70" font-family="Inter,sans-serif" font-size="10.5" fill="#554A61">2× P12 Arme + Nyloc</text>
  </g>
  <g transform="translate(674, 48)">
    <rect x="0" y="8" width="22" height="20" rx="3" fill="#FFB703" stroke="#22182C" stroke-width="1.5"/>
    <line x1="6" y1="8" x2="6" y2="28" stroke="#22182C" stroke-width="1.2"/>
    <line x1="16" y1="8" x2="16" y2="28" stroke="#22182C" stroke-width="1.2"/>
    <text x="0" y="54" font-family="Fira Code,monospace" font-weight="600" font-size="11.5" fill="#22182C">M3 Insert</text>
    <text x="0" y="70" font-family="Inter,sans-serif" font-size="10.5" fill="#554A61">19× Messing Ø4.2</text>
  </g>
  <g transform="translate(796, 48)">
    <circle cx="18" cy="18" r="15" fill="#00A859" stroke="#22182C" stroke-width="2"/>
    <circle cx="18" cy="18" r="7" fill="#F7F6F2" stroke="#22182C" stroke-width="1.5"/>
    <text x="0" y="54" font-family="Fira Code,monospace" font-weight="600" font-size="11.5" fill="#22182C">MF106ZZ</text>
    <text x="0" y="70" font-family="Inter,sans-serif" font-size="10.5" fill="#554A61">8× Lager 6×10×3</text>
  </g>
</svg>"""

BOM_PARTS = [
    ("P01", "Pelvis Base", "1×", "PETG 4w/35%", "88.2 g", "petg_35_pelvis"),
    ("P01c", "Yaw Servo Cap (L+R)", "2×", "PETG 4w/15%", "7.1 g", "petg_15_small"),
    (
        "P02",
        "Hip-Yaw-zu-Roll-Käfig (L+R)",
        "2×",
        "PETG 4w/25%",
        "13.8 g",
        "petg_25_hip",
    ),
    (
        "P03",
        "Hip-Roll-zu-Pitch-Sattel (L+R)",
        "2×",
        "PETG 4w/25%",
        "14.7 g",
        "petg_25_hip_roll",
    ),
    (
        "P04",
        "Thigh Link (L+R)",
        "2×",
        "PETG 4w/15%",
        "37.4 g",
        "petg_15_support_left / petg_15_support_right",
    ),
    (
        "P05",
        "Shin Link (L+R)",
        "2×",
        "PETG 4w/15%",
        "37.4 g",
        "petg_15_support_left / petg_15_support_right",
    ),
    ("P06", "Foot Plate (L+R)", "2×", "PETG 4w/15%", "35.3 g", "petg_15_feet"),
    ("P07", "Stack Carrier", "1×", "PETG 4w/15%", "45.4 g", "petg_15_carrier"),
    ("P07b", "Ear Servo Bridge", "1×", "PETG 4w/15%", "10.7 g", "petg_15_small"),
    ("P08a", "Shell Front", "1×", "Matte PLA 4w/15%", "69.7 g", "pla_4w15_shell_front"),
    ("P08b", "Shell Rear", "1×", "Matte PLA 4w/15%", "71.8 g", "pla_4w15_shell_rear"),
    ("P08c", "Rear Hatch", "1×", "Matte PLA 3w/15%", "6.7 g", "pla_3w15_small"),
    ("P10", "Outer Ear (L+R)", "2×", "Matte PLA 2w/5%", "9.0 g", "pla_2w5_ears"),
    ("P10i", "Inner Ear Pink (L+R)", "2×", "Matte PLA 2w/5%", "2.3 g", "pla_2w5_ears"),
    ("P12", "Passive Paw Arm", "2×", "Matte PLA 3w/15%", "5.3 g", "pla_3w15_small"),
    ("P14", "Cotton-Tail Pull", "1×", "Matte PLA 2w/5%", "5.5 g", "pla_2w5_ears"),
    ("P15", "Leg Cover Sleeve", "4×", "Matte PLA 3w/15%", "13.7 g", "pla_3w15_small"),
]


def mm(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def servo_sheet(cfg: dict, boss: float) -> str:
    """Orthographic inspection views. Datum Z=0 is the output shaft, units mm."""
    s = cfg["servo_sts3215"]
    length, width, _ = s["body"]
    case = s["axis_case_height"]
    offset = s["measured"]["axis_from_end_approx"]
    m = s["measured"]
    sw, sh, rise = m["rear_pad"]
    pw, ph = s["connector_socket"]
    near = s["mount_grid_axis_offset"]
    front, rear = s["mount_grid_top"], s["mount_grid_bottom"]
    scale, top = 8, 135
    bottom = top + length * scale
    axis = bottom - offset * scale
    blue, ink, pale = "#0064B9", "#192B40", "#EFF4F8"
    out = [
        """<svg xmlns="http://www.w3.org/2000/svg" class="diagram-svg" viewBox="0 0 1160 625" role="img" aria-label="ST3215 · Hornseite, Anschlussseite und Profil mit Prüfmaßen in Millimetern" font-family="Arial,sans-serif" text-anchor="middle">
    <rect width="1160" height="625" rx="14" fill="white"/>
    <path d="M22 64H1138 M22 562H1138 M384 80V542 M762 80V542" stroke="#C9D6DF"/>"""
    ]

    def label(x, y, t, size=17, color=ink, angle=0):
        out.append(
            f'<text transform="translate({x} {y}) rotate({angle})" fill="{color}" font-size="{size}" font-weight="600">{t}</text>'
        )

    def line(x, y, u, v, dash="none", color=blue):
        out.append(
            f'<path d="M{x} {y}L{u} {v}" stroke="{color}" stroke-width="1.25" stroke-dasharray="{dash}"/>'
        )

    def rect(x, y, w, h, fill=pale):
        out.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" stroke="{ink}" stroke-width="2" fill="{fill}"/>'
        )

    def circle(x, y, d, fill="white", dash="none"):
        out.append(
            f'<circle cx="{x}" cy="{y}" r="{d * scale / 2}" stroke="{ink}" fill="{fill}" stroke-width="1.7" stroke-dasharray="{dash}"/>'
        )

    def dimension(a, b, base, pos, vertical=False, measured=None):
        # Local horizontal dimension axis, rotated into the vertical for heights.
        out.append(
            f'<g transform="translate({pos} 0) rotate(90)">'
            if vertical
            else f'<g transform="translate(0 {pos})">'
        )
        ext = (pos - base) if vertical else (base - pos)
        line(a, ext, a, 0)
        line(b, ext, b, 0)
        line(a, 0, b, 0)
        out.append(f'<path d="M{a} 0l9 -3v6Z M{b} 0l-9 -3v6Z" fill="{blue}"/>')
        label(
            (a + b) / 2,
            -7,
            mm((b - a) / scale if measured is None else measured),
            17,
            blue,
        )
        out.append("</g>")

    label(190, 41, "B   /   Hornseite", 21)
    label(575, 41, "A   /   Anschlussseite", 21)
    label(963, 41, "C   /   Gehäuseprofil", 21)
    for x, grid in ((190, front), (575, rear)):
        half = width * scale / 2
        rect(x - half, top, 2 * half, length * scale)
        y1, y2 = axis - (near + grid[0]) * scale, axis - near * scale
        dx = grid[1] * scale / 2
        if x == 190:
            pad = m["front_pad_width"] * scale
            rect(
                x - pad / 2,
                top,
                pad,
                axis - s["horn_diameter"] * scale / 2 - top,
                "#FFE3A1",
            )
            circle(x, axis, s["horn_diameter"], "#D2DDE8")
            circle(x, axis, s["horn_bolt_circle"], "none", "7 4")
            circle(x, axis, s["horn_inner_bore"])
            h = s["horn_bolt_circle"] * scale / math.sqrt(8)
            for i in (-h, h):
                for j in (-h, h):
                    circle(x + i, axis + j, 3)
            dimension(x - half, x + half, top, 98)
            dimension(top, bottom, x - half, 38, True)
            dimension(axis, bottom, x + half, 344, True)
        else:
            rect(
                x - sw * scale / 2,
                axis - (s["connector_socket_z"] + ph / 2 + sh) * scale,
                sw * scale,
                sh * scale,
                "#FFE3A1",
            )
            rect(
                x - pw * scale / 2,
                axis - (s["connector_socket_z"] + ph / 2) * scale,
                pw * scale,
                ph * scale,
                "#ACE3F4",
            )
            circle(x, axis, boss, "#D2DDE8")
            circle(x, axis, s["rear_pin_bore_d"])
            dimension(x - dx, x + dx, y1, 98)
            dimension(y1, axis, x - dx, 425, True)
        for xx in (x - dx, x + dx):
            for yy in (y1, y2):
                circle(xx, yy, 2)
                line(xx - 11, yy, xx + 11, yy)
                line(xx, yy - 11, xx, yy + 11)
        dimension(y1, y2, x + dx, x + half + 41, True)
        line(x - half - 12, axis, x + half + 12, axis, "11 4 2 4")
        line(x, axis - 43, x, axis + 43, "11 4 2 4")
    x = 960
    a, b = x - case * scale / 2, x + case * scale / 2
    # Match the side photograph: shaft end up, horn left, idler right.
    cy = top + offset * scale
    step = (m["mount_land_span"] - case) * scale / 2
    shoulder = cy + near * scale
    front_rise = m["front_pad_rise"] * scale
    rear_rise = rise * scale
    horn = s["horn_diameter"] * scale
    disc = s["horn_thickness"] * scale
    left = a - s["horn_projection"] * scale
    right = b + s["rear_boss_h"] * scale
    rect(a, top, b - a, shoulder - top)
    rect(a - step, shoulder, b - a + 2 * step, bottom - shoulder)
    rect(a - front_rise, cy + horn / 2, front_rise, bottom - cy - horn / 2, "#FFE3A1")
    rect(
        b,
        cy + (s["connector_socket_z"] + ph / 2) * scale,
        rear_rise,
        sh * scale,
        "#FFE3A1",
    )
    rect(left, cy - horn / 2, disc, horn, "#D2DDE8")
    rect(
        left + disc,
        cy - s["spline_d"] * scale / 2,
        a - left - disc,
        s["spline_d"] * scale,
    )
    rect(b, cy - boss * scale / 2, right - b, boss * scale, "#D2DDE8")
    for sign in (-1, 1):
        y = cy + sign * s["rear_pin_bore_d"] * scale / 2
        line(b, y, right, y, "5 4")
    dimension(left, right, cy, 98, measured=m["pin_to_horn"])
    dimension(
        a - front_rise, b + rear_rise, bottom, 527, measured=m["max_housing_thickness"]
    )
    label(x, cy - 25, f"B – A  ·  {mm(case)} mm", 16)
    label(x, cy + 32, "Horn links · Zapfen rechts", 14)
    label(x, 355, "Schraubflächen", 16)
    label(x, 379, f"{mm(m['mount_land_span'])} mm", 16)
    line(left - 12, cy, right + 12, cy, "11 4 2 4")
    label(
        190,
        536,
        f"Horn Ø {mm(s['horn_diameter'])} · Lochkreis Ø {mm(s['horn_bolt_circle'])}",
        16,
    )
    label(575, 536, f"Absatz {mm(sw)} × {mm(sh)} · Buchsen {mm(pw)} × {mm(ph)}", 16)
    label(
        580,
        600,
        "ST3215     /     Messprofil in mm · Stufen und Achslage angenähert     /     Strichpunktlinie = Wellenachse     /     Nicht am Bildschirm abmessen",
        17,
    )
    return "".join(out) + "</svg>"


def servo_check(cfg: dict) -> str:
    s = cfg["servo_sts3215"]
    clearance = cfg["print"]["clearance"]
    m = s["measured"]
    sw, _, rise = m["rear_pad"]
    wh = s["connector_window"][1]
    near = s["mount_grid_axis_offset"]
    horn = near + s["mount_grid_top"][0]
    rear = near + s["mount_grid_bottom"][0]
    boss_d = s["rear_pin_d"]
    views = [
        ("thumb_servo", "A · Horn und Lochkreis"),
        ("servo_rear", "B · Absatz und Buchsen"),
        ("servo_profile", "C · Profil mit Anbauteilen"),
    ]
    photos = "".join(
        f'<figure><div class="lens"><img src="img/{file}.png" alt="{name}"></div><figcaption>{name}</figcaption></figure>'
        for file, name in views
    )
    rows = [
        (
            "Gehäusebreite",
            s["body"][1],
            "Freie Taschenbreite",
            s["body"][1] + 2 * clearance,
        ),
        (
            "Schraubflächen",
            m["mount_land_span"],
            "Innenabstand der Wangen",
            m["mount_land_span"] + 2 * clearance,
        ),
        (
            "Breite des Absatzes",
            sw,
            "Breite der hinteren Aussparung",
            sw + 2 * clearance,
        ),
        (
            "Über beide Aufbauten",
            m["max_housing_thickness"],
            "Abstand in den Aussparungen",
            m["max_housing_thickness"] + 2 * clearance,
        ),
        ("B · Achse bis fernes M2-Paar", horn, "Hornseite · Lochhöhe", horn),
        ("A · Achse bis fernes M2-Paar", rear, "Fensterseite · Lochhöhe", rear),
    ]
    table = "".join(
        f'<tr><td>{l}</td><td>{mm(v)}</td><td><input aria-label="Istmaß {l}" inputmode="decimal" placeholder="–"></td>'
        f'<td>{r}</td><td>{mm(w)}</td><td><input aria-label="Istmaß {r}" inputmode="decimal" placeholder="–"></td>'
        "<td><output>–</output></td></tr>"
        for l, v, r, w in rows
    )
    return f"""<section class="section-block" id="servo-check">
      <h2 class="section-title">Maßcheck · ST3215 und P04 / P05</h2>
      <p>Servo stromlos neben das Druckteil legen. In den Flächenansichten liegt die Achse unten, im Seitenprofil oben. Jede Ansicht lässt sich einzeln vergrößern.</p>
      <div class="servo-photos">{photos}</div>
      {servo_sheet(cfg, boss_d)}
      <p><strong>Profil prüfen.</strong> Zwischen den tieferen Flächen A und B liegen {mm(s["axis_case_height"])} mm. Der hintere Aufbau steht ab A um {mm(rise)} mm vor, der vordere ab B um {mm(m["front_pad_rise"])} mm. An den Schraubflächen wurden {mm(m["mount_land_span"])} mm gemessen. Das Modell verteilt die Stufe gleichmäßig auf beide Seiten. Die größte Gehäusedicke beträgt {mm(m["max_housing_thickness"])} mm.</p>
      <p><strong>Passprobe P16.</strong> Zuerst petg_15_servo_fit drucken. Die offene Aussparung zeigt zu den Buchsen. Den Ring mit der offenen Kante voran über das wellenferne Ende schieben. Alle vier M2-Löcher müssen ohne Aufbiegen fluchten. Die Kabelführung und das Gegenlager separat prüfen.</p>
      <p><strong>Passung P04/P05.</strong> Zwischen den Wangen sind im CAD {mm(m["mount_land_span"] + 2 * clearance)} mm frei. Bei zu engem Sitz den Servo nicht einpressen.</p>
      <p><strong>Bestätigtes Gesamtmaß.</strong> Zapfen bis Horn außen ohne Schraube gemessen {mm(m["pin_to_horn"])} mm. Aus Zapfen, Gehäuse und Horn ergeben sich {mm(s["rear_boss_h"] + s["axis_case_height"] + s["horn_projection"])} mm. Das CAD-Profil über beide Aufbauten ergibt {mm(s["axis_case_height"] + rise + m["front_pad_rise"])} mm. Die Verteilung der Abweichungen ist offen.</p>
      <p><strong>Lochbild prüfen.</strong> Bei gleich großen Löchern von gleicher Kante zu gleicher Kante messen. Das erste Paar liegt auf beiden Seiten {mm(near)} mm von der Wellenachse entfernt. P04 und P05 greifen nur am jeweils weiter entfernten Paar. Die beiden Höhen unterscheiden sich um <strong>{mm(rear - horn)} mm</strong>.</p>
      <div class="fit-scroll"><table><caption>Passprobe · Istmaße in mm eintragen</caption>
        <thead><tr><th>Servo</th><th>Soll</th><th>Ist</th><th>Druckteil</th><th>Soll</th><th>Ist</th><th>Differenz</th></tr></thead>
        <tbody>{table}</tbody></table></div>
      <p class="diagram-note">Differenz = Druckteil minus Servo. Ein negativer Wert bei Breite oder Dicke zeigt eine Engstelle. Bei den Lochhöhen zählt der Versatz. Die Eingaben gelten nur für diese Ansicht und lassen sich mitdrucken.</p>
      <p><strong>Am Druckteil prüfen.</strong> Miss die engste Stelle zwischen den Wangen. Beide Aufbauten müssen in den inneren Aussparungen gleiten. Das offene Fenster liegt auf der Buchsenseite. Die Fensterhöhe ist das Maß des CAD-Schnitts. Bei offener Unterkante prüfst du die Oberkante bei {mm(s["connector_window_z"] + wh / 2)} mm über der Wellenachse. Der Stecker sitzt tiefer, seine Buchsenmitte liegt bei {mm(s["connector_socket_z"])} mm.</p>
      <div class="hold"><strong>Gegenlager noch nicht montieren.</strong> Zapfen Ø {mm(boss_d)} mm · MF106ZZ innen Ø {mm(cfg["idler_bearing"]["bore"])} mm. An P03 bis P05 erreicht der Zapfen den Innenring nicht. Am Fuß zuerst die Testgabel P17 prüfen. Abstand am Original messen und die Abstützung vor dem Fügen klären.</div>
    </section>"""


def link_step(num: str, part: str, joint: str, ids: str, target: str) -> dict:
    """P04 and P05 share one CAD template and assembly sequence."""
    return {
        "num": num,
        "chapter": "legs",
        "chapter_label": "1 · Beine · inkl. Kabelführung",
        "repeat": "JE BEIN · MENGEN PRO SEITE",
        "title": f"{part} · {joint} vorbereiten",
        "subtitle": f"Je Bein ein Satz. Lege {part} mit der Gabel nach oben und dem rechteckigen Fenster zu dir. Das große einzelne Loch liegt oben auf derselben Seite.",
        "parts": [
            (part, "1×", "Gabel mit Fenster"),
            ("servo", "1×", f"ID {ids}"),
            ("MF106ZZ", "1×", "Flanschlager · 6 × 10 × 3 mm"),
            ("5264", "1×", "3-polig · ca. 120 mm"),
            ("M2", "4×", "M2 × 8 · Passprobe"),
        ],
        "hardware": [
            "Pinzette oder Greifer für den Stecker",
            "Passender Schraubendreher",
        ],
        "gate": "Passprobe · Flanschseite, Steckerweg und Gewindetiefe sind offen. Die Bilder zeigen eine mögliche Lage. Bis zur Klärung nichts einpressen oder festziehen.",
        "panels": [
            (
                "detail_bearing",
                "Lagersitz finden",
                "Zapfen und Lagerbohrung vergleichen. Lasche mit einem Loch stützen. Lager lose mit dem Rand nach außen anlegen. Fluchtet der Zapfen? Hat der Rand Platz? Die vier Löcher gegenüber gehören zum Horn.",
            ),
            (
                "detail_plug",
                "Kabel am losen Servo ansetzen",
                f"ID {ids}. Gehäuse und Führung der Buchse vergleichen. Nur am Steckergehäuse schieben. Das andere Ende für {target} markieren."
                + (
                    " Die zweite Buchse für das Kabel vom Fuß frei halten."
                    if num == "07"
                    else ""
                ),
            ),
            (
                "detail_slide",
                "Stecker durchs Fenster führen",
                "Zuerst den freien Stecker von innen durch das Fenster probieren. Dann den Servo mit der Welle unten und dem Horn auf der abgewandten Seite hochschieben. Kabel lose nachführen.",
            ),
            (
                "detail_m2",
                "Fensterseite prüfen",
                "Die Löcher über dem Fenster müssen zum Gewindepaar weiter weg von der Welle passen. Der Absatz sitzt im Ausschnitt, die Buchsen darunter. Das ausgeblendete Kabel von Schraubenkopf und Gehäusespalt fernhalten.",
            ),
            (
                "detail_m2_back",
                "Umdrehen und Rückseite prüfen",
                "Auf der Hornseite liegt das Schraubenpaar näher an der Welle. Beide Gewinde müssen fluchten. Schraubenlänge und nutzbare Gewindetiefe vor dem Ansetzen vergleichen. Bei Widerstand stoppen. Keine Löcher aufweiten.",
            ),
            (
                f"step_{num}",
                "Kabel neben dem Lager führen",
                "Das freie Ende am Rand nach oben führen. Lager und Gelenkspalt bleiben frei. Hülse probeweise anhalten und den Zugang zu den Buchsen mit dem echten Stecker prüfen.",
            ),
        ],
        "actions": [
            "<strong>Vor dem Festziehen prüfen.</strong> Das Gehäuse sitzt gerade, alle vier Gewinde fluchten, der Stecker sitzt vollständig und das Kabel lässt sich ohne Zug verlegen.",
            "Erst nach bestätigter Passung die Schrauben von beiden Seiten locker ansetzen und abwechselnd anziehen. Die Wangen dürfen sich nicht verbiegen.",
        ],
        "warn": "Passt der Stecker nicht durch das Fenster oder blockiert die Hülse den Zugang, Montage stoppen. Weder am Kabel ziehen noch den Stecker abschneiden oder das Druckteil nacharbeiten.",
    }


EARS = CFG["ears"]
DISPLAY = CFG["display"]
BRIDGE_SPAN = mm(2 * EARS["bridge_leg_y"])

STEPS: list[dict] = [
    # ================= CHAPTER 0: BENCH PREP & HEAT-SET INSERTS =================
    {
        "num": "01",
        "chapter": "prep",
        "chapter_label": "0 · Werkbank-Vorbereitung",
        "title": "Servos IDs 1–10 vergeben & auf 2048 zentrieren",
        "subtitle": "Alle 10 ST3215-Servos erhalten vor dem Einbau ihre feste Bus-ID, Return Delay = 0 und die mechanische Mittelstellung 2048.",
        "svg": SERVO_ID_MAP_SVG,
        "gate": "Werkbank · Vor Portzugriff, EEPROM-Schreiben und Bewegung jeweils die Freigabe einholen. Die ID-Zuordnung lässt sich vorher stromlos vorbereiten.",
        "parts": [("servo", "10×", "ST3215 12 V")],
        "hardware": [
            "USB-TTL Bus-Adapter",
            "12 V Netzteil",
            "sts_bench.py + FD-Tool",
            "Etiketten 1–10",
        ],
        "actions": [
            "Immer nur <strong>ein einzelnes ST3215-Servo</strong> gleichzeitig an den Bus-Adapter stecken.",
            "Mit <code>sts_bench.py --port &lt;PORT&gt; scan</code> die aktuelle ID feststellen. Nur bei genau einer Antwort fortfahren. Ziel-ID aus der Grafik ablesen.",
            "Nur bei abweichender ID <code>setid &lt;ALT&gt; &lt;NEU&gt;</code> verwenden. Danach erneut scannen und die Ziel-ID bestätigen. Erst dann <code>delay0 &lt;ID&gt;</code> mit demselben Port verwenden. Beide Befehle ändern das Servo-EEPROM.",
            "Servo mit der bestätigten ID beschriften. Für die Zentrierung im FD-Tool den Positionsmodus und den Zielwert <strong>2048</strong> prüfen. Nur nach Bewegungsfreigabe unbelastet anfahren und Istwert ablesen. Ohne bestätigte Mitte kein Horn montieren. Das Bench-Skript hat keinen Zentrierbefehl.",
            f"Die 25T-Metallhörner (Ø{mm(CFG['servo_sts3215']['horn_diameter'])} mm) für Knie (4/9), Sprunggelenk (5/10), Hip-Pitch (3/8) und Hip-Roll (2/7) gerade (0°) aufstecken. <strong>Die Hip-Yaw-Hörner (ID 1 &amp; 6) noch NICHT montieren</strong> — sie werden erst in Schritt 13 von unten auf den Zapfen unterhalb von P01 gesetzt.",
        ],
        "warn": "Niemals zwei unkonfigurierte Servos (Werks-ID 1) gleichzeitig am Bus konfigurieren!",
        "tip": "Vor dem nächsten Servo die Versorgung trennen. Die Etiketten müssen auch nach dem Einsetzen noch lesbar sein.",
    },
    {
        "num": "02",
        "chapter": "prep",
        "chapter_label": "0 · Werkbank & Gewindeeinsätze",
        "title": "12× M3 Heat-Set Inserts in Becken P01 einpressen",
        "subtitle": "Alle 12 Ø4.2 mm Gewindebohrungen im PETG-Becken werden im offenen Zustand senkrecht und bündig mit Messing-Inserts bestückt.",
        "img": "img/step_02.png",
        "parts": [("P01", "1×", "Pelvis Base (PETG)")],
        "hardware": ["12× M3 Insert (Ø4.2 mm)", "Lötkolben ~220 °C (PETG)"],
        "actions": [
            "<strong>4× Zentrale Carrier-Bosse (gold):</strong> Bei <code>(±28, ±30)</code> — tragen den Elektronik-Träger <code>P07</code>.",
            "<strong>4× Hohe Yaw-Cap-Säulen (blau):</strong> Oben auf den 4 hohen Säulen neben den Servo-Taschen — tragen die Druckkappen <code>P01c</code>.",
            "<strong>4× Äußere Schalen-Bosse (korall):</strong> Bei <code>(±48, ±66)</code> — tragen die 4 Montage-Laschen von <code>P08a</code> und <code>P08b</code>.",
            "Jedes Insert langsam, gerade und bündig mit der Stirnfläche einschmelzen.",
        ],
        "warn": "Einsatz abkühlen lassen. Bei schiefem Sitz oder überstehendem Material keine Baugruppe mit den Schrauben auf die Auflage zwingen.",
        "tip": "Nach dem Abkühlen eine M3-Schraube kurz von Hand durch jedes Insert drehen, um saubere Gewindegänge zu prüfen.",
    },
    {
        "num": "03",
        "chapter": "prep",
        "chapter_label": "0 · Werkbank & Gewindeeinsätze",
        "title": "Gewindeeinsätze für Träger, Brücke und Schwanz",
        "subtitle": "Drei Einzelteile, drei Einsetzrichtungen. Zuerst P07 und P07b aus PETG bearbeiten, zum Schluss P14 aus PLA.",
        "parts": [
            ("P07", "1×", "Elektronikträger"),
            ("P07b", "1×", "Ohrenbrücke"),
            ("P14", "1×", "Schwanz"),
        ],
        "hardware": ["7× M3-Gewindeeinsatz", "Einsetzspitze für M3"],
        "panels": [
            (
                "step_03",
                "P07 · von oben",
                "Vier Einsätze in die erhöhten Sockel setzen. Die benachbarten flachen Bohrungen bleiben als Werkzeugzugang frei.",
            ),
            (
                "detail_bridge_bottom",
                "P07b · von unten",
                f"Brücke wenden. Je einen Einsatz in die Stirnfläche der beiden Füße setzen. Abstand von Mitte zu Mitte {BRIDGE_SPAN} mm.",
            ),
            (
                "detail_tail_insert",
                "P14 · von der flachen Seite",
                "Spitze auf die für das PLA erprobte Temperatur abkühlen lassen. Den letzten Einsatz mittig und bündig einsetzen.",
            ),
        ],
        "actions": [
            "Nach dem Abkühlen alle sieben Einsätze auf geraden Sitz prüfen. Eine M3-Schraube muss sich von Hand ansetzen lassen.",
            "P07b probeweise auf die Randbohrungen von P07 stellen. Beide Füße müssen gleichzeitig flach aufliegen und die Gewinde mittig über den Löchern stehen.",
        ],
        "warn": "Bei Versatz die Druckversionen vergleichen. Die Brücke nicht mit den Schrauben in Position ziehen.",
    },
    # ================= CHAPTER 1: LEGS (2x L + R MIRRORED, UP TO P03) =================
    {
        "num": "04",
        "chapter": "legs",
        "chapter_label": "1 · Beine",
        "repeat": "JE BEIN · MENGEN PRO SEITE",
        "title": "Fuß P06 vorbereiten: Flanschlager & 3 mm EPDM-Sohle",
        "subtitle": "Jeder Fuß erhält das Gegenlager für die Doppelscherung und das EPDM-Schaumstoffpad für Teppich und Hartboden.",
        "img": "img/step_04.png",
        "tip": "Die 15°-Zehenfase zeigt nach vorn (+X) und verhindert das Hängenbleiben an Teppichkanten.",
        "parts": [
            ("P06", "1×", "Fußplatte"),
            ("MF106ZZ", "1×", "Flanschlager · 6 × 10 × 3 mm"),
        ],
        "hardware": ["1× EPDM-Pad · 3 mm"],
        "gate": "Vor dem Kleben beide Füße mit den Zehen nach vorn legen. Die beiden Druckvarianten unten vergleichen. Die rechte Seite ist noch nicht festgelegt.",
        "panels": [
            (
                "detail_same",
                "Variante A · gleiche Druckteile",
                "Blick von oben. Links im Bild ist Roboterlinks. Grün markiert die Lagerseite. Beide liegen rechts im Bild. Rechts liegt das Lager außen.",
            ),
            (
                "detail_mirror",
                "Variante B · rechts gespiegelt",
                "Beide Lagerseiten zeigen zur Mitte. P04, P05 und P06 je Seite als Satz zuordnen. Blau zeigt nach vorn, Grün auf die Lagerseite.",
            ),
            (
                "step_04",
                "Lagersitz am Fuß prüfen",
                "Das Lager vorerst beiseitelegen. Zuerst muss der Zapfen von oben durch die Führung gleiten. Das Lager erst danach von außen einsetzen.",
            ),
            (
                "detail_sole",
                "Fuß umdrehen",
                "Stützreste aus der Tasche entfernen. Das Pad zunächst mit Schutzfolie einlegen. Es darf nicht auf dem Rand liegen.",
            ),
        ],
        "actions": [
            "Vor dem Kleben die gewählte Seite mit Servo und Horn abgleichen. Die vier kleinen Bohrungen müssen zum Horn zeigen.",
            "Erst nach Freigabe der Druckvariante die Folie abziehen und das Pad von einer Kante zur anderen in die Tasche drücken. Bei 3 mm Padstärke und 2 mm Taschentiefe bleibt 1 mm Überstand.",
        ],
    },
    link_step("05", "P05", "Sprunggelenk", "5 links · 10 rechts", "Knie, ID 4 / 9"),
    {
        "num": "06",
        "chapter": "legs",
        "chapter_label": "1 · Beine",
        "repeat": "JE BEIN · MENGEN PRO SEITE",
        "title": "Fuß P06 an Unterschenkel P05 koppeln (Sprunggelenk)",
        "subtitle": "Doppelscherung: Das 25T-Horn überträgt das Drehmoment, die Abstützung am MF106ZZ ist noch offen.",
        "img": "img/step_06.png",
        "parts": [("P06", "1×", "Vorbereiteter Fuß")],
        "actions": [
            "Zuerst P17 ohne Lager prüfen. Den Zapfen von oben in die Nut schieben, die Hornseite flach anlegen. Die Gabel nicht spreizen. Erst bei fluchtenden Achsen das MF106ZZ von außen mit dem Flansch nach außen bis zur Schulter einschieben. Falls es klemmt, abbrechen.",
            "<strong>Ausrichtung prüfen:</strong> 15°-Zehenfase zeigt nach vorn (<code>+X</code>). 4-Loch-Lasche liegt am 25T-Horn an, Lager-Lasche auf dem hinteren Idler-Zapfen.",
            "Alle vier Bohrungen am Horn zur Deckung bringen. Die M3 × 8 nur anlegen. Bei Versatz den Fuß abnehmen und die Hornstellung prüfen.",
        ],
        "gate": "Passprobe P17/P06 · Außenhalt des Lagers und freie Bewegung prüfen. Ohne gesicherte Lagerung kein Lasttest.",
        "panels": [
            (
                "step_06",
                "Gelenk ausrichten",
                "Die Lasche mit vier kleinen Löchern gehört ans Horn. Die einzelne Lageröffnung auf der anderen Seite muss mit dem Gegenlagerzapfen fluchten. Die Gabel nicht aufbiegen.",
            ),
            (
                "detail_horn_06",
                "Vier Schrauben über Kreuz",
                "Alle vier M3 × 8 zunächst locker ansetzen. Erst nach Freigabe über Kreuz anziehen. Die Lasche muss flach aufliegen.",
            ),
        ],
        "extra": [("M3", "4×", "M3 × 8 · Horn")],
        "hardware": [],
    },
    link_step("07", "P04", "Knie", "4 links · 9 rechts", "Hüfte, ID 3 / 8"),
    {
        "num": "08",
        "gate": "Passprobe · Hülsen lose lassen. Den Zugang zur zweiten Kniebuchse mit beiden Hülsen prüfen.",
        "chapter": "legs",
        "chapter_label": "1 · Beine · inkl. Kabelführung",
        "repeat": "JE BEIN · MENGEN PRO SEITE",
        "title": "Bein-Cover P15 von oben aufschieben (vor Knie-Montage)",
        "subtitle": "Die geschlossenen Matte-PLA-Hülsen umschließen Box-Spine und 5264-Buskabel — sie müssen vor dem Verschrauben der Gelenke aufgeschoben werden.",
        "img": "img/step_08.png",
        "parts": [("P15", "2×", "Leg Cover Sleeve (Matte PLA)")],
        "hardware": ["Optional: schmaler Streifen Schaumband"],
        "warn": "Diesen Schritt nicht überspringen — nach dem Verschrauben des Knie- und Hüftgelenks lässt sich die geschlossene Hülse P15 nicht mehr aufschieben! Hinweis: P15 hat keine Rastnasen; falls die Hülse nach unten rutscht, innen mit einem kleinen Streifen doppelseitigem Klebeband fixieren.",
        "actions": [
            "Pro Bein zwei gleiche P15 bereitlegen. Zuerst eine über P05 vor Schritt 09, die zweite über P04 vor Schritt 11. Jeweils das freie Kabelende von unten durch die Hülse fädeln und oben festhalten.",
            "Hülse zunächst nur lose von oben über die Gabel führen. Mit einem losen Gegenstecker prüfen, ob die zweite Kniebuchse noch erreichbar ist.",
            "Bei blockierter Buchse die Hülse wieder abnehmen. Anschlussreihenfolge klären, bevor du das Gelenk schließt. Erst bei freiem Zugang an P04 wiederholen.",
        ],
        "panels": [
            (
                "step_08",
                "P15 von oben aufschieben",
                "Die goldene Hülse kommt von oben. Das Kabel gehört in die Hülse, außerhalb des Gelenkspalts.",
            ),
            (
                "detail_loop",
                "Kabelbogen kontrollieren",
                "Die obere Hülse ist hier ausgeblendet. Prüfe die Lage am echten Bauteil. Beim Schieben darf sich der Bogen nicht straffziehen.",
            ),
        ],
    },
    {
        "num": "09",
        "gate": "Passprobe · Nur lose zusammenstecken. Solange Lagerseite und Kabelführung offen sind, keine Gelenkschrauben festziehen.",
        "chapter": "legs",
        "chapter_label": "1 · Beine · inkl. Kabelführung",
        "repeat": "JE BEIN · MENGEN PRO SEITE",
        "title": "Kniegelenk koppeln (P05 → P04) & Knie-Kabelschlaufe stecken",
        "subtitle": "Unter- und Oberschenkel werden verbunden und die beiden unteren Servos mit einer flexiblen Service-Schlaufe verdrahtet.",
        "img": "img/step_09.png",
        "parts": [("P05", "1×", "Unterschenkel + Cover + Fuß")],
        "actions": [
            "Die Gabel oben am Unterschenkel P05 über das Knie des Oberschenkels P04 setzen. Die Seite mit vier Löchern gehört ans Horn, die Lagerseite an den gegenüberliegenden Zapfen.",
            "<strong>Kabel-Verbindung:</strong> Das von unten kommende <code>5264</code>-Kabel (ID 5 / ID 10) mit einer sanften <strong>Biegeschlaufe</strong> (hellblau) an Port 2 des Knie-Servos (ID 4 / ID 9) anstecken.",
            "Das Knie stromlos und ohne Kraft nur im freien Bereich bewegen. Beobachte den Bogen beim Beugen und Strecken. Bei Zug, Reibung oder Kontakt zum Gelenk sofort anhalten.",
        ],
        "panels": [
            (
                "step_09",
                "Gelenk ausrichten",
                "Die Lasche mit vier kleinen Löchern gehört ans Horn. Die einzelne Lageröffnung auf der anderen Seite muss mit dem Gegenlagerzapfen fluchten. Die Gabel nicht aufbiegen.",
            ),
            (
                "detail_horn_09",
                "Vier Schrauben über Kreuz",
                "Alle vier M3 × 8 zunächst locker ansetzen. Erst nach Freigabe über Kreuz anziehen. Die Lasche muss flach aufliegen.",
            ),
            (
                "detail_loop",
                "Kniebuchse vor dem Schließen prüfen",
                "Obere Hülse zur Ansicht ausgeblendet. Das Kabel vom Fuß mit einem lockeren Bogen seitlich am Lager vorbeilegen. Vorab prüfen, ob der Stecker auch mit P15 erreichbar bleibt.",
            ),
        ],
        "extra": [("M3", "4×", "M3 × 8 · Horn")],
        "hardware": ["Kabel aus dem vorigen Bauabschnitt"],
    },
    {
        "num": "10",
        "chapter": "legs",
        "chapter_label": "1 · Beine",
        "repeat": "JE BEIN · MENGEN PRO SEITE",
        "subtitle": "P03 (Hip-Roll-zu-Pitch-Sattel) trägt das horizontale Hip-Pitch-Servo und das hintere Roll-Gegenlager.",
        "img": "img/step_10.png",
        "title": "P03 · Pitch-Servo und Lager zur Probe anlegen",
        "gate": "Montagestopp · Im aktuellen P03 fehlen die M2-Befestigungsbohrungen für den Pitch-Servo. Ab hier dienen die Folgeschritte der Planung. Erst mit freigegebener Befestigung weiterbauen.",
        "parts": [
            ("P03", "1×", "Hüftsattel"),
            ("servo", "1×", "ID 3 links · 8 rechts"),
            ("MF106ZZ", "1×", "Flanschlager · 6 × 10 × 3 mm"),
        ],
        "hardware": ["Befestigung offen"],
        "actions": [
            "Die hintere Lasche hat nur eine Öffnung. Lager lose anhalten. Die gezeigte Flanschseite ist eine Passprobe.",
            "Das Servo waagerecht unter den Sattel halten. Die lange Gehäuseseite weist nach hinten. Die vier Löcher an der vorderen Lasche sind für das Roll-Horn bestimmt.",
        ],
        "warn": "Servo wieder herausnehmen. Keine Löcher bohren und keine Schrauben in die geschlossenen Wangen drehen.",
    },
    {
        "num": "11",
        "chapter": "legs",
        "chapter_label": "1 · Beine · inkl. Kabelführung",
        "repeat": "JE BEIN · MENGEN PRO SEITE",
        "title": "Bein an Hüft-Pitch-Sattel P03 koppeln & Kabel stecken",
        "subtitle": "Das Bein wird an der Hüft-Pitch-Achse befestigt und direkt mit dem Hip-Pitch-Servo verdrahtet.",
        "img": "img/step_11.png",
        "parts": [("P03", "1×", "Hüft-Pitch-Einheit")],
        "actions": [
            "P03 von oben zwischen die beiden Laschen am Oberschenkel P04 setzen. Erst Lager und Zapfen ausrichten, dann die vier Bohrungen am Horn vergleichen. Nach Freigabe mit <code>4× M3 × 8</code> befestigen.",
            "<strong>Kabel-Verbindung:</strong> Das aus dem Oberschenkel kommende <code>5264</code>-Kabel (ID 4 / ID 9) mit Bewegungsschlaufe (<code>±60°</code> Pitch-Bereich) an das Hip-Pitch-Servo (ID 3 / ID 8) stecken.",
        ],
        "panels": [
            (
                "step_11",
                "Gelenk ausrichten",
                "Die Lasche mit vier kleinen Löchern gehört ans Horn. Die einzelne Lageröffnung auf der anderen Seite muss mit dem Gegenlagerzapfen fluchten. Die Gabel nicht aufbiegen.",
            ),
            (
                "detail_horn_11",
                "Vier Schrauben über Kreuz",
                "Alle vier M3 × 8 zunächst locker ansetzen. Erst nach Freigabe über Kreuz anziehen. Die Lasche muss flach aufliegen.",
            ),
        ],
        "extra": [("M3", "4×", "M3 × 8 · Horn")],
        "hardware": ["Kabel aus dem vorigen Bauabschnitt"],
    },
    {
        "num": "12",
        "chapter": "legs",
        "chapter_label": "1 · Beine · KABEL-CHECK",
        "repeat": "2× PRÜFEN · LINKS + RECHTS",
        "title": "Bein-Kabelbaum prüfen & freies Roll-Anschlusskabel stecken",
        "subtitle": "Bein-Baugruppe bis P03 ist komplett. P02 wird bewusst erst am Becken verschraubt, damit alle Yaw-Schrauben zugänglich bleiben.",
        "img": "img/step_12.png",
        "parts": [("P03", "1×", "Bein-Baugruppe L / R (bis P03)")],
        "actions": [
            "An Port 2 des Hip-Pitch-Servos (ID 3 / ID 8) ein <code>~80 mm</code> langes <code>5264</code>-Kabel anstecken und nach oben bereitlegen  — es verbindet sich in Schritt 16 mit dem Hip-Roll-Servo (ID 2 / ID 7).",
            "<strong>Bewegungstest:</strong> Sprunggelenk, Knie und Hip-Pitch von Hand durchbewegen. Die gesamte hellblaue Kabeltrasse muss an jeder Position frei und ohne Zug laufen.",
            "Beide fertigen Beine (bis <strong>P03</strong>) mit den Zehen nach vorn auslegen und die Fensterseite mit der gewählten Druckvariante aus Schritt 04 vergleichen.",
        ],
        "tip": "Warum endet das Bein-Kapitel bei P03? In P02 sitzen die 4 Yaw-Schrauben direkt über dem Roll-Servo — daher verschrauben wir das leere P02 zuerst am Becken (Schritt 15) und setzen das Roll-Servo danach ein (Schritt 16).",
        "route": True,
        "extra": [("5264", "1×", "Pitch → Roll · ca. 80 mm")],
        "hardware": ["Mini-Kabelbinder"],
    },
    # ================= CHAPTER 2: PELVIS & MARRIAGE =================
    {
        "num": "13",
        "chapter": "pelvis",
        "chapter_label": "2 · Becken & Beine",
        "title": "Beide Hip-Yaw-Servos (ID 1 & 6) in P01 einsetzen & Hörner aufstecken",
        "subtitle": "Die Hüft-Yaw-Servos sitzen mit der Welle nach unten im Becken. Das CAD zeigt das Horn bereits montiert. Die 25T-Hörner werden anschließend von unten auf den Vielzahn-Zapfen gesetzt.",
        "img": "img/step_13.png",
        "parts": [
            ("P01", "1×", "Pelvis Base (mit Inserts)"),
            ("servo", "2×", "ID 1 (L) & ID 6 (R)"),
        ],
        "actions": [
            "<strong>ST3215 ID 1</strong> (links, <code>+Y</code>) und <strong>ID 6</strong> (rechts, <code>-Y</code>) mit der <strong>Welle nach unten</strong> in die Taschen von <strong>P01_pelvis_base</strong> einsetzen (blaue Pfeile).",
            "Beide Servos <strong>von unten</strong> durch die Bodenplatte mit je <code>4× M2 × 8</code> verschrauben.",
            f"Erst danach die beiden 25T-Hörner (<code>Ø{mm(CFG['servo_sts3215']['horn_diameter'])} mm</code>) <strong>unterhalb der P01-Bodenplatte</strong> direkt auf den durch die <code>Ø13 mm</code> Bohrung ragenden Vielzahn-Zapfen (Position <code>2048</code>) aufsetzen und mit der Mittelschraube sichern.",
        ],
        "gate": "Stopp O52 · Nur am losen Aufbau prüfen, ob der Vielzahn durch P01 vollständig ins Horn greift. Die Passung ist noch offen.",
        "warn": "Das Horn darf weder auf der Bodenplatte schleifen noch nur mit der Spitze des Vielzahns greifen. Bei unklarer Überdeckung nicht verschrauben oder nachsenken.",
        "extra": [("M2", "8×", "M2 × 8 · je 4")],
        "hardware": ["2× 25T-Horn + Mittelschraube"],
    },
    {
        "num": "14",
        "chapter": "pelvis",
        "chapter_label": "2 · Becken & Beine",
        "title": "Druckkappen P01c auf die Yaw-Servos schrauben",
        "subtitle": "Die beiden Kappen verschrauben sich in die 4 blauen M3-Inserts aus Schritt 02 und leiten Landestöße auf Druck ins Becken.",
        "img": "img/step_14.png",
        "parts": [("P01c", "2×", "Yaw Servo Cap (L+R)")],
        "hardware": ["4× M3 × 12 SHCS"],
        "actions": [
            "Linke und rechte (gespiegelte) <strong>P01c_yaw_servo_cap</strong> (gold) oben auf die hohen Boss-Säulen über den Yaw-Servos legen (blaue Pfeile).",
            "Mit je <code>2× M3 × 12</code> in die M3-Inserts festschrauben, bis die Kappe satt auf der Servo-Oberseite aufliegt.",
        ],
        "tip": "Vor dem Festziehen mit einem losen Stecker prüfen, ob beide Buchsen trotz Kappe erreichbar bleiben.",
    },
    {
        "num": "15",
        "chapter": "pelvis",
        "chapter_label": "2 · Becken & Beine",
        "title": "Leere Hüft-Käfige P02 zuerst an die P01 Yaw-Hörner schrauben",
        "subtitle": "Solange noch kein Roll-Servo in P02 sitzt, sind alle 4 Yaw-Schrauben von unten frei mit dem Inbus erreichbar.",
        "img": "img/step_15.png",
        "parts": [("P02", "2×", "P02 (Hip-Yaw-zu-Roll-Käfig, leer)")],
        "hardware": ["8× M3 × 8 SHCS"],
        "actions": [
            "Linken (<code>+Y</code>) und rechten (<code>-Y</code>, gespiegelten) <strong>P02_hip_yaw_bracket</strong> (gold, noch <strong>ohne</strong> Roll-Servo) von unten auf die beiden Hip-Yaw-Hörner ausrichten (blaue Pfeile).",
            "Die offenen U-Käfige zeigen nach innen zur Robotermitte, die Vorderseiten nach <code>+X</code>.",
            "Jede Seite von unten mit <code>4× M3 × 8</code> über Kreuz am 25T-Yaw-Horn festschrauben.",
        ],
        "tip": "Durch diese Reihenfolge (erst P02 leer verschrauben, dann Roll-Servo einsetzen) bleibt jeder Schraubenkopf voll zugänglich.",
    },
    {
        "num": "16",
        "chapter": "pelvis",
        "chapter_label": "2 · Becken & Beine · inkl. Kabelführung",
        "title": "Roll-Servos in P02, Beine (P03) koppeln & Buskabel durch P01",
        "subtitle": "Jetzt ziehen die Roll-Servos ein, beide Beine werden gekoppelt und die Buskabel durch die seitlichen Schlitze in P01 nach oben geführt.",
        "img": "img/step_16.png",
        "parts": [
            ("servo", "2×", "ID 2 (L) & ID 7 (R) Roll"),
            ("P03", "2×", "Komplettes Bein L + R"),
        ],
        "actions": [
            "Je ein <code>~100 mm</code> <code>5264</code>-Kabel an Port 1 der Roll-Servos (<strong>ID 2</strong> links / <strong>ID 7</strong> rechts) stecken, dann beide Servos (gold) in die verschraubten <strong>P02</strong>-Käfige einschieben und mit je <code>4× M2 × 8</code> sichern.",
            "Beide Beine (<strong>P03</strong>-Sattel) von unten auf die Roll-Hörner und die hinteren <code>MF106ZZ</code>-Lager setzen (blaue Pfeile, Fußspitzen nach vorn) und mit je <code>4× M3 × 8</code> an den vorderen Roll-Laschen verschrauben.",
            "Das freie <code>~80 mm</code> Kabel von Hip-Pitch (ID 3/8) an Port 2 des Roll-Servos (ID 2/7) stecken (Spiel für <code>-25°/+35°</code> Roll lassen).",
            "Das freie Kabel jedes Roll-Servos durch den Schlitz derselben Seite in P01 nach oben führen. Links zur ID 1, rechts zur ID 6 legen. Beide Enden beschriften und bis zur Prüfung in Schritt 21 lose lassen.",
        ],
        "warn": "Am Schlitz in P01 genügend Spiel für die volle Yaw-Drehung (-20° bis +35°) lassen, damit kein Zug auf den 5264-Steckern entsteht!",
        "route": True,
        "panels": [
            (
                "step_16",
                "Beine dem Becken zuordnen",
                "Fußspitzen nach vorn. Links gehört der Roll-Servo 2 zum Yaw-Servo 1, rechts 7 zu 6.",
            ),
            (
                "detail_pass",
                "Durchführung von unten",
                "Ausschnitt am linken Yaw-Platz, übrige Komponenten ausgeblendet. Das freie Kabelende durch den rechteckigen Schlitz neben der Tasche führen. Genug Spiel zum Drehen lassen.",
            ),
        ],
        "extra": [
            ("M2", "8×", "M2 × 8 · je 4"),
            ("M3", "8×", "M3 × 8 · je 4"),
            ("5264", "2×", "Roll → Yaw · ca. 100 mm"),
        ],
        "hardware": ["2× Leitung zum Board · Belegung offen"],
    },
    # ================= CHAPTER 3: ELECTRONICS CORE =================
    {
        "num": "17",
        "chapter": "elec",
        "chapter_label": "3 · Elektronik-Kern",
        "title": "Elektronik-Träger P07 auf das Becken schrauben",
        "subtitle": "P07 verschraubt sich durch 4 Werkzeug-Zugangsbohrungen im Deck direkt in die 4 goldenen M3-Inserts von P01.",
        "panels": [
            (
                "step_17",
                "Träger aufsetzen",
                "Displayrahmen nach vorn. Die vier Füße auf die mittleren Aufnahmen stellen. Beide Busleitungen bleiben außerhalb der Füße.",
            ),
            (
                "detail_access",
                "Werkzeug senkrecht führen",
                "Die Pfeile markieren die Werkzeugöffnungen. Die Schrauben sitzen eine Ebene tiefer in den Füßen. Die erhöhten Sockel bleiben für das Mainboard frei.",
            ),
        ],
        "parts": [("P07", "1×", "Stack Carrier (mit 4 Inserts)")],
        "hardware": ["4× M3 × 12 SHCS", "Inbus 2.5 mm"],
        "actions": [
            "Je eine M3 × 12 in die vier Füße setzen. Den 2,5-mm-Inbus durch die Öffnungen im Deck führen und alle Schrauben zunächst lose ansetzen.",
            "Kontrollieren, dass kein Kabel unter einem Fuß liegt. Über Kreuz anziehen und prüfen, ob der Träger eben aufliegt.",
        ],
    },
    # ================= PART 1: PCBA ACCEPTANCE + HAND THT =================
    {
        "num": "1.1",
        "chapter": "pcba",
        "title": "PCBA auspacken und prüfen",
        "subtitle": "Akku, USB und DevKit bleiben getrennt. Das Bild zeigt die Oberseite vor der Handbestückung. H1 liegt oben links, H2 oben rechts.",
        "stage": "pcba",
        "parts": [("pcba", "1×", "Mainboard mit SMD-Bestückung")],
        "hardware": [
            "ESD-Matte",
            "Lupe",
            "Multimeter",
            "Kamera",
            "Bestückungsplan und BOM",
        ],
        "actions": [
            "Platine an den Kanten anfassen. Beide Seiten fotografieren und auf Transportschäden, lose Teile und freiliegendes Kupfer prüfen.",
            "Bestückung mit der bestellten Variante abgleichen. Besonders die Diodenrichtung, die Ausrichtung von U_IMU und die sichtbaren Pins von U_INA226 sowie U_TX_BUF und U_RX_BUF prüfen. DNP bedeutet bewusst unbestückt. Verdeckte Lötstellen lassen sich mit der Lupe nicht beurteilen.",
            "Alle neun THT-Plätze müssen frei sein. Gegen Licht prüfen, ob die Bohrungen offen sind. Die vier Befestigungslöcher H1 bis H4 bleiben leer.",
            "<strong>Messpunkte oben suchen.</strong> H1 bleibt links oben. PAD_SRV_IN liegt am unteren Rand zwischen den Buchsenreihen, nahe der linken Reihe. Von den beiden übereinanderliegenden Flächen ist die untere GND (Pad 2), die obere VBAT_SRV_IN (Pad 1).",
            "Am spannungsfreien Board das Multimeter auf Widerstand stellen. Eine Messspitze an PAD_SRV_IN.2 halten. Mit der anderen nacheinander PAD_SRV_IN.1, J_DEVKIT_A.30 (V5_SYS, linke Buchsenreihe, zweites Loch von unten) und J_DBG.3 (3V3_BRD, unterstes Loch der Debug-Leiste) berühren. Messwerte nach dem Einschwingen notieren.",
        ],
        "warn": "Bei Schäden, unklarer Bestückung oder dauerhaft nahezu null Ohm an einer Versorgung stoppen. Abweichungen vor dem Löten mit dem Lieferanten klären.",
        "tip": "KiCad zeigt die Einbaulage. Bei fehlenden 3D-Modellen, etwa für Spulen, bleibt im Bild eine Lücke. Maßgeblich ist die bestellte Stückliste.",
    },
    {
        "num": "1.2",
        "chapter": "pcba",
        "title": "Teile sortieren und die Lötstelle vorbereiten",
        "subtitle": "Neun Bauteile bereitlegen. In den folgenden Schritten steckst du sie von oben ein und lötest auf der Unterseite. Die Kabelpads bleiben frei.",
        "svg": SOLDER_SVG,
        "parts": THT_PARTS,
        "hardware": [
            "Lötstation mit Ablage",
            "Elektroniklot",
            "Flussmittel",
            "Entlötlitze",
            "Platinenhalter",
            "Schutzbrille",
            "Absaugung",
            "Seitenschneider",
        ],
        "actions": [
            "Teile mit der Liste abgleichen. Fehlende Teile vor dem Löten beschaffen. Die offenen Stiftleisten und die umschlossenen JST-Stecker haben unterschiedliche Raster.",
            "Schutzbrille aufsetzen, Absaugung an der Lötstelle einschalten und die Platine am Rand einspannen. Die SMD-Bauteile dürfen keinen Druck abbekommen.",
            "Temperatur nach den Empfehlungen für dein Lot einstellen. Spitze reinigen und mit wenig frischem Lot benetzen. Am besten zuerst an einer Restplatine üben.",
            "<strong>Erwärmen.</strong> Die flache Seite der Spitze gleichzeitig an Pin und Kupferring legen. Das Lot von der gegenüberliegenden Seite an die erwärmte Verbindung führen.",
            "<strong>Benetzen.</strong> Sobald das Lot rund um den Pin verläuft und zum Pad hin ausläuft, zuerst den Lötdraht und dann die Spitze wegnehmen. Bis zum Erstarren ruhig halten.",
            "<strong>Kontrollieren.</strong> Pin und Pad müssen verbunden und der Umriss des Pins erkennbar sein. Perlt das Lot ab, abkühlen lassen, Flussmittel auftragen und beide Flächen erneut gemeinsam erwärmen.",
        ],
        "warn": "Nie mit der Spitze auf das Pad drücken. Bei einer Brücke überschüssiges Lot mit Flussmittel und Entlötlitze aufnehmen. Litze und Spitze zusammen abheben, solange das Lot flüssig ist.",
    },
    {
        "num": "1.3",
        "chapter": "pcba",
        "title": "Stiftleisten für Ohren und Debug einlöten",
        "subtitle": "J_EAR_L sitzt links. Rechts liegt J_DBG über J_EAR_R. Alle drei Leisten haben je drei Stifte.",
        "stage": "J_EAR_L",
        "parts": [THT_PARTS[0]],
        "hardware": ["Platinenhalter", "Lötstation und Lot", "Fixierband"],
        "actions": [
            "Jeweils die kurzen Enden durch die Platine stecken. Die langen Kontaktstifte zeigen nach oben. Den schwarzen Kunststoffsteg flach auflegen und mit hitzefestem Band sichern.",
            "Platine über die seitliche Kante wenden. Je Leiste nur einen äußeren Pin anlöten. Von der Seite prüfen, ob die Stifte senkrecht stehen und der Steg plan aufliegt.",
            "Falls eine Leiste kippt, nur die erste Stelle erneut erwärmen und die Leiste mit einer Haltevorrichtung ausrichten. Erst nach dem Abkühlen die übrigen Pins löten.",
            "Neun einzelne Lötstellen zählen. Bei H1 oben links laufen die Reihen von oben nach unten ab Pin 1. An beiden Ohrleisten ist die Reihenfolge Signal, V_EAR, GND. An J_DBG gilt DBG_IO, GND, 3V3_BRD.",
        ],
        "warn": "Die drei Stecker sehen gleich aus. Kein Servokabel an J_DBG anschließen.",
    },
    {
        "num": "1.4",
        "chapter": "pcba",
        "title": "Doppelreihe J_EXT gerade einsetzen",
        "subtitle": "Die Erweiterungsleiste gehört oben links unter H1. Beide Reihen müssen vollständig im Lochbild sitzen.",
        "stage": "J_EXT",
        "parts": [THT_PARTS[1]],
        "hardware": ["Lötstation und Lot", "Lupe", "Fixierband"],
        "actions": [
            "Kurze Enden durchstecken. Von unten prüfen, ob in jeder der beiden Reihen acht Pins sichtbar sind. Den Kunststoffsteg plan fixieren.",
            "Eine Ecke anlöten, Sitz prüfen und erst dann die diagonal gegenüberliegende Ecke fixieren. Von beiden Schmalseiten kontrollieren, ob die Leiste aufrecht steht.",
            "Die restlichen Pins abwechselnd in beiden Reihen löten. Mit der Lupe auch den schmalen Spalt zwischen den Reihen auf Brücken prüfen.",
        ],
        "tip": "Alle 16 Pins einzeln prüfen. Die Paare 1/2, 3/4 und 5/6 teilen jeweils ein Netz. Durchgang innerhalb dieser Paare ist vorgesehen.",
    },
    {
        "num": "1.5",
        "chapter": "pcba",
        "title": "Beide JST-XH-Busstecker ausrichten",
        "subtitle": "J_BUS_L und J_BUS_R liegen unter den Ohrleisten. Die Gehäuse sind gegeneinander gedreht.",
        "stage": "J_BUS_L",
        "parts": [THT_PARTS[2]],
        "hardware": ["Lötstation und Lot", "Lupe", "Passender loser Gegenstecker"],
        "actions": [
            "Bei H1 oben links die Gehäusekontur mit dem Aufdruck vergleichen. Pin 1 liegt bei J_BUS_L unten und bei J_BUS_R oben. Die seitlichen Aussparungen mit der Abbildung abgleichen.",
            "Beide Gehäuse bündig einsetzen und je einen äußeren Pin anheften. Nach dem Abkühlen den losen Gegenstecker vorsichtig zur Probe einsetzen und wieder abziehen. Er muss ohne Verkanten passen.",
            "Jeweils die beiden übrigen Pins löten. Alle sechs Lötstellen prüfen, auch die mechanisch mitgelöteten Pins 3.",
        ],
        "warn": "Pin 1 führt DATA, Pin 2 ist GND, Pin 3 ist auf dieser Platine unbeschaltet. Die Servoversorgung ist separat vorgesehen. Keine Brücke zu Pin 3 setzen.",
    },
    {
        "num": "1.6",
        "chapter": "pcba",
        "title": "DevKit-Buchsen parallel einlöten",
        "subtitle": "J_DEVKIT_A liegt links, J_DEVKIT_B rechts. Die beiden Reihen haben 33,02 mm Abstand. Das DevKit dient hier nur als stromlose Lehre.",
        "stage": "J_DEVKIT_A",
        "parts": [THT_PARTS[3]],
        "hardware": ["ESP32-S31-DevKitC-3", "Lötstation und Lot", "Lupe"],
        "actions": [
            "An jeder Buchsenleiste 31 unbeschädigte Kontakte zählen. Bei längeren Leisten außerhalb des Boards kürzen, Schnittkante entgraten und Späne entfernen.",
            "Beide Leisten mit den Buchsen nach oben einsetzen. DevKit ohne USB ausrichten. Am Ende bei H1/H2 gehört 3V3 auf A.1 und GND auf B.1. Die Zuordnung mit der Beschriftung des Moduls abgleichen.",
            "Alle Stifte gleichzeitig ansetzen. Prüfen, dass an keinem Ende eine Buchse frei bleibt. Das Modul gerade eindrücken und den Sitz der Kunststoffleisten kontrollieren.",
            "Je Leiste zuerst einen Endpin, dann den gegenüberliegenden Endpin heften. Nach dem Abkühlen das DevKit gleichmäßig abziehen. Bei Spannung oder Schiefstand die Heftpunkte einzeln korrigieren.",
            "Die übrigen Pins in kurzen Abschnitten löten und zwischen den Reihen wechseln. Abkühlen lassen, beide Reihen mit der Lupe entlanggehen und alle 62 Lötstellen zählen.",
        ],
        "warn": "Keine Kraft anwenden und kein Lot in die Buchsen laufen lassen. Bei unklarer Pinzuordnung stoppen. Das DevKit bleibt bis Schritt 18 abgezogen.",
    },
    {
        "num": "1.7",
        "chapter": "pcba",
        "title": "Elko C_BULK polrichtig einsetzen",
        "subtitle": "Der hohe Elko kommt zuletzt. Bei H1 oben links sitzt er rechts unter H2. Der Minusstreifen zeigt zum oberen Loch.",
        "stage": "C_BULK",
        "parts": [THT_PARTS[4]],
        "hardware": ["Lötstation und Lot", "Schutzbrille", "Seitenschneider"],
        "actions": [
            "Auf dem Becher 470 µF und 25 V prüfen. Den mit Minuszeichen markierten Streifen suchen. Bei gekürzten Drähten ist die Beinlänge kein zuverlässiges Merkmal.",
            "Minus in das obere runde Pad 2 (GND) stecken. Plus gehört in das untere Pad 1 (VSERVO) neben dem Pluszeichen. Den Becher ohne Zug auf den Drähten aufsetzen.",
            "Einen Anschluss von unten heften. Platine zurückdrehen und Minusstreifen, Pluszeichen und Sitz nochmals prüfen. Erst dann den zweiten Anschluss löten.",
            "Beide Stellen abkühlen lassen. Drahtende festhalten und nur den Überstand oberhalb des Lötkegels abschneiden. Alle Abschnitte von der Platine entfernen.",
        ],
        "warn": "Bei widersprüchlicher Markierung nicht weiterlöten. Ein verpolter Elko kann beim Einschalten platzen. Die Farbe des 3D-Modells ist kein Polungsmerkmal.",
    },
    {
        "num": "1.8",
        "chapter": "pcba",
        "title": "Lötseite prüfen und Messwerte vergleichen",
        "subtitle": "Alle neun Teile sind montiert. Akku, USB, DevKit und Kabel bleiben für die Kontrolle getrennt.",
        "stage": "C_BULK",
        "parts": [("mainboard", "1×", "Handbestückte PCBA")],
        "hardware": ["Lupe", "Multimeter", "Messwerte aus 1.1", "Kamera"],
        "actions": [
            "Mit der Lupe jede markierte Stelle prüfen. Zähle 9 an den kleinen Stiftleisten, 16 an J_EXT, 6 an den Bussteckern, 62 an den Buchsen und 2 am Elko. Zusammen sind das 95 Lötstellen.",
            "Auf Brücken, lose Drahtreste, unbenetzte Kupferringe und bewegliche Pins achten. Eine matte Oberfläche allein ist kein Fehler. Auffällige Stellen nach Schritt 1.2 nacharbeiten und erneut prüfen.",
            "Messungen aus 1.1 wiederholen. Zusätzlich zwischen C_BULK.1 und C_BULK.2 auf einen Kurzschluss prüfen. Den Messwert abwarten, während der Elko über das Messgerät lädt.",
            "Beide Seiten fotografieren. Erst wenn die Polung stimmt, alle Stecker gerade sitzen und keine ungeklärten Messwerte bleiben, die Platine für Schritt 18 antistatisch lagern.",
        ],
        "warn": "Ein kurzer Durchgangston allein reicht für die Diagnose nicht aus. Bei dauerhaft nahezu null Ohm zwischen Versorgung und GND nicht einschalten. Schritt 21 zeigt den noch offenen Kabelweg.",
    },
    {
        "num": "18",
        "chapter": "elec",
        "chapter_label": "3 · Elektronik-Kern",
        "title": "Mainboard (60×90 mm) montieren & ESP32-S31 aufstecken",
        "subtitle": "Das Mainboard sitzt auf den 4 grünen M3-Inserts von P07.",
        "img": "img/step_18.png",
        "parts": [
            ("mainboard", "1×", "60×90 mm · Revision prüfen"),
            ("DevKit", "1×", "ESP32-S31-DevKitC-3 · Schema"),
        ],
        "hardware": ["4× M3 × 8 SHCS"],
        "actions": [
            "<code>60 × 90 mm</code> <strong>Mainboard</strong> (grün) auf das <code>50 × 80 mm</code> Raster von <strong>P07</strong> auflegen.",
            "<strong>Orientierung prüfen.</strong> Die Kante mit C_BULK und SW_USR liegt wie im Bild zur Heckklappe.",
            "Mit <code>4× M3 × 8</code> in die 4 M3-Inserts von <strong>P07</strong> handfest verschrauben.",
            "<strong>ESP32-S31-DevKitC-3</strong> exakt ausgerichtet und gerade in die beiden 31-Pin-Buchsenleisten (<code>J_DEVKIT_A / B</code>) eindrücken (wie in Schritt 1.6 mit 3V3 an A.1 und GND an B.1).",
        ],
        "warn": "Alle 62 Pins vor dem Eindrücken optisch prüfen! Verkehrt herum oder versetzt aufgesteckt wird das ESP32-S31-DevKit zerstört.",
    },
    {
        "num": "19",
        "chapter": "elec",
        "chapter_label": "3 · Elektronik-Kern · inkl. Kabelführung",
        "title": "Display am Frontrahmen ausrichten",
        "subtitle": f"2,0″ IPS-Display · Waveshare ST7789V · Platine {mm(DISPLAY['size'][0])} × {mm(DISPLAY['size'][1])} mm",
        "parts": [
            ("LCD", "1×", "Waveshare ST7789V"),
            ("P07", "1×", "Bereits montierter Träger"),
        ],
        "hardware": ["8-poliges PH2.0-Kabel", "4× M2,5 × 8 mit Muttern · Länge prüfen"],
        "panels": [
            (
                "detail_lcd_frame",
                "Lochbild am IPS-Display prüfen",
                f"Abstand der Lochmitten {mm(DISPLAY['mount_grid'][0])} × {mm(DISPLAY['mount_grid'][1])} mm. Platine quer anhalten. Alle vier Ecken müssen gleichzeitig fluchten.",
            ),
            (
                "step_19",
                "Kabel über die Oberkante führen",
                "Zuerst die Displayvariante prüfen. Die Einkaufsliste nennt GH1,25, der Entwurf PH2,0. Nur bei bestätigter Passung und Belegung den Stecker auf der Rückseite einsetzen. Den Kabelbogen über den Rahmen legen. Der Sichtausschnitt bleibt frei. Die Linie zeigt den Weg schematisch.",
            ),
        ],
        "actions": [
            "Pin 1 und Reihenfolge an beiden Enden vergleichen. An J_DISP laufen die Signale ab Pin 1 in der Reihenfolge VCC, GND, DIN, CLK, CS, DC, RST, BL.",
            "Displayfläche nach vorn halten. Schrauben und Muttern zuerst lose ansetzen. Prüfen, ob die Muttern vollständig greifen und kein Schraubenkopf auf das Glas drückt.",
            "Kabel bis J_DISP legen und die Brücke probeweise aufsetzen. Der Stecker muss frei bleiben. Erst nach dieser Kontrolle die Schrauben über Kreuz anziehen.",
        ],
        "warn": "Falls die Platine sich wölbt, ein Loch versetzt ist oder das Kabel unter der Brücke liegt, wieder lösen und die Passung klären.",
    },
    {
        "num": "20",
        "chapter": "elec",
        "chapter_label": "3 · Elektronik-Kern · Passprobe",
        "title": "Ohrenbrücke und Mikroservos anprobieren",
        "subtitle": "P07b überspannt das Mainboard. Vor dem Verschrauben die Füße, den Displaystecker und beide Servotaschen prüfen.",
        "parts": [
            ("P07b", "1×", "Brücke mit zwei Einsätzen"),
            ("DM-S0020", "2×", "Ohrservo · Schema"),
        ],
        "hardware": ["2× M3 × 10 für die Füße"],
        "gate": "O59 · Die Maße im CAD beruhen auf Fotos. Gehäuse, Befestigungslaschen und Hornaufnahme am Original prüfen. Bis zur Freigabe nur lose anhalten.",
        "panels": [
            (
                "detail_bridge",
                "Brücke lose auflegen",
                f"Fußabstand {BRIDGE_SPAN} mm. Die beiden M3-Schrauben gehen später von unten durch P07. Im Bild sind Platine und Kabel ausgeblendet.",
            ),
            (
                "detail_ear_pocket",
                "Befestigungslaschen vergleichen",
                f"Je zwei Bohrungen pro Tasche. Lochabstand {mm(EARS['servo_ear_pitch'])} mm, Bohrungsdurchmesser {mm(EARS['servo_screw_d'])} mm. Das sind keine M3-Aufnahmen.",
            ),
            (
                "step_20",
                "Freiraum kontrollieren",
                "Die Blöcke zeigen die Servogehäuse. Prüfe den Abstand zum aufgesteckten DevKit, zum J_DISP-Stecker und zur Leitung am äußeren Steg.",
            ),
        ],
        "actions": [
            "Nach Freigabe die beiden M3 × 10 von unten in die Füße eindrehen. Die Brücke darf weder wippen noch die Platine belasten.",
            "Leitungen nach Seite beschriften. Links zu J_EAR_L und rechts zu J_EAR_R führen. Vor dem Stecken die Reihenfolge Signal, V_EAR, GND ab Pin 1 mit dem Servo vergleichen.",
        ],
        "warn": "Die Befestigung der Servos und die Verbindung zum Ohr bleiben offen. J_DBG ist kein Servoanschluss.",
    },
    {
        "num": "21",
        "chapter": "elec",
        "chapter_label": "3 · Elektronik-Kern · VERKABELUNG",
        "title": "Busleitungen zuordnen und Kabelweg prüfen",
        "subtitle": "Drehe die Platine mit den Bauteilen zu dir und H1 nach links oben. Die Buchsen sind gegeneinander gedreht. Die Pfeile unter der Karte zeigen die Reihenfolge der Servo-IDs.",
        "svg": WIRING_SVG,
        "parts": [("mainboard", "1×", "Verkabelter Torso-Kern")],
        "hardware": [
            "XT60 Loop-Key 18 AWG",
            "Deans→XT60 Adapter (D16)",
            "BUS_L & BUS_R",
            "Mini-Kabelbinder",
        ],
        "gate": "Stopp · Der Versorgungs-Kabelbaum ist ungeprüft. Keine Leitungen anlöten, keinen Akku anschließen und keinen Loop-Key einsetzen.",
        "route": True,
        "actions": [
            "Beide Busleitungen beschriften und bis zum jeweiligen Anschluss legen. Links endet an J_BUS_L, rechts an J_BUS_R.",
            "Die abgerundeten Rechteckpads markieren Pin 1. Die Karte zeigt die Platine, nicht die Steckerseite des Kabels. Für den Übergang von XH auf 5264 fehlen die bestätigte Kontaktfolge und die Zuordnung der Versorgung. Keinen Stecker einsetzen.",
            "Die sechs Padgruppen in der Karte am Board suchen und frei lassen. Vor Freigabe werden ein Kabelplan für beide Enden, die Einspeisepunkte und eine stromlose Durchgangsprüfung jeder Ader benötigt.",
        ],
        "warn": "Der dreipolige Busanschluss liefert keine Servoversorgung. Erst nach Freigabe des Kabelbaums weiterarbeiten.",
    },
    {
        "num": "22",
        "chapter": "elec",
        "chapter_label": "3 · Elektronik-Kern · STOP & TEST",
        "img": "img/step_22.png",
        "title": "Prüfaufbau für den Gesamtroboter klären",
        "subtitle": "Das Bild zeigt den geplanten offenen Aufbau. P11b nimmt nur einen einzelnen Yaw-Servo auf.",
        "gate": "Test gesperrt · Eine bestätigte Halterung für den ganzen Roboter fehlt. P11b trägt ein einzelnes Bein. Nicht den kompletten Roboter daran hängen.",
        "parts": [
            ("P11a", "1×", "Tischklemme · Einzelbein"),
            ("P11b", "1×", "Yaw-Aufnahme · Einzelbein"),
        ],
        "hardware": ["Ganzkörperhalterung offen"],
        "actions": [
            "Vor einem Test müssen die Befestigung am Roboter, die Kippsicherheit und der freie Bewegungsraum beider Beine geklärt sein.",
            "Prüfplan nach Freigabe vorbereiten. Zuerst Logik, Display und IMU getrennt prüfen, danach die Busse getrennt nach Seite und ID kontrollieren.",
            "Sollzuordnung für die spätere Prüfung: BUS_L mit IDs 1–5, BUS_R mit IDs 6–10. Die Freigabe für Bewegungen ist ein eigener Schritt. Erst nach bestandenem Test die Schale schließen.",
        ],
        "warn": "Bis zur Freigabe von Halterung, Mechanik und Versorgung bleibt der Gesamtaufbau stromlos.",
    },
    # ================= CHAPTER 4: SHELL & FINALE =================
    {
        "num": "23",
        "chapter": "shell",
        "chapter_label": "4 · Bunny-Schale & Finale",
        "title": "Zweifarbige Bunny-Ohren (P10 + P10i) zusammensetzen",
        "subtitle": "Die pastellrosa Inlays werden bündig in die cremefarbenen Ohrenschalen eingesetzt.",
        "img": "img/step_23.png",
        "parts": [
            ("P10", "2×", "Outer Ear (Matte PLA)"),
            ("P10i", "2×", "Inner Ear Pink (Matte PLA)"),
        ],
        "hardware": ["Optional: 1 Tropfen CA-Kleber"],
        "actions": [
            "Pastellrosa <strong>P10i_ear_inner</strong> (korall) von vorn bündig in die Aussparung der cremefarbenen <strong>P10_ear</strong> Außenschale drücken (blaue Pfeile).",
            "Für das zweite Ohr spiegelbildlich wiederholen. Bei leichtem Spiel mit einem winzigen Punkt Sekundenkleber fixieren.",
        ],
    },
    {
        "num": "24",
        "chapter": "shell",
        "chapter_label": "4 · Bunny-Schale & Finale",
        "title": "Passive Pfoten-Arme P12 seitlich montieren",
        "subtitle": "Vorgeschlagene Reihenfolge für die Passprobe. Die Frontschale P08a bleibt lose, damit du die Mutter von innen erreichst. Zugang und Schraubenlänge am Original prüfen.",
        "img": "img/step_24.png",
        "parts": [("P08a", "1×", "Lose Frontschale"), ("P12", "2×", "Pfotenarm")],
        "hardware": ["2× M3 × 16 SHCS", "2× Nylon-Scheibe", "2× M3 Nyloc-Mutter"],
        "actions": [
            "Die Frontschale P08a mit der offenen Seite zu dir halten. Je einen Arm P12 außen an die seitliche Achsbohrung legen.",
            f"Von außen je eine M3 × 16 durch den Arm führen. Die Nylon-Scheibe zwischen Arm und Schale legen. Schraube durch die {mm(CFG['shell']['wall'])} mm starke Schalenwand schieben.",
            "M3-Nyloc-Mutter innen ansetzen. Prüfen, ob das Gewinde den Sicherungsring erreicht und der Arm frei schwingt. Bei zu kurzem Gewinde oder klemmendem Arm abbrechen.",
        ],
        "stack": True,
    },
    {
        "num": "25",
        "chapter": "shell",
        "chapter_label": "4 · Bunny-Schale & Finale",
        "title": "Zweiteilige Schale (P08a + P08b) verschrauben & Ohren aufsetzen",
        "subtitle": "Front- und Heckschale verschrauben sich an den 4 inneren Bodenlaschen direkt in die 4 Eck-Inserts von P01 (Darstellung ohne Beine).",
        "img": "img/step_25.png",
        "parts": [
            ("P08a", "1×", "Shell Front (Matte PLA)"),
            ("P08b", "1×", "Shell Rear (Matte PLA)"),
            ("P10", "2×", "Fertige Ohren"),
        ],
        "hardware": ["4× M3 × 8 SHCS", "Ohren-Montage (nach O59)"],
        "actions": [
            "Frontschale mit beiden Armen von vorn über den Displayrahmen führen. Displaykabel und Innenmuttern auf Freigang prüfen. Beide vorderen Laschen mit je einer M3 × 8 lose ansetzen.",
            "Heckschale von hinten anlegen. Die Fuge muss ohne Druck schließen. Leitungen an der Fuge kontrollieren, dann die hinteren Laschen mit je einer M3 × 8 ansetzen und alle vier Schrauben gleichmäßig anziehen.",
            "Beide Ohren (<strong>P10 + P10i</strong>) von oben durch die Schalen-Öffnungen über den zentrierten <code>DM-S0020</code>-Wellen ausrichten (grüne Pfeile, <code>12°</code> nach außen geneigt).",
        ],
        "warn": "WARN · O59 offen: P10_ear erhält die exakte Servohorn-Aufnahme erst nach Vermessung der DM-S0020 Hörner (O59).",
        "gate": "Stopp · Erst nach bestandenem Test aus Schritt 22 und bestätigter Ohrenaufnahme O59 schließen. Kopffreiheit und Kabel mit beiden losen Schalenhälften prüfen.",
    },
    {
        "num": "26",
        "chapter": "shell",
        "chapter_label": "4 · Bunny-Schale & Finale",
        "img": "img/step_26.png",
        "parts": [
            ("battery", "1×", "3S 2200 mAh LiPo + Deans→XT60"),
            ("P08c", "1×", "Rear Hatch (Matte PLA)"),
            ("P14", "1×", "Cotton-Tail (mit Insert)"),
        ],
        "hardware": [
            "1× M3 × 10 SHCS",
            "Klettband (Akku)",
            "XT60 Loop-Key (außen zugänglich)",
        ],
        "title": "Heckklappe und Kabelweg trocken prüfen",
        "subtitle": "Die Explosionsansicht zeigt die geplante Lage von Akku, Klappe und Schwanz. Die Kabelführung ist offen.",
        "gate": "Stopp · Der Akku bleibt getrennt und der Loop-Key bleibt abgezogen. Die Halterung für den Gesamtroboter und die Stromversorgung sind noch nicht freigegeben.",
        "actions": [
            "P14 außen an die Klappe halten. Die M3 × 10 von innen durch P08c im Einsatz von P14 ansetzen.",
            "Den vorgesehenen Akkuraum zunächst mit einem stromlosen Platzhalter prüfen. Klettband und Kabel dürfen nicht in die Trennfuge geraten.",
            "Klappe probeweise auflegen. Der spätere Loop-Key muss von außen erreichbar bleiben. Bei Druck auf Leitungen die Klappe wieder abnehmen.",
        ],
        "warn": "Keine Inbetriebnahme. Der endgültige Austritt des Kabelbaums ist noch zu bestätigen.",
        "tip": "Den Abschluss erst nach Klärung aller offenen Passungen und Prüfungen markieren.",
    },
]


def material_register() -> str:
    """Keep package counts and PCB designators separate from per-robot quantities."""
    hw = ROOT / "track-c-hw-fw"
    sections = []
    for path, title, columns in (
        (
            hw / "bom.csv",
            "Einkauf und Werkstatt",
            {
                "group": "Gruppe",
                "item": "Artikel",
                "description": "Lieferumfang / Variante",
                "qty": "Bestellmenge",
            },
        ),
        (
            hw / "mainboard/jlcpcb_bom.csv",
            "Mainboard · alle Bestückungspositionen",
            {
                "Designator": "Positionen",
                "Comment": "Bauteil",
                "MPN": "Typ",
                "JLCPCB Class": "Klasse",
                "Qty": "Anzahl",
            },
        ),
    ):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        header = "".join(f"<th>{label}</th>" for label in columns.values())
        body = "".join(
            "<tr>"
            + "".join(f"<td>{escape(row[key])}</td>" for key in columns)
            + "</tr>"
            for row in rows
        )
        sections.append(f"""<details><summary>{title} · {len(rows)} Positionen</summary>
          <div class="fit-scroll"><table><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></div></details>""")
    return "".join(sections)


def assembly_inventory() -> str:
    # Count each placement once. A leg card describes one side, pelvis cards both.
    screws: dict[str, list[tuple[str, int]]] = {}
    for step in STEPS:
        labels = [
            f"{qty} {label}"
            for _, qty, label in step.get("parts", []) + step.get("extra", [])
        ]
        for label in labels + step.get("hardware", []):
            match = re.match(r"(\d+)× (M\d(?:,\d)? × \d+)\b", label)
            if match:
                qty = int(match[1]) * (2 if step["chapter"] == "legs" else 1)
                screws.setdefault(match[2], []).append((step["num"], qty))

    def card(image: str, qty: str, name: str, note: str, steps: str) -> str:
        links = "".join(f'<a href="#step-{n}">{n}</a>' for n in steps.split())
        return f"""<div class="bom-card">
          <div class="bom-thumb"><img src="img/{image}.png" alt="{escape(name)} · {escape(note)}">
            <span class="bom-qty">{qty}</span></div>
          <div class="bom-info"><div class="bom-name">{escape(name)}</div>
          <div class="stock-note">{escape(note)}</div>
          <div class="stock-links">Schritt {links}</div></div></div>"""

    def group(key: str, title: str, items: list[str]) -> str:
        return f'<section class="stock-group" id="bom-{key}"><h3>{title}</h3><div class="bom-grid">{"".join(items)}</div></section>'

    modules = group(
        "modules",
        "Antriebe, Mainboard und Module",
        [
            card(
                "thumb_servo", "10×", "ST3215 · 12 V", "Fünf je Bein · IDs 1–10", "01"
            ),
            card(
                "thumb_DM-S0020",
                "2×",
                "DM-S0020",
                "Ein Ohrservo pro Seite · Schema · Aufnahme offen",
                "20",
            ),
            card(
                "tht_pcba",
                "1×",
                "Mainboard · PCBA",
                "SMD vorbestückt · nach dem Löten dieselbe Platine weiterverwenden",
                "1.1 1.8 18",
            ),
            card(
                "thumb_DevKit",
                "1×",
                "ESP32-S31-DevKitC-3",
                "Steckmodul · 2 × 31 Pins · Schema",
                "1.6 18",
            ),
            card(
                "thumb_LCD",
                "1×",
                "IPS-Display · 2,0″",
                "ST7789 · Variante und Stecker prüfen",
                "19",
            ),
            card(
                "thumb_battery",
                "1×",
                "LiPo · 3S · 2200 mAh",
                "Stecksystem offen · getrennt lassen",
                "26",
            ),
        ],
    )
    refs = {
        "J_EAR_L": ("J_EAR_L, J_EAR_R, J_DBG", "1.3"),
        "J_EXT": ("J_EXT", "1.4"),
        "J_BUS_L": ("J_BUS_L, J_BUS_R", "1.5"),
        "J_DEVKIT_A": ("J_DEVKIT_A, J_DEVKIT_B", "1.6"),
        "C_BULK": ("C_BULK · Polung prüfen", "1.7"),
    }
    tht = group(
        "tht",
        "THT · vor dem Löten mit der gelieferten Platine vergleichen",
        [
            card(f"thumb_{code}", qty, label, *refs[code])
            for code, qty, label in THT_PARTS
        ],
    )
    wiring = group(
        "wiring",
        "Kabel und Versorgung · schematisch, Belegung offen",
        [
            card(
                "thumb_5264",
                "4×",
                "5264 · ca. 120 mm",
                "Je Bein Fuß → Knie und Knie → Pitch",
                "05 07",
            ),
            card("thumb_5264", "2×", "5264 · ca. 80 mm", "Pitch → Roll", "12"),
            card("thumb_5264", "2×", "5264 · ca. 100 mm", "Roll → Yaw", "16"),
            card(
                "tht_J_BUS_L",
                "2×",
                "Bus zum Mainboard",
                "XH ↔ 5264 · Kontaktfolge und Einspeisung offen",
                "16 21",
            ),
            card(
                "thumb_display_lead",
                "1×",
                "Displayleitung",
                "J_DISP · 8-polig · Gegenstecker prüfen",
                "19",
            ),
            card(
                "thumb_power_lead",
                "offen",
                "Versorgungskabelbaum",
                "Leitung, Sicherung mit Halter, Adapter und Loop-Key · keine Verdrahtungsfreigabe",
                "21 26",
            ),
        ],
    )
    mechanics = group(
        "hardware",
        "Gelenke, Einsätze und Sohlen",
        [
            card(
                "detail_horn_06",
                "10×",
                "25T-Horn mit Mittelschraube",
                "Je ST3215 ein Satz · Lieferumfang prüfen",
                "01 13",
            ),
            card(
                "thumb_MF106ZZ",
                "8×",
                "MF106ZZ · 6 × 10 × 3 mm",
                "Vier je Bein · Axialen Sitz prüfen",
                "04 05 07 10",
            ),
            card(
                "detail_tail_insert",
                "19×",
                "M3-Gewindeeinsatz",
                "12 in P01, 4 in P07, 2 in P07b, 1 in P14",
                "02 03",
            ),
            card(
                "detail_sole", "2×", "EPDM-Sohle · 3 mm", "Ein Zuschnitt je Fuß", "04"
            ),
        ],
    )
    notes = {
        "M2 × 8": "Passprobe · ohne P03",
        "M3 × 8": "Hörner, Mainboard und Schale",
        "M3 × 10": "Ohrenbrücke und Heckklappe",
        "M3 × 12": "Servokappen und Elektronikträger",
        "M2,5 × 8": "Mit je einer Mutter · Länge offen",
        "M3 × 16": "Je eine Nylon-Scheibe und M3-Nyloc-Mutter",
    }
    screw_images = {
        "M2 × 8": "thumb_M2",
        "M2,5 × 8": "thumb_M25_8",
        "M3 × 8": "thumb_M3",
        "M3 × 10": "thumb_M3_10",
        "M3 × 12": "thumb_M3_12",
        "M3 × 16": "thumb_M3_16",
    }
    fasteners = group(
        "screws",
        "Schrauben · Bedarf laut Montageplanung",
        [
            card(
                screw_images[size],
                f"{sum(q for _, q in uses)}×",
                size,
                notes.get(size, "Länge prüfen"),
                " ".join(n for n, _ in uses),
            )
            for size, uses in sorted(screws.items())
        ],
    )
    bench = group(
        "bench",
        "Prüfvorrichtung · nur für ein einzelnes Bein",
        [
            card(
                "thumb_P11a",
                "1×",
                "P11a · Tischklemme",
                "Separates Druckteil für den Prüfstand",
                "22",
            ),
            card(
                "thumb_P11b",
                "1×",
                "P11b · Yaw-Aufnahme",
                "Keine Halterung für den ganzen Roboter",
                "22",
            ),
        ],
    )
    return f"""<section class="section-block" id="bom">
      <h2 class="section-title">Teileübersicht · ein Roboter</h2>
      <p>Die Mengen gelten für beide Seiten zusammen. Bilder zum Vergrößern antippen. Die Schrittnummer führt direkt zum Einbau.</p>
      <nav class="stock-links" aria-label="Teilegruppen">
       <a href="#bom-modules">Servos &amp; Elektronik</a><a href="#bom-tht">THT</a><a href="#bom-wiring">Kabel</a>
       <a href="#bom-hardware">Mechanik</a><a href="#bom-screws">Schrauben</a><a href="#bom-bench">Prüfstand</a>
       <a href="#bom-print">3D-Druck</a><a href="#bom-source">Stücklisten</a></nav>
      {modules}{tht}{wiring}
      <section id="bom-accessories">{mechanics}{fasteners}
      <p>Schraubenbilder zeigen die Bauform. Länge unter dem Kopf prüfen. Für P03 und die Ohren ist die Befestigung noch offen.</p>
      <p><strong>Verbrauchsmaterial</strong> · Elektroniklot, Flussmittel, Entlötlitze, Fixierband, Etiketten, Mini-Kabelbinder, Schrumpfschlauch und Klettband. Optional doppelseitiges Band für P15 und Sekundenkleber für die Ohren.</p>
      {bench}</section>
      <section id="bom-source" class="stock-group">
      <h3>Stücklisten zum Abgleichen</h3>
      <p>Die Einkaufsdatei zählt Packungen und Reserve. Die Platinenliste enthält auch die oben gezeigten THT-Teile und unbestückte Positionen (DNP). Mengen nicht addieren.</p>
      <p class="hold">Vor dem Bestellen abgleichen. Einkauf und Bauentwurf unterscheiden sich bei Platinenrevision, Displayanschluss, Akkusteckern, Display-Schrauben und Druckmaterial.</p>
      {material_register()}</section></section>"""


def render_bom_cards() -> str:
    cards = []
    for code, name, qty, mat, mass, plate in BOM_PARTS:
        mat_cls = "badge-petg" if "PETG" in mat else "badge-pla"
        cards.append(f"""
        <div class="bom-card">
          <div class="bom-thumb">
            <img src="img/thumb_{code}.png" alt="{code} {name}" />
            <span class="bom-qty">{qty}</span>
          </div>
          <div class="bom-info">
            <div class="bom-head">
              <span class="mono bom-id">{code}</span>
              <span class="mat-badge {mat_cls}">{mat}</span>
            </div>
            <div class="bom-name">{name}</div>
            <div class="bom-meta mono">{mass} · {plate}</div>
          </div>
        </div>""")
    return "\n".join(cards)


def step_status(s: dict) -> str:
    num = s["num"]
    if num in {"10", "13", "20", "21", "22", "25", "26"}:
        return "Stopp"
    if num in {"11", "12", "14", "15", "16", "24"}:
        return "Planung"
    return "Passprobe" if s.get("gate") else "Montage"


def render_step_card(s: dict) -> str:
    num = s["num"]
    chapter_label = s.get("chapter_label", "Teil 1 · PCBA-Annahme & THT-Handbestückung")
    repeat_html = (
        f'<span class="repeat-badge">⟲ {s["repeat"]}</span>' if s.get("repeat") else ""
    )

    parts_items = []
    for code, qty, label in s.get("parts", []) + s.get("extra", []):
        src = "img/tht_pcba.png" if code == "pcba" else f"img/thumb_{code}.png"
        display_code = {
            "servo": "ST3215",
            "J_EAR_L": "J_EAR_L / R + J_DBG",
            "J_BUS_L": "J_BUS_L / R",
            "J_DEVKIT_A": "J_DEVKIT_A / B",
        }.get(code, code)
        parts_items.append(f"""
          <div class="part-pill">
            <a class="lens" href="{src}"><img src="{src}" alt="{escape(label)}" /></a>
            <div class="part-pill-text">
              <span class="part-qty">{qty}</span>
              <span class="part-code mono">{display_code}</span>
              <span class="part-label">{label}</span>
            </div>
          </div>""")

    hw_chips = "".join(
        f'<span class="hw-chip mono">{h}</span>' for h in s.get("hardware", [])
    )

    media_html = ""
    if s.get("stage"):
        media_html = solder_view(s["stage"], num in ("1.1", "1.8"))
    elif s.get("svg"):
        media_html = f'<div class="step-visual svg-stage">{s["svg"]}</div>'
    elif s.get("img"):
        media_html = f'<div class="step-visual lens"><img src="{s["img"]}" alt="Schritt {num} · {escape(s["title"])}" /></div>'

    if s.get("panels"):
        panels = "".join(
            f'<figure><div class="lens"><img src="img/{img}.png" alt="{escape(title)}" /></div>'
            f"<figcaption><strong>{title}</strong><span>{body}</span></figcaption></figure>"
            for img, title, body in s["panels"]
        )
        media_html = f'<div class="guide">{panels}</div>'
    if s.get("route"):
        for bus, first in (("BUS_L", 1), ("BUS_R", 6)):
            chain = " → ".join(
                f"<b>{joint} · {first + i}</b>"
                for i, joint in enumerate(("Yaw", "Roll", "Pitch", "Knie", "Fuß"))
            )
            media_html += f'<div class="route"><b>{bus}</b> → {chain}</div>'
    if s.get("stack"):
        media_html += """<svg class="diagram-svg" viewBox="0 0 640 180" role="img" aria-label="Armachse von außen nach innen. Schraube, Arm, Scheibe, Schale, Mutter.">
        <rect width="640" height="180" rx="14" fill="#F7F6F2"/>
        <g text-anchor="middle" fill="#22182c" font-size="16" font-family="sans-serif">
        <text x="66" y="27">Außen</text><text x="572" y="27">Innen</text>
        <path d="M32 89H608" stroke="#0077e6" stroke-dasharray="6 4" stroke-width="2"/>
        <path d="M30 64H61V80H159V98H61V114H30Z" fill="#8999AA"/>
        <path d="M190 40H268V80H190Z M190 98H268V138H190Z" fill="#ffb703"/>
        <path d="M329 59H341V80H329Z M329 98H341V119H329Z" fill="#0077e6"/>
        <path d="M412 39H433V80H412Z M412 98H433V139H412Z" fill="#aba7b1"/>
        <path d="M515 60H556L571 73V80H515Z M515 98H571V105L556 118H515Z" fill="#39485b"/>
        <text x="92" y="162">M3 × 16</text><text x="229" y="162">P12</text><text x="335" y="162">Nylon</text>
        <text x="423" y="162">P08a</text><text x="545" y="162">Nyloc</text></g></svg>"""
    status = step_status(s)
    gate = f'<div class="hold">{s["gate"]}</div>' if s.get("gate") else ""
    if num in {"07", "09", "10"}:
        gate += '<div class="hold"><strong>Gegenlager nicht montieren.</strong> Axiale Abstützung des MF106ZZ offen. <a href="#servo-check">Zum Maßcheck</a></div>'
    if status == "Planung":
        gate += '<div class="hold">Nur zur Planung. Die zugehörige Baugruppe ist noch nicht freigegeben. <a href="#open-issues">Offene Punkte ansehen</a></div>'
    plan = (
        "<h3>Geplanter Ablauf nach Freigabe</h3>"
        if status == "Planung" or num in {"13", "20", "25"}
        else ""
    )
    if status in {"Stopp", "Planung"}:
        controls = (
            f'<a class="blocked" href="#open-issues">{status} · offene Punkte</a>'
        )
    else:
        labels = [("", "Geprüft" if status == "Passprobe" else "Erledigt")]
        if s["chapter"] == "legs":
            labels = [("-L", "Links"), ("-R", "Rechts")]
        controls = (
            '<div class="toggles">'
            + "".join(
                f'<label class="done-toggle"><input type="checkbox" class="step-check" data-step="{num}{suffix}" aria-label="Schritt {num} · {label}"><span class="done-box">{label}</span></label>'
                for suffix, label in labels
            )
            + "</div>"
        )
    actions_html = "\n".join(f"<li>{a}</li>" for a in s["actions"])

    callouts = []
    if s.get("warn"):
        callouts.append(
            f'<div class="callout callout-warn"><strong>⚠️ ACHTUNG</strong><span>{s["warn"]}</span></div>'
        )
    if s.get("tip"):
        callouts.append(
            f'<div class="callout callout-tip"><strong>💡 PRO-TIPP</strong><span>{s["tip"]}</span></div>'
        )

    check_link = (
        '<a href="#servo-check">↗ Maßzeichnung und Passprobe</a>'
        if num in {"01", "04", "05", "06", "07", "09", "10", "11", "13", "16"}
        else ""
    )
    return f"""
    <article class="step-card" id="step-{num}" data-step="{num}" data-chapter="{s["chapter"]}" data-status="{status}">
      <header class="step-header">
        <div class="step-num-wrap">
          <div class="step-number">{num}</div>
          <div>
            <div class="step-chapter mono">{chapter_label}</div>
            <h2 class="step-title">{s["title"]}</h2>
            <p class="step-sub">{s["subtitle"]}</p>
          </div>
        </div>
        <div class="step-header-right">
          {repeat_html}
          {controls}
        </div>
      </header>
      {gate}
      <div class="step-body">
        <aside class="parts-tray">
          <div class="tray-title mono">TEILE FÜR SCHRITT {num}</div>
          <div class="parts-grid">
            {"".join(parts_items)}
          </div>
          <div class="hw-list">
            {hw_chips}
          </div>
          {check_link}
          <div class="diagram-note zoom-help">Bild antippen zum Vergrößern · Blättern mit ← → · Esc zum Schließen</div>
        </aside>

        <div class="step-main">
          {media_html}
        </div>
      </div>

      <div class="step-instructions">
        {plan}
        <ol class="action-list">
          {actions_html}
        </ol>
        {"".join(callouts)}
      </div>
    </article>"""


def build_html() -> str:
    total = len(STEPS)
    chapters = [
        (
            "pcba",
            "Teil 1 · PCBA-Annahme & THT-Handbestückung",
            "PCBA unbestromt gegen die BOM prüfen und freigeben, dann alle THT-Teile von Hand löten",
        ),
        (
            "prep",
            "0 · Vorbereitung & Gewindeeinsätze",
            "Servos IDs 1–10 zentrieren + alle M3 Heat-Set Inserts sauber einpressen",
        ),
        (
            "legs",
            "Beine · Mengen je Seite",
            "Druckvariante prüfen, dann beide Beine bis P03 inkl. 5264-Kabel & Service-Loops",
        ),
        (
            "pelvis",
            "Becken und Beine verbinden",
            "Hip-Yaw-Servos, Druckkappen, leeres P02 zuerst verschrauben, dann Roll-Servos & Beine",
        ),
        (
            "elec",
            "3 · Elektronik-Kern & Verkabelung",
            "Stack Carrier, Mainboard, Display, Ohren-Servos, Kabelbaum & Open-Core-Test",
        ),
        (
            "shell",
            "4 · Bunny-Schale & Finale",
            "Zweifarbige Ohren, Zweiteilige Schale, Pfoten-Arme, 3S-LiPo & Watte-Schwanz",
        ),
    ]

    steps_sections = []
    menu = []
    for_check = sum(step_status(s) in {"Montage", "Passprobe"} for s in STEPS)
    for ch_id, ch_title, ch_desc in chapters:
        ch_steps = [s for s in STEPS if s["chapter"] == ch_id]
        options = "".join(
            f'<option value="step-{st["num"]}">{st["num"]} · {step_status(st)} · {escape(st["title"])}</option>'
            for st in ch_steps
        )
        menu.append(f'<optgroup label="{escape(ch_title)}">{options}</optgroup>')
        steps_html = "\n".join(render_step_card(s) for s in ch_steps)
        steps_sections.append(f"""
        <section class="chapter-section" id="ch-{ch_id}">
          <div class="chapter-banner">
            <div class="signal-dots">
              <span class="dot dot-yellow"></span>
              <span class="dot dot-green"></span>
              <span class="dot dot-blue"></span>
            </div>
            <div>
              <h2 class="chapter-heading">{ch_title}</h2>
              <p class="chapter-desc">{ch_desc}</p>
            </div>
            <span class="chapter-count mono">{len(ch_steps)} Schritte</span>
          </div>
          {steps_html}
        </section>""")

    return f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>B.U.N.N.Y. v1.3 · Bauanleitung · {total} Schritte inkl. PCBA · TRMK</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Fira+Code:wght@400;500;600;700&family=Inter:wght@400;500;600;700&family=Sora:wght@600;700;800&display=swap" rel="stylesheet" />
  <style>
    :root {{
      /* TRMK Alpine Signal Pop Palette */
      --trmk-bg: #F7F6F2;
      --trmk-surface: #FFFFFF;
      --trmk-ink: #22182C;
      --trmk-muted: #554A61;
      --trmk-border: rgba(34, 24, 44, 0.12);

      --trmk-yellow: #FFB703;
      --trmk-blue: #0077E6;
      --trmk-green: #00A859;
      --trmk-coral: #FF5D8F;
      --trmk-sky: #00A6FB;

      --trmk-gradient: linear-gradient(120deg, #FFB703 0%, #FF5D8F 52%, #00A6FB 100%);
      --trmk-gradient-soft: linear-gradient(120deg, rgba(255,183,3,0.14) 0%, rgba(255,93,143,0.12) 52%, rgba(0,166,251,0.14) 100%);

      --font-display: 'Sora', system-ui, -apple-system, sans-serif;
      --font-body: 'Inter', system-ui, -apple-system, sans-serif;
      --font-mono: 'Fira Code', ui-monospace, SFMono-Regular, monospace;

      --radius-card: 20px;
      --radius-pill: 999px;
      --shadow-card: 0 6px 24px rgba(34, 24, 44, 0.06);
    }}

    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}

    body {{
      margin: 0;
      background: var(--trmk-bg);
      color: var(--trmk-ink);
      font-family: var(--font-body);
      line-height: 1.58;
      -webkit-font-smoothing: antialiased;
    }}

    code, .mono {{ font-family: var(--font-mono); }}
    code {{
      background: rgba(34, 24, 44, 0.06);
      padding: 2px 6px;
      border-radius: 6px;
      font-size: 0.9em;
      font-weight: 500;
    }}

    .container {{
      max-width: 1180px;
      margin: 0 auto;
      padding: 0 24px;
    }}

    header.topbar {{
      position: sticky;
      top: 0;
      z-index: 50;
      backdrop-filter: blur(14px);
      background: rgba(247, 246, 242, 0.92);
      border-bottom: 1px solid var(--trmk-border);
    }}
    .topbar-inner {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      height: 66px;
      gap: 16px;
    }}
    .brand-lockup {{
      display: inline-flex;
      align-items: center;
      gap: 12px;
      text-decoration: none;
      color: var(--trmk-ink);
    }}
    .brand-lockup svg {{ height: 28px; width: auto; }}
    .pill-tag {{
      font-family: var(--font-mono);
      font-size: 11px;
      font-weight: 600;
      padding: 4px 10px;
      border-radius: var(--radius-pill);
      background: var(--trmk-gradient-soft);
      border: 1px solid var(--trmk-border);
    }}
    .nav-pills {{
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
    }}
    .nav-pills a {{
      font-size: 13px;
      font-weight: 600;
      color: var(--trmk-muted);
      text-decoration: none;
      padding: 6px 12px;
      border-radius: var(--radius-pill);
      transition: all 0.15s ease;
    }}
    .nav-pills a:hover {{
      background: rgba(34, 24, 44, 0.07);
      color: var(--trmk-ink);
    }}
    .top-actions {{
      display: flex;
      align-items: center;
      gap: 12px;
    }}
    .progress-pill {{
      font-family: var(--font-mono);
      font-size: 12px;
      font-weight: 600;
      padding: 6px 12px;
      border-radius: var(--radius-pill);
      background: var(--trmk-surface);
      border: 1.5px solid var(--trmk-border);
    }}
    .btn-print {{
      font-family: var(--font-display);
      font-size: 12.5px;
      font-weight: 700;
      background: var(--trmk-ink);
      color: #F7F6F2;
      border: none;
      padding: 8px 14px;
      border-radius: var(--radius-pill);
      cursor: pointer;
    }}
    .btn-print:hover {{ opacity: 0.9; }}
    .progress-track {{
      height: 3px;
      background: rgba(34, 24, 44, 0.08);
      width: 100%;
    }}
    .progress-bar {{
      height: 100%;
      width: 0%;
      background: var(--trmk-gradient);
      transition: width 0.25s ease;
    }}

    .hero {{
      padding: 48px 0 40px;
      border-bottom: 1px solid var(--trmk-border);
    }}
    .hero-grid {{
      display: grid;
      grid-template-columns: 1.05fr 0.95fr;
      gap: 36px;
      align-items: center;
    }}
    .hero-eyebrow {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-family: var(--font-mono);
      font-size: 12px;
      font-weight: 600;
      padding: 5px 12px;
      border-radius: var(--radius-pill);
      background: var(--trmk-surface);
      border: 1.5px solid var(--trmk-border);
      margin-bottom: 14px;
    }}
    h1 {{
      font-family: var(--font-display);
      font-weight: 800;
      font-size: clamp(2.1rem, 4.1vw, 3.2rem);
      line-height: 1.06;
      letter-spacing: -0.03em;
      margin: 0 0 14px;
    }}
    .gradient-text {{
      background: var(--trmk-gradient);
      -webkit-background-clip: text;
      background-clip: text;
      color: transparent;
    }}
    .hero-lead {{
      font-size: 1.05rem;
      color: var(--trmk-muted);
      margin: 0 0 22px;
      max-width: 54ch;
    }}
    .spec-strip {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 10px;
      margin-bottom: 22px;
    }}
    .spec-box {{
      background: var(--trmk-surface);
      border: 1.5px solid var(--trmk-border);
      border-radius: 14px;
      padding: 12px 14px;
    }}
    .spec-val {{
      font-family: var(--font-display);
      font-weight: 800;
      font-size: 1.15rem;
      color: var(--trmk-ink);
    }}
    .spec-lbl {{
      font-family: var(--font-mono);
      font-size: 10.5px;
      color: var(--trmk-muted);
      margin-top: 2px;
    }}
    .hero-card {{
      background: var(--trmk-surface);
      border: 2px solid var(--trmk-ink);
      border-radius: 24px;
      padding: 14px;
      box-shadow: 10px 10px 0 rgba(34, 24, 44, 0.08);
    }}
    .hero-card img {{
      width: 100%;
      height: auto;
      display: block;
      border-radius: 14px;
      background: var(--trmk-bg);
    }}

    .preflight-grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 20px;
      margin: 28px 0;
    }}
    .info-panel {{
      background: var(--trmk-surface);
      border: 1.5px solid var(--trmk-border);
      border-radius: var(--radius-card);
      padding: 20px 24px;
      box-shadow: var(--shadow-card);
    }}
    .panel-title {{
      font-family: var(--font-display);
      font-weight: 800;
      font-size: 1rem;
      margin: 0 0 12px;
      display: flex;
      align-items: center;
      gap: 8px;
    }}
    .legend-list {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
    }}
    .legend-item {{
      display: flex;
      align-items: center;
      gap: 10px;
      font-size: 12.8px;
      font-weight: 500;
    }}
    .swatch {{
      width: 18px;
      height: 18px;
      border-radius: 6px;
      border: 2px solid var(--trmk-ink);
      flex-shrink: 0;
    }}
    .tool-tags {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }}
    .tool-tag {{
      font-size: 12.5px;
      font-weight: 500;
      padding: 6px 11px;
      border-radius: 10px;
      background: var(--trmk-bg);
      border: 1px solid var(--trmk-border);
    }}

    .section-block {{ margin: 36px 0; }}
    .section-title {{
      font-family: var(--font-display);
      font-weight: 800;
      font-size: 1.45rem;
      letter-spacing: -0.02em;
      margin: 0 0 14px;
    }}
    .gauge-svg, .diagram-svg {{ width: 100%; height: auto; display: block; }}
    .bom-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
      gap: 14px;
    }}
    .bom-card {{
      background: var(--trmk-surface);
      border: 1.5px solid var(--trmk-border);
      border-radius: 16px;
      overflow: hidden;
      display: flex;
      flex-direction: column;
    }}
    .bom-thumb {{
      position: relative;
      background: var(--trmk-bg);
      padding: 8px;
      height: 112px;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .bom-thumb img {{ max-width: 100%; max-height: 100%; object-fit: contain; }}
    .bom-qty {{
      position: absolute;
      top: 8px;
      left: 8px;
      font-family: var(--font-display);
      font-weight: 800;
      font-size: 12px;
      background: var(--trmk-ink);
      color: #F7F6F2;
      padding: 2px 8px;
      border-radius: var(--radius-pill);
    }}
    .bom-info {{ padding: 10px 12px 12px; }}
    .bom-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      margin-bottom: 4px;
    }}
    .bom-id {{ font-weight: 700; font-size: 13px; }}
    .mat-badge {{
      font-family: var(--font-mono);
      font-size: 10px;
      font-weight: 600;
      padding: 2px 7px;
      border-radius: var(--radius-pill);
    }}
    .badge-petg {{ background: rgba(0, 119, 230, 0.12); color: #005BB5; }}
    .badge-pla {{ background: rgba(255, 183, 3, 0.22); color: #22182C; }}
    .bom-name {{ font-weight: 600; font-size: 13px; }}
    .bom-meta {{ font-size: 10.5px; color: var(--trmk-muted); margin-top: 2px; }}
    .bench-note {{
      margin-top: 14px;
      padding: 12px 16px;
      border-radius: 14px;
      background: var(--trmk-surface);
      border: 1.5px dashed var(--trmk-border);
      font-size: 0.9rem;
      color: var(--trmk-muted);
    }}

    .chapter-section {{ margin: 48px 0; }}
    .chapter-banner {{
      display: flex;
      align-items: center;
      gap: 18px;
      background: var(--trmk-ink);
      color: #F7F6F2;
      padding: 20px 26px;
      border-radius: var(--radius-card);
      margin-bottom: 24px;
    }}
    .signal-dots {{ display: flex; gap: 7px; }}
    .dot {{ width: 12px; height: 12px; border-radius: 50%; }}
    .dot-yellow {{ background: var(--trmk-yellow); }}
    .dot-green {{ background: var(--trmk-green); }}
    .dot-blue {{ background: var(--trmk-blue); }}
    .chapter-heading {{
      font-family: var(--font-display);
      font-weight: 800;
      font-size: 1.35rem;
      margin: 0;
      letter-spacing: -0.02em;
    }}
    .chapter-desc {{ margin: 2px 0 0; font-size: 0.92rem; color: rgba(247, 246, 242, 0.76); }}
    .chapter-count {{
      margin-left: auto;
      font-size: 12px;
      padding: 5px 12px;
      border-radius: var(--radius-pill);
      background: rgba(247, 246, 242, 0.12);
      white-space: nowrap;
    }}

    .step-card {{
      background: var(--trmk-surface);
      border: 2px solid var(--trmk-border);
      border-radius: 24px;
      padding: 24px 28px 28px;
      margin-bottom: 28px;
      box-shadow: var(--shadow-card);
      transition: border-color 0.2s ease;
    }}
    .step-card.is-done {{
      border-color: var(--trmk-green);
      box-shadow: 0 0 0 2px rgba(0, 168, 89, 0.16);
    }}
    .step-header {{
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 16px;
      padding-bottom: 18px;
      border-bottom: 1.5px solid var(--trmk-border);
    }}
    .step-num-wrap {{ display: flex; align-items: flex-start; gap: 18px; }}
    .step-number {{
      font-family: var(--font-display);
      font-weight: 800;
      font-size: 2.3rem;
      line-height: 1;
      min-width: 92px;
      height: 68px;
      display: flex;
      align-items: center;
      justify-content: center;
      background: var(--trmk-ink);
      color: var(--trmk-yellow);
      border-radius: 16px;
      flex-shrink: 0;
      letter-spacing: -0.03em;
    }}
    .step-chapter {{
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--trmk-blue);
      margin-bottom: 3px;
    }}
    .step-title {{
      font-family: var(--font-display);
      font-weight: 800;
      font-size: 1.32rem;
      line-height: 1.2;
      margin: 0 0 4px;
      letter-spacing: -0.02em;
    }}
    .step-sub {{ margin: 0; font-size: 0.93rem; color: var(--trmk-muted); }}
    .step-header-right {{
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      gap: 8px;
      flex-shrink: 0;
    }}
    .repeat-badge {{
      font-family: var(--font-display);
      font-weight: 800;
      font-size: 11.5px;
      padding: 6px 12px;
      border-radius: var(--radius-pill);
      background: var(--trmk-yellow);
      color: var(--trmk-ink);
      border: 2px solid var(--trmk-ink);
      white-space: nowrap;
    }}
    .done-toggle {{ cursor: pointer; user-select: none; }}
    .done-toggle input {{ display: none; }}
    .done-box {{
      display: inline-block;
      font-family: var(--font-mono);
      font-size: 12px;
      font-weight: 600;
      padding: 6px 12px;
      border-radius: var(--radius-pill);
      border: 1.5px solid var(--trmk-border);
      color: var(--trmk-muted);
      background: var(--trmk-bg);
      transition: all 0.15s ease;
    }}
    .done-toggle input:checked + .done-box {{
      background: var(--trmk-green);
      border-color: var(--trmk-green);
      color: #22182C;
    }}

    .step-body {{
      display: grid;
      grid-template-columns: 245px 1fr;
      gap: 20px;
      margin-top: 20px;
      align-items: stretch;
    }}
    .parts-tray {{
      background: var(--trmk-bg);
      border: 2px solid var(--trmk-ink);
      border-radius: 16px;
      padding: 14px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }}
    .tray-title {{
      font-size: 10.5px;
      font-weight: 700;
      letter-spacing: 0.08em;
      color: var(--trmk-ink);
      border-bottom: 1.5px solid rgba(34, 24, 44, 0.14);
      padding-bottom: 6px;
    }}
    .parts-grid {{ display: flex; flex-direction: column; gap: 10px; }}
    .part-pill {{
      background: var(--trmk-surface);
      border: 1.5px solid var(--trmk-border);
      border-radius: 12px;
      padding: 8px 10px;
      display: flex;
      align-items: center;
      gap: 10px;
    }}
    .part-pill img {{
      width: 58px;
      height: 46px;
      object-fit: contain;
      background: var(--trmk-bg);
      border-radius: 8px;
      flex-shrink: 0;
    }}
    .part-pill-text {{ display: flex; flex-direction: column; line-height: 1.25; }}
    .part-qty {{ font-family: var(--font-display); font-weight: 800; font-size: 14px; color: var(--trmk-blue); }}
    .part-code {{ font-size: 11.5px; font-weight: 700; color: var(--trmk-ink); }}
    .part-label {{ font-size: 11px; color: var(--trmk-muted); }}
    .hw-list {{
      margin-top: auto;
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      padding-top: 8px;
      border-top: 1px dashed rgba(34, 24, 44, 0.18);
    }}
    .hw-chip {{
      font-size: 10.5px;
      font-weight: 600;
      padding: 4px 8px;
      border-radius: 8px;
      background: var(--trmk-surface);
      border: 1px solid var(--trmk-border);
      color: var(--trmk-ink);
    }}

    .tht-pair {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; text-align: center; font-size: 13px; }}
    .tht-pair img, .tht-pair svg {{ display: block; width: 100%; aspect-ratio: 2 / 3; object-fit: contain; margin-top: 10px; }}
    .tht-pair small {{ grid-column: 1 / -1; font-size: 13px; }}
    [data-chapter="pcba"]:not([data-step="1.2"]) .part-pill {{ flex-direction: column; align-items: stretch; }}
    [data-chapter="pcba"]:not([data-step="1.2"]) .part-pill img {{ width: 100%; height: auto; max-height: 170px; }}
    @media (max-width: 520px) {{ .tht-pair {{ grid-template-columns: 1fr; }} }}
    .step-visual {{
      background: var(--trmk-bg);
      border: 1.5px solid var(--trmk-border);
      border-radius: 16px;
      overflow: hidden;
      display: flex;
      align-items: center;
      justify-content: center;
      min-height: 360px;
    }}
    .step-visual img {{ width: 100%; height: auto; display: block; }}
    .svg-stage {{ padding: 10px; }}

    .step-instructions {{
      margin-top: 20px;
      padding-top: 18px;
      border-top: 1.5px solid var(--trmk-border);
    }}
    .action-list {{
      margin: 0;
      padding-left: 22px;
      display: grid;
      gap: 8px;
      font-size: 0.96rem;
    }}
    .action-list li::marker {{
      font-family: var(--font-display);
      font-weight: 800;
      color: var(--trmk-blue);
    }}
    .callout {{
      margin-top: 14px;
      padding: 12px 16px;
      border-radius: 12px;
      display: flex;
      gap: 12px;
      align-items: baseline;
      font-size: 0.9rem;
    }}
    .callout strong {{
      font-family: var(--font-display);
      font-size: 11.5px;
      letter-spacing: 0.04em;
      white-space: nowrap;
    }}
    .callout-warn {{
      background: rgba(255, 93, 143, 0.12);
      border-left: 4px solid var(--trmk-coral);
      color: var(--trmk-ink);
    }}
    .callout-warn strong {{ color: var(--trmk-ink); }}
    .callout-tip {{
      background: rgba(0, 168, 89, 0.10);
      border-left: 4px solid var(--trmk-green);
      color: var(--trmk-ink);
    }}
    .callout-tip strong {{ color: var(--trmk-ink); }}

    footer.manual-footer {{
      margin: 56px 0 40px;
      padding: 28px;
      background: var(--trmk-ink);
      color: #F7F6F2;
      border-radius: 24px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 20px;
      flex-wrap: wrap;
    }}
    .footer-brand {{ display: flex; align-items: center; gap: 14px; }}
    .footer-brand svg {{ width: 44px; height: 44px; }}

    @media (max-width: 900px) {{
      .hero-grid, .preflight-grid, .step-body {{ grid-template-columns: 1fr; }}
      .spec-strip {{ grid-template-columns: repeat(2, 1fr); }}

    }}

    @page {{
      size: A4 portrait;
      margin: 12mm;
    }}

    @media print {{
      body {{ background: #FFFFFF; }}
      header.topbar, .done-toggle {{ display: none !important; }}
      .step-card {{
        break-inside: avoid;
        page-break-inside: avoid;
        box-shadow: none;
        border: 1.5px solid #22182C;
      }}
      .chapter-banner {{
        break-after: avoid;
        page-break-after: avoid;
      }}
      * {{
        -webkit-print-color-adjust: exact;
        print-color-adjust: exact;
      }}
    }}
    .hold {{ border: 2px solid #B2375B; border-left-width: 7px; color: #692039; background: #FFF3F5; padding: 14px 18px; border-radius: 12px; margin-top: 16px; font-size: .94rem; line-height: 1.55; }}
    .guide {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; counter-reset: panel; }}
    .guide figure {{ counter-increment: panel; margin: 0; border: 1px solid var(--trmk-border); border-radius: 16px; overflow: hidden; background: white; break-inside: avoid; }}
    .guide figcaption {{ padding: 14px; font-size: .92rem; line-height: 1.5; }}
    .guide strong {{ display: block; margin-bottom: 8px; font-family: var(--font-display); }}
    .guide strong::before {{ content: counter(panel); display: inline-grid; place-items: center; min-width: 26px; height: 26px; margin-right: 8px; border-radius: 8px; color: #ffcd45; background: #22182c; }}
    .guide img {{ display: block; width: 100%; aspect-ratio: 1.4; object-fit: contain; background: #f7f6f2; }}
    .guide figure:last-child:nth-child(odd) {{ grid-column: 1 / -1; }}
    .guide figure:last-child:nth-child(odd) img {{ max-height: 385px; }}
    .route {{ display: flex; flex-wrap: wrap; align-items: center; gap: 7px; margin: 10px 0; font-size: .88rem; }}
    .route b {{ background: #e6f4ff; border-radius: 7px; padding: 6px 9px; }}
    .route b:first-child {{ color: white; background: #22182c; }}
    .diagram-note {{ color: var(--trmk-muted); font-size: .84rem; line-height: 1.5; }}
    .parts-tray {{ align-self: start; }}
    .step-main {{ min-width: 0; }}
    .guide figure img {{ background: var(--trmk-bg); }}
    .step-card {{ scroll-margin-top: 100px; }}
    .part-pill a {{ display: block; flex-shrink: 0; border-radius: 8px; }}
    .part-pill img {{ width: 75px; height: 60px; }}
    .zoomable {{ cursor: zoom-in; }}
    .zoomable:focus-visible {{ outline: 3px solid #0077e6; outline-offset: -4px; }}
    .lens {{ overflow: hidden; display: block; }}
    @media (hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference) {{
      .lens img {{ transition: transform .18s ease-out; }}
      .lens img:hover {{ transform: scale(1.7); }}
    }}
    #viewer {{ padding: 0; border: 0; border-radius: 16px; background: #f7f6f2; color: #22182c; width: min(96vw, 1300px); max-width: 96vw; max-height: 96dvh; }}
    #viewer::backdrop {{ background: rgba(18,12,25,.82); }}
    #viewer nav {{ display:flex; gap:8px; padding: 10px; align-items:center; background:#22182c; color:white; }}
    #viewer button {{ border:0; border-radius:9px; color:#22182c; background:#fff; font:inherit; font-weight:bold; padding:10px 14px; min-height:44px; cursor:pointer; }}
    #viewer button:last-child {{ background:#ffbe28; margin-left:auto; }}
    #viewer section {{ height: 65dvh; overflow:auto; display:grid; }}
    #viewer section > * {{ width:100%; height:65dvh; object-fit:contain; cursor:zoom-in; }}
    #viewer section.large > * {{ width:200%; height:130dvh; cursor:zoom-out; }}
    #viewer p {{ margin:0; padding: 12px 18px; font-size:.95rem; line-height:1.45; }}
    @media(max-width:650px) {{
      .guide {{ grid-template-columns:1fr; }}
      .step-header,.step-num-wrap {{ flex-wrap:wrap; gap:10px; }}
      .step-card {{ padding:14px; }}
      .step-visual {{ min-height:0; }}
      .step-header-right {{ flex-wrap:wrap; }}
      .step-title, .step-sub, .part-pill-text {{ overflow-wrap:anywhere; }}
      .step-body {{ grid-template-columns:minmax(0,1fr); }}
      .parts-tray {{ width:100%; }}
      #viewer nav {{ gap:5px; font-size:.82rem; }}
      #viewer button {{ padding:8px 11px; }}
    }}
    @media print {{
      #viewer, .zoom-help {{ display:none !important; }}
      .step-card:has(.guide) {{ break-inside:auto; page-break-inside:auto; }}
      .step-card:has(.guide) .step-body {{ display:block; }}
      .step-card:has(.guide) .parts-grid {{ display:grid; grid-template-columns:repeat(3,1fr); }}
      .guide {{ display:grid; grid-template-columns:repeat(2,1fr); margin-top:10px; }}
      .guide img {{ max-height:45mm; }}
      .guide figcaption {{ padding:7px; font-size:9pt; }}
    }}
    #servo-check {{ scroll-margin-top:100px; }}
    #servo-check .diagram-svg {{ border:1px solid #cad6df; border-radius:14px; }}
    .servo-photos {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; margin:18px 0; }}
    .servo-photos figure {{ margin:0; text-align:center; font-weight:700; font-size:.9rem; }}
    .servo-photos img {{ width:100%; display:block; }}
    .fit-scroll {{ overflow-x:auto; }}
    #servo-check table {{ width:100%; border-collapse:collapse; font-size:.94rem; }}
    #servo-check caption {{ text-align:left; font-weight:700; padding:10px 0; }}
    #servo-check :is(th,td) {{ text-align:left; padding:9px 14px; border-bottom:1px solid #ccd6e0; }}
    #servo-check th {{ color:white; background:#22182c; }}
    #servo-check input {{ width:5.2em; border:1px solid #aebdcb; padding:6px; border-radius:6px; font:inherit; }}
    #servo-check output {{ white-space:nowrap; font-weight:bold; }}
    #servo-check td:nth-child(2), #servo-check td:nth-child(5) {{ font-family:var(--font-mono); color:#005BAA; font-weight:bold; }}
    #servo-check tr:nth-child(even) {{ background:#edf3f7; }}
    @media print {{
      #servo-check {{ break-before:page; break-after:page; font-size:9pt; }}
      #servo-check .servo-photos img {{ height:28mm; object-fit:contain; }}
      #servo-check :is(th,td) {{ padding:2px 6px; font-size:9pt; }}
      #servo-check .diagram-svg {{ max-height:84mm; }}
    }}

    #jump {{ width:min(35vw,380px); min-width:0; font:inherit; font-weight:600; padding:9px; border:1px solid #beb6c6; border-radius:10px; background:white; color:#22182c; }}
    .workshop,.chapter-section,.section-block {{ scroll-margin-top:85px; }}
    .workshop {{ padding:22px; background:#22182c; color:white; border-radius:20px; margin:22px 0; break-inside:avoid; }}
    .workshop-head,.toggles {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
    .workshop-head {{ justify-content:space-between; }}
    .workshop h2 {{ margin:0; font-size:1.35rem; }}
    #resume {{ padding:9px 16px; background:#ffbe28; color:#22182c; border-radius:12px; text-decoration:none; font-weight:700; }}
    .decisions {{ display:grid; grid-template-columns:repeat(3,1fr); gap:12px; }}
    .decisions > div {{ background:#382d42; border-radius:13px; padding:15px; }}
    .decisions strong {{ color:#ffce57; }}
    .decisions a {{ display:block; font-size:.9rem; margin-top:9px; color:white; text-underline-offset:3px; }}
    .blocked {{ color:#87203b; font-weight:700; font-size:.85rem; }}
    [data-status="Passprobe"] .hold {{ border-color:#c98000; background:#fff6d8; color:#5e4111; }}
    [data-status="Planung"] .hold {{ border-color:#766e85; background:#f4f1f8; color:#433850; }}
    .done-toggle input {{ display:block; position:absolute; opacity:0; width:1px; height:1px; }}
    .done-toggle input:focus-visible + span {{ outline:3px solid #0077e6; }}
    .done-box::before {{ content:'○ '; }}
    .done-toggle input:checked + .done-box::before {{ content:'✓ '; }}
    .repeat-badge {{ white-space:normal; }}
    @media(max-width:850px) {{
      .decisions {{ grid-template-columns:1fr; }}
      .brand-lockup .pill-tag,.btn-print {{ display:none; }}
      .topbar-inner {{ gap:8px; padding:0 10px; }}
      #jump {{ flex:1; font-size:14px; }}
      .brand-lockup svg {{ height:16px; }}
      .top-actions {{ flex-shrink:0; }}
      .progress-pill {{ font-size:11px; padding:6px; }}
      .step-header {{ flex-direction:column; }}
      .step-header-right {{ align-items:flex-start; }}
      .chapter-banner {{ flex-wrap:wrap; }}
    }}
    @media print {{ #resume, .blocked {{ display:none; }} .workshop a {{ text-decoration:none; }} }}
    @media print {{
      html {{ font-size:12px; }}
      .chapter-banner {{ display:none; }}
      .chapter-section,.section-block {{ margin:0; }}
      .step-card {{ break-before:page; padding:3mm; margin:0; }}
      .step-header {{ flex-direction:row; padding-bottom:2mm; margin-bottom:2mm; }}
      .step-card .step-body,.step-card:has(.guide) .step-body {{ display:grid; grid-template-columns:46mm minmax(0,1fr); gap:3mm; margin-top:3mm; }}
      .step-card:has(.guide) .parts-grid {{ display:flex; }}
      .parts-tray,.part-pill,.guide figcaption,.hold,.callout {{ padding:2mm; gap:1.5mm; }}
      .hold,.callout,.step-instructions {{ margin-top:2mm; }}
      .step-instructions {{ padding-top:2mm; }}
      .action-list,.guide,.parts-grid {{ gap:2mm; }}
      .step-visual {{ min-height:0; }}
      .step-visual img,.tht-pair img,.tht-pair svg {{ max-height:96mm; object-fit:contain; }}
      .part-pill img {{ width:11mm; height:11mm; }}
      .guide img,.guide figure:last-child:nth-child(odd) img {{ max-height:34mm; }}
      .guide figcaption {{ font-size:8.5pt; line-height:1.3; }}
      .guide strong {{ margin-bottom:1mm; }}
      .hero-grid,.preflight-grid {{ grid-template-columns:1fr 1fr; }}
      .bom-grid {{ gap:2mm; }}
      .bom-card {{ break-inside:avoid; }}
      .bom-thumb {{ height:17mm; }}
      .bom-grid {{ grid-template-columns:repeat(5,1fr); }}
      .bom-head {{ flex-wrap:wrap; }}
      .decisions {{ grid-template-columns:repeat(3,1fr); }}
      #servo-check {{ zoom:.88; }}
      .step-card:is([data-step="1.2"],:has(.guide figure:nth-child(6))) .step-body {{ display:block; }}
      .step-card:is([data-step="1.2"],:has(.guide figure:nth-child(6))) .parts-grid {{ display:grid; grid-template-columns:repeat(5,1fr); }}
      .step-card:is([data-step="1.2"],:has(.guide figure:nth-child(6))) .part-pill {{ flex-direction:column; text-align:center; }}
      .step-card:is([data-step="1.2"],:has(.guide figure:nth-child(6))) .parts-tray {{ gap:1mm; margin-bottom:2mm; }}
      .hw-list {{ padding-top:1mm; gap:1mm; }}
      .guide:has(figure:nth-child(6)) {{ grid-template-columns:repeat(3,1fr); }}
      .step-card:has(.guide figure:nth-child(6)) {{ zoom:.82; }}
      .step-card[data-step="1.2"] .diagram-svg {{ max-height:72mm; }}
      .preflight-grid {{ break-before:page; }}
      .step-card.is-done {{ border-color:#22182c; }}
      .hold + .hold {{ margin-top:1mm; }}
      .bom-info {{ padding:1.5mm; }}
    }}
    .stock-group {{ margin:22px 0; scroll-margin-top:90px; }}
    .stock-group h3 {{ margin:0 0 12px; }}
    .stock-note {{ font-size:13px; color:var(--trmk-muted); margin:5px 0; }}
    .stock-links {{ display:flex; flex-wrap:wrap; align-items:center; gap:5px; font-size:13px; }}
    .stock-links a {{ font-weight:700; color:#00549f; background:#e5f2ff; padding:5px 9px; border-radius:7px; text-decoration:none; }}
    .stock-links a:hover {{ text-decoration:underline; }}
    #bom .bom-info {{ display:flex; flex:1; flex-direction:column; }}
    #bom .stock-links {{ margin-top:auto; padding-top:6px; }}
    #bom-source summary {{ padding:14px; cursor:pointer; font-weight:700; }}
    #bom-source details {{ background:white; border:1px solid #ddd; border-radius:12px; margin:10px 0; }}
    #bom-source table {{ border-collapse:collapse; width:100%; min-width:630px; font-size:13px; }}
    #bom-source :is(td,th) {{ text-align:left; padding:7px 10px; border-top:1px solid #eee; }}
    #bom-source tr:nth-child(even) {{ background:#f4f7fb; }}
    @media print {{
      #bom,#bom-accessories,#gauge {{ break-before:page; }}
      #bom-source,#bom nav {{ display:none; }}
      #bom .bom-grid {{ grid-template-columns:repeat(4,1fr); }}
      #bom #bom-tht .bom-grid {{ grid-template-columns:repeat(5,1fr); }}
      #bom :is(#bom-modules,#bom-wiring,#bom-screws) .bom-grid {{ grid-template-columns:repeat(3,1fr); }}
      #bom .bom-thumb {{ height:15mm; padding:2px; }}
      #bom :is(.stock-note,.stock-links,.bom-name,.bom-qty) {{ font-size:8pt; line-height:1.2; }}
      #bom .stock-group {{ margin:3mm 0; }}
      #bom .stock-links a {{ padding:1px; }}
      #bom .stock-group h3 {{ margin:2mm 0; }}
    }}
  </style>
</head>
<body>

  <header class="topbar">
    <div class="container topbar-inner">
      <a class="brand-lockup" href="#top">
        {TRMK_WORDMARK_SVG}
        <span class="pill-tag">B.U.N.N.Y. · v1.3</span>
      </a>
      <select id="jump" aria-label="Schritt oder Übersicht öffnen">
        <option value="">Schritt auswählen …</option>
        <option value="open-issues">Offene Punkte</option>
        <option value="servo-check">Maßcheck</option>
        <option value="gauge">Schrauben und Einsätze</option>
        <option value="bom">Alle Teile</option>
        <option value="bom-tht">THT-Handbestückung</option>
        <option value="bom-wiring">Kabel und Versorgung</option>
        <option value="bom-print">Druckteile</option>
        <option value="bom-source">Einkaufs- und Platinenliste</option>
        {"".join(menu)}
      </select>
      <div class="top-actions">
        <span class="progress-pill" id="progressText">0 / {for_check} geprüft</span>
        <button class="btn-print" onclick="window.print()">PDF drucken</button>
      </div>
    </div>
    <div class="progress-track"><div class="progress-bar" id="progressBar"></div></div>
  </header>

  <main class="container" id="top">

    <section class="hero">
      <div class="hero-grid">
        <div>
          <div class="hero-eyebrow">
            <span class="dot dot-yellow"></span>
            <span>PROTOTYPE 1 · STEP-BY-STEP ASSEMBLY MANUAL</span>
          </div>
          <h1>B.U.N.N.Y. <span class="gradient-text">Bauanleitung</span></h1>
          <p class="hero-lead">
            Links und rechts gelten aus Sicht des Roboters. Bilder anklicken oder antippen, um Details zu sehen. Bei einer Passprobe die Teile nur lose anlegen. Ein Montagestopp gilt auch für alle davon abhängigen Schritte.
          </p>
          <div class="spec-strip">
            <div class="spec-box">
              <div class="spec-val">1634 g</div>
              <div class="spec-lbl">GESAMTMASSE</div>
            </div>
            <div class="spec-box">
              <div class="spec-val">373.5 mm</div>
              <div class="spec-lbl">KRONE (458 OHR)</div>
            </div>
            <div class="spec-box">
              <div class="spec-val">19× M3</div>
              <div class="spec-lbl">HEAT-SET INSERTS</div>
            </div>
            <div class="spec-box">
              <div class="spec-val">{total} Schritte</div>
              <div class="spec-lbl">BAUANLEITUNG</div>
            </div>
          </div>
        </div>
        <div class="hero-card">
          <img src="img/hero_bunny.png" alt="B.U.N.N.Y. Prototype 1 Fertiges Modell" />
        </div>
      </div>

      <p class="diagram-note">Der ST3215 folgt dem CAD-Modell. Kabel, Stecker, Schrauben und Lager sind schematisch dargestellt. Die Farben zeigen die Funktion. Für Abmessungen, Polung und Passung zählt das reale Teil. Bei offenen Punkten ist der weitere Ablauf nur zur Planung dargestellt.</p>
      <section id="open-issues" class="workshop">
        <div class="workshop-head"><h2>Vor dem Aufbau</h2><a id="resume" href="#step-1.1">Zur ersten Prüfung →</a></div>
        <p>Prototyp · {for_check} von {total} Karten lassen sich bearbeiten. Eine abgehakte Passprobe dokumentiert nur die Prüfung. Sie gibt keine Montage frei.</p>
        <div class="decisions">
         <div><strong>Passprobe · lose anlegen</strong>
           <a href="#servo-check">Zapfen und Lagerbohrung vergleichen</a>
           <a href="#step-04">04 · Rechte Druckvariante zuordnen</a>
           <a href="#step-05">05 / 07 · Steckerweg und M2-Sitz prüfen</a></div>
         <div><strong>Mechanik · vor Montage klären</strong>
           <a href="#step-10">10 · P03 ohne Pitch-Befestigung</a>
           <a href="#step-13">13 · Eingriff des Yaw-Horns</a>
           <a href="#step-20">20 / 25 · Ohrenaufnahme am Original</a></div>
         <div><strong>Stromlos lassen</strong>
           <a href="#step-21">21 · Versorgung und Zugentlastung</a>
           <a href="#step-22">22 · Halterung für den ganzen Roboter</a>
           <a href="#step-26">26 · Akku und Zugang zum Loop-Key</a></div>
        </div>
      </section>
      <div class="preflight-grid">
        <div class="info-panel">
          <h3 class="panel-title">🎨 Farblegende der 3D-Ansichten</h3>
          <div class="legend-list">
            <div class="legend-item"><span class="swatch" style="background:#FFB703"></span><span><strong>Marigold:</strong> Neues Teil / Carrier-Inserts</span></div>
            <div class="legend-item"><span class="swatch" style="background:#0077E6"></span><span><strong>Cobalt-Pfeil:</strong> Füge- &amp; Montagerichtung</span></div>
            <div class="legend-item"><span class="swatch" style="background:#00A6FB"></span><span><strong>Sky-Linie:</strong> 5264-Buskabel &amp; Routing</span></div>
            <div class="legend-item"><span class="swatch" style="background:#00A859"></span><span><strong>Emerald:</strong> Lager, Mainboard, P07-Inserts</span></div>
            <div class="legend-item"><span class="swatch" style="background:#FF5D8F"></span><span><strong>Coral:</strong> EPDM, PH2.0-Kabel, Tail/Eck-Inserts</span></div>
          </div>
        </div>
        <div class="info-panel">
          <h3 class="panel-title">🛠️ Werkzeug-Checkliste</h3>
          <div class="tool-tags">
            <span class="tool-tag">Messschieber</span>
            <span class="tool-tag">Inbus 2 mm für M2,5</span>
            <span class="tool-tag">Kreuzschlitz passend zur Hornschraube</span>
            <span class="tool-tag">Winkel für Gewindeeinsätze</span>
            <span class="tool-tag">Sekundenkleber und optional doppelseitiges Klebeband</span>
            <span class="tool-tag">Inbus 1.5 mm (M2)</span>
            <span class="tool-tag">Kugelkopf-Inbus 2.5 mm (M3)</span>
            <span class="tool-tag">Lötkolben + M3 Insert-Spitze</span>
            <span class="tool-tag">USB-TTL Servo-Adapter</span>
            <span class="tool-tag">12 V Labornetzteil (3 A)</span>
            <span class="tool-tag">Seitenschneider &amp; Pinzette</span>
            <span class="tool-tag">Klettband &amp; Mini-Kabelbinder</span>
            <span class="tool-tag">P11a/P11b nur für ein Bein</span>
          </div>
        </div>
      </div>
    </section>

    {servo_check(CFG)}

    {assembly_inventory()}

    <section class="section-block" id="gauge">
      <h2 class="section-title">Schrauben, Inserts &amp; Normteile auf einen Blick</h2>
      {SCREW_GAUGE_SVG}
    </section>

    <section class="section-block" id="bom-print">
      <h2 class="section-title">3D-Druckteile · {len(BOM_PARTS)} Typen</h2>
      <div class="bom-grid">
        {render_bom_cards()}
      </div>
    </section>

    {"".join(steps_sections)}

    <footer class="manual-footer">
      <div class="footer-brand">
        {TRMK_CHIP_SVG}
        <div>
          <div style="font-family:var(--font-display);font-weight:800;font-size:1.05rem;">B.U.N.N.Y. · Bipedal Unit with Native Neural Yield</div>
          <div class="mono" style="font-size:12px;color:rgba(247,246,242,0.72);">Single source of truth: config/bunny.json (v1.3) · Styled with TRMK Brand Kit</div>
        </div>
      </div>
      <div class="mono" style="font-size:12px;color:#FFB703;">PROTOTYP · PRÜFPUNKTE OFFEN</div>
    </footer>

  </main>

  <dialog id="viewer" aria-label="Bilddetails">
    <nav><button data-prev aria-label="Vorheriges Bild">←</button><output></output><button data-next aria-label="Nächstes Bild">→</button><button data-zoom>Zoom</button><button data-close>Schließen</button></nav>
    <section></section><p aria-live="polite"></p>
  </dialog>
  <script>
    (function() {{
      document.querySelectorAll('#servo-check tbody tr').forEach(row => {{
        const fields = [...row.querySelectorAll('input')];
        row.addEventListener('input', () => {{
          const values = fields.map(field => field.value.trim().replace(',', '.'));
          const complete = values.every(v => /^\\d+(?:\\.\\d+)?$/.test(v) && Number.isFinite(+v) && +v > 0);
          row.querySelector('output').textContent = complete ?
            (+values[1] - +values[0]).toLocaleString('de-DE', {{minimumFractionDigits:2,maximumFractionDigits:2}}) : '–';
        }});
      }});
      const viewer = document.getElementById('viewer');
      const stage = viewer.querySelector('section');
      const caption = viewer.querySelector('p');
      let gallery = [], index = 0;
      function display(i) {{
        index = (i + gallery.length) % gallery.length;
        const el = gallery[index];
        const src = el.cloneNode(true);
        src.removeAttribute('tabindex');
        src.removeAttribute('role');
        src.style.transformOrigin = '';
        stage.classList.remove('large');
        stage.replaceChildren(src);
        stage.scrollTo(0,0);
        const fig = el.closest('figure');
        caption.textContent = fig?.querySelector('strong') ? fig.querySelector('strong').textContent + ' · ' + fig.querySelector('span').textContent : el.alt || el.getAttribute('aria-label');
        viewer.querySelector('output').textContent = (index+1) + ' / ' + gallery.length;
      }}
      function magnify(event) {{
        const rect = stage.getBoundingClientRect();
        const x = event.clientX ? event.clientX - rect.left : rect.width/2;
        const y = event.clientY ? event.clientY - rect.top : rect.height/2;
        const large = stage.classList.toggle('large');
        stage.scrollTo(large ? 2*x-rect.width/2 : 0, large ? 2*y-rect.height/2 : 0);
      }}
      stage.addEventListener('click', magnify);
      viewer.querySelector('[data-zoom]').onclick = () => magnify({{}});
      viewer.querySelector('[data-close]').onclick = () => viewer.close();
      viewer.querySelector('[data-prev]').onclick = () => display(index-1);
      viewer.querySelector('[data-next]').onclick = () => display(index+1);
      viewer.addEventListener('keydown', e => {{
        if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {{
          e.preventDefault();
          display(index + (e.key === 'ArrowLeft' ? -1 : 1));
        }}
      }});
      viewer.addEventListener('click', e => {{ if (e.target === viewer) viewer.close(); }});
      document.querySelectorAll('.step-card, .hero-card, .bom-card, #gauge, #servo-check').forEach(card => {{
        const images = [...card.querySelectorAll('img, .step-main svg, .gauge-svg, #servo-check svg')];
        images.forEach((el,i) => {{
          const trigger = el.closest('a') || el;
          trigger.classList.add('zoomable');
          trigger.setAttribute('aria-haspopup','dialog');
          if (trigger === el) {{
            trigger.tabIndex = 0;
            trigger.setAttribute('role','button');
            trigger.setAttribute('aria-label', el.alt || el.getAttribute('aria-label') || 'Bild vergrößern');
            trigger.addEventListener('keydown', e => {{
              if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); trigger.dispatchEvent(new MouseEvent('click')); }}
            }});
          }}
          if (el.closest('.lens')) el.addEventListener('pointermove', e => {{
            const rect = el.parentElement.getBoundingClientRect();
            el.style.transformOrigin = ((e.clientX-rect.left)/rect.width*100) + '% ' + ((e.clientY-rect.top)/rect.height*100) + '%';
          }});
          trigger.addEventListener('click', e => {{
            if (e.metaKey || e.ctrlKey) return;
            e.preventDefault();
            gallery = images;
            display(i);
            viewer.showModal();
          }});
        }});
      }});
      const KEY = 'bunny_assembly_v13_tht_done';
      const jump = document.getElementById('jump');
      jump.onchange = () => {{
        if (jump.value) location.hash = jump.value;
        jump.selectedIndex = 0;
      }};
      const checks = Array.from(document.querySelectorAll('.step-check'));
      const bar = document.getElementById('progressBar');
      const txt = document.getElementById('progressText');

      function load() {{
        try {{
          const current = localStorage.getItem(KEY);
          if (current !== null) return new Set(JSON.parse(current));
          const old = JSON.parse(localStorage.getItem('bunny_assembly_v13_28_done') || '[]');
          return new Set(old.filter(id => id !== '1.2'));
        }}
        catch {{ return new Set(); }}
      }}
      function save(set) {{
        try {{ localStorage.setItem(KEY, JSON.stringify(Array.from(set))); }} catch {{}}
      }}
      const done = load();

      const cards = [...document.querySelectorAll('.step-card')].filter(card => card.querySelector('.step-check'));
      const resume = document.getElementById('resume');
      // Earlier versions stored one completed card for both legs.
      for (const card of cards) {{
        if (card.querySelectorAll('.step-check').length === 2 && done.delete(card.dataset.step)) {{
          for (const cb of card.querySelectorAll('.step-check')) done.add(cb.dataset.step);
        }}
      }}
      function sync() {{
        let count = 0, first;
        for (const card of cards) {{
          const fields = [...card.querySelectorAll('.step-check')];
          fields.forEach(cb => cb.checked = done.has(cb.dataset.step));
          const complete = fields.every(cb => cb.checked);
          card.classList.toggle('is-done',complete);
          if (complete) count++;
          else if (!first) first = card;
        }}
        resume.href = first ? '#' + first.id : '#open-issues';
        resume.textContent = first ? 'Weiter bei ' + first.dataset.step + ' →' : 'Prüfungen erfasst · Stopps beachten';
        bar.style.width = Math.round(count / cards.length * 100) + '%';
        txt.textContent = count + ' / ' + cards.length + ' geprüft';
      }}

      checks.forEach(cb => {{
        cb.addEventListener('change', () => {{
          if (cb.checked) done.add(cb.dataset.step);
          else done.delete(cb.dataset.step);
          save(done);
          sync();
        }});
      }});
      sync();
    }})();
  </script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check existing manual and images without writing",
    )
    parser.add_argument(
        "--out", type=Path, default=OUT_HTML, help="HTML path beside the img directory"
    )
    args = parser.parse_args()
    html = build_html()
    if args.check:
        ids = re.findall(r' id="([^"]+)"', html)
        if len(set(ids)) != len(ids):
            parser.error("Duplicate HTML IDs")
        for src in set(re.findall(r'src="(img/[^"]+)"', html)):
            if not (args.out.parent / src).is_file():
                parser.error(f"Missing asset: {src}")
        if not args.out.is_file() or args.out.read_text(encoding="utf-8") != html:
            parser.error(f"Missing or outdated manual: {args.out}")
        print(f"Checked {len(STEPS)} steps in {args.out}")
        return
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
