#!/usr/bin/env python3
"""Slicer mass of the track A parts with the Bambu Studio CLI (gate evidence for part masses).

    python3 slice_mass.py                # every part in config print.parts that has an STL in <cad_dir>/out
    python3 slice_mass.py P06_foot       # one part
    python3 slice_mass.py --fit [--write]  # refit config print.mass_model from the stored results

Profiles are flattened from the installed Bambu Studio (machine "Bambu Lab P1S 0.4 nozzle", process
"0.20mm Standard @BBL X1C", Bambu ASA / PETG HF / PLA Basic) with walls, infill and gyroid from config
print.parts.<part>. The STL is turned to its print orientation (orient: z_up | x_down | x_up | y_down) first.
part_g = filament of a slice without supports (the part as weighed); with_supports_g / minutes when the profile
asks for supports. Results: <cad_dir>/out/slice_results.json (with SolidCraft volume and area from
parts_summary.json, which the fit uses). Standard library only; skips with a note when Bambu Studio is absent.
"""

import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sc_params

ROOT, CFG, OUT = sc_params.ROOT, sc_params.CFG, sc_params.OUT
RES = OUT / "slice_results.json"
APP = Path("/Applications/BambuStudio.app")
BIN = APP / "Contents/MacOS/BambuStudio"
PROF = APP / "Contents/Resources/profiles/BBL"
MACHINE = "Bambu Lab P1S 0.4 nozzle"
PROCESS = "0.20mm Standard @BBL X1C"
FILAMENT = {
    "ASA": "Bambu ASA @BBL X1C 0.4 nozzle",
    "PETG": "Bambu PETG HF @BBL P1S 0.4 nozzle",
    "PLA": "Bambu PLA Basic @BBL P1S 0.4 nozzle",
}


def flatten(kind, name):
    d = json.loads((PROF / kind / f"{name}.json").read_text())
    if d.get("inherits"):
        base = flatten(kind, d["inherits"])
        base.update(d)
        d = base
    d.pop("inherits", None)
    return d


def orient_stl(src, dst, how):
    """Rotate a binary STL: x_down puts the +X face on the bed (about Y +90), x_up the -X face (about Y -90),
    y_down the -Y face (about X +90)."""
    rot = {
        "z_up": lambda x, y, z: (x, y, z),
        "x_down": lambda x, y, z: (z, y, -x),
        "x_up": lambda x, y, z: (-z, y, x),
        "y_down": lambda x, y, z: (x, -z, y),
        "flip": lambda x, y, z: (x, -y, -z),
    }[how]
    data = Path(src).read_bytes()
    n = struct.unpack_from("<I", data, 80)[0]
    out = bytearray(data[:84])
    for i in range(n):
        off = 84 + 50 * i
        v = struct.unpack_from("<12f", data, off)
        w = []
        for k in range(4):
            w += rot(*v[3 * k : 3 * k + 3])
        out += struct.pack("<12f", *w) + data[off + 48 : off + 50]
    Path(dst).write_bytes(bytes(out))


def slice_one(stl, prof, supports, td):
    proc = flatten("process", PROCESS)
    proc.update(
        {
            "wall_loops": str(prof["walls"]),
            "sparse_infill_density": f"{prof['infill_pct']}%",
            "sparse_infill_pattern": "gyroid",
            "curr_bed_type": "Textured PEI Plate",
            "enable_prime_tower": "0",
        }
    )
    if supports:
        proc.update(
            {
                "enable_support": "1",
                "support_type": "normal(auto)",
                "support_on_build_plate_only": "1",
            }
        )
    fil = flatten("filament", FILAMENT[prof["material"]])
    fil["compatible_printers"] = []
    fil["compatible_printers_condition"] = ""
    paths = {}
    for k, d in (("m", flatten("machine", MACHINE)), ("p", proc), ("f", fil)):
        paths[k] = Path(td) / f"{k}_{supports}.json"
        paths[k].write_text(json.dumps(d))
    od = Path(td) / f"o_{supports}"
    od.mkdir()
    subprocess.run(
        [
            str(BIN),
            "--load-settings",
            f"{paths['m']};{paths['p']}",
            "--load-filaments",
            str(paths["f"]),
            "--arrange",
            "1",
            "--orient",
            "0",
            "--slice",
            "0",
            "--outputdir",
            str(od),
            "--export-3mf",
            "o.3mf",
            str(stl),
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=1800,
    )
    r = json.loads((od / "result.json").read_text())
    if r.get("return_code") != 0:
        raise RuntimeError(r.get("error_string"))
    pl = r["sliced_plates"][0]
    return round(pl["filaments"][0]["total_used_g"], 1), round(
        pl["total_predication"] / 60
    )


def fit(results, cfg):
    """Least squares for m/rho = A * t + (V - A * t) * f  ->  m/rho = V f + A t (1 - f); per walls/infill profile."""
    groups = {}
    for r in results.values():
        if r.get("volume_mm3") and r.get("part_g"):
            groups.setdefault(r["profile_key"], []).append(r)
    model = {}
    for key, rows in groups.items():
        dens = {"ASA": 1.05, "PETG": 1.27, "PLA": 1.24}
        ys = [r["part_g"] * 1000 / dens[r["material"]] for r in rows]
        vs = [r["volume_mm3"] for r in rows]
        as_ = [r["area_mm2"] for r in rows]
        if (
            len(rows) == 1
        ):  # one part: core fraction = the infill fraction, solve the shell thickness
            f = int(key.split("w")[1]) / 100
            t = (ys[0] - vs[0] * f) / (as_[0] * (1 - f))
        else:  # 2x2 normal equations for (f, g = t (1 - f))
            svv = sum(v * v for v in vs)
            saa = sum(a * a for a in as_)
            sva = sum(v * a for v, a in zip(vs, as_))
            svy = sum(v * y for v, y in zip(vs, ys))
            say = sum(a * y for a, y in zip(as_, ys))
            det = svv * saa - sva * sva
            f = (svy * saa - say * sva) / det
            g = (svv * say - sva * svy) / det
            t = g / (1 - f)
        res = [
            round(
                100
                * (
                    dens[r["material"]]
                    * (a * t + max(v - a * t, 0) * f)
                    / 1000
                    / r["part_g"]
                    - 1
                ),
                1,
            )
            for r, v, a in zip(rows, vs, as_)
        ]
        model[key] = {
            "t_shell": round(t, 3),
            "f_core": round(f, 3),
            "n": len(rows),
            "parts": sorted(r["part"] for r in rows),
            "residual_pct": res,
        }
    return model


def write_model(model):
    """config print.mass_model, replaced in place (one line per profile)"""
    import re

    s = CFG.read_text()
    body = ",\n".join(
        f'              "{k}": {json.dumps(v)}' for k, v in sorted(model.items())
    )
    blk = (
        '"mass_model": {\n              "_doc": "m = rho * (A * t_shell + (V - A * t_shell) * f_core), V/A from SolidCraft; '
        'fitted to Bambu Studio slicer masses by slice_mass.py --fit --write",\n'
        + body
        + "\n            }"
    )
    if '"mass_model"' in s:
        s = re.sub(
            r'"mass_model": \{.*?\n            \}',
            lambda m: blk,
            s,
            count=1,
            flags=re.DOTALL,
        )
    else:
        s = s.replace('"parts": {', blk + ',\n            "parts": {', 1)
    json.loads(s)
    CFG.write_text(s)


def main(argv):
    cfg = json.loads(CFG.read_text())
    results = json.loads(RES.read_text()) if RES.exists() else {}
    summ = (
        json.loads((OUT / "parts_summary.json").read_text())
        if (OUT / "parts_summary.json").exists()
        else {}
    )
    if "--fit" in argv:
        model = fit(results, cfg)
        print(json.dumps(model, indent=1))
        if "--write" in argv:
            write_model(model)
            print("wrote config print.mass_model")
        return 0
    if not BIN.exists():
        print("SKIP slice_mass (Bambu Studio not installed)")
        return 0
    sel = [a for a in argv if not a.startswith("--")]
    for part, prof in cfg["print"]["parts"].items():
        if part.startswith("_") or (sel and not any(part.startswith(s) for s in sel)):
            continue
        stl = OUT / f"{part}.stl"
        if not stl.exists():
            continue
        with tempfile.TemporaryDirectory() as td:
            o = Path(td) / f"{part}.stl"
            orient_stl(stl, o, prof["orient"])
            g, t = slice_one(o, prof, False, td)
            r = {
                "part": part,
                "part_g": g,
                "minutes": t,
                "material": prof["material"],
                "orient": prof["orient"],
                "profile_key": f"{prof['walls']}w{prof['infill_pct']}",
                "volume_mm3": summ.get(part, {}).get("volume_mm3"),
                "area_mm2": summ.get(part, {}).get("area_mm2"),
            }
            if prof.get("supports", "none") != "none" and "--no-support" not in argv:
                r["with_supports_g"], r["with_supports_min"] = slice_one(
                    o, prof, True, td
                )
        results[part] = r
        print(
            f"{part:22s} {prof['material']:4s} {r['profile_key']:6s} {prof['orient']:6s} part {g:6.1f} g  {t:4d} min"
            + (
                f"   with supports {r['with_supports_g']} g {r['with_supports_min']} min"
                if "with_supports_g" in r
                else ""
            )
        )
        RES.write_text(json.dumps(results, indent=1, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
