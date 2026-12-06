#!/usr/bin/env python3
"""Recipe and assembly verification checks for SolidCraft builds (PASS | WARN | FAIL).

Single responsibility: evaluate recipe checks (keep-out booleans), gaps, coaxial cylinder radii,
parameter probes, and assembly joint.find_limits against config/requirements.
"""
from __future__ import annotations

import json
import math
import tempfile
from pathlib import Path

import sc_params
import verdict as V


def judge_check(part: str, chk: dict, removed: float) -> dict:
    """kind clear: removed volume <= max_mm3 (0.5); kind hits: > min_mm3 (1.0)."""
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


def run_check(part: str, chk: dict, v0: float, ev, eval_picks_fn, evaluate_fn) -> dict:
    name, kind = chk["name"], chk.get("kind", "clear")
    with tempfile.TemporaryDirectory() as td:
        cs = Path(td) / "check.json"
        cs.write_text(json.dumps({"commands": eval_picks_fn(chk["steps"], ev)}))
        m, err = evaluate_fn(sc_params.SC / f"{part}.sc", cs)
    method = f"keep-out {kind} (solidcraft-cli eval)"
    if m is None:
        return dict(V.verdict(f"{part}: {name}", V.FAIL, method=method, detail=f"check did not run: {err}"), name=name)
    body = next((b for b in m["bodies"] if b["name"] == chk.get("body", "Part")), None)
    if body is None:
        return dict(V.verdict(f"{part}: {name}", V.FAIL, method=method, detail="part body gone after the check steps"), name=name)
    return judge_check(part, chk, v0 - body["volume_mm3"])


def judge_gap(part: str, chk: dict, ev) -> dict:
    """Config rule no feature reads: 'value' >= 'min', both recipe expressions."""
    name = chk["name"]
    got, need = round(ev.eval(chk["value"]), 2), round(ev.eval(chk["min"]), 2)
    v = V.judge(f"{part}: {name}", got >= need, got, f">= {need} mm", "recipe expression", known=chk.get("known"))
    detail = f"{chk['value']} = {got:.2f} mm (min {chk['min']} = {need:.2f})"
    return dict(v, name=name, detail=detail + (f"  {v['detail']}" if v["detail"] else ""))


def judge_radii(part: str, spec: list[dict], faces: list[dict], ev) -> list[dict]:
    """Each entry {name, point, axis, r, tol=0.005}: coaxial cylinder face with |radius - r| <= tol."""
    out = []
    cyls = [f["cylinder"] for f in faces if f.get("surface_type") == "cylinder" and f.get("cylinder")]
    for entry in spec:
        p = [ev.eval(v) if isinstance(v, str) else float(v) for v in entry["point"]]
        axis = [float(v) for v in entry["axis"]]
        norm = math.sqrt(sum(v * v for v in axis))
        axis = [v / norm for v in axis]
        want, tol = ev.eval(entry["r"]), entry.get("tol", 0.005)
        found = []
        for c in cyls:
            if abs(sum(x * y for x, y in zip(c["axis"], axis))) < math.cos(math.radians(1.0)):
                continue
            d = [pi - oi for pi, oi in zip(p, c["origin"])]
            t = sum(x * y for x, y in zip(d, axis))
            if math.sqrt(max(sum(x * x for x in d) - t * t, 0.0)) <= 0.05:
                found.append(round(c["radius"], 4))
        ok = any(abs(r - want) <= tol for r in found)
        v = V.judge(
            f"{part}: {entry['name']}", ok,
            min(found, key=lambda r: abs(r - want)) if found else None,
            f"r {want:.3f} +- {tol}", "model.faces cylinder radius",
        )
        v["detail"] = f"coaxial cylinder radii {sorted(set(found))} vs {entry['r']} = {want:.4f} mm"
        out.append(dict(v, name=entry["name"]))
    return out


def run_radii(part: str, rec: dict, ev, run_cli_fn) -> list[dict]:
    with tempfile.TemporaryDirectory() as td:
        sp, js = Path(td) / "faces.json", Path(td) / "faces_out.json"
        sp.write_text(json.dumps({"commands": [{"command": "model.faces", "params": {"body": "Part"}}]}))
        rc, so, se = run_cli_fn(["run", str(sp), "--in", str(sc_params.SC / f"{part}.sc"),
                                 "--results", "--json-out", str(js), "--quiet"])
        res = json.loads(js.read_text()) if js.exists() else None
    if rc != 0 or not isinstance(res, list):
        return [
            dict(V.verdict(f"{part}: {e['name']}", V.FAIL, method="model.faces",
                           detail=f"faces not read: {(se or so)[-300:]}"), name=e["name"])
            for e in rec["radii"]
        ]
    return judge_radii(part, rec["radii"], res[0]["faces"], ev)


def run_probe(rec: dict, cfg: dict, pr: dict, script_for_fn, eval_script_fn) -> dict:
    """Rebuild with 'set' overrides: must build as one body; with 'acts', removing that step must change volume."""
    part, name = rec["part"], pr["name"]
    check, method = f"{part}: {name}", "parameter probe (solidcraft-cli eval)"
    fail = lambda detail, **kw: dict(V.verdict(check, V.FAIL, method=method, detail=detail, **kw), name=name)
    try:
        script, _ = script_for_fn(rec, cfg, pr["set"])
    except (ValueError, KeyError, NameError, SyntaxError) as exc:
        return fail(f"probe not applicable: {exc}")
    m, err = eval_script_fn(script)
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
    m2, err2 = eval_script_fn(without)
    if m2 is None:
        return fail(f"build without {pr['acts']} failed: {err2[-300:]}")
    delta = round(abs(v1 - m2["bodies"][0]["volume_mm3"]), 2)
    lim = pr.get("min_mm3", 1.0)
    v = V.judge(check, delta > lim, delta, f"> {lim} mm3", method)
    return dict(v, name=name, detail=f"{pr['acts']} changes the volume by {delta:.2f} mm3 (min {lim})")


def judge_limits(assembly: str, limits: dict, results: list | None, cfg: dict) -> list[dict]:
    """PASS when part contact comes at or beyond the config limit on both sides."""
    by_name = {r.get("name"): r for r in results or [] if isinstance(r, dict)}
    out = []
    for joint, spec in limits.items():
        spec = {"config": spec} if isinstance(spec, str) else spec
        lo, hi = sc_params.lookup(cfg, spec["config"])
        check, method = f"{assembly} {joint} range", "solidcraft joint.find_limits"
        vals = (by_name.get(joint) or {}).get("values") or []
        if not vals or "min" not in vals[0] or "max" not in vals[0]:
            out.append(V.verdict(check, V.FAIL, required=[lo, hi], method=method, detail="no find_limits result"))
            continue
        got = [round(vals[0]["min"], 1), round(vals[0]["max"], 1)]
        out.append(V.judge(check, got[0] <= lo and got[1] >= hi, got, [lo, hi], method, known=spec.get("known")))
    return out


def run_part_checks(part: str, rec: dict, cfg: dict, vol_mm3: float, ev,
                    eval_picks_fn, evaluate_fn, run_cli_fn, script_for_fn, eval_script_fn) -> list[dict]:
    checks = [run_check(part, c, vol_mm3, ev, eval_picks_fn, evaluate_fn) for c in rec.get("checks", [])]
    checks += [judge_gap(part, c, ev) for c in rec.get("gaps", [])]
    if rec.get("radii"):
        checks += run_radii(part, rec, ev, run_cli_fn)
    checks += [run_probe(rec, cfg, p, script_for_fn, eval_script_fn) for p in rec.get("probes", [])]
    return checks


def selftest(eval_picks_fn, script_for_fn) -> int:
    """Gate logic unit tests without SolidCraft."""
    cfg = {"joint_limits_deg": {"knee": [0.0, 110.0], "ankle": [-45.0, 45.0]}}
    fx = [{"name": "knee", "values": [{"min": -95.8, "max": 95.8}]},
          {"name": "ankle", "values": [{"min": -64.5, "max": 64.5}]}]
    st = lambda lim, res=fx: [v["status"] for v in judge_limits("leg", lim, res, cfg)]
    plain = {"knee": "joint_limits_deg.knee", "ankle": "joint_limits_deg.ankle"}
    assert st(plain) == [V.FAIL, V.PASS], st(plain)
    assert st(dict(plain, knee={"config": "joint_limits_deg.knee", "known": "O18"})) == [V.WARN, V.PASS]
    assert st(dict(plain, ankle={"config": "joint_limits_deg.ankle", "known": "x"}))[1] == V.PASS
    assert st(plain, None) == [V.FAIL, V.FAIL]
    assert st(plain, [{"name": "knee", "values": []}] + fx[1:]) == [V.FAIL, V.PASS]

    c = {"name": "k", "kind": "clear"}
    assert judge_check("P", c, 0.2)["status"] == V.PASS and judge_check("P", c, 12.0)["status"] == V.FAIL
    assert judge_check("P", dict(c, known="deck"), 12.0)["status"] == V.WARN
    assert judge_check("P", dict(c, known="deck"), 0.0)["status"] == V.PASS
    assert judge_check("P", {"name": "h", "kind": "hits"}, 0.0)["status"] == V.FAIL
    assert judge_check("P", {"name": "x", "kind": "nope"}, 0.0)["status"] == V.FAIL

    ev = sc_params.Evaluator()
    ev.set("a", 3.2, "mm")
    ev.set("b", 10.0, "mm")
    g = {"name": "g", "value": "a", "min": "b"}
    assert judge_gap("P", g, ev)["status"] == V.FAIL
    assert judge_gap("P", dict(g, known="L1"), ev)["status"] == V.WARN
    assert judge_gap("P", dict(g, min="a", known="L1"), ev)["status"] == V.PASS
    assert eval_picks_fn([{"command": "solid.fillet", "params": {"edges": [[0, "a", "b/2"], {"point": ["-a", 1, 2]}]}}], ev) \
        == [{"command": "solid.fillet", "params": {"edges": [[0, 3.2, 5.0], {"point": [-3.2, 1, 2]}]}}]

    try:
        script_for_fn(sc_params.load_recipe("P04_thigh"), sc_params.load_cfg(), {"no_such_parameter": "1 mm"})
        raise AssertionError("override of an unknown parameter must raise")
    except ValueError:
        pass

    faces = [{"surface_type": "cylinder", "cylinder": {"origin": [0, 0, 5], "axis": [0, 0, -1], "radius": 1.7}},
             {"surface_type": "plane"}]
    ev.set("r_ok", 1.7, "mm")
    ev.set("r_bad", 1.6, "mm")
    rs = lambda r, pt=(0, 0, 0): judge_radii("P", [{"name": "bore", "point": list(pt), "axis": [0, 0, 1], "r": r}], faces, ev)[0]["status"]
    assert rs("r_ok") == V.PASS and rs("r_bad") == V.FAIL and rs("r_ok", (3, 0, 0)) == V.FAIL
    print("sc_build selftest: OK")
    return 0
