#!/usr/bin/env python3
"""SolidCraft user parameters of a part, taken from the project config (track-a-cad/project.json).

Each recipe <recipes>/<part>.json lists the config keys it uses under "params" (dotted paths, list
items as path[i], optional ":unit" suffix). A key becomes a SolidCraft parameter named after it:
    foot.length -> foot_length      servo_sts3215.body[1] -> servo_body_1      legs.ankle_height -> legs_ankle_height
(the block "servo_sts3215" is shortened to "servo"). Units: mm, except keys ending in _deg (deg) and ":" overrides.

    python3 sc_params.py P06_foot            # {"name": "value unit", ...} for solidcraft-cli --params-file
    python3 sc_params.py P06_foot --table    # name, value, config key
Standard library only.
"""
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

def _root():
    if os.environ.get("PROJECT_ROOT"):
        return Path(os.environ["PROJECT_ROOT"]).resolve()
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else Path.cwd()


# project layout: <root>/track-a-cad/project.json (override with $CAD_PROJECT) names config, work dir and recipes
ROOT = _root()
PROJECT = json.loads(Path(os.environ.get("CAD_PROJECT", ROOT / "track-a-cad/project.json")).read_text())
CFG = ROOT / PROJECT["config"]
CAD = ROOT / PROJECT["cad_dir"]
OUT = CAD / "out"
SC = CAD / "sc"
RECIPES = ROOT / PROJECT["recipes"]
ALIAS = {"servo_sts3215": "servo"}


def load_cfg():
    return json.loads(CFG.read_text())


def lookup(cfg, path):
    node = cfg
    for part in path.split("."):
        m = re.fullmatch(r"([A-Za-z0-9_]+)((?:\[\d+\])*)", part)
        node = node[m.group(1)]
        for idx in re.findall(r"\[(\d+)\]", m.group(2)):
            node = node[int(idx)]
    return node


def param_name(path):
    block, _, rest = path.partition(".")
    name = ALIAS.get(block, block) + ("_" + rest if rest else "")
    return re.sub(r"\[(\d+)\]", r"_\1", name).replace(".", "_")


def unit_of(path, override=None):
    if override is not None:
        return override
    return "deg" if path.split(".")[-1].split("[")[0].endswith("_deg") else "mm"


def params(recipe, cfg=None):
    """[(name, value, unit, config path)] for the recipe's config keys."""
    cfg = cfg or load_cfg()
    out = []
    for entry in recipe.get("params", []):
        path, _, unit = entry.partition(":")
        val = lookup(cfg, path)
        if not isinstance(val, (int, float)):
            raise SystemExit(f"{recipe['part']}: config {path} is not a number ({val!r})")
        out.append((param_name(path), float(val), unit_of(path, unit if _ else None), path))
    return out


def expr(value, unit):
    v = f"{value:.6g}"
    return f"{v} {unit}" if unit else v


class Evaluator:
    """Numeric values of config and derived parameters (Python side of the SolidCraft expressions).
    Angles are kept in radians here, so tan(foot_toe_chamfer_deg) gives the same number as in SolidCraft."""

    FUNCS = {k: getattr(math, k) for k in ("sin", "cos", "tan", "sqrt", "hypot", "atan", "atan2", "floor", "ceil", "pi")}
    FUNCS.update(abs=abs, min=min, max=max, pow=pow, sign=lambda x: (x > 0) - (x < 0))

    def __init__(self):
        self.ns = dict(self.FUNCS)

    def set(self, name, value, unit):
        self.ns[name] = math.radians(value) if unit == "deg" else value

    def eval(self, text):
        if isinstance(text, (int, float)):
            return float(text)
        t = re.sub(r"(\d)\s*(mm|deg)\b", lambda m: m.group(1) + ("*pi/180" if m.group(2) == "deg" else ""), text)
        return float(eval(t.replace("^", "**"), {"__builtins__": {}}, self.ns))


def resolve(rec):
    """A recipe with "template": "_name" takes params, derived, steps and checks from track-a-cad/solidcraft/_name.json;
    its own "params" are added first and its own "derived" go before the template's (e.g. the link length)."""
    if "template" not in rec:
        return rec
    t = json.loads((RECIPES / f"{rec['template']}.json").read_text())
    out = dict(t)
    out.update({k: v for k, v in rec.items() if k not in ("params", "derived")})
    out["params"] = rec.get("params", []) + t.get("params", [])
    out["derived"] = rec.get("derived", []) + t.get("derived", [])
    return out


def load_recipe(part):
    p = RECIPES / f"{part}.json"
    if not p.exists():
        raise SystemExit(f"no recipe {p.relative_to(ROOT)}")
    return resolve(json.loads(p.read_text()))


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    rec = load_recipe(argv[0])
    ps = params(rec)
    if "--table" in argv:
        for n, v, u, path in ps:
            print(f"{n:34s} {expr(v, u):>12s}  {path}")
    else:
        print(json.dumps({n: expr(v, u) for n, v, u, _ in ps}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
