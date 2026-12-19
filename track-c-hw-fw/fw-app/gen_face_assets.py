#!/usr/bin/env python3
"""Generate bny_face_assets_gen.hpp (RGB565 face parts) for the display renderer.

Assets are composed from parts, not whole faces: one blank head plus eyes
(open/half/closed/happy), nose, mouths (w / open) and blush. Parts come from
assets/face/sheet_parts.png (dark background, keyed to alpha); happy eyes and
the open mouth come from sheet_happy.png cell 1 (cream head background, keyed
by a feature mask). Placements and sizes are measured from assembled reference
cells (sheet_wink_1, sheet_sleep_3/4, sheet_happy_1) as fractions of the head
box, then scaled to the canonical head sprite. Also writes review PNGs
(split crops, parts, composed 320x240 frames) to assets/face/out/ (gitignored). Source sheets (`sheet_parts.png`,
`sheet_wink/happy/sleep.png`, 4x2 grids on `#101014`) are the only hand-owned inputs;
re-pick a reference cell in `ref_parts()` if a placement reads wrong on the panel.
Pillow only; connected components are a small two-pass union-find below.
"""

import argparse
import sys
from pathlib import Path

try:
    from PIL import Image, ImageChops
except ImportError:
    sys.exit(
        "gen_face_assets.py needs Pillow: pip install pillow (or .venv/bin/python)"
    )

RESAMPLE = Image.Resampling.LANCZOS

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets" / "face"
OUT_H = HERE / "include" / "bny_face_assets_gen.hpp"
BOX = (296, 216)  # head fit box inside the 320x240 frame
BG = (16, 16, 20)  # sheet background; quantizes to the renderer's bg 0x1082
FRAME = (320, 240)
THRESH = 40  # max-channel above this counts as head (bg max is 20)


def pixels(im):
    get = getattr(im, "get_flattened_data", im.getdata)
    return list(get())


def channels(im):
    r, g, b = im.split()
    mx = ImageChops.lighter(ImageChops.lighter(r, g), b)
    mn = ImageChops.darker(ImageChops.darker(r, g), b)
    return r, g, b, mx, mn


def mask_dark(im, thr=THRESH):
    return channels(im)[3].point(lambda v: 255 if v > thr else 0)


def mask_pink(im):
    r, g, b, _, _ = channels(im)
    return ImageChops.multiply(
        r.point(lambda v: 255 if v > 175 else 0),
        ImageChops.multiply(
            ImageChops.difference(r, g).point(lambda v: 255 if v > 35 else 0),
            ImageChops.difference(r, b).point(lambda v: 255 if v > 12 else 0),
        ),
    )


def mask_brown(im):
    _, _, _, mx, mn = channels(im)
    sat = ImageChops.difference(mx, mn).point(lambda v: 255 if v > 28 else 0)
    dark = mx.point(lambda v: 255 if THRESH < v < 190 else 0)
    return ImageChops.multiply(sat, dark)


def alpha_dark(im):
    """Alpha for parts on the dark sheet background: ramp between bg and part."""
    return channels(im)[3].point(
        lambda v: 0 if v <= 32 else 255 if v >= 70 else (v - 32) * 255 // 38
    )


def alpha_feature(im):
    """Alpha for parts on the cream head: saturated or dark pixels are opaque."""
    _, _, _, mx, mn = channels(im)
    sat = ImageChops.difference(mx, mn).point(
        lambda v: 0 if v <= 25 else 255 if v >= 70 else (v - 25) * 255 // 45
    )
    dark = mx.point(
        lambda v: 255 if v <= 150 else 0 if v >= 215 else (215 - v) * 255 // 65
    )
    return ImageChops.lighter(sat, dark)


def comps(mask, rgb=None):
    """Connected components (4-connectivity) of a 0/255 mask: box, area, center, mean color."""
    w, h = mask.size
    data = pixels(mask)
    rgb_data = pixels(rgb) if rgb else None
    labels = [-1] * (w * h)
    parent = []

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for y in range(h):
        base = y * w
        for x in range(w):
            i = base + x
            if not data[i]:
                continue
            left = labels[i - 1] if x > 0 else -1
            top = labels[i - w] if y > 0 else -1
            if left < 0 and top < 0:
                labels[i] = len(parent)
                parent.append(len(parent))
            elif top < 0:
                labels[i] = left
            elif left < 0:
                labels[i] = top
            else:
                labels[i] = left
                ra, rb = find(left), find(top)
                if ra != rb:
                    parent[rb] = ra
    stats = {}
    for y in range(h):
        base = y * w
        for x in range(w):
            i = base + x
            lab = labels[i]
            if lab < 0:
                continue
            s = stats.get(find(lab))
            if s is None:
                s = stats[find(lab)] = [x, y, x, y, 0, 0, 0, 0]
            s[0] = min(s[0], x)
            s[1] = min(s[1], y)
            s[2] = max(s[2], x)
            s[3] = max(s[3], y)
            s[4] += 1
            if rgb_data:
                px = rgb_data[i]
                s[5] += px[0]
                s[6] += px[1]
                s[7] += px[2]
    out = []
    for x0, y0, x1, y1, area, sr, sg, sb in stats.values():
        out.append(
            {
                "box": (x0, y0, x1 + 1, y1 + 1),
                "area": area,
                "cx": (x0 + x1 + 1) / 2,
                "cy": (y0 + y1 + 1) / 2,
                "mean": (sr / area, sg / area, sb / area) if area else (0, 0, 0),
            }
        )
    return sorted(out, key=lambda c: c["area"], reverse=True)


def spans(flags):
    out, i, n = [], 0, len(flags)
    while i < n:
        if flags[i]:
            j = i
            while j < n and flags[j]:
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def split_cells(im):
    """4x2 tight head crops, row-major, split at the empty gutter midpoints."""
    w, h = im.size
    data = pixels(mask_dark(im))
    col_any = [False] * w
    row_any = [False] * h
    for y in range(h):
        base = y * w
        for x in range(w):
            if data[base + x]:
                col_any[x] = True
                row_any[y] = True
    cols, rows = spans(col_any), spans(row_any)
    if len(cols) != 4 or len(rows) != 2:
        raise SystemExit(f"expected 4x2 grid, got cols={cols} rows={rows}")
    xb = [0] + [(cols[i][1] + cols[i + 1][0]) // 2 for i in range(3)] + [w]
    yb = [0, (rows[0][1] + rows[1][0]) // 2, h]
    cells = []
    for r in range(2):
        for c in range(4):
            cell = im.crop((xb[c], yb[r], xb[c + 1], yb[r + 1]))
            bbox = mask_dark(cell).getbbox()
            if bbox is None:
                raise SystemExit("empty cell")
            cells.append((r * 4 + c + 1, cell.crop(bbox)))
    return cells


def rgb565(px):
    r, g, b = px
    return (
        (((r * 31 + 127) // 255) << 11)
        | (((g * 63 + 127) // 255) << 5)
        | ((b * 31 + 127) // 255)
    )


def keyed(im, alpha):
    out = im.convert("RGBA")
    out.putalpha(alpha)
    return out


def prep_part(rgba, tw, th):
    """Resize a keyed part; return (premultiplied RGB565 list, alpha list, straight preview)."""
    r, g, b, a = rgba.split()
    prem = Image.merge("RGB", tuple(ImageChops.multiply(c, a) for c in (r, g, b)))
    prem = prem.resize((tw, th), RESAMPLE)
    alpha = a.resize((tw, th), RESAMPLE)
    vals = [rgb565(px) for px in pixels(prem)]
    return vals, pixels(alpha), rgba.resize((tw, th), RESAMPLE)


def placement(box, ref_w, ref_h, head_w, head_h):
    """Reference bbox -> (x, y, w, h) relative to the canonical head sprite."""
    tw = max(2, round((box[2] - box[0]) / ref_w * head_w))
    th = max(2, round((box[3] - box[1]) / ref_h * head_h))
    cx = (box[0] + box[2]) / 2 / ref_w * head_w
    cy = (box[1] + box[3]) / 2 / ref_h * head_h
    return (round(cx - tw / 2), round(cy - th / 2), tw, th)


def pick(cs, n, what):
    cs = sorted(cs, key=lambda c: c["area"], reverse=True)[:n]
    if len(cs) != n:
        raise SystemExit(f"{what}: expected {n}, got {len(cs)}")
    return sorted(cs, key=lambda c: c["cx"])


def ref_parts(sheets):
    """Measure part boxes (in reference-crop pixels) from assembled cells."""
    refs = {}
    wink = sheets["sheet_wink.png"][1]
    W, H = wink.size
    brown = [c for c in comps(mask_brown(wink), wink) if c["area"] > 30]
    refs["eye_open"] = pick([c for c in brown if c["cy"] < H * 0.6], 2, "open eyes")
    # The w mouth's brown component includes the tick up to the nose; measure
    # only the line below the nose (y > 0.68H) so its height stays shallow.
    sub = mask_brown(wink).crop(
        (W * 35 // 100, H * 68 // 100, W * 65 // 100, H * 78 // 100)
    )
    bb = sub.getbbox()
    if bb is None:
        raise SystemExit("w mouth: empty region")
    mbox = (
        bb[0] + W * 35 // 100,
        bb[1] + H * 68 // 100,
        bb[2] + W * 35 // 100,
        bb[3] + H * 68 // 100,
    )
    refs["mouth_w"] = [
        {
            "box": mbox,
            "cx": (mbox[0] + mbox[2]) / 2,
            "cy": (mbox[1] + mbox[3]) / 2,
            "area": 10**9,
        }
    ]
    pink = [c for c in comps(mask_pink(wink), wink) if c["area"] > 30]
    refs["nose"] = pick(
        [c for c in pink if W * 0.4 < c["cx"] < W * 0.6 and c["cy"] < H * 0.68],
        1,
        "nose",
    )
    refs["blush"] = pick(
        [
            c
            for c in pink
            if c["cy"] > H * 0.6 and (c["cx"] < W * 0.35 or c["cx"] > W * 0.65)
        ],
        2,
        "blush",
    )
    for name, cell, want in [("eye_half", 3, 2), ("eye_closed", 4, 2)]:
        crop = sheets["sheet_sleep.png"][cell]
        _cw, ch = crop.size
        cs = [
            c
            for c in comps(mask_brown(crop), crop)
            if c["area"] > 60 and c["cy"] < ch * 0.65
        ]
        refs[name] = pick(cs, want, name)
    happy = sheets["sheet_happy.png"][1]
    W, H = happy.size
    brown = [c for c in comps(mask_brown(happy), happy) if c["area"] > 30]
    refs["eye_happy"] = pick([c for c in brown if c["cy"] < H * 0.6], 2, "happy eyes")
    feat = [
        c
        for c in comps(ImageChops.lighter(mask_brown(happy), mask_pink(happy)), happy)
        if c["area"] > 100
    ]
    refs["mouth_open"] = pick(
        [c for c in feat if W * 0.4 < c["cx"] < W * 0.6 and c["cy"] > H * 0.6],
        1,
        "open mouth",
    )
    return refs


def sheet_parts(im):
    """Named part crops (RGBA, dark-keyed) from sheet_parts.png."""
    W, _H = im.size
    cs = [c for c in comps(mask_dark(im), im) if c["area"] >= 60]
    head_c = cs[0]
    rest = cs[1:]

    def is_pink(c):
        r, g, _ = c["mean"]
        return r > 150 and r - g > 40

    pink = [c for c in rest if is_pink(c)]
    if len(pink) != 3:
        raise SystemExit(f"parts sheet: expected 3 pink parts, got {len(pink)}")
    nose_c = min(pink, key=lambda c: c["cy"])
    blush_cs = sorted((c for c in pink if c is not nose_c), key=lambda c: c["cx"])
    mouth_cs = [
        c
        for c in rest
        if not is_pink(c) and c["box"][3] - c["box"][1] < 40 and c["cx"] > W * 0.7
    ]
    if len(mouth_cs) != 1:
        raise SystemExit(f"parts sheet: expected 1 w mouth, got {len(mouth_cs)}")
    eye_cs = sorted(
        (
            c
            for c in rest
            if c["area"] > 1000 and not is_pink(c) and c is not mouth_cs[0]
        ),
        key=lambda c: c["cy"],
    )
    if len(eye_cs) != 6:
        raise SystemExit(f"parts sheet: expected 6 eyes, got {len(eye_cs)}")
    tiny = [c for c in rest if c["area"] < 300]

    def eye_crop(c):
        x0, y0, x1, y1 = c["box"]
        for t in tiny:  # brow ticks / lash tips belonging to this eye
            if x0 - 15 <= t["cx"] <= x1 + 15 and y0 - 30 <= t["cy"] <= y1:
                x0, y0 = min(x0, t["box"][0]), min(y0, t["box"][1])
                x1, y1 = max(x1, t["box"][2]), max(y1, t["box"][3])
        crop = im.crop((x0, y0, x1, y1))
        return keyed(crop, alpha_dark(crop))

    parts = {"head": im.crop(head_c["box"]), "nose": None, "mouth_w": None}
    for name, pair in [
        ("eye_open", eye_cs[0:2]),
        ("eye_half", eye_cs[2:4]),
        ("eye_closed", eye_cs[4:6]),
    ]:
        pair = sorted(pair, key=lambda c: c["cx"])
        parts[name + "_l"] = eye_crop(pair[0])
        parts[name + "_r"] = eye_crop(pair[1])
    for name, c in [
        ("nose", nose_c),
        ("mouth_w", mouth_cs[0]),
        ("blush_l", blush_cs[0]),
        ("blush_r", blush_cs[1]),
    ]:
        crop = im.crop(c["box"])
        parts[name] = keyed(crop, alpha_dark(crop))
    return parts


def main():
    sheets = {}
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=ASSETS / "out")
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    (out_dir / "parts").mkdir(parents=True, exist_ok=True)

    for name in ("sheet_wink.png", "sheet_happy.png", "sheet_sleep.png"):
        cells = split_cells(Image.open(ASSETS / name).convert("RGB"))
        sheets[name] = dict(cells)
        for idx, crop in cells:
            crop.save(out_dir / f"{name[:-4]}_{idx}.png")
    parts_im = Image.open(ASSETS / "sheet_parts.png").convert("RGB")

    refs = ref_parts(sheets)
    parts = sheet_parts(parts_im)
    happy = sheets["sheet_happy.png"][1]
    for side, ref in zip(("l", "r"), refs["eye_happy"]):
        crop = happy.crop(ref["box"])
        parts[f"eye_happy_{side}"] = keyed(crop, alpha_feature(crop))
    mref = refs["mouth_open"][0]
    mcrop = happy.crop(mref["box"])
    parts["mouth_open"] = keyed(mcrop, alpha_feature(mcrop))

    head_src = parts.pop("head")
    s = min(BOX[0] / head_src.width, BOX[1] / head_src.height)
    head = head_src.resize(
        (round(head_src.width * s), round(head_src.height * s)), RESAMPLE
    )
    HW, HH = head.size
    head.save(out_dir / "parts" / "head.png")

    # part name -> (reference box list index or single, ref crop size)
    ref_for = {
        "eye_open_l": (refs["eye_open"][0], sheets["sheet_wink.png"][1].size),
        "eye_open_r": (refs["eye_open"][1], sheets["sheet_wink.png"][1].size),
        "eye_half_l": (refs["eye_half"][0], sheets["sheet_sleep.png"][3].size),
        "eye_half_r": (refs["eye_half"][1], sheets["sheet_sleep.png"][3].size),
        "eye_closed_l": (refs["eye_closed"][0], sheets["sheet_sleep.png"][4].size),
        "eye_closed_r": (refs["eye_closed"][1], sheets["sheet_sleep.png"][4].size),
        "eye_happy_l": (refs["eye_happy"][0], happy.size),
        "eye_happy_r": (refs["eye_happy"][1], happy.size),
        "nose": (refs["nose"][0], sheets["sheet_wink.png"][1].size),
        "mouth_w": (refs["mouth_w"][0], sheets["sheet_wink.png"][1].size),
        "mouth_open": (mref, happy.size),
        "blush_l": (refs["blush"][0], sheets["sheet_wink.png"][1].size),
        "blush_r": (refs["blush"][1], sheets["sheet_wink.png"][1].size),
    }
    placed = {}
    for name, (ref, (rw, rh)) in ref_for.items():
        x, y, tw, th = placement(ref["box"], rw, rh, HW, HH)
        vals, alphas, preview = prep_part(parts[name], tw, th)
        placed[name] = (x, y, tw, th, vals, alphas)
        preview.save(out_dir / "parts" / f"{name}.png")

    def compose(eye_l, eye_r, mouth):
        frame = Image.new("RGBA", FRAME, BG + (255,))
        ox, oy = (FRAME[0] - HW) // 2, (FRAME[1] - HH) // 2
        frame.paste(head, (ox, oy))
        for name in ("blush_l", "blush_r", "nose", mouth, eye_l, eye_r):
            x, y, _tw, _th, _, _ = placed[name]
            frame.alpha_composite(
                Image.open(out_dir / "parts" / f"{name}.png"), (ox + x, oy + y)
            )
        return frame.convert("RGB")

    compose("eye_open_l", "eye_open_r", "mouth_w").save(out_dir / "frame_idle.png")
    compose("eye_half_l", "eye_half_r", "mouth_w").save(out_dir / "frame_focus.png")
    compose("eye_closed_l", "eye_closed_r", "mouth_w").save(out_dir / "frame_sleep.png")
    compose("eye_closed_l", "eye_closed_r", "mouth_w").save(out_dir / "frame_blink.png")
    compose("eye_happy_l", "eye_happy_r", "mouth_open").save(
        out_dir / "frame_happy.png"
    )

    lines = [
        "// GENERATED by gen_face_assets.py from assets/face/sheet_*.png. Do not edit.",
        "#pragma once",
        "#include <array>",
        "#include <cstdint>",
        "namespace bny {",
        f"inline constexpr int kHeadW = {HW};",
        f"inline constexpr int kHeadH = {HH};",
    ]
    hvals = [rgb565(px) for px in pixels(head)]
    lines.append(f"inline constexpr std::array<uint16_t, {len(hvals)}> kHead = {{")
    for i in range(0, len(hvals), 16):
        lines.append("    " + ", ".join(f"0x{v:04X}" for v in hvals[i : i + 16]) + ",")
    lines.append("};")
    for name, (x, y, tw, th, vals, alphas) in placed.items():
        cap = "".join(w.title() for w in name.split("_"))
        lines.append(f"inline constexpr int kPart{cap}X = {x};")
        lines.append(f"inline constexpr int kPart{cap}Y = {y};")
        lines.append(f"inline constexpr int kPart{cap}W = {tw};")
        lines.append(f"inline constexpr int kPart{cap}H = {th};")
        lines.append(
            f"inline constexpr std::array<uint16_t, {len(vals)}> kPart{cap} = {{"
        )
        for i in range(0, len(vals), 16):
            lines.append(
                "    " + ", ".join(f"0x{v:04X}" for v in vals[i : i + 16]) + ","
            )
        lines.append("};")
        lines.append(
            f"inline constexpr std::array<uint8_t, {len(alphas)}> kPart{cap}Alpha = {{"
        )
        for i in range(0, len(alphas), 24):
            lines.append("    " + ", ".join(str(v) for v in alphas[i : i + 24]) + ",")
        lines.append("};")
    lines.append("}  // namespace bny")
    OUT_H.write_text("\n".join(lines) + "\n")
    total = len(hvals) * 2 + sum(len(p[4]) * 3 for p in placed.values())
    print(f"wrote {OUT_H} (head {HW}x{HH}, {len(placed)} parts, {total} B) + {out_dir}")


if __name__ == "__main__":
    main()
