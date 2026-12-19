#!/usr/bin/env python3
"""Automated rating and bottleneck diagnostic loop for B.U.N.N.Y. policies (0-10 scale)."""

import argparse
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from dr_probe import run_probe
from eval_policy import SKILLS, evaluate

HERE = Path(__file__).resolve().parent


def score_skill(name, r):
    s = 10.0 * (r["surv_pct"] / 100.0)
    if name == "stand":
        s -= min(3.5, 4.0 * r["dist_m"])
        s -= min(2.5, max(0.0, (r["power_w"] - 3.0) / 5.0))
        s -= min(1.5, r["h_err_mm"] / 10.0)
        s -= min(1.5, r["hdg_deg"] / 10.0)
    elif name == "squat":
        s -= min(3.0, 5.0 * r["dist_m"])
        s -= min(3.0, max(0.0, r["h_err_mm"] - 4.0) / 8.0)
        s -= min(1.5, max(0.0, (r["power_w"] - 3.0) / 6.0))
        s -= min(1.0, r["hdg_deg"] / 10.0)
    elif name == "walk":
        s -= min(2.5, max(0.0, 1.4 - r["dist_m"]) * 2.0)
        s -= min(2.5, r["v_err"] / 0.06)
        s -= min(2.0, r["hdg_deg"] / 10.0)
        s -= min(1.0, r["h_err_mm"] / 15.0)
    elif name == "turn":
        s -= min(2.5, max(0.0, r["dist_m"] - 0.35) * 3.0)
        s -= min(3.0, r["hdg_deg"] / 10.0)
        s -= min(2.0, r["v_err"] / 0.08)
    elif name == "bounce":
        s -= min(3.0, max(0.0, r["dist_m"] - 0.25) * 2.5)
        s -= min(3.0, max(0.0, r["h_err_mm"] - 6.0) / 7.0)
        s -= min(1.5, r["hdg_deg"] / 10.0)
    elif name == "run":
        s -= min(3.0, max(0.0, 5.0 - r["dist_m"]) * 0.9)
        s -= min(2.5, r["v_err"] / 0.06)
        s -= min(2.0, r["hdg_deg"] / 10.0)
    return float(np.clip(s, 0.0, 10.0))


def _print_comparison(report, baseline_path):
    base = json.loads(Path(baseline_path).read_text())
    print(
        f"\n=== Delta vs Baseline: {base.get('label', Path(baseline_path).stem)} -> {report['label']} ==="
    )
    print(
        f"{'skill':7s} {'base_c':>7s} {'new_c':>7s} {'dc':>6s} | {'base_d':>7s} {'new_d':>7s} {'dd':>6s}"
    )
    for sk in SKILLS:
        bc, nc = base["skill_scores"][sk]["clean"], report["skill_scores"][sk]["clean"]
        bd, nd = base["skill_scores"][sk]["dr"], report["skill_scores"][sk]["dr"]
        print(
            f"{sk:7s} {bc:7.2f} {nc:7.2f} {nc - bc:+6.2f} | {bd:7.2f} {nd:7.2f} {nd - bd:+6.2f}"
        )
    b_all = base["probe"][-1]["surv_pct"]
    n_all = report["probe"][-1]["surv_pct"]
    d_overall = report["overall_score"] - base["overall_score"]
    print(f"all_dr_surv: {b_all:.1f}% -> {n_all:.1f}% ({n_all - b_all:+.1f}%)")
    print(
        f"OVERALL    : {base['overall_score']:.2f}/10 -> {report['overall_score']:.2f}/10 ({d_overall:+.2f})"
    )
    rec = (
        "PROMOTE"
        if (d_overall >= 0.0 and n_all >= b_all - 5.0)
        or (n_all > b_all + 5.0 and d_overall >= -0.25)
        else "KEEP_BASELINE"
    )
    print(f"Recommendation: {rec}")


def assess(policy_path, label, episodes=10, out_dir=None, compare_path=None):
    policy = Path(policy_path)
    sess = ort.InferenceSession(str(policy), providers=["CPUExecutionProvider"])
    clean_rows = {}
    dr_rows = {}
    print(f"=== Auto-Assessment: {label} ({policy.stat().st_size / 1024:.1f} KB) ===")
    print(
        f"{'skill':7s} {'clean_10':>8s} {'dr_10':>6s} {'c_surv':>7s} {'c_dist':>7s} {'c_hdg':>6s} {'c_hmm':>6s} {'c_pwr':>6s} | {'d_surv':>7s} {'d_dist':>7s}"
    )
    skill_scores = {}
    for idx, sk in enumerate(SKILLS):
        rc = evaluate(
            policy,
            task=sk,
            episodes=episodes,
            dr_scale=0.0,
            seed=100 + idx * 31,
            sess=sess,
        )
        rd = evaluate(
            policy,
            task=sk,
            episodes=episodes,
            dr_scale=1.0,
            seed=500 + idx * 31,
            sess=sess,
        )
        sc = score_skill(sk, rc)
        sd = score_skill(sk, rd)
        clean_rows[sk] = rc
        dr_rows[sk] = rd
        skill_scores[sk] = {"clean": round(sc, 2), "dr": round(sd, 2)}
        print(
            f"{sk:7s} {sc:8.2f} {sd:6.2f} {rc['surv_pct']:6.1f}% {rc['dist_m']:7.2f} "
            f"{rc['hdg_deg']:6.1f} {rc['h_err_mm']:6.1f} {rc['power_w']:6.2f} | {rd['surv_pct']:6.1f}% {rd['dist_m']:7.2f}"
        )

    probe = run_probe(policy, task="all", episodes=episodes, dr_scale=1.0, seed=200)
    all_dr_surv = probe[-1]["surv_pct"]
    mean_clean = float(np.mean([v["clean"] for v in skill_scores.values()]))
    mean_dr = float(np.mean([v["dr"] for v in skill_scores.values()]))
    overall = 0.55 * mean_clean + 0.45 * mean_dr

    weakest_skills = sorted(
        skill_scores.items(), key=lambda kv: 0.5 * kv[1]["clean"] + 0.5 * kv[1]["dr"]
    )[:2]
    weakest_axes = sorted(
        probe[1:-1], key=lambda r: (r["surv_pct"], -r["falls_per_min"])
    )[:2]

    print(
        f"\nComposite Score (/10): clean={mean_clean:.2f}, dr={mean_dr:.2f}, all_dr_surv={all_dr_surv:.1f}%, OVERALL={overall:.2f}/10"
    )
    print(
        "Weakest skills :",
        ", ".join(f"{k} (clean {v['clean']}, dr {v['dr']})" for k, v in weakest_skills),
    )
    print(
        "Weakest DR axes:",
        ", ".join(f"{a['axis']} ({a['surv_pct']:.1f}%)" for a in weakest_axes),
    )

    report = {
        "label": label,
        "policy": str(policy),
        "size_kb": round(policy.stat().st_size / 1024.0, 2),
        "overall_score": round(overall, 2),
        "mean_clean": round(mean_clean, 2),
        "mean_dr": round(mean_dr, 2),
        "skill_scores": skill_scores,
        "clean": clean_rows,
        "dr": dr_rows,
        "probe": probe,
    }
    if out_dir:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{label}_report.json").write_text(json.dumps(report, indent=2) + "\n")
    if compare_path:
        _print_comparison(report, compare_path)
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument("policy", type=str)
    p.add_argument("--label", type=str, required=True)
    p.add_argument("--episodes", type=int, default=10)
    p.add_argument("--out-dir", type=str, default=str(HERE / "runs" / "videos"))
    p.add_argument(
        "--compare",
        type=str,
        default=None,
        help="Optional baseline *_report.json to compare against",
    )
    args = p.parse_args()
    assess(
        args.policy,
        args.label,
        episodes=args.episodes,
        out_dir=args.out_dir,
        compare_path=args.compare,
    )


if __name__ == "__main__":
    main()
