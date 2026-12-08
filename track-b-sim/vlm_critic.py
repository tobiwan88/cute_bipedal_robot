#!/usr/bin/env python3
"""Visual-Eureka video/sheet critic & side-by-side comparator (Loop 1)."""
import argparse
import base64
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
RUBRIC = HERE / "skill_rubric.json"
SKILLS = ("stand", "squat", "walk", "turn", "bounce", "run")


def _find_telemetry(media_path):
    p = Path(media_path)
    stem = p.stem[:-6] if p.stem.endswith("_sheet") else p.stem
    for cand in (
        p.with_name(f"{stem}_telemetry.json"),
        p.with_name("telemetry.json"),
    ):
        if cand.exists():
            return cand
    return None


def score_video_telemetry(telem):
    """Score per-skill 18s showcase telemetry on a 1-10 scale aligned with skill_rubric.json."""
    sk = telem["skills"]
    scores = {}
    for name in SKILLS:
        r = sk[name]
        s = 10.0 - 4.0 * min(2, int(r["falls"]))
        if name == "stand":
            s -= min(4.0, r["dist_m"] * 25.0)
            s -= min(2.5, max(0.0, r["power_w"] - 1.5) * 0.5)
            s -= min(1.5, r["h_err_mm"] / 8.0)
            s -= min(1.5, r["hdg_deg"] / 8.0)
        elif name == "squat":
            # Target crouch ~48 mm drop (z: 255 -> ~207 mm) with minimal drift.
            s -= min(4.5, max(0.0, 42.0 - r["crouch_depth_mm"]) / 8.0)
            s -= min(3.0, r["dist_m"] * 12.0)
            s -= min(1.5, max(0.0, r["h_err_mm"] - 4.0) / 8.0)
            s -= min(1.0, r["hdg_deg"] / 10.0)
        elif name == "walk":
            # 3.5 s at ~0.20 m/s -> ~0.50-0.75 m net progress, low heading error.
            s -= min(4.0, max(0.0, 0.45 - r["dist_m"]) * 9.0)
            s -= min(2.5, r["v_err"] / 0.08)
            s -= min(2.0, r["hdg_deg"] / 12.0)
            s -= min(1.0, r["h_err_mm"] / 18.0)
        elif name == "turn":
            s -= min(3.5, max(0.0, r["dist_m"] - 0.16) * 8.0)
            s -= min(3.0, r["hdg_deg"] / 12.0)
            s -= min(2.5, r["v_err"] / 0.10)
        elif name == "bounce":
            # Target ~32 mm amplitude -> ~55-64 mm peak-to-peak z oscillation in place.
            s -= min(4.5, max(0.0, 48.0 - r["bounce_pp_mm"]) / 9.0)
            s -= min(3.0, max(0.0, r["dist_m"] - 0.08) * 10.0)
            s -= min(1.5, r["hdg_deg"] / 10.0)
        elif name == "run":
            # 3.0 s at 0.40 m/s -> ~1.0-1.2 m in 3 s clip.
            s -= min(4.0, max(0.0, 0.95 - r["dist_m"]) * 5.0)
            s -= min(2.5, r["v_err"] / 0.10)
            s -= min(2.0, r["hdg_deg"] / 12.0)
        scores[name] = round(float(np.clip(s, 1.0, 10.0)), 2)
    return {
        "label": telem.get("label", "unknown"),
        "scores": scores,
        "mean_score": round(float(np.mean(list(scores.values()))), 2),
        "skills": sk,
    }


def _banner_png(path, width, text, color):
    img = Image.new("RGB", (width, 26), (18, 20, 26))
    draw = ImageDraw.Draw(img)
    draw.text((10, 6), text, fill=color)
    img.save(path)


def make_compare_video(video_a, video_b, out_mp4, blind=False):
    tag_a = "[A]" if blind else f"[A] {Path(video_a).stem}"
    tag_b = "[B]" if blind else f"[B] {Path(video_b).stem}"
    out = Path(out_mp4)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        ba = Path(tmp) / "a.png"
        bb = Path(tmp) / "b.png"
        _banner_png(ba, 640, tag_a, (255, 225, 100))
        _banner_png(bb, 640, tag_b, (110, 230, 255))
        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_a), "-i", str(video_b),
            "-loop", "1", "-t", "18", "-i", str(ba),
            "-loop", "1", "-t", "18", "-i", str(bb),
            "-filter_complex", "[2:v][0:v]vstack=inputs=2[va];[3:v][1:v]vstack=inputs=2[vb];[va][vb]hstack=inputs=2[v]",
            "-map", "[v]", "-shortest",
            "-an", "-vcodec", "libx264", "-pix_fmt", "yuv420p", "-crf", "22",
            str(out),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg hstack failed: {res.stderr}")
    print(f"wrote side-by-side comparison video: {out} ({out.stat().st_size/1024:.0f} KB)")
    return out


def build_prompt(media_a, media_b=None, compare_video=None, metrics_text="", telem_a=None, telem_b=None):
    rubric = json.loads(RUBRIC.read_text())
    lines = [
        "Rate B.U.N.N.Y.'s movements on a 1-10 scale (mapped from this 1-5 rubric criteria: 1-2 poor, 3-4 weak, 5-6 acceptable, 7-8 good/natural, 9-10 S+ lifelike & crisp).",
        f"Rubric: {RUBRIC}",
        f"Note: {rubric['notes']}",
        "",
        "Skills & Criteria:",
    ]
    for name, info in rubric["skills"].items():
        lines.append(f"- {name.upper()}: {info['description']}")
        lines.append(f"  Primary Challenge: {info['primary_challenge']} | Rate: {info['what_to_rate']}")
    if telem_a:
        lines += ["", f"Video A Companion Telemetry ({telem_a}):", Path(telem_a).read_text().strip()]
    if telem_b:
        lines += ["", f"Video B Companion Telemetry ({telem_b}):", Path(telem_b).read_text().strip()]
    if metrics_text:
        lines += ["", "Measured Telemetry:", metrics_text.strip()]
    if media_b or compare_video:
        lines += ["", "Video Inspection Instructions:"]
        if compare_video:
            lines.append(f"1. Call read_file directly on the synchronized side-by-side comparison MP4: {compare_video}")
        lines.append(f"2. Optionally inspect individual media: A={media_a}" + (f", B={media_b}" if media_b else ""))
        lines.append(
            "Output: 1-10 scores for A and B on each of the 6 skills (STAND, SQUAT, WALK, TURN, BOUNCE, RUN), "
            "pairwise winner per skill, overall winner, mean score, and top 3 physics/reward fixes for any skill < 8."
        )
    else:
        lines += [
            "",
            f"Inspect video/media via read_file: {media_a}",
            "Output: 1-10 score + 1-sentence visual justification for each of the 6 skills, mean score, plus the top 3 concrete physical reasons movements still look robotic/unnatural and specific fixes.",
        ]
    return "\n".join(lines)


def run_mlx(prompt, images, model_id):
    try:
        from mlx_vlm import generate, load
        from mlx_vlm.prompt_utils import apply_chat_template
    except ImportError as exc:
        raise SystemExit(
            "mlx-vlm is not installed. Install on Apple Silicon with: "
            "uv pip install --python .venv/bin/python mlx-vlm"
        ) from exc
    model, processor = load(model_id)
    formatted = apply_chat_template(processor, model.config, prompt, num_images=len(images))
    out = generate(model, processor, formatted, images, max_tokens=800, verbose=False)
    print(out.text if hasattr(out, "text") else out)


def run_gemini(prompt, video_path, model_id="gemini-4-hydrogen"):
    try:
        from google import genai
    except ImportError as exc:
        raise SystemExit(
            "google-genai is not installed. Install with: "
            "uv pip install --python .venv/bin/python google-genai"
        ) from exc
    p = Path(video_path)
    mime = "video/mp4" if p.suffix.lower() == ".mp4" else "image/png"
    kind = "video" if mime.startswith("video/") else "image"
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    client = genai.Client()
    interaction = client.interactions.create(
        model=model_id,
        input=[
            {"type": kind, "data": b64, "mime_type": mime},
            {"type": "text", "text": prompt},
        ],
    )
    print(interaction.output_text or "")


def _run_heuristic(media_a, media_b):
    ta = _find_telemetry(media_a)
    if not ta:
        raise SystemExit(f"missing companion *_telemetry.json for {media_a}; re-render with record_policy.py")
    ra = score_video_telemetry(json.loads(ta.read_text()))
    stem_a = Path(media_a).stem[:-6] if Path(media_a).stem.endswith("_sheet") else Path(media_a).stem
    out_a = Path(media_a).with_name(f"{stem_a}_video_score.json")
    out_a.write_text(json.dumps(ra, indent=2) + "\n")

    if not media_b:
        print(f"=== Video Telemetry Score (1-10): {ra['label']} (mean {ra['mean_score']:.2f}/10) ===")
        for sk in SKILLS:
            r = ra["skills"][sk]
            print(
                f"  {sk:7s}: {ra['scores'][sk]:4.1f}/10 | dist={r['dist_m']:5.2f}m hdg={r['hdg_deg']:4.1f}deg "
                f"pwr={r['power_w']:5.2f}W crouch={r['crouch_depth_mm']:4.1f}mm bounce_pp={r['bounce_pp_mm']:4.1f}mm falls={r['falls']}"
            )
        print(f"wrote {out_a}")
        return

    tb = _find_telemetry(media_b)
    if not tb:
        raise SystemExit(f"missing companion *_telemetry.json for {media_b}; re-render with record_policy.py")
    rb = score_video_telemetry(json.loads(tb.read_text()))
    print(f"=== Pairwise Video Telemetry Score (1-10): A={ra['label']} vs B={rb['label']} ===")
    print(f"{'skill':7s} {'A_10':>6s} {'B_10':>6s} {'delta':>7s} {'winner':>7s}")
    for sk in SKILLS:
        sa, sb = ra["scores"][sk], rb["scores"][sk]
        win = "A" if sa > sb + 0.25 else ("B" if sb > sa + 0.25 else "TIE")
        print(f"{sk:7s} {sa:6.2f} {sb:6.2f} {sb - sa:+7.2f} {win:>7s}")
    win_all = "B" if rb["mean_score"] > ra["mean_score"] else "A"
    print(f"MEAN   : A={ra['mean_score']:.2f}/10  B={rb['mean_score']:.2f}/10  delta={rb['mean_score'] - ra['mean_score']:+.2f}  winner={win_all}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("media_a", type=str, help="MP4 video or contact sheet PNG for policy A")
    p.add_argument("--media-b", "--sheet-b", dest="media_b", type=str, default=None, help="MP4 video or contact sheet PNG for policy B")
    p.add_argument("--compare-video", type=str, default=None, help="Output synchronized side-by-side MP4 path")
    p.add_argument("--blind", action="store_true", help="Use neutral [A]/[B] overlays in --compare-video")
    p.add_argument("--metrics", type=str, default="")
    p.add_argument("--backend", choices=("prompt", "heuristic", "mlx", "gemini"), default="prompt")
    p.add_argument("--model", type=str, default=None)
    args = p.parse_args()

    compare_out = None
    if args.compare_video:
        if not args.media_b:
            raise SystemExit("--compare-video requires --media-b")
        compare_out = make_compare_video(args.media_a, args.media_b, args.compare_video, blind=args.blind)

    if args.backend == "heuristic":
        _run_heuristic(args.media_a, args.media_b)
        return

    metrics_text = Path(args.metrics).read_text() if args.metrics and Path(args.metrics).exists() else args.metrics
    ta = _find_telemetry(args.media_a)
    tb = _find_telemetry(args.media_b) if args.media_b else None
    prompt = build_prompt(args.media_a, args.media_b, compare_video=compare_out, metrics_text=metrics_text, telem_a=ta, telem_b=tb)
    if args.backend == "prompt":
        print(prompt)
    elif args.backend == "gemini":
        media = str(compare_out) if compare_out else args.media_a
        run_gemini(prompt, media, model_id=args.model or "gemini-4-hydrogen")
    else:
        imgs = [args.media_a] + ([args.media_b] if args.media_b else [])
        run_mlx(prompt, imgs, args.model or "mlx-community/Qwen3-VL-8B-Instruct-4bit")


if __name__ == "__main__":
    main()
