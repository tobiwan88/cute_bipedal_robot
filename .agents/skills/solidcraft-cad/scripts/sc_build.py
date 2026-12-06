#!/usr/bin/env python3
"""Build the parts in SolidCraft from their recipes (<recipes>/*.json) and the project config.
Per part: STEP + STL, volume / bbox / mass model, recipe checks (clear, hits, gaps, radii, probes); after a full build the
leg assembly (URDF + joint range check). Verdicts PASS | WARN | FAIL (verdict.py) -> out/cad_gate.json; summary -> out/parts_summary.json.

    python3 sc_build.py [P06_foot P04 ...] [--no-export] [--no-gen]
    python3 -I sc_build.py --selftest
"""
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sc_params  # noqa: E402
import verdict as V  # noqa: E402

ROOT, CAD, OUT, SC = sc_params.ROOT, sc_params.CAD, sc_params.OUT, sc_params.SC
SCRIPTS = OUT / "sc_scripts"
EXPORT_QUALITY = "fine"
# MuJoCo refuses STLs above 200k faces: such parts also get a coarser copy in out/view/ for assembly_view
MJ_STL_MAX_FACES = 200000
VIEW_QUALITY = "standard"
VIEW = OUT / "view"
CLI = shutil.which("solidcraft-cli") or "/Applications/SolidCraft.app/Contents/MacOS/solidcraft-cli"
DENSITY = {"ASA": 1.05, "PETG": 1.27, "PLA": 1.24}   # g/cm3, Bambu filament profiles
PICK_KEYS = ("edges", "faces")
GATE = []


def eval_picks(steps, ev):
    """SolidCraft picks take numbers only: evaluate expression coordinates with the part's parameters."""
    def pt(p):
        if isinstance(p, dict) and "point" in p:
            return dict(p, point=pt(p["point"]))
        if isinstance(p, list):
            return [round(ev.eval(v), 6) if isinstance(v, str) else v for v in p]
        return p
    out = []
    for s in steps:
        prm = s.get("params", {})
        if any(k in prm for k in PICK_KEYS):
            s = dict(s, params={k: ([pt(p) for p in v] if k in PICK_KEYS else v) for k, v in prm.items()})
        out.append(s)
    return out


def script_for(rec, cfg, override=None):
    """override: {parameter: expression} for probes; an unknown name raises."""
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


def sc_version():
    try:
        return subprocess.run([CLI, "--version"], capture_output=True, text=True, timeout=60).stdout.strip() or None
    except OSError:
        return None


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


def eval_script(script):
    with tempfile.TemporaryDirectory() as td:
        sp = Path(td) / "probe.json"
        sp.write_text(json.dumps(script))
        return evaluate(sp)


def clean_step(path):
    """STEP header FILE_NAME: file name only, no author or organisation."""
    s = path.read_text(errors="replace")
    s = re.sub(r"FILE_NAME\('[^']*','[^']*',\([^)]*\),\([^)]*\),", f"FILE_NAME('{path.name}','',(''),(''),", s, count=1)
    path.write_text(s)


def mass_model(vol, area, prof, cfg):
    """m = rho * (A * t_shell + max(V - A * t_shell, 0) * f_core), calibration in config print.mass_model."""
    key = f"{prof['walls']}w{prof['infill_pct']}"
    c = cfg["print"].get("mass_model", {}).get(key)
    if not c:
        return None, key
    t, f = c["t_shell"], c["f_core"]
    return DENSITY[prof["material"]] * (area * t + max(vol - area * t, 0.0) * f) / 1000.0, key


def stl_faces(path):
    with open(path, "rb") as f:
        head = f.read(84)
    return int.from_bytes(head[80:84], "little") if len(head) == 84 else 0


def view_copy(part):
    v = VIEW / f"{part}.stl"
    if stl_faces(OUT / f"{part}.stl") <= MJ_STL_MAX_FACES:
        v.unlink(missing_ok=True)
        return
    VIEW.mkdir(exist_ok=True)
    rc, so, se = run(["run", "--in", f"sc/{part}.sc", "--out", str(v.relative_to(CAD)), "--quality", VIEW_QUALITY, "--quiet"])
    if rc != 0 or stl_faces(v) > MJ_STL_MAX_FACES:
        v.unlink(missing_ok=True)
        print(f"WARN  {part}: view copy failed or still above {MJ_STL_MAX_FACES} faces", file=sys.stderr)


def build(rec, cfg, export=True):
    part = rec["part"]
    script, ev = script_for(rec, cfg)
    SCRIPTS.mkdir(parents=True, exist_ok=True)
    SC.mkdir(exist_ok=True)
    sp = SCRIPTS / f"{part}.json"
    sp.write_text(json.dumps(script, indent=1) + "\n")
    args = ["run", str(sp.relative_to(CAD)), "--save", f"sc/{part}.sc", "--quiet", "--param-check", "strict"]
    if export:
        args += ["--out", f"out/{part}.step", "--out", f"out/{part}.stl", "--quality", EXPORT_QUALITY]
    rc, so, se = run(args)
    res = {"part": part, "ok": rc == 0}
    if rc != 0:
        res["error"] = (se or so).strip()[-1500:]
        return res
    if export:
        clean_step(OUT / f"{part}.step")
        view_copy(part)
    m, err = evaluate(SC / f"{part}.sc")
    if m is None:
        res.update(ok=False, error=err)
        return res
    bodies = m["bodies"]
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
    res["checks"] = [run_check(part, c, b0["volume_mm3"], ev) for c in rec.get("checks", [])]
    res["checks"] += [judge_gap(part, c, ev) for c in rec.get("gaps", [])]
    if rec.get("radii"):
        res["checks"] += run_radii(part, rec, ev)
    res["checks"] += [run_probe(rec, cfg, p) for p in rec.get("probes", [])]
    if V.failed(res["checks"]):
        res["ok"] = False
    return res


def run_check(part, chk, v0, ev):
    name, kind = chk["name"], chk.get("kind", "clear")
    with tempfile.TemporaryDirectory() as td:
        cs = Path(td) / "check.json"
        cs.write_text(json.dumps({"commands": eval_picks(chk["steps"], ev)}))
        m, err = evaluate(SC / f"{part}.sc", cs)
    method = f"keep-out {kind} (solidcraft-cli eval)"
    if m is None:
        return dict(V.verdict(f"{part}: {name}", V.FAIL, method=method, detail=f"check did not run: {err}"), name=name)
    body = next((b for b in m["bodies"] if b["name"] == chk.get("body", "Part")), None)
    if body is None:
        return dict(V.verdict(f"{part}: {name}", V.FAIL, method=method, detail="part body gone after the check steps"), name=name)
    return judge_check(part, chk, v0 - body["volume_mm3"])


def judge_check(part, chk, removed):
    """kind clear: removed volume <= max_mm3 (0.5); kind hits: > min_mm3 (1.0), proves the keep-out meets material."""
    name, kind = chk["name"], chk.get("kind", "clear")
    method = f"keep-out {kind} (solidcraft-cli eval)"
    removed = round(removed, 1)
    if kind == "clear":
        lim = chk.get("max_mm3", 0.5)
        v = V.judge(f"{part}: {name}", removed <= lim, removed, f"<= {lim} mm3", method, known=chk.get("known"))
        detail = f"overlap {removed:.1f} mm3 (max {lim})"
    elif kind == "hits":
        lo = chk.get("min_mm3", 1.0)
        v = V.judge(f"{part}: {name}", removed > lo, removed, f"> {lo} mm3", method)
        detail = f"overlap {removed:.1f} mm3 (expected > {lo})"
    else:
        v = V.verdict(f"{part}: {name}", V.FAIL, method=method)
        detail = f"unknown kind {kind}"
    return dict(v, name=name, detail=detail + (f"  {v['detail']}" if v["detail"] else ""))


def judge_gap(part, chk, ev):
    """Config rule no feature reads: "value" >= "min", both recipe expressions."""
    name = chk["name"]
    got, need = round(ev.eval(chk["value"]), 2), round(ev.eval(chk["min"]), 2)
    v = V.judge(f"{part}: {name}", got >= need, got, f">= {need} mm", "recipe expression", known=chk.get("known"))
    detail = f"{chk['value']} = {got:.2f} mm (min {chk['min']} = {need:.2f})"
    return dict(v, name=name, detail=detail + (f"  {v['detail']}" if v["detail"] else ""))


def judge_radii(part, spec, faces, ev):
    """Each entry {name, point, axis, r, tol=0.005}: a coaxial cylinder face (1 deg, 0.05 mm) with |radius - r| <= tol."""
    out = []
    cyl = [f["cylinder"] for f in faces if f.get("surface_type") == "cylinder" and f.get("cylinder")]
    for e in spec:
        p = [ev.eval(v) if isinstance(v, str) else float(v) for v in e["point"]]
        a = [float(v) for v in e["axis"]]
        na = math.sqrt(sum(v * v for v in a))
        a = [v / na for v in a]
        want, tol = ev.eval(e["r"]), e.get("tol", 0.005)
        found = []
        for c in cyl:
            if abs(sum(x * y for x, y in zip(c["axis"], a))) < math.cos(math.radians(1.0)):
                continue
            d = [pi - oi for pi, oi in zip(p, c["origin"])]
            t = sum(x * y for x, y in zip(d, a))
            if math.sqrt(max(sum(x * x for x in d) - t * t, 0.0)) <= 0.05:
                found.append(round(c["radius"], 4))
        ok = any(abs(r - want) <= tol for r in found)
        v = V.judge(f"{part}: {e['name']}", ok, min(found, key=lambda r: abs(r - want)) if found else None,
                    f"r {want:.3f} +- {tol}", "model.faces cylinder radius")
        v["detail"] = f"coaxial cylinder radii {sorted(set(found))} vs {e['r']} = {want:.4f} mm"
        out.append(dict(v, name=e["name"]))
    return out


def run_radii(part, rec, ev):
    with tempfile.TemporaryDirectory() as td:
        sp, js = Path(td) / "faces.json", Path(td) / "faces_out.json"
        sp.write_text(json.dumps({"commands": [{"command": "model.faces", "params": {"body": "Part"}}]}))
        rc, so, se = run(["run", str(sp), "--in", str(SC / f"{part}.sc"), "--results", "--json-out", str(js), "--quiet"])
        res = json.loads(js.read_text()) if js.exists() else None
    if rc != 0 or not isinstance(res, list):
        return [dict(V.verdict(f"{part}: {e['name']}", V.FAIL, method="model.faces", detail=f"faces not read: {(se or so)[-300:]}"),
                     name=e["name"]) for e in rec["radii"]]
    return judge_radii(part, rec["radii"], res[0]["faces"], ev)


def run_probe(rec, cfg, pr):
    """Rebuild with "set" values: must build as one body; with "acts": <step>, removing that step must change the volume
    by > min_mm3 (catches picks or sizes that do not follow config)."""
    part, name = rec["part"], pr["name"]
    check, method = f"{part}: {name}", "parameter probe (solidcraft-cli eval)"
    fail = lambda detail, **k: dict(V.verdict(check, V.FAIL, method=method, detail=detail, **k), name=name)
    try:
        script, _ = script_for(rec, cfg, pr["set"])
    except (ValueError, KeyError, NameError, SyntaxError) as e:
        return fail(f"probe not applicable: {e}")
    m, err = eval_script(script)
    if m is None:
        return fail(f"build failed: {err[-300:]}", required="builds")
    errs = [t["name"] for t in m.get("timeline", []) if t.get("error")]
    if errs or len(m["bodies"]) != 1:
        return fail(f"feature errors {errs}, {len(m['bodies'])} bodies", required="builds, 1 body")
    v1 = m["bodies"][0]["volume_mm3"]
    if "acts" not in pr:
        return dict(V.verdict(check, V.PASS, round(v1, 2), "builds, 1 body", method, f"builds, vol {v1:.2f} mm3"), name=name)
    without = dict(script, commands=[c for c in script["commands"] if c.get("params", {}).get("name") != pr["acts"]])
    if len(without["commands"]) == len(script["commands"]):
        return fail(f"no step named {pr['acts']}")
    m2, err2 = eval_script(without)
    if m2 is None:
        return fail(f"build without {pr['acts']} failed: {err2[-300:]}")
    d = round(abs(v1 - m2["bodies"][0]["volume_mm3"]), 2)
    lim = pr.get("min_mm3", 1.0)
    v = V.judge(check, d > lim, d, f"> {lim} mm3", method)
    return dict(v, name=name, detail=f"{pr['acts']} changes the volume by {d:.2f} mm3 (min {lim})")


def cfg_expr(text, cfg):
    """'legs.ankle_height + legs.shin' -> number."""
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
    rc, so, se = run(["run", str(sp.relative_to(CAD)), "--save", f"sc/{name}.sc", "--out", f"out/{name}/{name}.urdf", "--quiet"])
    if rc != 0:
        print(f"FAIL    {name:22s} {(se or so).strip()[-600:]}")
        GATE.append(V.verdict(f"{name} build", V.FAIL, method="solidcraft-cli run", detail=(se or so).strip()[-300:]))
        return False
    print(f"OK      {name:22s} sc/{name}.sc, out/{name}/{name}.urdf")
    with tempfile.TemporaryDirectory() as td:
        fl = Path(td) / "fl.json"
        fl.write_text(json.dumps({"commands": [{"command": "joint.find_limits", "params": {"joint": j}} for j in a.get("limits", {})]}))
        rc, so, se = run(["run", str(fl), "--in", f"sc/{name}.sc", "--results", "--quiet"])
    try:
        res = json.loads(so[so.index("["):])
    except ValueError:
        res = None
        print(f"        find_limits did not run: {(se or so).strip()[-300:]}")
    verdicts = judge_limits(name, a.get("limits", {}), res, cfg)
    for v in verdicts:
        print(f"        {v['check']:22s} {v['status']:4s} part contact {v['measured']} deg vs config {v['required']} deg"
              + (f"  {v['detail']}" if v["detail"] else ""))
    GATE.extend(verdicts)
    return not V.failed(verdicts)


def judge_limits(assembly, limits, results, cfg):
    """limits: {joint: config path | {"config", "known"}}; results: joint.find_limits output or None.
    PASS when part contact comes at or beyond the config limit on both sides."""
    by_name = {r.get("name"): r for r in results or [] if isinstance(r, dict)}
    out = []
    for j, spec in limits.items():
        spec = {"config": spec} if isinstance(spec, str) else spec
        lo, hi = sc_params.lookup(cfg, spec["config"])
        check, method = f"{assembly} {j} range", "solidcraft joint.find_limits"
        vals = (by_name.get(j) or {}).get("values") or []
        if not vals or "min" not in vals[0] or "max" not in vals[0]:
            out.append(V.verdict(check, V.FAIL, required=[lo, hi], method=method, detail="no find_limits result"))
            continue
        got = [round(vals[0]["min"], 1), round(vals[0]["max"], 1)]
        out.append(V.judge(check, got[0] <= lo and got[1] >= hi, got, [lo, hi], method, known=spec.get("known")))
    return out


def selftest():
    """Gate logic without SolidCraft."""
    cfg = {"joint_limits_deg": {"knee": [0.0, 110.0], "ankle": [-45.0, 45.0]}}
    fx = [{"name": "knee", "values": [{"min": -95.8, "max": 95.8}]}, {"name": "ankle", "values": [{"min": -64.5, "max": 64.5}]}]
    st = lambda lim, res=fx: [v["status"] for v in judge_limits("leg", lim, res, cfg)]
    plain = {"knee": "joint_limits_deg.knee", "ankle": "joint_limits_deg.ankle"}
    assert st(plain) == [V.FAIL, V.PASS], st(plain)
    assert st(dict(plain, knee={"config": "joint_limits_deg.knee", "known": "O18"})) == [V.WARN, V.PASS]
    assert st(dict(plain, ankle={"config": "joint_limits_deg.ankle", "known": "x"}))[1] == V.PASS
    assert st(plain, None) == [V.FAIL, V.FAIL]
    assert st(plain, [{"name": "knee", "values": []}] + fx[1:]) == [V.FAIL, V.PASS]
    c = {"name": "k", "kind": "clear"}
    assert judge_check("P", c, 0.2)["status"] == V.PASS and judge_check("P", c, 12.0)["status"] == V.FAIL
    assert judge_check("P", dict(c, known="deck", pin_mm3=99.0), 12.0)["status"] == V.WARN
    assert judge_check("P", dict(c, known="deck"), 0.0)["status"] == V.PASS
    assert judge_check("P", {"name": "h", "kind": "hits"}, 0.0)["status"] == V.FAIL
    assert judge_check("P", {"name": "x", "kind": "nope"}, 0.0)["status"] == V.FAIL
    ev = sc_params.Evaluator()
    ev.set("a", 3.2, "mm"), ev.set("b", 10.0, "mm")
    g = {"name": "g", "value": "a", "min": "b"}
    assert judge_gap("P", g, ev)["status"] == V.FAIL
    assert judge_gap("P", dict(g, known="L1", pin_mm=4.0), ev)["status"] == V.WARN
    assert judge_gap("P", dict(g, min="a", known="L1"), ev)["status"] == V.PASS
    assert eval_picks([{"command": "solid.fillet", "params": {"edges": [[0, "a", "b/2"], {"point": ["-a", 1, 2]}]}}], ev) \
        == [{"command": "solid.fillet", "params": {"edges": [[0, 3.2, 5.0], {"point": [-3.2, 1, 2]}]}}]
    try:
        script_for(sc_params.load_recipe("P04_thigh"), sc_params.load_cfg(), {"no_such_parameter": "1 mm"})
        raise AssertionError("override of an unknown parameter must raise")
    except ValueError:
        pass
    faces = [{"surface_type": "cylinder", "cylinder": {"origin": [0, 0, 5], "axis": [0, 0, -1], "radius": 1.7}},
             {"surface_type": "plane"}]
    ev.set("r_ok", 1.7, "mm"), ev.set("r_bad", 1.6, "mm")
    rs = lambda r, pt=(0, 0, 0): judge_radii("P", [{"name": "bore", "point": list(pt), "axis": [0, 0, 1], "r": r}], faces, ev)[0]["status"]
    assert rs("r_ok") == V.PASS and rs("r_bad") == V.FAIL and rs("r_ok", (3, 0, 0)) == V.FAIL
    print("sc_build selftest: OK")
    return 0


def generate():
    """Run the recipe generators named in project.json (\"generators\"): generated recipes are not in git."""
    for g in sc_params.PROJECT.get("generators", []):
        r = subprocess.run([sys.executable, "-I", str(ROOT / g)], capture_output=True, text=True)
        if r.returncode:
            print(f"FAIL    generator {g}\n{(r.stderr or r.stdout).strip()[-400:]}")
            return False
    return True


def main(argv):
    if "--selftest" in argv:
        return selftest()
    if "--no-gen" not in argv and not generate():
        return 1
    export = "--no-export" not in argv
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
    failed = False
    for rp in recs:
        rec = sc_params.resolve(json.loads(rp.read_text()))
        if sel and not any(rec["part"].startswith(s) for s in sel):
            continue
        res = build(rec, cfg, export)
        if not res["ok"] and "checks" not in res:
            GATE.append(V.verdict(f"{rec['part']}: build", V.FAIL, method="solidcraft-cli run", detail=res.get("error", "")[-300:]))
        GATE.extend({k: v for k, v in c.items() if k != "name"} for c in res.get("checks", []))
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
            failed |= not build_assembly(ap, cfg)
    OUT.mkdir(exist_ok=True)
    summary_p.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    if not sel:
        V.write(OUT / "cad_gate.json", GATE, tool="sc_build", solidcraft=sc_version(), export=export)
    failed |= V.failed(GATE)
    print("verdicts: " + ", ".join(f"{k} {c}" for k, c in V.counts(GATE).items()))
    print("sc_build:", "FAILED" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
