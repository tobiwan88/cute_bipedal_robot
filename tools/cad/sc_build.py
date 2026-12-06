#!/usr/bin/env python3
"""Build the track A parts in SolidCraft from their recipes and config, without MCP.

    python3 tools/cad/sc_build.py                 # every recipe in track-a-cad/solidcraft/
    python3 tools/cad/sc_build.py P06_foot P04    # parts whose name starts with these
    python3 tools/cad/sc_build.py --no-export     # build, measure and check only

For each recipe track-a-cad/solidcraft/<part>.json:
  1. script = parameters.add for every config key in "params" (values from config/pebble_walker.json, see
     sc_params.py) + parameters.add for every "derived" expression + the recipe "steps" (SolidCraft commands);
     written to track-a-cad/out/sc_scripts/<part>.json. Edge/face picks may hold expressions ([0, "py0", "zb"]):
     SolidCraft takes numbers only there, so they are evaluated with the part's parameters (eval_picks)
  2. solidcraft-cli run <script> --save track-a-cad/sc/<part>.sc --out track-a-cad/out/<part>.step/.stl
  3. solidcraft-cli eval -> volume, area, bbox, body count, closed; STEP header FILE_NAME reduced to the file name
  4. each recipe "checks" entry runs on the saved design (solidcraft-cli eval <check> --in <part>.sc):
     kind "clear": the steps cut a keep-out body from the part; the removed volume must be <= max_mm3 (default 0.5);
     a check with "known": <open decision> and "pin_mm3" (+- "tol_mm3", default 1) reports KNOWN while the overlap
     stays at the pin (tools/cad/verdict.py); kind "hits": the volume must change
     recipe "gaps": a config rule no feature reads (value and min are expressions; "known" + "pin_mm" for KNOWN)
     recipe "probes": rebuild with other parameter values ("set"), must build as one body; "acts": <step> must
     still change the volume (a pick or size that does not follow config FAILs)
  4b. recipe "head" (head parts, gen/head_features.py): mesh checks on the export (tools/cad/head_checks.py, numpy):
     wall along the normal, boss pad wall, openings near bosses, boss underside overhang; numpy missing = UNVERIFIED
  5. mass: the effective-density model (README "Mass") with the print profile of config print.parts.<part>
     and the calibration in config print.mass_model; slicer masses from tools/cad/slice_mass.py when present
  6. assemblies track-a-cad/solidcraft/assemblies/*.json (after a full build): "@vars" replaced by config
     expressions, saved as sc/<name>.sc, URDF + STL meshes to out/<name>/, joint.find_limits for each joint in
     "limits" (part-on-part contact) compared with config: FAIL when contact comes before the config limit, KNOWN
     when the limit entry names an open decision and pins the contact angles ({"config", "known", "pin", "tol"}),
     UNVERIFIED (= failure) when find_limits does not run or returns no result for a joint
Verdicts: track-a-cad/out/cad_gate.json (PASS | FAIL | KNOWN | UNVERIFIED, config hash, SolidCraft version);
summary: track-a-cad/out/parts_summary.json. Last line `sc_build: OK|FAILED`. Standard library only.
    python3 -I tools/cad/sc_build.py --selftest   # gate logic on the recorded find_limits fixture; with
        solidcraft-cli also the link and foot probes on the recipe (PASS) and on the literal-pick fixtures (FAIL), else SKIP;
        head mesh checks (head_checks.selftest: fixtures cut from the pre-D47 P08 export must FAIL)
    python3 -I tools/cad/sc_build.py --selftest-geometry   # recipe keep-out checks on old-geometry fixtures (full builds)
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

ROOT = sc_params.ROOT
CAD = ROOT / "track-a-cad"
OUT = CAD / "out"
SC = CAD / "sc"
SCRIPTS = OUT / "sc_scripts"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
# STL tessellation (SolidCraft 0.55: standard gives 44k faces for the shell and a volume 0.29 % off the kernel; fine ~ the 0.50 face count)
EXPORT_QUALITY = "fine"
# MuJoCo 3.x/4.x STL decoder refuses more than 200000 faces: a part above it also gets a coarser visual copy in out/view/
# (assembly_view loads that one; every gate keeps reading out/<part>.stl at EXPORT_QUALITY)
MJ_STL_MAX_FACES = 200000
VIEW_QUALITY = "standard"
VIEW = OUT / "view"
CLI = shutil.which("solidcraft-cli") or "/Applications/SolidCraft.app/Contents/MacOS/solidcraft-cli"
DENSITY = {"ASA": 1.05, "PETG": 1.27, "PLA": 1.24}   # g/cm3, Bambu filament profiles (filament_density)


PICK_KEYS = ("edges", "faces")   # SolidCraft picks: points [x, y, z] (or {"point": [...]}) that snap to the nearest edge/face


def eval_picks(steps, ev):
    """SolidCraft takes numbers only in a pick, so a recipe pick may hold expressions ("zb", "foot_width/2"): they are
    evaluated here with the part's parameters, and the pick follows config like every other size (review G1/G4)."""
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
    """override: {SolidCraft parameter name (config or derived): expression} replaces that parameter (parameter probes);
    an unknown name raises, so a probe can never pass by setting nothing."""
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
        comment = d[2] if len(d) > 2 else "derived"
        val = ev.eval(text)
        unit = d[3] if len(d) > 3 else None
        ev.set(name, val, unit or "mm")
        p = {"name": name, "expression": text, "comment": comment}
        if unit is not None:
            p["unit"] = unit
        cmds.append({"command": "parameters.add", "params": p})
    if override:
        raise ValueError(f"{rec['part']}: override of unknown parameter(s) {sorted(override)}")
    cmds += eval_picks(rec["steps"], ev)
    return {"commands": cmds}, ev


GATE = []                 # every verdict of this run -> out/cad_gate.json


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


def stl_faces(path):
    with open(path, "rb") as f:
        head = f.read(84)
    return int.from_bytes(head[80:84], "little") if len(head) == 84 else 0


def view_copy(part):
    """Coarser visual STL for MuJoCo when the gate export is above its face limit; a stale copy is removed."""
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
    set_aside(SC / f"{part}.sc")
    args = ["run", str(sp.relative_to(CAD)), "--save", f"sc/{part}.sc", "--quiet", "--param-check", "strict"]   # typos in a command key stop the run
    if export:
        args += ["--out", f"out/{part}.step", "--out", f"out/{part}.stl", "--quality", EXPORT_QUALITY]
    rc, so, se = run(args)
    keep_if_same(SC / f"{part}.sc")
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
    for chk in rec.get("gaps", []):
        res["checks"].append(judge_gap(part, chk, ev))
    if rec.get("radii"):
        res["checks"] += run_radii(part, rec, ev)
    for pr in rec.get("probes", []):
        res["checks"].append(run_probe(rec, cfg, pr))
    if rec.get("head"):
        res["checks"] += [dict(v, name=v["check"].split(": ", 1)[-1]) for v in run_head(rec, cfg, export)]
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
        return dict(V.verdict(f"{part}: {name}", V.UNVERIFIED, method=method, detail=f"check did not run: {err}"), name=name)
    body = next((b for b in m["bodies"] if b["name"] == chk.get("body", "Part")), None)
    if body is None:
        return dict(V.verdict(f"{part}: {name}", V.UNVERIFIED, method=method, detail="part body gone after the check steps"),
                    name=name)
    return judge_check(part, chk, v0 - body["volume_mm3"])


def head_spec(rec, cfg):
    """Recipe "head" block -> numbers: string values are config expressions (cfg_expr)."""
    h = dict(rec["head"])
    for k in ("wall_min", "pad_min", "overhang_max_deg"):
        if isinstance(h.get(k), str):
            h[k] = cfg_expr(h[k], cfg)
    return h


def run_head(rec, cfg, export):
    """Mesh checks of a head part on its STL (the export of this run, else a temporary export of the saved design)."""
    part = rec["part"]
    try:
        import head_checks
    except ImportError as e:                       # numpy missing: the checks did not run -> failure
        return [V.verdict(f"{part}: head mesh checks", V.UNVERIFIED, method="head_checks", detail=f"not run: {e}")]
    spec = head_spec(rec, cfg)
    with tempfile.TemporaryDirectory() as td:
        stl = OUT / f"{part}.stl"
        if not export:
            stl = Path(td) / f"{part}.stl"
            rc, so, se = run(["run", "--in", str(SC / f"{part}.sc"), "--out", str(stl), "--quality", EXPORT_QUALITY, "--quiet"])
            if rc != 0:
                return [V.verdict(f"{part}: head mesh checks", V.UNVERIFIED, method="head_checks", detail=f"export failed: {(se or so)[-300:]}")]
        out, _ = head_checks.run_shell(part, stl, spec) if spec.get("kind", "shell") == "shell" else ([], None)
    return out


def judge_check(part, chk, removed):
    name, kind = chk["name"], chk.get("kind", "clear")
    method = f"keep-out {kind} (solidcraft-cli eval)"
    removed = round(removed, 1)
    if kind == "clear":
        lim = chk.get("max_mm3", 0.5)
        v = V.judge(f"{part}: {name}", removed <= lim, removed, f"<= {lim} mm3", method,
                    known=chk.get("known"), pin=chk.get("pin_mm3"), tol=chk.get("tol_mm3", 1.0))
        detail = f"overlap {removed:.1f} mm3 (max {lim})" + (f"  {v['detail']}" if v["detail"] else "")
        if v.get("known") and v["status"] == V.KNOWN:
            detail += f"  known: {v['known']}"
    elif kind == "hits":    # the keep-out must meet material (proves the check body is where we think)
        lo = chk.get("min_mm3", 1.0)
        v = V.judge(f"{part}: {name}", removed > lo, removed, f"> {lo} mm3", method)
        detail = f"overlap {removed:.1f} mm3 (expected > {lo})"
    else:
        v = V.verdict(f"{part}: {name}", V.FAIL, method=method, detail=f"unknown kind {kind}")
        detail = v["detail"]
    return dict(v, name=name, detail=detail)


def judge_gap(part, chk, ev):
    """A dimension rule of config that no feature reads (e.g. print.wire_channel): "value" and "min" are recipe
    expressions, evaluated with the part's parameters. Verdict rules as a keep-out check (KNOWN needs "pin_mm")."""
    name = chk["name"]
    got, need = round(ev.eval(chk["value"]), 2), round(ev.eval(chk["min"]), 2)
    v = V.judge(f"{part}: {name}", got >= need, got, f">= {need} mm", "recipe expression (sc_params.Evaluator)",
                known=chk.get("known"), pin=chk.get("pin_mm"), tol=chk.get("tol_mm", 0.05))
    detail = f"{chk['value']} = {got:.2f} mm (min {chk['min']} = {need:.2f})" + (f"  {v['detail']}" if v["detail"] else "")
    if v.get("known") and v["status"] == V.KNOWN:
        detail += f"  known: {v['known']}"
    return dict(v, name=name, detail=detail)


def judge_radii(part, spec, faces, ev):
    """Check 6: each entry {name, point: [expr x3], axis: [x3], r: expr, tol} needs a cylinder face of the body whose
    axis is parallel (1 deg) and passes within 0.05 mm of point, with |radius - r| <= tol (default 0.005 mm).
    faces: model.faces result of the saved design (body_topology), so the radius is the kernel's, not the recipe's."""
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
            ca = c["axis"]
            if abs(sum(x * y for x, y in zip(ca, a))) < math.cos(math.radians(1.0)):
                continue
            d = [pi - oi for pi, oi in zip(p, c["origin"])]
            t = sum(x * y for x, y in zip(d, a))
            off = math.sqrt(max(sum(x * x for x in d) - t * t, 0.0))
            if off <= 0.05:
                found.append(round(c["radius"], 4))
        ok = any(abs(r - want) <= tol for r in found)
        v = V.judge(f"{part}: {e['name']}", ok, min(found, key=lambda r: abs(r - want)) if found else None, f"r {want:.3f} +- {tol}",
                    "model.faces cylinder radius (solidcraft-cli run --results)")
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
        return [dict(V.verdict(f"{part}: {e['name']}", V.UNVERIFIED, method="model.faces", detail=f"faces not read: {(se or so)[-300:]}"),
                     name=e["name"]) for e in rec["radii"]]
    return judge_radii(part, rec["radii"], res[0]["faces"], ev)


def eval_script(script):
    """Run a command script without a design (solidcraft-cli eval) -> (measurement, error)."""
    with tempfile.TemporaryDirectory() as td:
        sp = Path(td) / "probe.json"
        sp.write_text(json.dumps(script))
        return evaluate(sp)


def run_probe(rec, cfg, pr):
    """Parameter probe: rebuild the part from its recipe with "set" ({parameter: expression}) and require a clean
    build (no feature error, one body); with "acts": <step name>, the build without that step must differ in volume
    by more than "min_mm3" (default 1), i.e. the feature still finds its edges at the probed values.
    Catches picks or sizes that do not follow config (review G1: a literal fillet pick)."""
    part, name = rec["part"], pr["name"]
    check, method = f"{part}: {name}", "parameter probe (solidcraft-cli eval)"
    try:
        script, _ = script_for(rec, cfg, pr["set"])
    except (ValueError, KeyError, NameError, SyntaxError) as e:
        return dict(V.verdict(check, V.FAIL, method=method, detail=f"probe not applicable: {e}"), name=name)
    m, err = eval_script(script)
    if m is None:
        return dict(V.verdict(check, V.FAIL, required="builds", method=method, detail=f"build failed: {err[-300:]}"), name=name)
    errs = [t["name"] for t in m.get("timeline", []) if t.get("error")]
    if errs or len(m["bodies"]) != 1:
        return dict(V.verdict(check, V.FAIL, required="builds, 1 body", method=method,
                              detail=f"feature errors {errs}, {len(m['bodies'])} bodies"), name=name)
    v1 = m["bodies"][0]["volume_mm3"]
    if "acts" not in pr:
        return dict(V.verdict(check, V.PASS, measured=round(v1, 2), required="builds, 1 body", method=method,
                              detail=f"builds, vol {v1:.2f} mm3"), name=name)
    without = dict(script, commands=[c for c in script["commands"] if c.get("params", {}).get("name") != pr["acts"]])
    if len(without["commands"]) == len(script["commands"]):
        return dict(V.verdict(check, V.FAIL, method=method, detail=f"no step named {pr['acts']}"), name=name)
    m2, err2 = eval_script(without)
    if m2 is None:
        return dict(V.verdict(check, V.UNVERIFIED, method=method, detail=f"build without {pr['acts']} failed: {err2[-300:]}"),
                    name=name)
    d = round(abs(v1 - m2["bodies"][0]["volume_mm3"]), 2)
    lim = pr.get("min_mm3", 1.0)
    v = V.judge(check, d > lim, d, f"> {lim} mm3", method)
    return dict(v, name=name, detail=f"{pr['acts']} changes the volume by {d:.2f} mm3 (min {lim})")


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
        res = None
        print(f"        find_limits did not run: {(se or so).strip()[-300:]}")
    verdicts = judge_limits(name, a.get("limits", {}), res, cfg)
    for v in verdicts:
        print(f"        {v['check']:22s} {v['status']:10s} part contact {v['measured']} deg vs config {v['required']} deg"
              + (f"  {v['detail']}" if v["detail"] else "") + (f"  known: {v['known']}" if v.get("known") else ""))
    GATE.extend(verdicts)
    return not V.failed(verdicts)


def judge_limits(assembly, limits, results, cfg):
    """limits: {joint: config path | {"config", "known", "pin": [min, max], "tol"}}; results: joint.find_limits output
    (list, one entry per joint in order) or None when it did not run -> one verdict per joint."""
    by_name = {r.get("name"): r for r in results or [] if isinstance(r, dict)}
    out = []
    for j, spec in limits.items():
        spec = {"config": spec} if isinstance(spec, str) else spec
        lo, hi = sc_params.lookup(cfg, spec["config"])
        check, method = f"{assembly} {j} range", "solidcraft joint.find_limits"
        vals = (by_name.get(j) or {}).get("values") or []
        if not vals or "min" not in vals[0] or "max" not in vals[0]:
            out.append(V.verdict(check, V.UNVERIFIED, required=[lo, hi], method=method, detail="no find_limits result"))
            continue
        got = [round(vals[0]["min"], 1), round(vals[0]["max"], 1)]
        out.append(V.judge(check, got[0] <= lo and got[1] >= hi, got, [lo, hi], method,
                           known=spec.get("known"), pin=spec.get("pin"), tol=spec.get("tol", 1.0)))
    return out


def selftest():
    """Gate logic on recorded SolidCraft output: the pre-O18 knee (contact +-95.8 deg vs 0..110) must FAIL without the
    known note, be KNOWN with it, FAIL when the pin is wrong or when the result is missing; keep-out, gap and pick
    logic; then the link parameter probes (probe_selftest)."""
    cfg = {"joint_limits_deg": {"knee": [0.0, 110.0], "ankle": [-45.0, 45.0]}}
    fx = json.loads((FIXTURES / "leg_find_limits_2026-12-04.json").read_text())["results"]
    st = lambda lim, res=fx: [v["status"] for v in judge_limits("leg", lim, res, cfg)]
    plain = {"knee": "joint_limits_deg.knee", "ankle": "joint_limits_deg.ankle"}
    assert st(plain) == [V.FAIL, V.PASS], st(plain)
    known = dict(plain, knee={"config": "joint_limits_deg.knee", "known": "O18", "pin": [-95.8, 95.8], "tol": 1.0})
    assert st(known) == [V.KNOWN, V.PASS], st(known)
    assert st(dict(known, knee=dict(known["knee"], pin=[-98.0, 98.0]))) == [V.FAIL, V.PASS]       # drift
    assert st(dict(known, ankle={"config": "joint_limits_deg.ankle", "known": "x", "pin": [-64.5, 64.5]}))[1] == V.FAIL
    assert st(plain, None) == [V.UNVERIFIED, V.UNVERIFIED]
    assert st(plain, fx[:1]) == [V.FAIL, V.UNVERIFIED]
    assert st(plain, [{"name": "knee", "values": []}] + fx[1:]) == [V.UNVERIFIED, V.PASS]
    # D28 fixed the knee: the shipped leg assembly must reject the pre-D28 geometry (FAIL, no known note left)
    leg = json.loads((sc_params.RECIPES / "assemblies/leg.json").read_text())["limits"]
    real = sc_params.load_cfg()
    assert [v["status"] for v in judge_limits("leg", leg, fx, real)] == [V.FAIL, V.PASS]
    # part keep-out checks
    c = {"name": "k", "kind": "clear"}
    assert judge_check("P", c, 0.2)["status"] == V.PASS and judge_check("P", c, 12.0)["status"] == V.FAIL
    ck = dict(c, known="deck", pin_mm3=12.0)
    assert judge_check("P", ck, 12.0)["status"] == V.KNOWN and judge_check("P", ck, 0.0)["status"] == V.FAIL
    assert judge_check("P", dict(c, known="deck"), 12.0)["status"] == V.FAIL                        # no pin
    assert judge_check("P", {"name": "h", "kind": "hits"}, 0.0)["status"] == V.FAIL
    # gap rules (expression value vs minimum, KNOWN with a pin)
    ev = sc_params.Evaluator()
    ev.set("a", 3.2, "mm"), ev.set("b", 10.0, "mm")
    g = {"name": "g", "value": "a", "min": "b"}
    assert judge_gap("P", g, ev)["status"] == V.FAIL
    assert judge_gap("P", dict(g, known="L1", pin_mm=3.2), ev)["status"] == V.KNOWN
    assert judge_gap("P", dict(g, known="L1", pin_mm=4.0), ev)["status"] == V.FAIL                 # drift
    assert judge_gap("P", dict(g, min="a", known="L1", pin_mm=3.2), ev)["status"] == V.FAIL        # stale known
    # picks from expressions; overrides of unknown names raise
    assert eval_picks([{"command": "solid.fillet", "params": {"edges": [[0, "a", "b/2"], {"point": ["-a", 1, 2]}]}}], ev) \
        == [{"command": "solid.fillet", "params": {"edges": [[0, 3.2, 5.0], {"point": [-3.2, 1, 2]}]}}]
    link = sc_params.load_recipe("P04_thigh")
    try:
        script_for(link, real, {"no_such_parameter": "1 mm"})
        raise AssertionError("override of an unknown parameter must raise")
    except ValueError:
        pass
    # check 6 on recorded faces of the P12 arm (2026-12-05): bore r 1.7 = print.screw_slide_clear/2; a bore made
    # with the locating size (1.6) or no cylinder at the point must FAIL
    faces = json.loads((FIXTURES / "p12_faces_2026-12-05.json").read_text())
    ev.set("r_ok", 1.7, "mm"), ev.set("r_bad", 1.6, "mm")
    rs = lambda r, pt=(0, 0, 0): judge_radii("P", [{"name": "bore", "point": list(pt), "axis": [0, 0, 1], "r": r}], faces, ev)[0]["status"]
    assert rs("r_ok") == V.PASS and rs("r_bad") == V.FAIL and rs("r_ok", (3, 0, 0)) == V.FAIL
    try:                                            # head mesh checks: known answers + old-geometry fixtures (numpy)
        import head_checks
        assert head_checks.selftest() == 0, "head_checks selftest failed"
    except ImportError as e:
        raise AssertionError(f"head_checks selftest did not run: {e}")
    print(probe_selftest(real))


PICK_FIXTURES = ("link_fillet_literal_pick_2026-12-05.json", "foot_corner_literal_pick_2026-12-05.json")
GEOM_FIXTURES = ("p08_tab_untrimmed_pre_d47.json",)


def geometry_selftest(cfg):
    """Recipe checks against the old geometry (needs solidcraft-cli, a full part build each, ~2 min for P08): each
    fixture appends the old features to the current recipe; the named keep-out check must PASS on the recipe as
    built (out/cad_gate.json) and FAIL on the fixture build. Run by check.sh --full."""
    if not (shutil.which("solidcraft-cli") or Path(CLI).exists()):
        print("sc_build geometry selftest: SKIP (no solidcraft-cli)")
        return 1
    ok = True
    for f in GEOM_FIXTURES:
        fx = json.loads((FIXTURES / f).read_text())
        rec = sc_params.load_recipe(fx["part"])
        chk = next(c for c in rec["checks"] if c["name"] == fx["check"])
        old = dict(rec, steps=rec["steps"] + fx["append"])
        script, ev = script_for(old, cfg)
        with tempfile.TemporaryDirectory() as td:
            sp, design = Path(td) / "s.json", Path(td) / "fixture.sc"
            sp.write_text(json.dumps(script))
            rc, so, se = run(["run", str(sp), "--save", str(design), "--quiet", "--param-check", "strict"])
            if rc != 0:
                print(f"FAIL {f}: fixture build failed: {(se or so)[-300:]}")
                ok = False
                continue
            m, err = evaluate(design)
            cs = Path(td) / "check.json"
            cs.write_text(json.dumps({"commands": eval_picks(chk["steps"], ev)}))
            m2, err2 = evaluate(design, cs)
        if m is None or m2 is None:
            print(f"FAIL {f}: check did not run: {err or err2}")
            ok = False
            continue
        v0 = next(b for b in m["bodies"] if b["name"] == "Part")["volume_mm3"]
        v1 = next(b for b in m2["bodies"] if b["name"] == "Part")["volume_mm3"]
        v = judge_check(fx["part"], chk, v0 - v1)
        good = v["status"] == V.FAIL
        ok &= good
        print(f"{'OK' if good else 'FAIL'}   {fx['part']}: {fx['check']} on {f} -> {v['status']} ({v['detail']})")
    print(f"sc_build geometry selftest: {'OK' if ok else 'FAILED'}")
    return 0 if ok else 1


def probe_selftest(cfg):
    """Review G1/G4 regression (needs solidcraft-cli): each fixture holds the pre-stage-2 step with literal picks;
    the part's probes must PASS on the recipe and FAIL with the fixture step swapped in. Without solidcraft-cli the
    probes are reported as SKIP, never as a pass."""
    if not (shutil.which("solidcraft-cli") or Path(CLI).exists()):
        return "sc_build selftest: OK (logic only; SKIP parameter probes: no solidcraft-cli)"
    lines = []
    for f in PICK_FIXTURES:
        fx = json.loads((FIXTURES / f).read_text())
        rec = sc_params.load_recipe(fx["part"])
        assert rec.get("probes"), f"{fx['part']} recipe has no probes"
        now = [run_probe(rec, cfg, p) for p in rec["probes"]]
        assert all(v["status"] == V.PASS for v in now), [(v["check"], v["status"], v["detail"]) for v in now]
        name = fx["step"]["params"]["name"]
        old = dict(rec, steps=[fx["step"] if s.get("params", {}).get("name") == name else s for s in rec["steps"]])
        assert old["steps"] != rec["steps"], f"no step {name} in the {fx['part']} recipe"
        was = [run_probe(old, cfg, p) for p in rec["probes"]]
        assert all(v["status"] == V.FAIL for v in was), [(v["check"], v["status"], v["detail"]) for v in was]
        lines.append(f"  {fx['part']}: {len(now)} probes PASS on the recipe, FAIL on {f}: " + "; ".join(v["detail"] for v in was))
    return "\n".join(lines + ["sc_build selftest: OK"])


def main(argv):
    if "--selftest-geometry" in argv:
        return geometry_selftest(sc_params.load_cfg())
    if "--selftest" in argv:
        return selftest()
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
        bb = res["bbox"]
        mg = res.get("mass_model_g")
        print(f"OK      {res['part']:22s} bbox {bb[0]:6.1f} x {bb[1]:6.1f} x {bb[2]:6.1f} mm  vol {res['volume_mm3']/1000:6.1f} cm3"
              f"  area {res['area_mm2']/100:6.1f} cm2  model {mg if mg is not None else '-':>5} g ({res.get('mass_model_profile', '-')})"
              f"  slicer {res.get('slicer_g', '-')} g")
        for w in res["warnings"]:
            print(f"        warning {w}")
        for c in res["checks"]:
            print(f"        check {c['name']:34s} {c['status']:4s} {c['detail']}")
    head = [sc_params.resolve(json.loads(r.read_text())) for r in recs if r.stem == "P08_shell"]
    if head and not failed and head[0].get("head", {}).get("sweeps") and (not sel or any(p.startswith(s) for s in sel for p in ("P08", "P10", "P12"))):
        try:                                       # check 4: arm / ear sweeps against the P08 skin (exported STLs)
            import head_checks
            hv = head_checks.run_sweeps(head_spec(head[0], cfg), OUT)
        except ImportError as e:
            hv = [V.verdict("P08_shell: head sweeps", V.UNVERIFIED, method="head_checks", detail=f"not run: {e}")]
        for v in hv:
            print(f"        sweep {v['check']:52s} {v['status']:4s} {v['detail']}")
        GATE.extend(hv)
    if not sel and not failed and export:
        for ap in sorted((sc_params.RECIPES / "assemblies").glob("*.json")):
            failed |= not build_assembly(ap, cfg)
    OUT.mkdir(exist_ok=True)
    summary_p.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    if not sel:
        V.write(OUT / "cad_gate.json", GATE, tool="sc_build", solidcraft=sc_version(), export=export)
    failed |= V.failed(GATE)
    n = {s: sum(v["status"] == s for v in GATE) for s in (V.PASS, V.KNOWN, V.FAIL, V.UNVERIFIED)}
    print("verdicts: " + ", ".join(f"{k} {c}" for k, c in n.items()))
    print("sc_build:", "FAILED" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
