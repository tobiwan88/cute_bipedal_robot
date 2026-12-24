#!/usr/bin/env python3
"""Build the printable fit check guide, docs/assembly-manual/fit-check.html and .pdf.

--render redraws the pictures in Blender first.
"""

import argparse
import base64
import io
import json
import shutil
import subprocess
from html import escape

from build_assembly_manual_html import (
    BLUE,
    GOLD,
    INK,
    OUT_DIR,
    RED,
    ROOT,
    TRMK_WORDMARK_SVG,
    icon,
    svg,
)
from PIL import Image

CFG = json.loads((ROOT / "config/bunny.json").read_text())
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
GREEN, GREY = "#00A859", "#B9B4AC"
prn, screws, fork, lcd = (
    CFG[k] for k in ("print", "fasteners", "disc_fork", "display")
)
step_mm = CFG["fit"]["increment"]
bite = screws["m2_length"] - screws["m2_grip"]


def de(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


SEATS = [de(prn["bearing_seat_d"] + i * step_mm) for i in range(-2, 3)]
INSERTS = [de(prn["insert_hole_m3"] + i * step_mm) for i in range(-1, 2)]
RINGS = [de(fork["ring_min"] + i * fork["ring_step"]) for i in range(5)]
RING_NAMES = [f"{i + 1} Kerbe{'n' if i else ''} · {t}" for i, t in enumerate(RINGS)]
LCD_W, LCD_H = (f"{v:g}" for v in lcd["mount_grid"])
DECK = " × ".join(f"{v:g}" for v in CFG["deck"]["mount_grid"])
IDLER = f"M3 × {fork['idler_screw_length']}"
HOLES = {"h0": "M2", "h1": INSERTS[0], "h2": INSERTS[1], "h3": INSERTS[2], "h4": "M3"}
SIZES = {f"s{i}": t for i, t in enumerate(SEATS)} | {"notch": "Kerbe"}


def line(d: str, color: str = INK, width: float = 4, extra: str = "") -> str:
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" {extra}/>'


def rect(x, y, w, h, fill, r=0) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{INK}" stroke-width="3"/>'


def circle(x, y, r, fill="#fff") -> str:
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{INK}" stroke-width="3"/>'


def tilt(body: str, degrees: float) -> str:
    return f'<g transform="rotate({degrees} 80 50)">{body}</g>'


def sleeve(gap: float, angle: float) -> str:
    walls = rect(20, 28, 18, 50, GREY) + rect(122, 28, 18, 50, GREY)
    return walls + tilt(rect(38 + gap, 8, 84 - 2 * gap, 84, "#3B4051", 3), angle)


def hole(dx: float) -> str:
    return circle(80, 50, 34, GREY) + circle(80 + dx, 50 + dx / 3, 18, INK)


def cable(path: str) -> str:
    return (
        rect(14, 24, 30, 52, "#3B4051")
        + rect(44, 38, 24, 24, "#fff")
        + line(path, "#00A6FB", 8)
    )


def seated(lift: float, angle: float, body: float, flange: float, fill: str) -> str:
    """A round part in its hole, cut open."""
    walls = rect(6, 40, 74 - body, 52, GREY) + rect(80 + body, 40, 74 - body, 52, GREY)
    part = rect(80 - flange, 28 - lift, 2 * flange, 12, fill)
    return walls + tilt(part + rect(80 - body, 40 - lift, 2 * body, 36, fill), angle)


def stack(ring: float, angle: float = 0) -> str:
    return (
        rect(12, 10, 26, 80, GREY)
        + rect(104, 22, 44, 56, "#C5CFD8")
        + tilt(rect(102 - ring, 18, ring, 64, GOLD), angle)
    )


def turning(angle: float) -> str:
    return (
        rect(20, 74, 120, 18, GREY)
        + tilt(rect(52, 14, 56, 54, "#3B4051", 4), angle)
        + line("M30 40Q34 16 48 8M130 40Q126 16 112 8", BLUE, 5)
    )


PICTOS = {
    "sleeve": (sleeve(3, 0), sleeve(3, 9)),
    "hole": (hole(0), hole(15)),
    "cable": (cable("M68 50Q110 50 140 20"), cable("M68 50H88V86H140")),
    "bearing": (seated(0, 0, 40, 48, GOLD), seated(11, 6, 38, 46, GOLD)),
    "insert": (seated(-12, 0, 26, 26, "#E5BB63"), seated(-2, 12, 26, 26, "#E5BB63")),
    "bolt": (seated(0, 0, 18, 34, "#9DAEC1"), seated(24, 0, 24, 36, "#9DAEC1")),
    "stack": (stack(58), stack(32, 0)),
    "turn": (turning(0), turning(14)),
    "flat": (
        rect(20, 56, 120, 16, GREY) + rect(20, 38, 120, 16, "#1C4F8C"),
        rect(20, 64, 120, 16, GREY) + tilt(rect(20, 38, 120, 14, "#1C4F8C"), -10),
    ),
}


def depth_test() -> str:
    """The self-tapping screw through the wall, into a deep and a shallow hole."""
    scale, wall = 42, screws["m2_grip"]

    def panel(top: int, depth: float, ok: bool) -> str:
        x0, x1 = 250, 250 + wall * scale
        tip = x0 + screws["m2_length"] * scale
        mid, color = top + 150, GREEN if ok else RED
        end = x1 + depth * scale
        mark = (
            line(f"M900 {mid}L940 {mid + 42}L1015 {mid - 48}", "#fff", 22)
            if ok
            else line(
                f"M912 {mid - 42}L996 {mid + 42}M996 {mid - 42}L912 {mid + 42}",
                "#fff",
                22,
            )
        )
        return f"""{rect(x0, top + 20, wall * scale, 260, GREY)}{rect(x1, top + 20, 330, 260, "#8D93A5")}
        <rect x="{x1}" y="{mid - 42}" width="{depth * scale}" height="84" fill="#fff" stroke="{INK}" stroke-width="3"/>
        <rect x="{x0 - 56}" y="{mid - 72}" width="56" height="144" rx="14" fill="{GOLD}" stroke="{INK}" stroke-width="4"/>
        <path d="M{x0} {mid - 32}H{tip - 40}L{tip} {mid}L{tip - 40} {mid + 32}H{x0}Z" fill="{GOLD if ok else RED}" stroke="{INK}" stroke-width="4"/>
        <circle cx="955" cy="{mid}" r="92" fill="{color}"/>{mark}
        {line(f"M{x1} {top + 78}H{end}M{x1} {top + 62}V{top + 94}M{end} {top + 62}V{top + 94}", color, 7)}
        <text x="{(x1 + end) / 2}" y="{top + 58}" fill="{INK}" font-size="42" font-weight="800" text-anchor="middle">T</text>
        <text x="{x1 + 316}" y="{top + 262}" fill="{INK}" font-size="38" font-weight="800" text-anchor="end">Servo</text>"""

    return svg(
        "120 0 960 620",
        "Schraube im Schnitt: oben tiefes Loch, unten zu flaches Loch",
        panel(0, bite + 0.6, True) + panel(310, bite / 2, False),
    )


# Results: (key, label in the summary, planned value or "", choices or [] for a number)
def number(key, label, plan=""):
    return key, label, plan, []


def pick(key, label, *choices, plan=""):
    return key, label, plan, list(choices)


STEPS: list[dict] = [
    {
        "title": "Loch messen: Antriebsseite",
        "pic": "fit_t_drive",
        "take": ["1 Servo ohne Strom", "Zahnstocher", "Messschieber"],
        "do": "Zahnstocher bis zum Boden. Mit dem Nagel markieren. Länge messen.",
        "note": "Nur die 2 markierten Löcher. Der kleinere Wert zählt.",
        "ask": [number("t_drive", "T Antriebsseite")],
    },
    {
        "title": "Loch messen: Buchsenseite",
        "pic": "fit_t_socket",
        "take": ["Servo", "Zahnstocher", "Messschieber"],
        "do": "Servo umdrehen. Genauso messen.",
        "note": "Wieder die 2 markierten Löcher, kleinerer Wert.",
        "ask": [number("t_socket", "T Buchsenseite")],
    },
    {
        "title": "Darf die Schraube rein?",
        "pic": depth_test(),
        "take": ["Deine 2 Werte T"],
        "do": f"Die Schraube {screws['m2_length']:g} mm ragt {bite:g} mm ins Servo.",
        "stop": f"T unter {bite:g} mm: Schraube 2 × {screws['m2_length']:g} nie eindrehen!",
        "ask": [
            pick("t_ok", f"T mindestens {bite:g} mm", "beide Seiten", "nein, zu flach")
        ],
    },
    {
        "title": "Kurzer Ring aufs Servo",
        "pic": "fit_p16_on",
        "tags": {"notch": "Kerbe", "sockets": "Buchsen"},
        "take": ["P16", "Servo"],
        "do": "Von oben aufschieben. Kerbe zu den Buchsen.",
        "picto": ("sleeve", "gleitet von Hand", "klemmt oder wackelt"),
        "ask": [pick("p16_fit", "P16 Sitz", "gut", "klemmt", "wackelt")],
    },
    {
        "title": "Durch die Löcher schauen",
        "pic": "fit_p16_holes",
        "take": ["P16 auf dem Servo"],
        "do": "2 Löcher hier, 2 auf der anderen Seite.",
        "note": "Nur schauen, nicht schrauben.",
        "picto": ("hole", "Löcher genau übereinander", "Loch verdeckt"),
        "ask": [pick("p16_holes", "P16 Löcher", "alle 4 gut", "versetzt")],
    },
    {
        "title": "Langer Ring aufs Servo",
        "pic": "fit_p21_on",
        "tags": {"notch": "Fenster", "sockets": "Buchsen"},
        "take": ["P21", "Servo"],
        "do": "P16 ab. P21 aufschieben. Fenster zu den Buchsen.",
        "picto": ("sleeve", "gleitet von Hand", "klemmt oder wackelt"),
        "ask": [pick("p21_fit", "P21 Sitz", "gut", "klemmt", "wackelt")],
    },
    {
        "title": "Kabel einstecken",
        "pic": "fit_p21_plug",
        "take": ["P21 auf dem Servo", "Servokabel"],
        "do": "Stecker durchs Fenster in die Buchse.",
        "note": "Anderes Kabelende bleibt frei. Kein Strom.",
        "picto": ("cable", "rastet ein, Kabel frei", "stößt an oder knickt"),
        "ask": [pick("p21_plug", "P21 Stecker", "gut", "stößt an", "Kabel knickt")],
    },
    {
        "title": "Lager eindrücken",
        "pic": "fit_p18_in",
        "tags": SIZES,
        "take": ["P18", "1 Lager MF106ZZ"],
        "do": "Am Kerben-Ende anfangen. Breiter Rand zu dir. Am Rand drücken.",
        "note": "Nur mit dem Daumen, kein Hammer.",
        "picto": ("bearing", "stramm, Rand liegt an", "schief oder steht vor"),
    },
    {
        "title": "Lager raus, nächstes Loch",
        "pic": "fit_p18_out",
        "tags": {k: t for k, t in SIZES.items() if k != "notch"},
        "take": ["P18 von hinten", "Holzstab"],
        "do": "Von hinten herausdrücken. Dann ein Loch enger probieren.",
        "note": "Stopp beim ersten Loch: stramm, kein Wackeln, dreht leicht.",
        "ask": [
            pick(
                "p18", "P18 Lagersitz", *SEATS, "keiner", plan=de(prn["bearing_seat_d"])
            )
        ],
    },
    {
        "title": "Schrauben durchstecken",
        "pic": "fit_p22_screws",
        "tags": HOLES,
        "take": ["P22", "Schraube 2 × 6", "Schraube M3 × 6"],
        "do": "Links die dünne, rechts die dicke.",
        "picto": ("bolt", "fällt durch bis zum Kopf", "bleibt stecken"),
        "ask": [
            pick("p22_m2", "P22 Loch M2", "gut", "zu eng", plan=de(prn["m2_clear"])),
            pick("p22_m3", "P22 Loch M3", "gut", "zu eng", plan=de(prn["m3_clear"])),
        ],
    },
    {
        "title": "Einsätze einschmelzen",
        "pic": "fit_p22_iron",
        "tags": HOLES,
        "take": ["P22", "3 Einsätze M3", "Lötkolben"],
        "do": "Einsatz aufsetzen. Langsam gerade eindrücken, bis er bündig ist.",
        "heat": "Heiß! Brille auf, Fenster auf. Danach 5 Minuten abkühlen.",
        "picto": ("insert", "gerade und bündig", "schief"),
    },
    {
        "title": "Einsätze prüfen",
        "pic": "fit_p22_turn",
        "tags": HOLES,
        "take": ["P22, kalt", "Schraube M3 × 6", "Kreuz PH1"],
        "do": "Schraube in jeden Einsatz drehen. Am Kopf ziehen.",
        "note": "Gut: gerade, fest, dreht nicht mit. Den besten ankreuzen.",
        "ask": [
            pick(
                "p22", "P22 Einsatz", *INSERTS, "keiner", plan=de(prn["insert_hole_m3"])
            )
        ],
    },
    {
        "title": "Ringe trennen",
        "pic": "fit_p23",
        "tags": {f"r{i}": t for i, t in enumerate(RINGS)}
        | {f"n{i}": f"{i + 1}" for i in range(5)},
        "take": ["P23", "Seitenschneider"],
        "do": "Stege abknipsen, Reste glätten. Kerben zählen.",
        "note": "Mehr Kerben = dicker.",
    },
    {
        "title": "Scheiben und Ring aufstecken",
        "pic": "fit_p23_on",
        "tags": {"one": "1 Kerbe"},
        "take": ["Servo ohne Ring P21", "2 Scheiben", "Ring mit 1 Kerbe"],
        "do": "Scheiben auf beide Seiten. Ring auf den Stift der Buchsenseite.",
        "note": "Mittelschrauben noch weglassen.",
    },
    {
        "title": "In die Gabel schieben",
        "pic": "fit_p17_in",
        "tags": {"plain": "glatt: Buchsen", "hub": "dick: Antrieb"},
        "take": ["P17", "Servo mit Ring"],
        "do": "Von oben einschieben. Dann den nächstdickeren Ring probieren.",
        "note": "Den dicksten nehmen, der noch leicht Spiel hat.",
        "picto": ("stack", "kleiner Spalt", "großer Spalt oder klemmt"),
        "ask": [pick("p23", "P23 Ring", *RING_NAMES, "keiner")],
    },
    {
        "title": "Antriebsseite schrauben",
        "pic": "fit_p17_drive",
        "tags": {"first": "zuerst"},
        "take": ["5 Schrauben M3 × 6", "Kreuz PH1"],
        "do": "Erst die Mitte, dann 4 außen.",
        "note": "Nur handfest.",
    },
    {
        "title": "Buchsenseite schrauben",
        "pic": "fit_p17_idler",
        "take": [f"4 Schrauben {IDLER}", "Inbus 2,5"],
        "do": "4 Schrauben durch Gabel und Ring in die Scheibe.",
        "note": "Nur handfest. Stößt eine an: aufhören.",
    },
    {
        "title": "Von Hand drehen",
        "pic": "fit_p17_turn",
        "take": ["Gelenk"],
        "do": "Gabel festhalten. Servo langsam hin und her drehen.",
        "stop": "Nie mit Strom drehen!",
        "picto": ("turn", "dreht frei, kippelt nicht", "schleift oder kippelt"),
        "ask": [
            pick("p17_turn", "P17 Drehen", "frei", "schleift"),
            pick("p17_rock", "P17 Kippeln", "nein", "ja"),
        ],
    },
    {
        "title": "Display messen",
        "pic": "fit_p19_size",
        "dims": [("a0", "a1", "A", 90), ("b0", "b1", "B", 90), ("c0", "c1", "C", -80)],
        "take": ["Display", "Messschieber"],
        "do": "A und B: Lochmitte zu Lochmitte. C: Glas bis Bolzenende.",
        "ask": [
            number("lcd_a", "Display A", LCD_W),
            number("lcd_b", "Display B", LCD_H),
            number("lcd_c", "Display C", de(lcd["depth"])),
        ],
    },
    {
        "title": "Display auflegen",
        "pic": "fit_p19_on",
        "take": ["P19", "Display"],
        "do": "4 Bolzen auf die 4 Löcher.",
        "picto": ("flat", "liegt flach, Löcher passen", "kippelt oder versetzt"),
        "ask": [pick("p19", "P19 Display", "gut", "passt nicht", "Display fehlt")],
    },
    {
        "title": "Platine auflegen",
        "pic": "fit_p20_on",
        "take": ["P20", "Platine ohne Strom"],
        "do": f"4 Löcher übereinander. Abstand {DECK} mm.",
        "note": "Noch keine Platine? „fehlt“ ankreuzen, fertig.",
        "picto": ("flat", "liegt flach, Löcher passen", "kippelt oder versetzt"),
        "ask": [pick("p20", "P20 Platine", "gut", "passt nicht", "Platine fehlt")],
    },
]


def tag(x: float, y: float, text: str, size: int = 38) -> str:
    w = len(text) * size * 0.58 + 30
    return f'<rect x="{x - w / 2:.0f}" y="{y - size * 0.72:.0f}" width="{w:.0f}" height="{size * 1.44:.0f}" rx="16" fill="#fff" stroke="{INK}" stroke-width="4"/><text x="{x:.0f}" y="{y + size * 0.36:.0f}" font-size="{size}" font-weight="800" text-anchor="middle" fill="{INK}">{escape(text)}</text>'


def picture(name: str, tags: dict, label: str, dims=(), size: int = 38) -> str:
    if name.startswith("<svg"):
        return name
    spots = LABELS[name]
    w, h = spots["size"]
    buffer = io.BytesIO()
    with Image.open(OUT_DIR / f"img/{name}.png") as image:
        image.convert("RGB").save(buffer, "WEBP", quality=88)
    data = base64.b64encode(buffer.getvalue()).decode()
    marks = ""
    for key, text in tags.items():
        x, y = spots["tags"][key]
        marks += tag(min(x, w - 80), y, text, size)
    for a, b, text, off in dims:
        (x0, y0), (x1, y1) = spots["tags"][a], spots["tags"][b]
        length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        nx, ny = (y1 - y0) / length * off, (x0 - x1) / length * off
        marks += line(f"M{x0} {y0}l{nx} {ny}M{x1} {y1}l{nx} {ny}", RED, 4)
        marks += line(f"M{x0 + nx} {y0 + ny}L{x1 + nx} {y1 + ny}", RED, 7)
        marks += tag((x0 + x1) / 2 + nx, (y0 + y1) / 2 + ny, text, 44)
    return svg(
        f"0 0 {w} {h}",
        label,
        f'<image href="data:image/webp;base64,{data}" width="{w}" height="{h}"/>{marks}',
    )


def field(ask: tuple, where: str) -> str:
    key, label, plan, choices = ask
    hint = f"<small>geplant {plan}</small>" if plan else ""
    if choices:
        body = "".join(
            f'<label><input type="checkbox" data-key="{key}" value="{escape(c)}">{escape(c)}</label>'
            for c in choices
        )
    else:
        body = f'<label><input type="text" inputmode="decimal" data-key="{key}" aria-label="{escape(label)}"> mm</label>'
    return f'<div class="ask {where}"><b>{escape(label)}{hint}</b><span>{body}</span></div>'


def render_step(num: int, s: dict) -> str:
    take = "".join(f"<li>{escape(t)}</li>" for t in s["take"])
    alarm = "".join(
        f'<p class="alarm {kind}">{icon(kind)}{escape(s[kind])}</p>'
        for kind in ("stop", "heat")
        if kind in s
    )
    pictos = ""
    if "picto" in s:
        kind, good, bad = s["picto"]
        pictos = "".join(
            f'<div class="{name}">{svg("0 0 160 100", text, drawing)}<b>{mark} {title}</b><span>{escape(text)}</span></div>'
            for name, mark, title, text, drawing in (
                ("good", "✓", "Gut", good, PICTOS[kind][0]),
                ("bad", "✗", "Nicht gut", bad, PICTOS[kind][1]),
            )
        )
    note = f'<p class="note">{escape(s["note"])}</p>' if "note" in s else ""
    asks = "".join(field(a, "in") for a in s.get("ask", []))
    if not asks:
        asks = f'<div class="ask in"><span><label><input type="checkbox" data-key="done{num}" value="fertig">Fertig</label></span></div>'
    return f"""<article class="step" id="s{num}"><header><strong>{num}</strong><h2>{escape(s["title"])}</h2></header>
    <figure>{picture(s["pic"], s.get("tags", {}), s["title"], s.get("dims", ()))}</figure>
    <div class="side"><ul class="take">{take}</ul><p class="do">{escape(s["do"])}</p>{alarm}{note}
    {f'<div class="pictos">{pictos}</div>' if pictos else ""}</div><footer>{asks}</footer></article>"""


STYLE = """
:root{--ink:#22182C;--gold:#FFB703;--red:#D7263D;--green:#00A859;--line:#DDD8D0}
*{box-sizing:border-box}body{margin:0;background:#F1EEE8;color:var(--ink);font:600 17px/1.3 Sora,system-ui,"Helvetica Neue",Arial,sans-serif;-webkit-print-color-adjust:exact;print-color-adjust:exact}
svg{display:block;max-width:100%}ul{list-style:none;margin:0;padding:0}p,h1,h2{margin:0}
main{max-width:1080px;margin:0 auto;padding:16px}
.step,.cover,.report{background:#fff;border-radius:18px;padding:20px;margin-bottom:18px}
.step{display:grid;grid-template-columns:1.45fr 1fr;gap:10px 20px;align-content:start}
.step header,.step footer{grid-column:1/3}header{display:flex;align-items:center;gap:16px}
header strong{font-size:56px;line-height:1;letter-spacing:-.04em;font-weight:800}h2{font-size:26px}
figure{margin:0;border:2px solid var(--line);border-radius:14px;overflow:hidden;display:flex;align-items:center}figure svg{width:100%;height:100%}
.side{display:flex;flex-direction:column;gap:11px}
.take{display:flex;flex-wrap:wrap;gap:6px}.take li{background:#EAF3FC;border:2px solid var(--ink);border-radius:9px;padding:3px 10px;font-size:15px;font-weight:700}
.do{font-size:20px;font-weight:800;line-height:1.25}.note{border-left:6px solid var(--gold);padding-left:10px}
.icon{width:34px;height:34px;flex:none}.alarm{display:flex;align-items:center;gap:10px;border-radius:10px;padding:9px 12px;font-weight:800;background:var(--red);color:#fff}
.alarm.heat{background:#FFE7AD;color:var(--ink)}.alarm.stop .icon path:first-child{stroke:#fff;stroke-width:3}
.pictos{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:auto}.pictos div{border:3px solid var(--green);border-radius:12px;padding:6px;text-align:center;font-size:14px;line-height:1.2}
.pictos svg{height:78px;margin:0 auto 4px}.pictos b{display:block;color:#007A40;font-size:16px}.pictos .bad{border-color:var(--red)}.pictos .bad b{color:var(--red)}
.step footer{border:3px solid var(--ink);border-radius:12px;padding:8px 14px;display:flex;flex-wrap:wrap;gap:8px 30px}
.ask{display:flex;align-items:center;flex-wrap:wrap;gap:6px 18px}.ask>b small{display:block;font-weight:600;font-size:12px;color:#5A4F64}
.ask span{display:flex;flex-wrap:wrap;gap:6px 16px}.ask label{display:flex;align-items:center;gap:7px;white-space:nowrap;cursor:pointer}
input[type=checkbox]{appearance:none;width:26px;height:26px;margin:0;border:3px solid var(--ink);border-radius:6px;background:#fff;flex:none}input:checked{background:var(--green);box-shadow:inset 0 0 0 4px #fff}
input[type=text]{width:84px;border:0;border-bottom:3px solid var(--ink);border-radius:0;background:none;font:800 20px/1.2 inherit;text-align:center;color:inherit}
.cover .bar{width:150px}.cover h1{font-size:52px;letter-spacing:-.03em;line-height:1.05;margin:14px 0 4px}.cover figure{margin:14px 0}
.cover .alarm{margin-top:10px;font-size:19px}.kit{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}.kit li{border:2px solid var(--ink);border-radius:9px;padding:4px 11px}.cover h2{font-size:20px;margin-top:14px}
.report h1{font-size:38px;letter-spacing:-.02em;margin-bottom:10px}.report .ask{display:grid;grid-template-columns:215px 1fr;border-top:2px solid var(--line);padding:8px 0;font-size:16px}
button{font:800 18px/1 inherit;font-family:inherit;background:var(--gold);border:0;border-radius:30px;padding:15px 24px;margin-top:14px;cursor:pointer;color:inherit}textarea{width:100%;height:9em;margin-top:10px;font:15px/1.4 monospace}
@media(max-width:700px){main{padding:8px}.step,.cover,.report{padding:14px}.step{grid-template-columns:minmax(0,1fr)}.step header,.step footer{grid-column:1}h2{font-size:22px}header strong{font-size:46px}.cover h1{font-size:40px}.report .ask{grid-template-columns:1fr}}
@media print{@page{size:A4;margin:9mm}body{background:#fff;font-size:11.5pt}main{max-width:none;padding:0}button,textarea{display:none}
.step,.cover,.report{border-radius:0;margin:0;padding:0;break-inside:avoid}.cover,.report{height:277mm;break-after:page}.report{break-after:auto}
.step{height:135mm;grid-template-rows:auto minmax(0,1fr) auto;align-content:stretch;overflow:hidden}.step:nth-of-type(odd){margin-bottom:3mm;padding-bottom:3mm;border-bottom:1px dashed #999;height:139mm}.step:nth-of-type(even){break-after:page}
header strong{font-size:44px}h2{font-size:22px}.do{font-size:17px}figure{min-height:0}.pictos svg{height:62px}.report .ask{padding:6px 0;font-size:11pt}}
"""

SCRIPT = """
const KEY='bunny_fit_check',all=[...document.querySelectorAll('[data-key]')];
let state;try{state=JSON.parse(localStorage.getItem(KEY))||{}}catch{state={}}
function show(){all.forEach(e=>{const v=state[e.dataset.key]||'';if(e.type==='checkbox')e.checked=v===e.value;else if(e!==document.activeElement)e.value=v})}
all.forEach(e=>e.addEventListener('input',()=>{state[e.dataset.key]=e.type==='checkbox'?(e.checked?e.value:''):e.value;try{localStorage.setItem(KEY,JSON.stringify(state))}catch{}show()}));
document.querySelector('button').onclick=()=>{const t=document.querySelector('textarea');
 t.value=[...document.querySelectorAll('.report .ask')].map(r=>r.dataset.name+': '+(state[r.querySelector('[data-key]').dataset.key]||'offen')).join('\\n');t.hidden=false;t.select();document.execCommand('copy')};
show();
"""


def build() -> str:
    steps = "\n".join(render_step(i, s) for i, s in enumerate(STEPS, 1))
    steps = steps.replace(" × ", "\u00a0×\u00a0")
    report = "".join(
        field(a, "out").replace("<div ", f'<div data-name="{escape(a[1])}" ', 1)
        for s in STEPS
        for a in s.get("ask", [])
    )
    kit = "".join(
        f"<li>{t}</li>"
        for t in (
            "1 Servo + 2 Scheiben",
            "Servokabel",
            "1 Lager MF106ZZ",
            "3 Einsätze M3",
            "5 Schrauben M3 × 6",
            f"4 Schrauben {IDLER}",
            "1 Schraube 2 × 6",
            "Display",
            "Messschieber",
            "Zahnstocher",
            "Holzstab",
            "Lötkolben",
            "Kreuz PH1",
            "Inbus 2,5",
            "Seitenschneider",
        )
    )
    parts = {f"P{i}": f"P{i}" for i in range(16, 24)}
    return f"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>B.U.N.N.Y. Passprobe</title><style>{STYLE}</style></head><body><main>
<section class="cover"><div class="bar">{TRMK_WORDMARK_SVG}</div><h1>Passprobe</h1><p>{len(STEPS)} Schritte, von 1 bis {len(STEPS)}. Pro Schritt 1 Kreuz oder 1 Zahl.</p>
<figure>{picture("fit_all", parts, "Alle Testteile mit Nummer", size=30)}</figure>
<h2>Bereitlegen</h2><ul class="kit">{kit}</ul>
<p class="alarm stop">{icon("stop")}Servo nie an Strom. Nur mit der Hand drehen.</p>
<p class="alarm stop">{icon("stop")}Schraube 2 × 6 nicht ins Servo drehen.</p></section>
{steps}
<section class="report"><h1>Das meldest du zurück</h1>{report}<button>Als Text kopieren</button><textarea hidden aria-label="Ergebnis als Text"></textarea></section>
</main><script>{SCRIPT}</script></body></html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", action="store_true")
    if parser.parse_args().render:
        script = ROOT / "tools/cad/render_fit_check.py"
        subprocess.run(
            ["blender", "--background", "--python-exit-code", "1", "--python", script],
            check=True,
            stdout=subprocess.DEVNULL,
        )
    LABELS.update(json.loads((OUT_DIR / "img/fit_labels.json").read_text()))
    page = OUT_DIR / "fit-check.html"
    page.write_text(build(), encoding="utf-8")
    print(f"wrote {page}")
    if browser := shutil.which(CHROME) or shutil.which("chromium"):
        pdf = page.with_suffix(".pdf")
        subprocess.run(
            [
                browser,
                "--headless",
                "--no-pdf-header-footer",
                f"--print-to-pdf={pdf}",
                page.as_uri(),
            ],
            check=True,
            capture_output=True,
        )
        print(f"wrote {pdf}")


LABELS: dict = {}

if __name__ == "__main__":
    main()
