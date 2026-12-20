#!/usr/bin/env python3
"""Generate the HTML assembly manual (docs/assembly-manual/index.html) for B.U.N.N.Y.

Structure: Part 1 (PCBA acceptance + hand-soldered THT parts, steps 1.1-1.8)
followed by the 26 mechanical/electrical build steps (01-26).
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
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

WIRING_SVG = """<svg viewBox="0 0 920 390" class="diagram-svg" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="B.U.N.N.Y. Power and Bus Wiring Schematic">
  <rect width="920" height="390" rx="16" fill="#F7F6F2"/>
  <rect x="28" y="42" width="176" height="82" rx="14" fill="#FFB703" stroke="#22182C" stroke-width="2.5"/>
  <text x="116" y="70" text-anchor="middle" font-family="Sora,sans-serif" font-weight="800" font-size="13.5" fill="#22182C">3S LiPo 2200 mAh</text>
  <text x="116" y="90" text-anchor="middle" font-family="Fira Code,monospace" font-size="10.5" fill="#22182C">11.1–12.6 V · 35C</text>
  <text x="116" y="109" text-anchor="middle" font-family="Fira Code,monospace" font-size="9.5" fill="#22182C">Deans → XT60 (D16)</text>

  <line x1="204" y1="83" x2="244" y2="83" stroke="#FF5D8F" stroke-width="4.5"/>
  <rect x="244" y="54" width="136" height="58" rx="12" fill="#FF5D8F" stroke="#22182C" stroke-width="2.5"/>
  <text x="312" y="79" text-anchor="middle" font-family="Sora,sans-serif" font-weight="800" font-size="13" fill="#22182C">XT60 Loop-Key</text>
  <text x="312" y="98" text-anchor="middle" font-family="Fira Code,monospace" font-size="10.5" fill="#22182C">Hard E-Stop (-X)</text>

  <line x1="380" y1="83" x2="432" y2="83" stroke="#FF5D8F" stroke-width="4.5"/>
  <text x="406" y="72" text-anchor="middle" font-family="Fira Code,monospace" font-size="9.5" fill="#22182C">18 AWG</text>

  <rect x="432" y="28" width="236" height="334" rx="18" fill="#22182C"/>
  <rect x="444" y="40" width="212" height="310" rx="12" fill="#2E223B" stroke="rgba(247,246,242,0.18)" stroke-width="1.5"/>
  <text x="550" y="68" text-anchor="middle" font-family="Sora,sans-serif" font-weight="800" font-size="14" fill="#F7F6F2">60×90 mm Mainboard</text>
  <text x="550" y="88" text-anchor="middle" font-family="Fira Code,monospace" font-size="10.5" fill="#FFB703">ESP32-S31-DevKitC-3</text>

  <rect x="462" y="106" width="176" height="34" rx="8" fill="#00A859"/>
  <text x="550" y="128" text-anchor="middle" font-family="Fira Code,monospace" font-weight="600" font-size="11" fill="#22182C">IPD50P04 + INA226 (2 mΩ)</text>

  <rect x="462" y="152" width="176" height="34" rx="8" fill="#0077E6"/>
  <text x="550" y="174" text-anchor="middle" font-family="Fira Code,monospace" font-weight="600" font-size="11" fill="#FFFFFF">2× SN74LV4T125 · 1 Mbps</text>

  <rect x="462" y="198" width="176" height="34" rx="8" fill="#3C2F4D" stroke="#FFB703" stroke-width="1.5"/>
  <text x="550" y="220" text-anchor="middle" font-family="Fira Code,monospace" font-size="11" fill="#F7F6F2">LSM6DSV16X IMU (1 kHz)</text>

  <rect x="462" y="244" width="176" height="34" rx="8" fill="#3C2F4D" stroke="#00A859" stroke-width="1.5"/>
  <text x="550" y="266" text-anchor="middle" font-family="Fira Code,monospace" font-size="11" fill="#F7F6F2">TPS62933 (5V + 4.0V Ears)</text>

  <rect x="462" y="290" width="176" height="34" rx="8" fill="#3C2F4D" stroke="#FF5D8F" stroke-width="1.5"/>
  <text x="550" y="312" text-anchor="middle" font-family="Fira Code,monospace" font-size="11" fill="#F7F6F2">A.1 = 3V3 · B.1 = GND</text>

  <line x1="668" y1="78" x2="720" y2="78" stroke="#0077E6" stroke-width="4"/>
  <rect x="720" y="48" width="172" height="58" rx="12" fill="#FFFFFF" stroke="#0077E6" stroke-width="2.5"/>
  <text x="806" y="72" text-anchor="middle" font-family="Sora,sans-serif" font-weight="700" font-size="13" fill="#22182C">BUS_L · Linkes Bein</text>
  <text x="806" y="92" text-anchor="middle" font-family="Fira Code,monospace" font-size="11" fill="#0077E6">IDs 1 → 2 → 3 → 4 → 5</text>

  <line x1="668" y1="154" x2="720" y2="154" stroke="#00A859" stroke-width="4"/>
  <rect x="720" y="124" width="172" height="58" rx="12" fill="#FFFFFF" stroke="#00A859" stroke-width="2.5"/>
  <text x="806" y="148" text-anchor="middle" font-family="Sora,sans-serif" font-weight="700" font-size="13" fill="#22182C">BUS_R · Rechtes Bein</text>
  <text x="806" y="168" text-anchor="middle" font-family="Fira Code,monospace" font-size="11" fill="#007A40">IDs 6 → 7 → 8 → 9 → 10</text>

  <line x1="668" y1="230" x2="720" y2="230" stroke="#FFB703" stroke-width="4"/>
  <rect x="720" y="200" width="172" height="58" rx="12" fill="#FFFFFF" stroke="#FFB703" stroke-width="2.5"/>
  <text x="806" y="224" text-anchor="middle" font-family="Sora,sans-serif" font-weight="700" font-size="13" fill="#22182C">2.0" ST7789V LCD</text>
  <text x="806" y="244" text-anchor="middle" font-family="Fira Code,monospace" font-size="10.5" fill="#554A61">8-Pin PH2.0 · SPI2</text>

  <line x1="668" y1="306" x2="720" y2="306" stroke="#FF5D8F" stroke-width="4"/>
  <rect x="720" y="276" width="172" height="58" rx="12" fill="#FFFFFF" stroke="#FF5D8F" stroke-width="2.5"/>
  <text x="806" y="300" text-anchor="middle" font-family="Sora,sans-serif" font-weight="700" font-size="13" fill="#22182C">2× DM-S0020 Ohren</text>
  <text x="806" y="320" text-anchor="middle" font-family="Fira Code,monospace" font-size="10.5" fill="#22182C">J_EAR_L / J_EAR_R · 4.0V</text>

  <rect x="28" y="156" width="352" height="206" rx="14" fill="#FFFFFF" stroke="#22182C" stroke-width="2"/>
  <text x="48" y="186" font-family="Sora,sans-serif" font-weight="800" font-size="13" fill="#0077E6">KABEL-ZUGENTLASTUNG &amp; ROUTING</text>
  <text x="48" y="214" font-family="Inter,sans-serif" font-size="12.5" fill="#22182C">• BUS_L / BUS_R durch P01 cable_pass (y = ±60)</text>
  <text x="48" y="240" font-family="Inter,sans-serif" font-size="12.5" fill="#22182C">• 18 AWG Akku-Kabel unter P07 nach -X führen</text>
  <text x="48" y="266" font-family="Inter,sans-serif" font-size="12.5" fill="#22182C">• PH2.0 Display-Kabel über P07-Oberkante</text>
  <text x="48" y="292" font-family="Inter,sans-serif" font-size="12.5" fill="#22182C">• Ohren-Kabel an P07b-Außenstegen entlang</text>
  <text x="48" y="322" font-family="Fira Code,monospace" font-size="11" fill="#007A40">Kabelbinder bündig abschneiden (Schale P08)</text>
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
  <text x="20" y="26" font-family="Sora,sans-serif" font-weight="700" font-size="12" fill="#554A61">SCHRAUBEN-, INSERT- &amp; LAGER-ÜBERSICHT (SCHAFTLÄNGE OHNE KOPF)</text>
  <g transform="translate(24, 48)">
    <rect x="0" y="10" width="12" height="16" rx="2" fill="#22182C"/>
    <rect x="12" y="14" width="30" height="8" rx="1" fill="#554A61"/>
    <text x="0" y="54" font-family="Fira Code,monospace" font-weight="600" font-size="11.5" fill="#22182C">M2 × 8</text>
    <text x="0" y="70" font-family="Inter,sans-serif" font-size="10.5" fill="#554A61">40× Servo-Gehäuse</text>
  </g>
  <g transform="translate(150, 48)">
    <rect x="0" y="7" width="15" height="22" rx="2.5" fill="#22182C"/>
    <rect x="15" y="12" width="30" height="12" rx="1.5" fill="#0077E6"/>
    <text x="0" y="54" font-family="Fira Code,monospace" font-weight="600" font-size="11.5" fill="#22182C">M3 × 8</text>
    <text x="0" y="70" font-family="Inter,sans-serif" font-size="10.5" fill="#554A61">44× Hörner &amp; PCB</text>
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
    <text x="0" y="54" font-family="Fira Code,monospace" font-weight="600" font-size="11.5" fill="#22182C">MF105ZZ</text>
    <text x="0" y="70" font-family="Inter,sans-serif" font-size="10.5" fill="#554A61">8× Lager 5×10×4</text>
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
    ("P04", "Thigh Link (L+R)", "2×", "PETG 4w/15%", "37.4 g", "petg_15_support"),
    ("P05", "Shin Link (L+R)", "2×", "PETG 4w/15%", "37.4 g", "petg_15_support"),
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

STEPS = [
    # ================= CHAPTER 0: BENCH PREP & HEAT-SET INSERTS =================
    {
        "num": "01",
        "chapter": "prep",
        "chapter_label": "0 · Werkbank-Vorbereitung",
        "title": "Servos IDs 1–10 vergeben & auf 2048 zentrieren",
        "subtitle": "Alle 10 STS3215-Servos erhalten vor dem Einbau ihre feste Bus-ID, Return Delay = 0 und die mechanische Mittelstellung 2048.",
        "svg": SERVO_ID_MAP_SVG,
        "parts": [("servo", "10×", "STS3215 12 V")],
        "hardware": [
            "USB-TTL Bus-Adapter",
            "12 V Netzteil",
            "sts_bench.py + FD-Tool",
            "Etiketten 1–10",
        ],
        "actions": [
            "Immer nur <strong>ein einzelnes STS3215-Servo</strong> gleichzeitig an den Bus-Adapter stecken.",
            "Mit <code>sts_bench.py --port ... setid 1 &lt;NEU&gt;</code> die IDs <strong>1–5</strong> (Linkes Bein) und <strong>6–10</strong> (Rechtes Bein) vergeben, danach <code>sts_bench.py --port ... delay0 &lt;ID&gt;</code> ausführen.",
            "Jedes Servo direkt beschriften (<strong>1–10</strong>) und über das Feetech FD-Debug-Tool (oder ein kurzes Bench-Skript) exakt auf Position <strong>2048 (0°)</strong> fahren.",
            "Die 25T-Metallhörner (Ø19.2 mm) für Knie (4/9), Sprunggelenk (5/10), Hip-Pitch (3/8) und Hip-Roll (2/7) gerade (0°) aufstecken. <strong>Die Hip-Yaw-Hörner (ID 1 &amp; 6) noch NICHT montieren</strong> — sie werden erst in Schritt 13 von unten auf den Zapfen unterhalb von P01 gesetzt.",
        ],
        "warn": "Niemals zwei unkonfigurierte Servos (Werks-ID 1) gleichzeitig am Bus konfigurieren! Auch den Bench-Testständer P11a/P11b (Platte petg_25_bench) bereits für Schritt 22 bereitlegen.",
        "tip": "Jedes Servo auf der Werkbank kurz um ±100 Ticks testen, bevor es im Bein verschraubt wird.",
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
        "warn": "Überschüssiges PETG am Rand sofort mit einer flachen Metallklinge plan andrücken, damit P07, P01c und P08a/b spannungsfrei aufliegen!",
        "tip": "Nach dem Abkühlen eine M3-Schraube kurz von Hand durch jedes Insert drehen, um saubere Gewindegänge zu prüfen.",
    },
    {
        "num": "03",
        "chapter": "prep",
        "chapter_label": "0 · Werkbank & Gewindeeinsätze",
        "title": "7× M3 Heat-Set Inserts in P07 (4×), P07b (2×) & P14 (1×) einpressen",
        "subtitle": "Elektronik-Träger, Ohren-Brücke und Watte-Schwanz erhalten ihre Gewindeeinsätze bei materialgerechter Temperatur.",
        "img": "img/step_03.png",
        "parts": [
            ("P07", "1×", "Stack Carrier (PETG)"),
            ("P07b", "1×", "Ear Servo Bridge (PETG)"),
            ("P14", "1×", "Cotton-Tail (Matte PLA)"),
        ],
        "hardware": ["7× M3 Insert (Ø4.2 mm)", "PETG ~220 °C", "Matte PLA ~195 °C"],
        "actions": [
            "<strong>P07 Stack Carrier (4× grün, PETG ~220 °C):</strong> 4× M3 Inserts von oben in die 4 erhöhten Mainboard-Bosse (<code>50 × 80 mm</code> Raster) einschmelzen.",
            "<strong>P07b Ear Servo Bridge (2× PETG ~220 °C):</strong> 2× M3 Inserts von unten in die beiden Standfüße (<code>y = ±48.5 mm</code>) einschmelzen — hier greifen später die <code>M3 × 10</code> Schrauben von unterhalb des P07-Decks.",
            "<strong>Lötkolben auf ~195 °C abkühlen lassen</strong> (für Matte PLA).",
            "<strong>P14 Cotton-Tail (1× korall, Matte PLA ~195 °C):</strong> 1× M3 Insert senkrecht in die flache Rückseite des Watte-Schwanzes pressen.",
        ],
        "warn": "Bei Matte PLA (P14) unbedingt auf ~195 °C reduzieren! Zu hohe Temperatur verformt die dünne Kugeloberfläche.",
        "tip": "Damit sind alle 19 M3 Heat-Set Inserts im gesamten Roboter fertig eingesetzt.",
    },
    # ================= CHAPTER 1: LEGS (2x L + R MIRRORED, UP TO P03) =================
    {
        "num": "04",
        "chapter": "legs",
        "chapter_label": "1 · Beine",
        "repeat": "2× BAUEN · LINKS + RECHTS GESPIEGELT",
        "title": "Fuß P06 vorbereiten: Flanschlager & 3 mm EPDM-Sohle",
        "subtitle": "Jeder Fuß erhält das Gegenlager für die Doppelscherung und das EPDM-Schaumstoffpad für Teppich und Hartboden.",
        "img": "img/step_04.png",
        "parts": [("P06", "1×", "Foot Plate (L/R)")],
        "hardware": ["1× MF105ZZ (5×10×4 mm)", "1× EPDM-Pad 3 mm"],
        "actions": [
            "Stützstruktur aus der <code>2 mm</code> Sohlentasche von <strong>P06_foot</strong> vollständig entfernen.",
            "<code>1× MF105ZZ</code> Flanschlager (grün) von außen bündig in die <code>-Y</code> Idler-Lasche (<code>Ø10.1 mm</code> Sitz) drücken (Flansch außen).",
            "Schutzfolie vom rechteckigen <code>3 mm</code> EPDM-Pad (korall) abziehen und sauber in die <code>2 mm</code> Sohlentasche kleben (steht <code>1 mm</code> über).",
        ],
        "tip": "Die 15°-Zehenfase zeigt nach vorn (+X) und verhindert das Hängenbleiben an Teppichkanten.",
    },
    {
        "num": "05",
        "chapter": "legs",
        "chapter_label": "1 · Beine · inkl. Kabelführung",
        "repeat": "2× BAUEN · LINKS + RECHTS GESPIEGELT",
        "title": "Unterschenkel P05: Kabel stecken, Servo & Lager montieren",
        "subtitle": "Das 5264-Buskabel wird zuerst am Servo angesteckt und beim Einschieben durch das -Y-Seitenfenster geführt.",
        "img": "img/step_05.png",
        "parts": [
            ("P05", "1×", "Shin Link (L/R)"),
            ("servo", "1×", "ID 5 (L) / ID 10 (R)"),
        ],
        "hardware": ["1× 5264 Buskabel (~120 mm)", "4× M2 × 8", "1× MF105ZZ Lager"],
        "actions": [
            "<code>1× MF105ZZ</code> Lager (grün) in die obere Clevis-Idler-Lasche von <strong>P05_shin</strong> pressen.",
            "<strong>Kabel zuerst:</strong> Ein 3-poliges <code>5264</code>-Buskabel (hellblau) am Sprunggelenk-Servo (ID 5 links / ID 10 rechts) anstecken.",
            "Servo <strong>von unten</strong> in <strong>P05</strong> einschieben (blauer Pfeil) und das Kabel durch das quadratische <code>-Y</code> Seitenfenster nach außen und entlang der hinteren <code>-Y</code>-Wange nach oben führen.",
            "Servo mit <code>4× M2 × 8</code> festschrauben.",
        ],
        "warn": "Kabel unbedingt VOR dem Einschieben anstecken und beim Anziehen der M2-Schrauben nicht einklemmen!",
    },
    {
        "num": "06",
        "chapter": "legs",
        "chapter_label": "1 · Beine",
        "repeat": "2× BAUEN · LINKS + RECHTS GESPIEGELT",
        "title": "Fuß P06 an Unterschenkel P05 koppeln (Sprunggelenk)",
        "subtitle": "Doppelscherung: Das 25T-Horn überträgt das Drehmoment, das MF105ZZ-Lager stützt die Gegenseite spielfrei ab.",
        "img": "img/step_06.png",
        "parts": [("P06", "1×", "Vorbereiteter Fuß")],
        "hardware": ["4× M3 × 8 SHCS"],
        "actions": [
            "Vorbereiteten Fuß <strong>P06</strong> (gold) von unten über das Sprunggelenk-Servo in <strong>P05</strong> führen (blauer Pfeil).",
            "<strong>Ausrichtung prüfen:</strong> 15°-Zehenfase zeigt nach vorn (<code>+X</code>). 4-Loch-Lasche liegt am 25T-Horn an, Lager-Lasche auf dem hinteren Idler-Zapfen.",
            "Mit <code>4× M3 × 8</code> (14 mm Lochkreis) über Kreuz festschrauben (grüner Pfeil).",
        ],
        "tip": "Bei Servoposition 2048 steht der Unterschenkel im 90°-Winkel senkrecht auf der Fußsohle.",
    },
    {
        "num": "07",
        "chapter": "legs",
        "chapter_label": "1 · Beine · inkl. Kabelführung",
        "repeat": "2× BAUEN · LINKS + RECHTS GESPIEGELT",
        "title": "Oberschenkel P04: Kabel stecken, Knie-Servo & Lager montieren",
        "subtitle": "Identischer Ablauf wie beim Unterschenkel: 5264-Kabel zuerst an Port 1 stecken, dann Servo von unten einschieben.",
        "img": "img/step_07.png",
        "parts": [
            ("P04", "1×", "Thigh Link (L/R)"),
            ("servo", "1×", "ID 4 (L) / ID 9 (R)"),
        ],
        "hardware": ["1× 5264 Buskabel (~120 mm)", "4× M2 × 8", "1× MF105ZZ Lager"],
        "actions": [
            "<code>1× MF105ZZ</code> Lager (grün) in die obere Clevis-Idler-Lasche von <strong>P04_thigh</strong> einpressen.",
            "<strong>Kabel zuerst:</strong> Ein <code>5264</code>-Buskabel (hellblau) an Port 1 des Knie-Servos (ID 4 links / ID 9 rechts) anstecken. Port 2 bleibt frei für das Kabel vom Unterschenkel.",
            "Servo <strong>von unten</strong> in <strong>P04_thigh</strong> schieben (blauer Pfeil), Kabel durch das <code>-Y</code> Seitenfenster an der Wange nach oben führen und mit <code>4× M2 × 8</code> sichern.",
        ],
    },
    {
        "num": "08",
        "chapter": "legs",
        "chapter_label": "1 · Beine · inkl. Kabelführung",
        "repeat": "2× BAUEN · LINKS + RECHTS GESPIEGELT",
        "title": "Bein-Cover P15 von oben aufschieben (vor Knie-Montage)",
        "subtitle": "Die geschlossenen Matte-PLA-Hülsen umschließen Box-Spine und 5264-Buskabel — sie müssen vor dem Verschrauben der Gelenke aufgeschoben werden.",
        "img": "img/step_08.png",
        "parts": [("P15", "2×", "Leg Cover Sleeve (Matte PLA)")],
        "hardware": ["Optional: schmaler Streifen Schaumband"],
        "actions": [
            "Das <code>5264</code>-Buskabel (hellblau) eng an die hintere <code>-Y</code>-Wange von <strong>P05</strong> anlegen (frei von der oberen Lagerbohrung).",
            "Erste Hülse <strong>P15_leg_cover</strong> (gold) senkrecht von oben über die Clevis auf <strong>P05_shin</strong> schieben (blauer Pfeil).",
            "Dasselbe für <strong>P04_thigh</strong> wiederholen und die zweite <strong>P15</strong>-Hülse von oben aufschieben.",
        ],
        "warn": "Diesen Schritt nicht überspringen — nach dem Verschrauben des Knie- und Hüftgelenks lässt sich die geschlossene Hülse P15 nicht mehr aufschieben! Hinweis: P15 hat keine Rastnasen; falls die Hülse nach unten rutscht, innen mit einem kleinen Streifen doppelseitigem Klebeband fixieren.",
    },
    {
        "num": "09",
        "chapter": "legs",
        "chapter_label": "1 · Beine · inkl. Kabelführung",
        "repeat": "2× BAUEN · LINKS + RECHTS GESPIEGELT",
        "title": "Kniegelenk koppeln (P05 → P04) & Knie-Kabelschlaufe stecken",
        "subtitle": "Unter- und Oberschenkel werden verbunden und die beiden unteren Servos mit einer flexiblen Service-Schlaufe verdrahtet.",
        "img": "img/step_09.png",
        "parts": [("P05", "1×", "Unterschenkel + Cover + Fuß")],
        "hardware": ["4× M3 × 8 SHCS", "5264 Stecker ID 5→4 (bzw. 10→9)"],
        "actions": [
            "Obere Clevis von <strong>P05_shin</strong> über das Knie-Servo in <strong>P04_thigh</strong> setzen (blauer Pfeil) und mit <code>4× M3 × 8</code> (grüner Pfeil) am Knie-Horn festschrauben.",
            "<strong>Kabel-Verbindung:</strong> Das von unten kommende <code>5264</code>-Kabel (ID 5 / ID 10) mit einer sanften <strong>Biegeschlaufe</strong> (hellblau) an Port 2 des Knie-Servos (ID 4 / ID 9) anstecken.",
            "Knie stromlos über <code>0° bis +110°</code> schwenken: Das Kabel darf bei <code>110°</code> weder spannen noch im Gelenkspalt einklemmen.",
        ],
    },
    {
        "num": "10",
        "chapter": "legs",
        "chapter_label": "1 · Beine",
        "repeat": "2× BAUEN · LINKS + RECHTS GESPIEGELT",
        "title": "Hüft-Pitch-Sattel P03: Lager & Hip-Pitch-Servo einsetzen",
        "subtitle": "P03 (Hip-Roll-zu-Pitch-Sattel) trägt das horizontale Hip-Pitch-Servo und das hintere Roll-Gegenlager.",
        "img": "img/step_10.png",
        "parts": [
            ("P03", "1×", "P03 (Hip-Roll-zu-Pitch-Sattel)"),
            ("servo", "1×", "ID 3 (L) / ID 8 (R)"),
        ],
        "hardware": ["4× M2 × 8", "1× MF105ZZ Lager"],
        "actions": [
            "Stützreste im Servo-Sattel von <strong>P03_hip_roll_bracket</strong> sauber entfernen.",
            "<code>1× MF105ZZ</code> Lager (grün) in die hintere Roll-Lasche von <strong>P03</strong> pressen.",
            "<strong>STS3215</strong> (ID 3 links / ID 8 rechts) horizontal von unten in <strong>P03</strong> einsetzen (blauer Pfeil, Servokörper zeigt nach hinten <code>-X</code>) und mit <code>4× M2 × 8</code> verschrauben.",
        ],
    },
    {
        "num": "11",
        "chapter": "legs",
        "chapter_label": "1 · Beine · inkl. Kabelführung",
        "repeat": "2× BAUEN · LINKS + RECHTS GESPIEGELT",
        "title": "Bein an Hüft-Pitch-Sattel P03 koppeln & Kabel stecken",
        "subtitle": "Das Bein wird an der Hüft-Pitch-Achse befestigt und direkt mit dem Hip-Pitch-Servo verdrahtet.",
        "img": "img/step_11.png",
        "parts": [("P03", "1×", "Hüft-Pitch-Einheit")],
        "hardware": ["4× M3 × 8 SHCS", "5264 Stecker ID 4→3 (bzw. 9→8)"],
        "actions": [
            "Die <strong>P03</strong>-Einheit von oben in die obere Clevis von <strong>P04_thigh</strong> einsetzen (blauer Pfeil) und mit <code>4× M3 × 8</code> (grüner Pfeil) am Pitch-Horn verschrauben.",
            "<strong>Kabel-Verbindung:</strong> Das aus dem Oberschenkel kommende <code>5264</code>-Kabel (ID 4 / ID 9) mit Bewegungsschlaufe (<code>±60°</code> Pitch-Bereich) an das Hip-Pitch-Servo (ID 3 / ID 8) stecken.",
        ],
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
        "hardware": ["1× 5264 Kabel ID 3→2 (~80 mm)", "Mini-Kabelbinder"],
        "actions": [
            "An Port 2 des Hip-Pitch-Servos (ID 3 / ID 8) ein <code>~80 mm</code> langes <code>5264</code>-Kabel anstecken und nach oben bereitlegen  — es verbindet sich in Schritt 16 mit dem Hip-Roll-Servo (ID 2 / ID 7).",
            "<strong>Bewegungstest:</strong> Sprunggelenk, Knie und Hip-Pitch von Hand durchbewegen. Die gesamte hellblaue Kabeltrasse muss an jeder Position frei und ohne Zug laufen.",
            "Beide fertigen Beine (bis <strong>P03</strong>) spiegelbildlich nebeneinander legen (Füße <code>+X</code> nach vorn, Kabeltrassen jeweils auf der Innenseite).",
        ],
        "tip": "Warum endet das Bein-Kapitel bei P03? In P02 sitzen die 4 Yaw-Schrauben direkt über dem Roll-Servo — daher verschrauben wir das leere P02 zuerst am Becken (Schritt 15) und setzen das Roll-Servo danach ein (Schritt 16).",
    },
    # ================= CHAPTER 2: PELVIS & MARRIAGE =================
    {
        "num": "13",
        "chapter": "pelvis",
        "chapter_label": "2 · Becken & Hochzeit",
        "title": "Beide Hip-Yaw-Servos (ID 1 & 6) in P01 einsetzen & Hörner aufstecken",
        "subtitle": "Die Hüft-Yaw-Servos sitzen Welle-nach-unten im Becken. Die 25T-Hörner werden anschließend von unten auf den Vielzahn-Zapfen gesetzt.",
        "img": "img/step_13.png",
        "parts": [
            ("P01", "1×", "Pelvis Base (mit Inserts)"),
            ("servo", "2×", "ID 1 (L) & ID 6 (R)"),
        ],
        "hardware": ["8× M2 × 8", "2× 25T-Horn + Mittelschraube"],
        "actions": [
            "<strong>STS3215 ID 1</strong> (links, <code>+Y</code>) und <strong>ID 6</strong> (rechts, <code>-Y</code>) mit der <strong>Welle nach unten</strong> in die Taschen von <strong>P01_pelvis_base</strong> einsetzen (blaue Pfeile).",
            "Beide Servos <strong>von unten</strong> durch die Bodenplatte mit je <code>4× M2 × 8</code> verschrauben.",
            "Erst danach die beiden 25T-Hörner (<code>Ø19.2 mm</code>) <strong>unterhalb der P01-Bodenplatte</strong> direkt auf den durch die <code>Ø13 mm</code> Bohrung ragenden Vielzahn-Zapfen (Position <code>2048</code>) aufsetzen und mit der Mittelschraube sichern.",
        ],
        "warn": "WARN · O52 offen: Der Servo-Zapfen ragt laut Datenblatt 3.0 mm vor, die P01-Bodenplatte ist 4.0 mm dick. Vor der Montage an Servo #1 prüfen, ob der Zapfen sauber in das 25T-Horn greift oder ob eine 1 mm Senkung in P01 erforderlich ist!",
    },
    {
        "num": "14",
        "chapter": "pelvis",
        "chapter_label": "2 · Becken & Hochzeit",
        "title": "Druckkappen P01c auf die Yaw-Servos schrauben",
        "subtitle": "Die beiden Kappen verschrauben sich in die 4 blauen M3-Inserts aus Schritt 02 und leiten Landestöße auf Druck ins Becken.",
        "img": "img/step_14.png",
        "parts": [("P01c", "2×", "Yaw Servo Cap (L+R)")],
        "hardware": ["4× M3 × 12 SHCS"],
        "actions": [
            "Linke und rechte (gespiegelte) <strong>P01c_yaw_servo_cap</strong> (gold) oben auf die hohen Boss-Säulen über den Yaw-Servos legen (blaue Pfeile).",
            "Mit je <code>2× M3 × 12</code> in die M3-Inserts festschrauben, bis die Kappe satt auf der Servo-Oberseite aufliegt.",
        ],
        "tip": "Die oberen Aussparungen in P01c lassen die 5264-Stecker der Yaw-Servos frei zugänglich.",
    },
    {
        "num": "15",
        "chapter": "pelvis",
        "chapter_label": "2 · Becken & Hochzeit",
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
        "chapter_label": "2 · Becken & Hochzeit · inkl. Kabelführung",
        "title": "Hochzeit: Roll-Servos in P02, Beine (P03) koppeln & Buskabel durch P01",
        "subtitle": "Jetzt ziehen die Roll-Servos ein, beide Beine werden gekoppelt und die Buskabel durch die P01 cable_pass-Schlitze nach oben geführt.",
        "img": "img/step_16.png",
        "parts": [
            ("servo", "2×", "ID 2 (L) & ID 7 (R) Roll"),
            ("P03", "2×", "Komplettes Bein L + R"),
        ],
        "hardware": [
            "8× M2 × 8",
            "8× M3 × 8 SHCS",
            "2× 5264 Kabel (~100 mm) ID 2→1",
            "2× 5264 Mainboard-Lead (~120 mm)",
        ],
        "actions": [
            "Je ein <code>~100 mm</code> <code>5264</code>-Kabel an Port 1 der Roll-Servos (<strong>ID 2</strong> links / <strong>ID 7</strong> rechts) stecken, dann beide Servos (gold) in die verschraubten <strong>P02</strong>-Käfige einschieben und mit je <code>4× M2 × 8</code> sichern.",
            "Beide Beine (<strong>P03</strong>-Sattel) von unten auf die Roll-Hörner und die hinteren <code>MF105ZZ</code>-Lager setzen (blaue Pfeile, Fußspitzen nach <code>+X</code>) und mit je <code>4× M3 × 8</code> an den vorderen Roll-Laschen verschrauben.",
            "Das freie <code>~80 mm</code> Kabel von Hip-Pitch (ID 3/8) an Port 2 des Roll-Servos (ID 2/7) stecken (Spiel für <code>-25°/+35°</code> Roll lassen).",
            "<strong>Kabel-Durchführung P01:</strong> Das <code>~100 mm</code> Kabel vom Roll-Servo (hellblau links, grün rechts) durch den jeweiligen <code>cable_pass</code>-Schlitz in <strong>P01</strong> (<code>y = ±60, x = 24..36 mm</code>) nach oben fädeln und mit ca. <strong>25 mm Bewegungsspiel</strong> (für <code>-20°/+35°</code> Yaw) an <strong>ID 1</strong> bzw. <strong>ID 6</strong> stecken. An Port 2 von ID 1 &amp; ID 6 je ein <code>~120 mm</code> Mainboard-Kabel anstecken.",
        ],
        "warn": "Am cable_pass-Schlitz genügend Spiel für die volle Yaw-Drehung (-20° bis +35°) lassen, damit kein Zug auf den 5264-Steckern entsteht!",
    },
    # ================= CHAPTER 3: ELECTRONICS CORE =================
    {
        "num": "17",
        "chapter": "elec",
        "chapter_label": "3 · Elektronik-Kern",
        "title": "Elektronik-Träger P07 auf das Becken schrauben",
        "subtitle": "P07 verschraubt sich durch 4 Werkzeug-Zugangsbohrungen im Deck direkt in die 4 goldenen M3-Inserts von P01.",
        "img": "img/step_17.png",
        "parts": [("P07", "1×", "Stack Carrier (mit 4 Inserts)")],
        "hardware": ["4× M3 × 12 SHCS", "Inbus 2.5 mm"],
        "actions": [
            "Die beiden nach oben gelegten Buskabel (<code>BUS_L</code> &amp; <code>BUS_R</code>) außen an den Seitenträgern von <strong>P07</strong> vorbeiführen.",
            "<strong>P07_stack_carrier</strong> (gold) von oben auf die 4 zentralen Boss-Säulen <code>(±28, ±30)</code> von <strong>P01</strong> setzen (Display-Rahmen nach vorn <code>+X</code>).",
            "Die <code>4× M3 × 12</code> Schrauben in die Füße einsetzen und mit dem <strong>2.5 mm Inbus senkrecht von oben durch die 4 Ø4.5 mm Zugangsbohrungen im P07-Deck</strong> in die M3-Inserts festziehen.",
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
        "warn": "Pin 1 führt DATA, Pin 2 ist GND, Pin 3 ist auf dieser Platine unbeschaltet. Die Servoversorgung läuft separat. Keine Brücke zu Pin 3 setzen.",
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
        "warn": "Ein kurzer Durchgangston allein reicht für die Diagnose nicht aus. Bei dauerhaft nahezu null Ohm zwischen Versorgung und GND nicht einschalten. Die Versorgungsleitungen folgen in Schritt 21.",
    },
    {
        "num": "18",
        "chapter": "elec",
        "chapter_label": "3 · Elektronik-Kern",
        "title": "Mainboard (60×90 mm) montieren & ESP32-S31 aufstecken",
        "subtitle": "Das 4-Layer-Mainboard sitzt auf den 4 grünen M3-Inserts von P07.",
        "img": "img/step_18.png",
        "parts": [("mainboard", "1×", "60×90 mm 4-Layer PCB")],
        "hardware": ["4× M3 × 8 SHCS", "ESP32-S31-DevKitC-3"],
        "actions": [
            "4-Layer <code>60 × 90 mm</code> <strong>Mainboard</strong> (grün) auf das <code>50 × 80 mm</code> Raster von <strong>P07</strong> auflegen.",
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
        "title": '2.0" IPS-Display verschrauben & 8-Pin PH2.0-Kabel verlegen',
        "subtitle": "Das Display wird mit 4× M2.5 am Front-Rahmen von P07 befestigt und über die Oberkante sauber mit dem Mainboard verbunden.",
        "img": "img/step_19.png",
        "parts": [("mainboard", "1×", '2.0" ST7789V IPS LCD')],
        "hardware": ["8-Pin PH2.0 Kabel", "4× M2.5 × 8 + Muttern"],
        "actions": [
            'Das 8-polige <code>PH2.0</code>-Kabel (korall) zuerst hinten am <strong>2.0" ST7789V Display</strong> anstecken (Pinfolge: <code>VCC, GND, DIN, CLK, CS, DC, RST, BL</code>).',
            "Display (gold) in Richtung des blauen Pfeils am Front-Rahmen von <strong>P07</strong> anlegen und mit <code>4× M2.5 × 8</code> (+ M2.5 Muttern) an den 4 <code>Ø2.7 mm</code> Eckbohrungen befestigen.",
            "<strong>Kabelführung:</strong> Das <code>PH2.0</code>-Kabel im Bogen sauber <strong>über die Oberkante des P07-Rahmens</strong> direkt auf den Display-Header des Mainboards stecken (nicht durch den Sichtausschnitt führen, kein Überstand nach vorn für Schale <code>P08a</code>).",
        ],
    },
    {
        "num": "20",
        "chapter": "elec",
        "chapter_label": "3 · Elektronik-Kern · inkl. Kabelführung",
        "title": "Ohren-Brücke P07b, Mikro-Servos & Ohren-Kabel montieren",
        "subtitle": "P07b wird von unten durch den äußeren P07-Deckrand direkt in die beiden M3-Inserts aus Schritt 03 verschraubt.",
        "img": "img/step_20.png",
        "parts": [("P07b", "1×", "Ear Servo Bridge (mit 2 Inserts)")],
        "hardware": ["2× M3 × 10 SHCS", "2× DM-S0020 Mikro-Servo"],
        "actions": [
            "<strong>P07b_ear_bridge</strong> (gold) auf die äußeren Deck-Kanten von <strong>P07</strong> (<code>y = ±48.5 mm</code>, komplett außerhalb des Mainboards) aufsetzen (blaue Pfeile).",
            "<strong>Von unten</strong> durch die beiden <code>Ø3.4 mm</code> Durchgangsbohrungen im P07-Deck mit <code>2× M3 × 10</code> fest in die beiden M3-Inserts von <strong>P07b</strong> verschrauben.",
            "Beide <strong>DM-S0020</strong> Mikro-Servos (korall) bei <code>y = ±28 mm</code> montieren und die beiden 3-adrigen Kabel (hellblau) an den Außenstegen von <strong>P07b</strong> nach unten zu <code>J_EAR_L</code> (GPIO 44) bzw. <code>J_EAR_R</code> (GPIO 45) führen.",
        ],
        "warn": "WARN · O59 offen: Die exakte Baugröße und Schraubbohrung der DM-S0020 Mikro-Servos ist noch UNVERIFIED (O59) — nach Ankunft vermessen und ggf. Servo-Sitze auf P07b anpassen.",
    },
    {
        "num": "21",
        "chapter": "elec",
        "chapter_label": "3 · Elektronik-Kern · VERKABELUNG",
        "title": "Komplette Torso-Verkabelung & Zugentlastung",
        "subtitle": "Alle Bus-, Power- und Signalkabel werden angeschlossen, gebündelt und für die Schalenmontage zugentlastet.",
        "svg": WIRING_SVG,
        "parts": [("mainboard", "1×", "Verkabelter Torso-Kern")],
        "hardware": [
            "XT60 Loop-Key 18 AWG",
            "Deans→XT60 Adapter (D16)",
            "BUS_L & BUS_R",
            "Mini-Kabelbinder",
        ],
        "actions": [
            "<strong>BUS_L (hellblau):</strong> Linkes Bein (IDs <strong>1–5</strong>) auf den <code>BUS_L</code>-Header des Mainboards stecken.",
            "<strong>BUS_R (grün):</strong> Rechtes Bein (IDs <strong>6–10</strong>) auf den <code>BUS_R</code>-Header des Mainboards stecken.",
            "<strong>Power-Harness (18 AWG):</strong> Den <code>XT60</code>-Loop-Key-Kabelbaum vom hinteren <code>VSERVO</code>-Anschluss sauber unter <strong>P07</strong> nach hinten (<code>-X</code>) verlegen. Für den <code>3S 2200 mAh OVONIC</code> Akku den <strong>Deans-zu-XT60 Adapter (D16)</strong> bereitlegen.",
            "Alle losen Kabelschlaufen mit Mini-Kabelbindern an den Streben von <strong>P07</strong> zugentlasten und überstehende Enden bündig abschneiden.",
        ],
        "warn": "Polung am 18 AWG Power-Eingang doppelt prüfen (+12 V rot / GND schwarz)! Der XT60 Loop-Key bleibt bis zum kontrollierten Bench-Test (Schritt 22) abgezogen.",
    },
    {
        "num": "22",
        "chapter": "elec",
        "chapter_label": "3 · Elektronik-Kern · STOP & TEST",
        "title": "Open-Core-Funktionstest (Pflicht-Gate vor Schalen-Schluss)",
        "subtitle": "Solange noch alles offen liegt, prüfen wir Elektronik, Sensoren und alle 12 Servos auf dem Bench-Ständer.",
        "img": "img/step_22.png",
        "parts": [("mainboard", "1×", "Offener Roboter auf P11-Ständer")],
        "hardware": [
            "P11a + P11b Bench-Ständer",
            "USB-C Datenkabel",
            "12 V Netzteil (3 A Limit, XT60)",
        ],
        "actions": [
            "Roboter sicher auf dem <strong>Bench-Ständer (P11a + P11b)</strong> einspannen, sodass beide Beine frei hängen.",
            '<strong>Test 1 — Nur USB-C (ohne 12 V, Loop-Key gezogen):</strong> Firmware auf <code>ESP32-S31</code> flashen → <code>2.0" LCD</code> aktiv, <code>LSM6DSV16X</code> IMU liefert 1 kHz Daten, <code>SERVO_EN</code> bleibt aus (Beine schlaff).',
            "<strong>Test 2 — 12 V Labornetzteil (3 A Strombegrenzung):</strong> Labornetzteil per XT60-Adapter an den Akku-Eingang anschließen und <strong>XT60 Loop-Key für den Test einstecken</strong>. <code>INA226</code> (2 mΩ Shunt) Spannung/Strom prüfen, Bus-Ping auf <code>BUS_L (1–5)</code> &amp; <code>BUS_R (6–10)</code> → <strong>10/10 OK</strong>.",
            "<strong>Test 3 — Neutralpose &amp; Ohren:</strong> Neutralpose anfahren (<code>Hip -15° · Knee +30° · Ankle -15°</code>) und beide <code>DM-S0020</code> Ohren auf 0° prüfen. Danach Loop-Key wieder abziehen und 12 V trennen.",
        ],
        "warn": "Hardware-Sicherheit: Servos im Test nur frei hängend auf dem Bench-Ständer (P11) und mit 3 A Strombegrenzung bewegen. Finger aus allen Gelenkspalten halten!",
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
        "title": "Zweiteilige Schale (P08a + P08b) verschrauben & Ohren aufsetzen",
        "subtitle": "Front- und Heckschale verschrauben sich an den 4 inneren Bodenlaschen direkt in die 4 Eck-Inserts von P01 (Darstellung ohne Beine).",
        "img": "img/step_24.png",
        "parts": [
            ("P08a", "1×", "Shell Front (Matte PLA)"),
            ("P08b", "1×", "Shell Rear (Matte PLA)"),
            ("P10", "2×", "Fertige Ohren"),
        ],
        "hardware": ["4× M3 × 8 SHCS", "Ohren-Montage (nach O59)"],
        "actions": [
            "<strong>P08a_shell_front</strong> (gold) von vorn (<code>+X</code>, blauer Pfeil) über den Display-Rahmen schieben (prüfen, dass das <code>PH2.0</code>-Kabel frei liegt) und die beiden vorderen Bodenlaschen mit <code>2× M3 × 8</code> in die vorderen <strong>P01</strong>-Eck-Inserts <code>(+48, ±66)</code> schrauben.",
            "<strong>P08b_shell_rear</strong> von hinten (<code>-X</code>, blauer Pfeil) an der Trennfuge (<code>x = 0</code>) schließen und die beiden hinteren Bodenlaschen mit <code>2× M3 × 8</code> in <code>(-48, ±66)</code> sichern.",
            "Beide Ohren (<strong>P10 + P10i</strong>) von oben durch die Schalen-Öffnungen über den zentrierten <code>DM-S0020</code>-Wellen ausrichten (grüne Pfeile, <code>12°</code> nach außen geneigt).",
        ],
        "warn": "WARN · O59 offen: P10_ear erhält die exakte Servohorn-Aufnahme erst nach Vermessung der DM-S0020 Hörner (O59).",
    },
    {
        "num": "25",
        "chapter": "shell",
        "chapter_label": "4 · Bunny-Schale & Finale",
        "title": "Passive Pfoten-Arme P12 seitlich montieren",
        "subtitle": "Die Pfoten schwingen leichtgängig an einer M3×16 Achsschraube durch die Ø3.4 mm Bohrungen von P08a — die Innenmutter wird vor dem Akku durch die Heckklappe gegengehalten.",
        "img": "img/step_25.png",
        "parts": [("P12", "2×", "Passive Paw Arm (Matte PLA)")],
        "hardware": ["2× M3 × 16 SHCS", "2× Nylon-Scheibe", "2× M3 Nyloc-Mutter"],
        "actions": [
            "Beide <strong>P12_arm</strong> (gold) links und rechts an die beiden <code>Ø3.4 mm</code> Achsbohrungen von <strong>P08a</strong> (<code>x = 6 mm, z = 22 mm</code>) anlegen (blaue Pfeile, <code>28°</code> nach vorn geneigt).",
            "Von außen jeweils <code>1× M3 × 16</code> durch den Arm (<code>8.5 mm</code> Restwand unter der Senkung), Nylon-Scheibe und die <code>2.0 mm</code> Schalenwand führen.",
            "<strong>Innenmutter vor dem Akku montieren:</strong> Die <code>M3</code>-Nyloc-Mutter durch die noch offene <code>54 × 40 mm</code> Heckklappe im Schalen-Inneren gegenhalten und nur so weit anziehen, dass der Arm spielfrei, aber noch leicht beweglich bleibt.",
        ],
    },
    {
        "num": "26",
        "chapter": "shell",
        "chapter_label": "4 · Bunny-Schale & Finale",
        "title": "Watte-Schwanz, 3S-LiPo, Heckklappe & XT60 Loop-Key → Fertig",
        "subtitle": "Der Watte-Schwanz dient als Griff für die Heckklappe. Der XT60 Loop-Key wird als allerletztes auf dem Bench-Ständer gesteckt.",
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
        "actions": [
            "<strong>P14_tail</strong> (korall) von innen durch die zentrale Bohrung von <strong>P08c_rear_hatch</strong> (gold) mit <code>1× M3 × 10</code> in das PLA-Insert schrauben (grüner Pfeil).",
            "Roboter auf den <strong>P11 Bench-Ständer</strong> stellen (Beine frei). Geladenen <strong>3S 2200 mAh LiPo</strong> (gelb) von hinten in den <code>108 × 36 mm</code> Schacht von <strong>P01</strong> unterhalb von <strong>P07</strong> einschieben (blauer Pfeil) und mit Klettband sichern.",
            "Akku über den <code>Deans→XT60</code> Adapter an den Power-Harness stecken und die <strong>P08c</strong> Heckklappe schließen — darauf achten, dass der <strong>XT60 Loop-Key von außen am Heck greifbar bleibt</strong>.",
            "Erst wenn alles geprüft ist und die Beine frei hängen, den <strong>XT60 Loop-Key als allerletzten Schritt einstecken</strong>.",
        ],
        "warn": "Not-Aus-Regel: Der XT60 Loop-Key muss auch bei geschlossener Heckklappe sofort von außen greifbar sein, damit der 12 V Servo-Stromkreis im Fehlerfall physisch in unter 1 Sekunde getrennt werden kann!",
        "tip": "B.U.N.N.Y. Prototype 1 (1634.0 g · 373.5 mm Krone · 10+2 DoF) ist komplett aufgebaut und bereit für den ersten Stand-Test.",
    },
]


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


def render_step_card(s: dict) -> str:
    num = s["num"]
    chapter_label = s.get("chapter_label", "Teil 1 · PCBA-Annahme & THT-Handbestückung")
    repeat_html = (
        f'<span class="repeat-badge">⟲ {s["repeat"]}</span>' if s.get("repeat") else ""
    )

    parts_items = []
    for code, qty, label in s.get("parts", []):
        src = "img/tht_pcba.png" if code == "pcba" else f"img/thumb_{code}.png"
        parts_items.append(f"""
          <div class="part-pill">
            <a href="{src}"><img src="{src}" alt="{label}" /></a>
            <div class="part-pill-text">
              <span class="part-qty">{qty}</span>
              <span class="part-code mono">{code if code != "servo" else "STS3215"}</span>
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
        media_html = f'<div class="step-visual"><img src="{s["img"]}" alt="Schritt {num}: {s["title"]}" /></div>'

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

    return f"""
    <article class="step-card" id="step-{num}" data-step="{num}" data-chapter="{s["chapter"]}">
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
          <label class="done-toggle" title="Schritt als erledigt markieren">
            <input type="checkbox" class="step-check" data-step="{num}"/>
            <span class="done-box">✓ Erledigt</span>
          </label>
        </div>
      </header>

      <div class="step-body">
        <aside class="parts-tray">
          <div class="tray-title mono">TEILE FÜR SCHRITT {num}</div>
          <div class="parts-grid">
            {"".join(parts_items)}
          </div>
          <div class="hw-list">
            {hw_chips}
          </div>
        </aside>

        <div class="step-main">
          {media_html}
        </div>
      </div>

      <div class="step-instructions">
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
            "1 · Beine & interne Kabelführung (2× L + R)",
            "Spiegelbildlicher Aufbau beider Beine bis P03 inkl. 5264-Kabel & Service-Loops",
        ),
        (
            "pelvis",
            "2 · Becken & Bein-Hochzeit",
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
    for ch_id, ch_title, ch_desc in chapters:
        ch_steps = [s for s in STEPS if s["chapter"] == ch_id]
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
  <title>B.U.N.N.Y. v1.3 · Teil 1 PCBA + 26 Schritte Bauanleitung · TRMK</title>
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
      .nav-pills {{ display: none; }}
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
  </style>
</head>
<body>

  <header class="topbar">
    <div class="container topbar-inner">
      <a class="brand-lockup" href="#top">
        {TRMK_WORDMARK_SVG}
        <span class="pill-tag">B.U.N.N.Y. · v1.3</span>
      </a>
      <nav class="nav-pills" aria-label="Kapitel">
        <a href="#bom">Teileliste</a>
        <a href="#ch-prep">0 · Prep &amp; Inserts</a>
        <a href="#ch-legs">1 · Beine</a>
        <a href="#ch-pelvis">2 · Becken</a>
        <a href="#ch-elec">3 · Core &amp; Kabel</a>
        <a href="#ch-shell">4 · Schale</a>
      </nav>
      <div class="top-actions">
        <span class="progress-pill" id="progressText">0 / {total} fertig</span>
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
            Jeder einzelne Bauschritt, alle M3 Heat-Set Inserts, jede 5264-Kabelführung und jeder Funktionstest — visuell geführt wie eine LEGO-Technic-Anleitung im TRMK Alpine-Signal-Pop-System.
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
              <div class="spec-lbl">5 BAUGRUPPEN</div>
            </div>
          </div>
        </div>
        <div class="hero-card">
          <img src="img/hero_bunny.png" alt="B.U.N.N.Y. Prototype 1 Fertiges Modell" />
        </div>
      </div>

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
            <span class="tool-tag">Inbus 1.5 mm (M2)</span>
            <span class="tool-tag">Kugelkopf-Inbus 2.5 mm (M3)</span>
            <span class="tool-tag">Lötkolben + M3 Insert-Spitze</span>
            <span class="tool-tag">USB-TTL Servo-Adapter</span>
            <span class="tool-tag">12 V Labornetzteil (3 A)</span>
            <span class="tool-tag">Seitenschneider &amp; Pinzette</span>
            <span class="tool-tag">Klettband &amp; Mini-Kabelbinder</span>
            <span class="tool-tag">P11a/P11b Bench-Ständer</span>
          </div>
        </div>
      </div>
    </section>

    <section class="section-block" id="gauge">
      <h2 class="section-title">Schrauben, Inserts &amp; Normteile auf einen Blick</h2>
      {SCREW_GAUGE_SVG}
    </section>

    <section class="section-block" id="bom">
      <h2 class="section-title">3D-Druckteile-Inventar (17 Bauteile · Bambu Lab P1S)</h2>
      <div class="bom-grid">
        {render_bom_cards()}
      </div>
      <div class="bench-note">
        <strong>Werkstatt-Hilfsmittel (Platte <code>petg_25_bench</code>):</strong> Zusätzlich <code>1× P11a_bench_clamp</code> + <code>1× P11b_bench_leg_mount</code> (PETG 4w/25%) auf einem 2020-Aluprofil für den sicheren Open-Core-Test in Schritt 22 und die Inbetriebnahme in Schritt 26 bereitlegen.
      </div>
    </section>

    {"".join(steps_sections)}

    <footer class="manual-footer">
      <div class="footer-brand">
        {TRMK_CHIP_SVG}
        <div>
          <div style="font-family:var(--font-display);font-weight:800;font-size:1.05rem;">B.U.N.N.Y. · Bipedal Unit with Native Neural Yield</div>
          <div class="mono" style="font-size:12px;color:rgba(247,246,242,0.72);">Single source of truth: config/bunny.json (v1.3) · Styled with TRMK Brand Kit · Reviewed by Claude Opus</div>
        </div>
      </div>
      <div class="mono" style="font-size:12px;color:#FFB703;">{total} / {total} SCHRITTE · READY FOR STAND TEST</div>
    </footer>

  </main>

  <script>
    (function() {{
      const KEY = 'bunny_assembly_v13_tht_done';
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

      function sync() {{
        let count = 0;
        checks.forEach(cb => {{
          const card = cb.closest('.step-card');
          const isDone = done.has(cb.dataset.step);
          cb.checked = isDone;
          if (card) card.classList.toggle('is-done', isDone);
          if (isDone) count++;
        }});
        const pct = Math.round((count / checks.length) * 100);
        bar.style.width = pct + '%';
        txt.textContent = count + ' / ' + checks.length + ' fertig';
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
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(build_html(), encoding="utf-8")
    print(f"wrote {OUT_HTML.relative_to(ROOT)} ({OUT_HTML.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
