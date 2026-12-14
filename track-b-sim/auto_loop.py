#!/usr/bin/env python3
"""Automated 3-tier Champion/Challenger RL + Gemini Video-Critic loop for B.U.N.N.Y.

Loop per round:
  1. Train Challenger PPO policy (resume from Champion, using current reward_config).
  2. Render 18 s full-assembly showcase MP4s on flat + target terrain.
  3. Tier 1 (Telemetry): score showcase telemetry + check survival/falls/regression.
  4. Tier 2 (Decisions API): blind [A] vs [B] pairwise vote + P(natural) per skill.
  5. Tier 3 (Gemini 4 Hydrogen): watch MP4 + telemetry and emit a bounded +-20%
     JSON patch to reward_config.json targeting the weakest skills.
  6. Promote Challenger -> Champion if Tier 1 + Tier 2 pass; otherwise roll back
     weights and apply the Tier 3 patch for the next round.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

from bunny_env import load_reward_config
from terrain import TERRAIN_MODES
from vlm_critic import SKILLS, _media_block, make_compare_video, score_video_telemetry

HERE = Path(__file__).resolve().parent
PYTHON = sys.executable


def _run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=check, text=True)


def _record_and_score(
    policy_onnx: Path,
    out_dir: Path,
    label: str,
    *,
    terrain: str,
    terrain_level: float,
) -> tuple[Path, dict[str, Any]]:
    _run(
        [
            PYTHON,
            str(HERE / "record_policy.py"),
            str(policy_onnx),
            "--mode",
            "all",
            "--terrain",
            terrain,
            "--terrain-level",
            str(terrain_level),
            "--out-dir",
            str(out_dir),
            "--label",
            label,
        ]
    )
    mp4 = out_dir / f"{label}.mp4"
    telem = json.loads((out_dir / f"{label}_telemetry.json").read_text())
    return mp4, score_video_telemetry(telem)


def _decisions_judge(
    media_a: Path,
    media_b: Path | None = None,
    *,
    has_pair: bool = False,
    model_id: str = "gemini-decision-1",
) -> dict[str, dict[str, Any]]:
    """Run Gemini Decisions API on single MP4 (P(natural)) or blind pair ([A] vs [B])."""
    from google import genai

    client = genai.Client(http_options={"api_version": "v1alpha"})
    is_pair = has_pair or media_b is not None
    media = [media_a] + ([media_b] if media_b else [])
    questions: dict[str, Any] = {}
    for sk in SKILLS:
        if is_pair:
            questions[sk] = {
                "type": "choice",
                "instructions": (
                    f"Compare [A] (left) vs [B] (right) on the {sk.upper()} segment "
                    f"(0-18s showcase). Choose the robot that moves more naturally, "
                    f"crisply, and with better balance."
                ),
                "criteria": {
                    "A": f"Left robot [A] performs {sk.upper()} more naturally and stably.",
                    "B": f"Right robot [B] performs {sk.upper()} more naturally and stably.",
                },
            }
        else:
            questions[sk] = {
                "type": "noul",
                "instructions": (
                    f"In the {sk.upper()} segment, does the bipedal robot move "
                    f"naturally and crisply without stumbling, drifting, or looking stiff?"
                ),
            }
    res = client.decisions.create(
        model=model_id,
        input=cast("Any", [_media_block(p, client=client) for p in media]),
        questions=questions,
    )
    out: dict[str, dict[str, Any]] = {}
    for sk, ans in (getattr(res, "answers", {}) or {}).items():
        if is_pair:
            out[sk] = {
                "choice": str(getattr(ans, "choice", "?")),
                "confidence": float(getattr(ans, "confidence", 0.0)),
            }
        else:
            out[sk] = {
                "p_natural": float(getattr(ans, "noul", 0.0)),
                "confidence": float(getattr(ans, "confidence", 0.0)),
            }
    return out


def _propose_reward_patch(
    mp4_path: Path,
    telem_score: dict[str, Any],
    decisions: dict[str, dict[str, Any]],
    current_cfg: dict[str, dict[str, float]],
    *,
    model_id: str = "gemini-4-hydrogen",
) -> dict[str, dict[str, float]]:
    """Ask Gemini 4 Hydrogen for a bounded +-20% reward_config JSON patch."""
    from google import genai

    client = genai.Client()
    prompt = (
        "You are tuning PPO reward weights for B.U.N.N.Y. (370 mm bipedal robot) "
        "to reach 10/10 natural movements on flat ground and rough terrain.\n"
        f"Current reward_config.json:\n{json.dumps(current_cfg, indent=2)}\n\n"
        f"Latest 18s showcase telemetry scores:\n{json.dumps(telem_score['scores'], indent=2)}\n"
        f"Latest Gemini Decisions P(natural):\n{json.dumps(decisions, indent=2)}\n\n"
        "Watch the 18s video and output ONLY a JSON object with at most 4 key updates "
        "nested under existing section names (walk, turn, run, stand, squat, bounce, general) "
        "to fix the 1-2 weakest skills. Keep every proposed value within +-20% of its current value."
    )
    interaction = client.interactions.create(
        model=model_id,
        input=cast(
            "Any",
            [{"type": "text", "text": prompt}, _media_block(mp4_path, client=client)],
        ),
    )
    raw = ""
    for item in getattr(interaction, "outputs", []) or []:
        text = getattr(item, "text", None)
        if text:
            raw += text
    match = re.search(r"\{[\s\S]*\}", raw)
    if not match:
        return {}
    try:
        patch = json.loads(match.group(0))
    except json.JSONDecodeError:
        return {}
    return _clamp_patch(current_cfg, patch, max_frac=0.20)


def _clamp_patch(
    cfg: dict[str, dict[str, float]],
    patch: dict[str, Any],
    *,
    max_frac: float = 0.20,
) -> dict[str, dict[str, float]]:
    clamped: dict[str, dict[str, float]] = {}
    for sec, updates in patch.items():
        if sec not in cfg or not isinstance(updates, dict):
            continue
        sec_out: dict[str, float] = {}
        for k, v in updates.items():
            if k not in cfg[sec] or not isinstance(v, (int, float)):
                continue
            cur = float(cfg[sec][k])
            lo, hi = (
                (cur * (1.0 - max_frac), cur * (1.0 + max_frac))
                if cur >= 0.0
                else (cur * (1.0 + max_frac), cur * (1.0 - max_frac))
            )
            sec_out[k] = round(max(lo, min(hi, float(v))), 4)
        if sec_out:
            clamped[sec] = sec_out
    return clamped


def _apply_patch(
    cfg: dict[str, dict[str, float]], patch: dict[str, dict[str, float]]
) -> dict[str, dict[str, float]]:
    merged = {sec: dict(vals) for sec, vals in cfg.items()}
    for sec, updates in patch.items():
        if sec in merged:
            merged[sec].update(updates)
    return merged


def _tier1_passes(
    champ_score: dict[str, Any], chal_score: dict[str, Any]
) -> tuple[bool, str]:
    falls = sum(int(v["falls"]) for v in chal_score["skills"].values())
    if falls > 0:
        return False, f"challenger had {falls} fall(s) in 18s showcase"
    for sk in SKILLS:
        if sk in champ_score["scores"] and sk in chal_score["scores"]:
            drop = chal_score["scores"][sk] - champ_score["scores"][sk]
            if drop < -0.60:
                return False, f"{sk} regressed by {drop:+.2f}"
    if chal_score["mean_score"] < champ_score["mean_score"] - 0.10:
        return (
            False,
            f"mean score {chal_score['mean_score']:.2f} < champ {champ_score['mean_score']:.2f}",
        )
    return True, f"mean {chal_score['mean_score']:.2f}/10 (0 falls)"


def _tier2_passes(pairwise: dict[str, dict[str, Any]]) -> tuple[bool, str]:
    wins_b = sum(
        1
        for v in pairwise.values()
        if v.get("choice") == "B" and v.get("confidence", 0.0) >= 0.55
    )
    strong_loss_a = sum(
        1
        for v in pairwise.values()
        if v.get("choice") == "A" and v.get("confidence", 0.0) >= 0.75
    )
    ok = wins_b >= 4 and strong_loss_a == 0
    return ok, f"B wins {wins_b}/6 (strong A losses: {strong_loss_a})"


def run_loop(args: argparse.Namespace) -> None:
    work = Path(args.out)
    vids = work / "videos"
    vids.mkdir(parents=True, exist_ok=True)
    log_path = work / "history.jsonl"

    cfg = load_reward_config(args.reward_config)
    cfg_path = work / "reward_config_active.json"
    cfg_path.write_text(json.dumps(cfg, indent=2) + "\n")

    champ_ckpt = Path(args.champion_ckpt)
    champ_onnx = Path(args.champion_onnx)
    champ_mp4, champ_score = _record_and_score(
        champ_onnx,
        vids,
        "champ_r0",
        terrain=args.terrain,
        terrain_level=args.terrain_level,
    )
    print(
        f"[round 0] champion {champ_onnx.name}: mean={champ_score['mean_score']:.2f}/10",
        flush=True,
    )

    has_api = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
    if args.dry_run:
        print(f"dry-run OK (GEMINI_API_KEY={'set' if has_api else 'missing'})")
        return

    for rnd in range(1, args.rounds + 1):
        rnd_dir = work / f"round_{rnd:02d}"
        _run(
            [
                PYTHON,
                "-u",
                str(HERE / "train_ppo.py"),
                "--task",
                "all",
                "--history",
                str(args.history),
                "--terrain",
                args.terrain,
                "--terrain-level",
                str(args.terrain_level),
                "--reward-config",
                str(cfg_path),
                "--dr-scale",
                str(args.dr_scale),
                "--sym-coef",
                "0.25",
                "--init-std",
                str(args.init_std),
                "--num-envs",
                str(args.num_envs),
                "--total-steps",
                str(args.steps_per_round),
                "--lr",
                str(args.lr),
                "--resume",
                str(champ_ckpt),
                "--out",
                str(rnd_dir),
            ]
        )
        chal_onnx = rnd_dir / "best_policy.onnx"
        chal_ckpt = rnd_dir / "best.pt"
        if not chal_onnx.exists():
            chal_onnx = rnd_dir / "policy.onnx"
            chal_ckpt = rnd_dir / "checkpoint.pt"

        chal_mp4, chal_score = _record_and_score(
            chal_onnx,
            vids,
            f"chal_r{rnd:02d}",
            terrain=args.terrain,
            terrain_level=args.terrain_level,
        )
        t1_ok, t1_msg = _tier1_passes(champ_score, chal_score)

        pairwise: dict[str, dict[str, Any]] = {}
        natural: dict[str, dict[str, Any]] = {}
        t2_ok, t2_msg = True, "skipped (no GEMINI_API_KEY)"
        patch: dict[str, dict[str, float]] = {}

        if has_api:
            cmp_mp4 = vids / f"compare_r{rnd:02d}.mp4"
            make_compare_video(champ_mp4, chal_mp4, cmp_mp4, blind=True)
            pairwise = _decisions_judge(cmp_mp4, has_pair=True)
            t2_ok, t2_msg = _tier2_passes(pairwise)
            natural = _decisions_judge(chal_mp4)
            patch = _propose_reward_patch(chal_mp4, chal_score, natural, cfg)

        promoted = t1_ok and t2_ok
        if promoted:
            champ_ckpt = work / "champion.pt"
            champ_onnx = work / "champion.onnx"
            shutil.copy2(chal_ckpt, champ_ckpt)
            shutil.copy2(chal_onnx, champ_onnx)
            champ_mp4, champ_score = chal_mp4, chal_score

        if patch:
            cfg = _apply_patch(cfg, patch)
            cfg_path.write_text(json.dumps(cfg, indent=2) + "\n")

        entry = {
            "round": rnd,
            "promoted": promoted,
            "tier1": {"ok": t1_ok, "msg": t1_msg, "score": chal_score["mean_score"]},
            "tier2": {"ok": t2_ok, "msg": t2_msg, "pairwise": pairwise},
            "natural": natural,
            "patch": patch,
        }
        with log_path.open("a") as fh:
            fh.write(json.dumps(entry) + "\n")
        print(
            f"[round {rnd:02d}] {'PROMOTED' if promoted else 'REJECTED'} | "
            f"T1: {t1_msg} | T2: {t2_msg} | patch: {patch}",
            flush=True,
        )

        min_nat = min((v.get("p_natural", 0.0) for v in natural.values()), default=0.0)
        if (
            promoted
            and chal_score["mean_score"] >= args.target_score
            and min_nat >= 0.85
        ):
            print(
                f"Reached target score {chal_score['mean_score']:.2f}/10!", flush=True
            )
            break


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--champion-ckpt", type=str, required=True)
    p.add_argument("--champion-onnx", type=str, required=True)
    p.add_argument("--out", type=str, default=str(HERE / "runs" / "auto_loop"))
    p.add_argument(
        "--reward-config", type=str, default=str(HERE / "reward_config_crisp.json")
    )
    p.add_argument("--terrain", choices=TERRAIN_MODES, default="gauntlet")
    p.add_argument("--terrain-level", type=float, default=0.85)
    p.add_argument("--history", type=int, default=3)
    p.add_argument("--dr-scale", type=float, default=0.35)
    p.add_argument("--init-std", type=float, default=0.10)
    p.add_argument("--lr", type=float, default=1.5e-4)
    p.add_argument("--num-envs", type=int, default=8)
    p.add_argument("--steps-per-round", type=int, default=1_500_000)
    p.add_argument("--rounds", type=int, default=5)
    p.add_argument("--target-score", type=float, default=9.2)
    p.add_argument("--dry-run", action="store_true")
    run_loop(p.parse_args())


if __name__ == "__main__":
    main()
