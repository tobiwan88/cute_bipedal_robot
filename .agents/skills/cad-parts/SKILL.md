---
name: cad-parts
description: Builds and checks Pebble-Walker printed parts - SolidCraft recipes in track-a-cad/solidcraft built from config by tools/cad/sc_build.py; new parts, servo measurement updates, slicer masses, STEP/STL export, assembly view. Use for any mechanical part or CAD change. Read robot-base first.
---

# CAD parts

Workflow, layout, head assembly: `track-a-cad/README.md`.

## Commands
- Build: `.venv/bin/python tools/cad/sc_build.py [part]` -> `track-a-cad/out/<part>.step|.stl`, `sc/<part>.sc`, check rows PASS / WARN / FAIL.
- STL check: `.venv/bin/python tools/cad/stl_check.py` (watertight, one body, volume = SolidCraft volume).
- Assembly: `.venv/bin/python tools/cad/assembly_view.py` (CAD parts on the MuJoCo tree; PNGs, GLB, overlap checks).
- Mass: `tools/cad/slice_mass.py [--fit --write]` (Bambu Studio CLI), then `python3 -I tools/calc/mass_budget.py --write`.
- Optional: `tools/cad/sc_drawings.py` (print-review drawings), `tools/cad/print_analysis.py` (thickness, overhang maps).

## Rules
- Every size comes from config. A literal in a generator is a bug, except a cosmetic fillet with a comment.
- Long recipes come from `track-a-cad/solidcraft/gen/gen_*.py`. Edit the generator, never the recipe output, `.sc` or `out/*`.
- Frames: +X forward, +Y left, +Z up; link frame = lower axis at origin, link along +Z.
- Servo sizes are UNVERIFIED until servo #1 is measured (body, `axis_from_shaft_end`, M2 grids, rear boss). Then update config,
  regenerate, print P05 + P06 as the fit print before any batch print.
- Print flat so bending runs along layers; PETG, 0.2 mm layers, 4 walls, 35 % gyroid, M3 heat-set inserts.
- Clearances come from `print` keys (`clearance`, `slide_clearance`, `m3_clear`, `insert_hole_m3`, `m2_clear`, `friction_plug`).
- Kinematics stay in step with the sim: an axis or link length change is a config change; regenerate the MJCF and run `stand_test.py`.
- STEP headers carry no author (`sc_build.clean_step`).
- A collision or fit bug becomes a recipe check that fails on the old geometry. Keep checks few.

## SolidCraft 0.55
- Read `solidcraft-cli skill solidcraft-modeling SKILL.md` before changing a generator.
- Builds run with `--param-check strict` and STL `--quality fine`.
- Try a risky edit with `batch` `dry_run: true` and `expect`; what-if values with `check_parameters` or `--param NAME=EXPR`.
- Look at one part: `solidcraft-cli snapshot <script> --out shot.png --view iso`.
- A kernel upgrade can move volumes by a few tenths of a percent: re-check mesh thresholds, not exact pins.

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| Unitless parameter rejected | SolidCraft needs `unit: ""` | set it in `sc_params` |
| Thin part mass too low | volume x density ignores walls | slicer mass or `print.mass_model` |
| URDF masses wrong | URDF uses density 1.29 | take masses from config |
| MuJoCo refuses a mesh | STL over 200k faces | use the coarse copy `out/view/` |
| Horn screw head proud of the link | relief hole missing or too small | `horn_relief_diameter` in every link |
