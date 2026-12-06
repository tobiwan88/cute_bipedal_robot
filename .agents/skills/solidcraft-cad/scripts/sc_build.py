#!/usr/bin/env python3
"""Build parts in SolidCraft from recipes (<recipes>/*.json) and the project config.

Single responsibility: run recipe generators, compile config parameters into SolidCraft scripts,
invoke solidcraft-cli to build/export STEP + STL, and delegate checks to sc_checks.py.

    python3 sc_build.py [P06_foot P04 ...] [--no-export] [--no-gen] [--no-checks]
    python3 -I sc_build.py --selftest
"""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sc_checks  # noqa: E402
import sc_params  # noqa: E402
import verdict as V  # noqa: E402

ROOT, CAD, OUT, SC = sc_params.ROOT, sc_params.CAD, sc_params.OUT, sc_params.SC
SCRIPTS = OUT / "sc_scripts"
VIEW = OUT / "view"
EXPORT_QUALITY = "fine"
VIEW_QUALITY = "standard"
MJ_STL_MAX_FACES = 200000
CLI = shutil.which("solidcraft-cli") or "/Applications/SolidCraft.app/Contents/MacOS/solidcraft-cli"
DENSITY = {"ASA": 1.05, "PETG": 1.27, "PLA": 1.24}
PICK_KEYS = ("edges", "faces")


def eval_picks(steps: list[dict], ev: sc_params.Evaluator) -> list[dict]:
    """Evaluate expression coordinates in edge/face picks (SolidCraft picks take numbers only)."""
    def pt(p):
        if isinstance(p, dict) and "point" in p:
            return dict(p, point=pt(p["point"]))
        if isinstance(p, list):
            return [round(ev.eval(v), 6) if isinstance(v, str) else v for v in p]
        return p

    out = []
    for step in steps:
        prm = step.get("params", {})
        if any(k in prm for k in PICK_KEYS):
            step = dict(step, params={k: ([pt(p) for p in v] if k in PICK_KEYS else v) for k, v in prm.items()})
        out.append(step)
    return out


def script_for(rec: dict, cfg: dict, override: dict | None = None) -> tuple[dict, sc_params.Evaluator]:
    """Compile a recipe + config into a SolidCraft command list and parameter evaluator."""
    override = dict(override or {})
    ev = sc_params.Evaluator()
    cmds = []
    for name, val, unit, path in sc_params.params(rec, cfg):
        text = sc_params.expr(val, unit)
        if name in override:
            text = override.pop(name)
            val = ev.eval(text)
            val = math.degrees(val) if unit == "deg" else val
        ev.set(name, val, unit)
        cmds.append({"command": "parameters.add",
                     "params": {"name": name, "expression": text, "comment": f"config {path}", "unit": unit}})
    for d in rec.get("derived", []):
        name, text = d[0], d[1]
        text = override.pop(name, text)
        val = ev.eval(text)
        unit = d[3] if len(d) > 3 else None
        ev.set(name, val, unit or "mm")
        p = {"name": name, "expression": text, "comment": d[2] if len(d) > 2 else "derived"}
        if unit is not None:
            p["unit"] = unit
        cmds.append({"command": "parameters.add", "params": p})
    if override:
        raise ValueError(f"{rec['part']}: override of unknown parameter(s) {sorted(override)}")
    cmds += eval_picks(rec["steps"], ev)
    return {"commands": cmds}, ev


def sc_version() -> str | None:
    try:
        return subprocess.run([CLI, "--version"], capture_output=True, text=True, timeout=60).stdout.strip() or None
    except OSError:
        return None


def run_cli(args: list[str], cwd: Path = CAD) -> tuple[int, str, str]:
    r = subprocess.run([CLI] + args, cwd=cwd, capture_output=True, text=True, timeout=1800)
    return r.returncode, r.stdout, r.stderr


def evaluate(design: Path, script: Path | None = None) -> tuple[dict | None, str | None]:
    with tempfile.TemporaryDirectory() as td:
        js = Path(td) / "eval.json"
        args = ["eval"] + ([str(script), "--in", str(design)] if script else [str(design)]) + ["--json-out", str(js), "--quiet"]
        _, so, se = run_cli(args)
        if not js.exists():
            return None, (se or so).strip()[-800:]
        return json.loads(js.read_text()), None


def eval_script(script: dict) -> tuple[dict | None, str | None]:
    with tempfile.TemporaryDirectory() as td:
        sp = Path(td) / "probe.json"
        sp.write_text(json.dumps(script))
        return evaluate(sp)


def clean_step(path: Path) -> None:
    """Strip author/organisation from STEP FILE_NAME header."""
    s = path.read_text(errors="replace")
    s = re.sub(r"FILE_NAME\('[^']*','[^']*',\([^)]*\),\([^)]*\),", f"FILE_NAME('{path.name}','',(''),(''),", s, count=1)
    path.write_text(s)


def mass_model(vol: float, area: float, prof: dict, cfg: dict) -> tuple[float | None, str]:
    """m = rho * (A * t_shell + max(V - A * t_shell, 0) * f_core)."""
    key = f"{prof['walls']}w{prof['infill_pct']}"
    cal = cfg["print"].get("mass_model", {}).get(key)
    if not cal:
        return None, key
    t, f = cal["t_shell"], cal["f_core"]
    return DENSITY[prof["material"]] * (area * t + max(vol - area * t, 0.0) * f) / 1000.0, key


def stl_faces(path: Path) -> int:
    with open(path, "rb") as fh:
        head = fh.read(84)
    return int.from_bytes(head[80:84], "little") if len(head) == 84 else 0


def ensure_view_copy(part: str) -> None:
    """Create a coarser STL in out/view/ if the fine STL exceeds MuJoCo's 200k-face limit."""
    view_stl = VIEW / f"{part}.stl"
    if stl_faces(OUT / f"{part}.stl") <= MJ_STL_MAX_FACES:
        view_stl.unlink(missing_ok=True)
        return
    VIEW.mkdir(exist_ok=True)
    rc, _, _ = run_cli(["run", "--in", f"sc/{part}.sc", "--out", str(view_stl.relative_to(CAD)),
                        "--quality", VIEW_QUALITY, "--quiet"])
    if rc != 0 or stl_faces(view_stl) > MJ_STL_MAX_FACES:
        view_stl.unlink(missing_ok=True)
        print(f"WARN  {part}: view copy failed or still above {MJ_STL_MAX_FACES} faces", file=sys.stderr)


def build_part(rec: dict, cfg: dict, export: bool = True, run_checks: bool = True) -> dict:
    part = rec["part"]
    script, ev = script_for(rec, cfg)
    SCRIPTS.mkdir(parents=True, exist_ok=True)
    SC.mkdir(exist_ok=True)
    sp = SCRIPTS / f"{part}.json"
    sp.write_text(json.dumps(script, indent=1) + "\n")

    args = ["run", str(sp.relative_to(CAD)), "--save", f"sc/{part}.sc", "--quiet", "--param-check", "strict"]
    if export:
        args += ["--out", f"out/{part}.step", "--out", f"out/{part}.stl", "--quality", EXPORT_QUALITY]
    rc, so, se = run_cli(args)
    res: dict = {"part": part, "ok": rc == 0}
    if rc != 0:
        res["error"] = (se or so).strip()[-1500:]
        return res
    if export:
        clean_step(OUT / f"{part}.step")
        ensure_view_copy(part)

    metrics, err = evaluate(SC / f"{part}.sc")
    if metrics is None:
        res.update(ok=False, error=err)
        return res
    bodies = metrics["bodies"]
    b0 = bodies[0]
    lo, hi = b0["bbox"]["min"], b0["bbox"]["max"]
    res.update(
        bodies=len(bodies),
        closed=all(b["closed"] for b in bodies),
        volume_mm3=round(b0["volume_mm3"], 1),
        area_mm2=round(b0["area_mm2"], 1),
        bbox_min=[round(v, 2) for v in lo],
        bbox_max=[round(v, 2) for v in hi],
        bbox=[round(h - l, 1) for l, h in zip(lo, hi)],
        feature_errors=[t["name"] for t in metrics.get("timeline", []) if t.get("error")],
        warnings=[f"{t['name']}: {t['warning']}" for t in metrics.get("timeline", []) if t.get("warning")],
    )
    if len(bodies) != 1:
        res["ok"] = False
        res["error"] = f"{len(bodies)} bodies (want 1): {[b['name'] for b in bodies]}"
    prof = cfg["print"]["parts"].get(part)
    if prof:
        g, key = mass_model(b0["volume_mm3"], b0["area_mm2"], prof, cfg)
        res["mass_model_g"] = round(g, 1) if g is not None else None
        res["mass_model_profile"] = f"{prof['material']} {key}"

    if run_checks:
        res["checks"] = sc_checks.run_part_checks(
            part, rec, cfg, b0["volume_mm3"], ev,
            eval_picks, evaluate, run_cli, script_for, eval_script,
        )
        if V.failed(res["checks"]):
            res["ok"] = False
    else:
        res["checks"] = []
    return res


def cfg_expr(text: str, cfg: dict) -> float:
    expr = re.sub(
        r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+(?:\[\d+\])*)+",
        lambda m: repr(float(sc_params.lookup(cfg, m.group(0)))),
        text,
    )
    return float(eval(expr, {"__builtins__": {}}, {}))


def build_assembly(ap: Path, cfg: dict, gate: list[dict], run_checks: bool = True) -> bool:
    asm = json.loads(ap.read_text())
    name = asm["name"]
    text = json.dumps(asm["commands"])
    for k, expr in asm.get("vars", {}).items():
        text = text.replace(f'"{k}"', repr(cfg_expr(expr, cfg)))
    sp = SCRIPTS / f"{name}.json"
    sp.write_text(json.dumps({"commands": json.loads(text)}, indent=1) + "\n")
    (OUT / name).mkdir(parents=True, exist_ok=True)
    rc, so, se = run_cli(["run", str(sp.relative_to(CAD)), "--save", f"sc/{name}.sc",
                          "--out", f"out/{name}/{name}.urdf", "--quiet"])
    if rc != 0:
        print(f"FAIL    {name:22s} {(se or so).strip()[-600:]}")
        gate.append(V.verdict(f"{name} build", V.FAIL, method="solidcraft-cli run", detail=(se or so).strip()[-300:]))
        return False
    print(f"OK      {name:22s} sc/{name}.sc, out/{name}/{name}.urdf")
    if not run_checks or not asm.get("limits"):
        return True
    with tempfile.TemporaryDirectory() as td:
        fl = Path(td) / "fl.json"
        fl.write_text(json.dumps({"commands": [{"command": "joint.find_limits", "params": {"joint": j}}
                                               for j in asm["limits"]]}))
        _, so, se = run_cli(["run", str(fl), "--in", f"sc/{name}.sc", "--results", "--quiet"])
    try:
        res = json.loads(so[so.index("["):])
    except ValueError:
        res = None
        print(f"        find_limits did not run: {(se or so).strip()[-300:]}")
    verdicts = sc_checks.judge_limits(name, asm["limits"], res, cfg)
    for v in verdicts:
        print(f"        {v['check']:22s} {v['status']:4s} part contact {v['measured']} deg vs config {v['required']} deg"
              + (f"  {v['detail']}" if v["detail"] else ""))
    gate.extend(verdicts)
    return not V.failed(verdicts)


def run_generators() -> bool:
    for gen in sc_params.PROJECT.get("generators", []):
        r = subprocess.run([sys.executable, "-I", str(ROOT / gen)], capture_output=True, text=True)
        if r.returncode:
            print(f"FAIL    generator {gen}\n{(r.stderr or r.stdout).strip()[-400:]}")
            return False
    return True


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return sc_checks.selftest(eval_picks, script_for)
    if "--no-gen" not in argv and not run_generators():
        return 1

    export = "--no-export" not in argv
    do_checks = "--no-checks" not in argv
    sel = [a for a in argv if not a.startswith("--")]
    cfg = sc_params.load_cfg()
    recs = sorted(r for r in sc_params.RECIPES.glob("*.json") if not r.name.startswith("_"))
    if not recs:
        print("no recipes")
        return 1

    summary_p = OUT / "parts_summary.json"
    summary = json.loads(summary_p.read_text()) if summary_p.exists() else {}
    sl = OUT / "slice_results.json"
    slices = json.loads(sl.read_text()) if sl.exists() else {}
    gate: list[dict] = []
    failed = False

    for rp in recs:
        rec = sc_params.resolve(json.loads(rp.read_text()))
        if sel and not any(rec["part"].startswith(s) for s in sel):
            continue
        res = build_part(rec, cfg, export, do_checks)
        if not res["ok"] and not res.get("checks"):
            gate.append(V.verdict(f"{rec['part']}: build", V.FAIL, method="solidcraft-cli run",
                                  detail=res.get("error", "")[-300:]))
        gate.extend({k: v for k, v in c.items() if k != "name"} for c in res.get("checks", []))
        if rec["part"] in slices:
            res["slicer_g"] = slices[rec["part"]].get("part_g")
        summary[rec["part"]] = res
        failed |= not res["ok"]
        if not res["ok"]:
            print(f"FAIL    {res['part']:22s} {res.get('error', '')}")
            for c in res.get("checks", []):
                print(f"        check {c['name']}: {c['status']} {c['detail']}")
            continue
        bb, mg = res["bbox"], res.get("mass_model_g")
        print(f"OK      {res['part']:22s} bbox {bb[0]:6.1f} x {bb[1]:6.1f} x {bb[2]:6.1f} mm  vol {res['volume_mm3']/1000:6.1f} cm3"
              f"  area {res['area_mm2']/100:6.1f} cm2  model {mg if mg is not None else '-':>5} g ({res.get('mass_model_profile', '-')})"
              f"  slicer {res.get('slicer_g', '-')} g")
        for w in res["warnings"]:
            print(f"        warning {w}")
        for c in res["checks"]:
            print(f"        check {c['name']:34s} {c['status']:4s} {c['detail']}")

    if not sel and not failed and export:
        for ap in sorted((sc_params.RECIPES / "assemblies").glob("*.json")):
            failed |= not build_assembly(ap, cfg, gate, do_checks)

    OUT.mkdir(exist_ok=True)
    summary_p.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    if not sel and do_checks:
        V.write(OUT / "cad_gate.json", gate, tool="sc_build", solidcraft=sc_version(), export=export)
    failed |= V.failed(gate)
    print("verdicts: " + ", ".join(f"{k} {c}" for k, c in V.counts(gate).items()))
    print("sc_build:", "FAILED" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
