#!/usr/bin/env python3
"""Build the track A parts in SolidCraft from their recipes and config, without MCP.

    python3 tools/cad/sc_build.py                 # every recipe in track-a-cad/solidcraft/
    python3 tools/cad/sc_build.py P06_foot P04    # parts whose name starts with these
    python3 tools/cad/sc_build.py --no-export     # build, measure and check only

For each recipe track-a-cad/solidcraft/<part>.json:
  1. script = parameters.add for every config key in "params" (values from config/pebble_walker_v13.json, see
     sc_params.py) + parameters.add for every "derived" expression + the recipe "steps" (SolidCraft commands);
     written to track-a-cad/out/sc_scripts/<part>.json
  2. solidcraft-cli run <script> --save track-a-cad/sc/<part>.sc --out track-a-cad/out/<part>.step/.stl
  3. solidcraft-cli eval -> volume, area, bbox, body count, closed; STEP header FILE_NAME reduced to the file name
  4. each recipe "checks" entry runs on the saved design (solidcraft-cli eval <check> --in <part>.sc):
     kind "clear": the steps cut a keep-out body from the part; the removed volume must be <= max_mm3 (default 0.5);
     a check with "known": <open decision> reports WARN instead of FAIL; kind "hits": the volume must change
  5. mass: the effective-density model (README "Mass") with the print profile of config print.parts.<part>
     and the calibration in config print.mass_model; slicer masses from tools/cad/slice_mass.py when present
  6. assemblies track-a-cad/solidcraft/assemblies/*.json (after a full build): "@vars" replaced by config
     expressions, saved as sc/<name>.sc, URDF + STL meshes to out/<name>/, joint.find_limits for each joint in
     "limits" (part-on-part contact) compared with config: WARN when contact comes before the config limit
Summary: track-a-cad/out/parts_summary.json. Last line `sc_build: OK|FAILED`. Standard library only.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sc_params  # noqa: E402

ROOT = sc_params.ROOT
CAD = ROOT / "track-a-cad"
OUT = CAD / "out"
SC = CAD / "sc"
SCRIPTS = OUT / "sc_scripts"
CLI = shutil.which("solidcraft-cli") or "/Applications/SolidCraft.app/Contents/MacOS/solidcraft-cli"
DENSITY = {"ASA": 1.05, "PETG": 1.27, "PLA": 1.24}   # g/cm3, Bambu filament profiles (filament_density)


def script_for(rec, cfg):
    ev = sc_params.Evaluator()
    cmds = []
    for name, val, unit, path in sc_params.params(rec, cfg):
        ev.set(name, val, unit)
        cmds.append({"command": "parameters.add",
                     "params": {"name": name, "expression": sc_params.expr(val, unit), "comment": f"config {path}", "unit": unit}})
    for d in rec.get("derived", []):
        name, text = d[0], d[1]
        comment = d[2] if len(d) > 2 else "derived"
        val = ev.eval(text)
        unit = d[3] if len(d) > 3 else None
        ev.set(name, val, unit or "mm")
        p = {"name": name, "expression": text, "comment": comment}
        if unit is not None:
            p["unit"] = unit
        cmds.append({"command": "parameters.add", "params": p})
    cmds += rec["steps"]
    return {"commands": cmds}, ev


def run(args, cwd=CAD):
    r = subprocess.run([CLI] + args, cwd=cwd, capture_output=True, text=True, timeout=1800)
    return r.returncode, r.stdout, r.stderr


def evaluate(design, script=None):
    with tempfile.TemporaryDirectory() as td:
        js = Path(td) / "eval.json"
        args = ["eval"] + ([str(script), "--in", str(design)] if script else [str(design)]) + ["--json-out", str(js), "--quiet"]
        rc, so, se = run(args)
        if not js.exists():
            return None, (se or so).strip()[-800:]
        return json.loads(js.read_text()), None


def clean_step(path):
    """Keep the STEP header generic: FILE_NAME carries the file name only, no author or organisation."""
    s = path.read_text(errors="replace")
    s = re.sub(r"FILE_NAME\('[^']*','[^']*',\([^)]*\),\([^)]*\),",
               f"FILE_NAME('{path.name}','',(''),(''),", s, count=1)
    path.write_text(s)


PREV = OUT / ".sc_prev"


def set_aside(design):
    """Move the current design out of the way before a save (the design name and link paths follow the save path)."""
    PREV.mkdir(parents=True, exist_ok=True)
    if design.exists():
        design.replace(PREV / design.name)


def keep_if_same(design):
    """The .sc container bytes change on every save (cache, zip entries) while the design does not: put the old file
    back when `solidcraft-cli textconv` of both is the same, so git only sees real design changes."""
    old = PREV / design.name
    if old.exists() and design.exists():
        a = subprocess.run([CLI, "textconv", str(old)], capture_output=True, text=True).stdout
        b = subprocess.run([CLI, "textconv", str(design)], capture_output=True, text=True).stdout
        if a and a == b:
            old.replace(design)
            return
    elif old.exists():
        old.replace(design)       # the save failed: keep the previous design


def mass_model(vol, area, prof, cfg):
    """Effective-density model, calibrated against the Bambu Studio slicer (README "Mass"):
       m = rho * (A * t_shell + max(V - A * t_shell, 0) * f_core)
    t_shell, f_core per (walls, infill) from config print.mass_model."""
    mm = cfg["print"].get("mass_model", {})
    key = f"{prof['walls']}w{prof['infill_pct']}"
    c = mm.get(key)
    if not c:
        return None, key
    t, f = c["t_shell"], c["f_core"]
    return DENSITY[prof["material"]] * (area * t + max(vol - area * t, 0.0) * f) / 1000.0, key


def build(rec, cfg, export=True):
    part = rec["part"]
    script, ev = script_for(rec, cfg)
    SCRIPTS.mkdir(parents=True, exist_ok=True)
    SC.mkdir(exist_ok=True)
    sp = SCRIPTS / f"{part}.json"
    sp.write_text(json.dumps(script, indent=1) + "\n")
    set_aside(SC / f"{part}.sc")
    args = ["run", str(sp.relative_to(CAD)), "--save", f"sc/{part}.sc", "--quiet"]
    if export:
        args += ["--out", f"out/{part}.step", "--out", f"out/{part}.stl"]
    rc, so, se = run(args)
    keep_if_same(SC / f"{part}.sc")
    res = {"part": part, "ok": rc == 0}
    if rc != 0:
        res["error"] = (se or so).strip()[-1500:]
        return res
    if export:
        clean_step(OUT / f"{part}.step")
    m, err = evaluate(SC / f"{part}.sc")
    if m is None:
        res.update(ok=False, error=err)
        return res
    bodies = [b for b in m["bodies"]]
    b0 = bodies[0]
    lo, hi = b0["bbox"]["min"], b0["bbox"]["max"]
    res.update(bodies=len(bodies), closed=all(b["closed"] for b in bodies), volume_mm3=round(b0["volume_mm3"], 1),
               area_mm2=round(b0["area_mm2"], 1), bbox_min=[round(v, 2) for v in lo], bbox_max=[round(v, 2) for v in hi],
               bbox=[round(h - l, 1) for l, h in zip(lo, hi)],
               feature_errors=[t["name"] for t in m.get("timeline", []) if t.get("error")],
               warnings=[f"{t['name']}: {t['warning']}" for t in m.get("timeline", []) if t.get("warning")])
    if len(bodies) != 1:
        res["ok"] = False
        res["error"] = f"{len(bodies)} bodies (want 1): {[b['name'] for b in bodies]}"
    prof = cfg["print"]["parts"].get(part)
    if prof:
        g, key = mass_model(b0["volume_mm3"], b0["area_mm2"], prof, cfg)
        res["mass_model_g"] = round(g, 1) if g is not None else None
        res["mass_model_profile"] = f"{prof['material']} {key}"
    res["checks"] = []
    for chk in rec.get("checks", []):
        res["checks"].append(run_check(part, chk, b0["volume_mm3"], ev))
    if any(c["status"] == "FAIL" for c in res["checks"]):
        res["ok"] = False
    return res


def run_check(part, chk, v0, ev):
    name, kind = chk["name"], chk.get("kind", "clear")
    with tempfile.TemporaryDirectory() as td:
        cs = Path(td) / "check.json"
        cs.write_text(json.dumps({"commands": chk["steps"]}))
        m, err = evaluate(SC / f"{part}.sc", cs)
    if m is None:
        return {"name": name, "status": "FAIL", "detail": f"check did not run: {err}"}
    body = next((b for b in m["bodies"] if b["name"] == chk.get("body", "Part")), None)
    if body is None:
        return {"name": name, "status": "FAIL", "detail": "part body gone after the check steps"}
    removed = v0 - body["volume_mm3"]
    if kind == "clear":
        lim = chk.get("max_mm3", 0.5)
        st = "OK" if removed <= lim else ("WARN" if chk.get("known") else "FAIL")
        return {"name": name, "status": st, "detail": f"overlap {removed:.1f} mm3 (max {lim})"
                + (f"  known: {chk['known']}" if st == "WARN" else "")}
    if kind == "hits":      # the keep-out must meet material (proves the check body is where we think)
        st = "OK" if removed > chk.get("min_mm3", 1.0) else "FAIL"
        return {"name": name, "status": st, "detail": f"overlap {removed:.1f} mm3 (expected > {chk.get('min_mm3', 1.0)})"}
    return {"name": name, "status": "FAIL", "detail": f"unknown kind {kind}"}


def cfg_expr(text, cfg):
    """'legs.ankle_height + legs.shin' -> number (config paths joined with + - * /)"""
    expr = re.sub(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+(?:\[\d+\])*)+",
                  lambda m: repr(float(sc_params.lookup(cfg, m.group(0)))), text)
    return float(eval(expr, {"__builtins__": {}}, {}))


def build_assembly(ap, cfg):
    a = json.loads(ap.read_text())
    name = a["name"]
    text = json.dumps(a["commands"])
    for k, e in a.get("vars", {}).items():
        text = text.replace(f'"{k}"', repr(cfg_expr(e, cfg)))
    sp = SCRIPTS / f"{name}.json"
    sp.write_text(json.dumps({"commands": json.loads(text)}, indent=1) + "\n")
    (OUT / name).mkdir(parents=True, exist_ok=True)
    set_aside(SC / f"{name}.sc")
    rc, so, se = run(["run", str(sp.relative_to(CAD)), "--save", f"sc/{name}.sc", "--out", f"out/{name}/{name}.urdf", "--quiet"])
    keep_if_same(SC / f"{name}.sc")
    if rc != 0:
        print(f"FAIL    {name:22s} {(se or so).strip()[-600:]}")
        return False
    print(f"OK      {name:22s} sc/{name}.sc, out/{name}/{name}.urdf")
    with tempfile.TemporaryDirectory() as td:
        fl = Path(td) / "fl.json"
        fl.write_text(json.dumps({"commands": [{"command": "joint.find_limits", "params": {"joint": j}} for j in a.get("limits", {})]}))
        rc, so, se = run(["run", str(fl), "--in", f"sc/{name}.sc", "--results", "--quiet"])
    try:
        res = json.loads(so[so.index("["):])
    except ValueError:
        print(f"        find_limits did not run: {(se or so).strip()[-300:]}")
        return True
    for r, (j, path) in zip(res, a.get("limits", {}).items()):
        lo, hi = sc_params.lookup(cfg, path)
        v = r["values"][0]
        st = "OK" if v["min"] <= lo and v["max"] >= hi else "WARN"
        print(f"        joint {j:8s} {st:4s} part contact at {v['min']:.1f} / {v['max']:.1f} deg vs config {lo} / {hi} deg"
              + ("" if st == "OK" else "  (open decision: geometry or joint limit)"))
    return True


def main(argv):
    export = "--no-export" not in argv
    sel = [a for a in argv if not a.startswith("--")]
    cfg = sc_params.load_cfg()
    recs = sorted(r for r in sc_params.RECIPES.glob("*.json") if not r.name.startswith("_"))
    if not recs:
        print("no recipes"); return 1
    summary_p = OUT / "parts_summary.json"
    summary = json.loads(summary_p.read_text()) if summary_p.exists() else {}
    slices = {}
    sl = OUT / "slice_results.json"
    if sl.exists():
        slices = json.loads(sl.read_text())
    failed = False
    for rp in recs:
        rec = sc_params.resolve(json.loads(rp.read_text()))
        if sel and not any(rec["part"].startswith(s) for s in sel):
            continue
        res = build(rec, cfg, export)
        if rec["part"] in slices:
            res["slicer_g"] = slices[rec["part"]].get("part_g")
        summary[rec["part"]] = res
        failed |= not res["ok"]
        if not res["ok"]:
            print(f"FAIL    {res['part']:22s} {res.get('error', '')}")
            for c in res.get("checks", []):
                print(f"        check {c['name']}: {c['status']} {c['detail']}")
            continue
        bb = res["bbox"]
        mg = res.get("mass_model_g")
        print(f"OK      {res['part']:22s} bbox {bb[0]:6.1f} x {bb[1]:6.1f} x {bb[2]:6.1f} mm  vol {res['volume_mm3']/1000:6.1f} cm3"
              f"  area {res['area_mm2']/100:6.1f} cm2  model {mg if mg is not None else '-':>5} g ({res.get('mass_model_profile', '-')})"
              f"  slicer {res.get('slicer_g', '-')} g")
        for w in res["warnings"]:
            print(f"        warning {w}")
        for c in res["checks"]:
            print(f"        check {c['name']:34s} {c['status']:4s} {c['detail']}")
    if not sel and not failed and export:
        for ap in sorted((sc_params.RECIPES / "assemblies").glob("*.json")):
            failed |= not build_assembly(ap, cfg)
    OUT.mkdir(exist_ok=True)
    summary_p.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    print("sc_build:", "FAILED" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
