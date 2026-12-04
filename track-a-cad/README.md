# Track A CAD (SolidCraft)

## Architecture
- `config/pebble_walker_v13.json` stays the single source of truth. Nothing in a recipe is a robot number: every
  size is a SolidCraft user parameter named after its config key (`foot.length` -> `foot_length`,
  `servo_sts3215.body[1]` -> `servo_body_1`, see `tools/cad/sc_params.py`) or a named derived expression of them.
- One part = one recipe `track-a-cad/solidcraft/<part>.json`: `params` (config keys), `derived` (named expressions),
  `steps` (SolidCraft commands, exactly what an MCP `batch` takes; every size field is an expression), `checks`
  (keep-out bodies that must not meet the part).
- `tools/cad/sc_build.py` turns a recipe into a full command script (`out/sc_scripts/<part>.json`: `parameters.add`
  from config + the steps) and runs it with **`solidcraft-cli`** (ships with SolidCraft, no MCP and no app window
  needed). It saves the design `sc/<part>.sc`, exports `out/<part>.step` + `out/<part>.stl`, measures with
  `solidcraft-cli eval`, runs the checks and writes `out/parts_summary.json`.
- The `.sc` designs are fully parametric: open one in SolidCraft and change a parameter, or rebuild with other values
  from the shell: `solidcraft-cli run --in sc/P06_foot.sc --param "legs_ankle_height=26 mm" --out foot.stl`.
  `python3 tools/cad/sc_params.py <part>` prints the config values as a `--params-file`. A change that should stay
  goes into config, then rerun `sc_build.py` (the `.sc` is generated, like the STEP/STL).
- Agents may build or debug a part interactively through the SolidCraft MCP tools (`batch` with the same steps);
  the recipe in the repo is what counts. Parallel agents use `solidcraft-cli` only (one MCP design per session).
- `pw_parts.py` (CadQuery) is legacy: kept as a cross-check of the v1.3 geometry, no longer the generator.

## Commands
```
python3 -I tools/cad/sc_build.py [P06 ...]      # build, export, measure, check (needs solidcraft-cli)
python3 -I tools/cad/slice_mass.py [P06 ...]    # slicer mass with the Bambu Studio CLI (print.parts profiles)
python3 -I tools/cad/sc_params.py P06_foot --table
```
python3 -I tools/cad/slice_mass.py --fit --write  # refit config print.mass_model from the slicer results
python3 -I tools/cad/part_checks.py             # spine torsion, P01c cap bending (hand calculations)
.venv/bin/python tools/cad/stl_check.py         # STLs watertight, one body, volume = SolidCraft volume
```
`scripts/check.sh` runs `part_checks` and the gate-logic selftests; `scripts/check.sh --full` also runs `sc_build.py`,
`stl_check.py` and `assembly_view.py`, and fails when one of them is skipped (`--allow-skip` to accept that).

### Fail-closed verdicts
Every CAD check ends in PASS, FAIL, KNOWN or UNVERIFIED (`tools/cad/verdict.py`); FAIL and UNVERIFIED fail the gate.
KNOWN = the requirement is missed, an open decision owns the miss, and the measured value is still at its pin
(recipe check: `"known"`, `"pin_mm3"`, `"tol_mm3"`; assembly limit: `{"config", "known", "pin": [min, max], "tol"}`;
assembly view: `KNOWN_OVERLAPS`). A value off the pin FAILs, and so does a known entry whose requirement is met
again (drop the note). A check that did not run is UNVERIFIED, never a pass. Results with config hash and
SolidCraft version: `out/cad_gate.json`, `out/assembly_gate.json`. `sc_build.py --selftest` replays the recorded
pre-O18 knee result (`tools/cad/fixtures/`) and must reject it (the geometry before D28).

## Layout
| Path | What |
|---|---|
| `solidcraft/<part>.json` | recipe (source). `_link.json` is the P04/P05 template (`"template": "_link"`) |
| `solidcraft/gen/*.py` | writers of the long recipes (pelvis, bench, shell); edit there, rerun, then `sc_build.py` |
| `solidcraft/assemblies/leg.json` | leg assembly (links the part designs, revolute knee/ankle from config) |
| `sc/<part>.sc` | generated SolidCraft designs (open in the app; parametric) |
| `out/<part>.step`, `.stl` | generated exports; STEP header carries the file name only |
| `out/leg_assembly/` | URDF + meshes of the leg (SolidCraft `export` .urdf) |
| `out/parts_summary.json`, `out/slice_results.json` | measured volume, area, bbox, checks, masses |
| `out/cad_gate.json`, `out/assembly_gate.json` | gate verdicts (PASS/FAIL/KNOWN/UNVERIFIED), config hash, tool version |
| `pw_parts.py` | legacy CadQuery generator (v1.3 geometry, writes `legacy_out/`, ignored) |

## Mass
- Measured: every exported STL is sliced with the **Bambu Studio CLI** (`tools/cad/slice_mass.py`, profiles flattened
  from the installed app: P1S 0.4, 0.20 mm Standard, Bambu ASA / PETG HF / PLA Basic, gyroid, walls and infill from
  config `print.parts.<part>`, STL turned to its print orientation). `part_g` = filament without supports = the part
  as weighed. This route reproduces the DFM round's slicer numbers (DFM proposal foot 30.1 g / 34.3 g with supports).
- Model (fallback without Bambu Studio): `m = rho * (A * t_shell + (V - A * t_shell) * f_core)`, V and A from
  SolidCraft, rho from the filament profile, `t_shell` and `f_core` per walls/infill profile fitted to the slicer
  masses (`config print.mass_model`, with the residuals). 3 walls 15 %: t 1.004 mm, f 0.119 (4 parts, residual
  <= 5.4 %, the 5.6 g cap is the outlier); cross-check on the legacy CadQuery P06 at 3w15: model 31.3 g vs DFM slicer
  31.3 g. The old `vol x 1.07 x 0.55` estimate is wrong for thin parts (it read P04 27.7 g, slicer 39.4 g).
- The SolidCraft `eval` mass uses a default solid density (1.29 g/cm3) and the URDF inertials come from it: use the
  MJCF (`gen_mjcf.py`, masses from `mass_items_g`) for simulation, the URDF for geometry.
- `mass_items_g` entries for printed parts carry `source: slicer (...)`; after a geometry change rerun
  `sc_build.py`, `slice_mass.py`, update those entries and `python3 -I tools/calc/mass_budget.py --write`.

## Known items (2026-12-04)
- Servo-dependent numbers are UNVERIFIED (servo #1): body, `axis_from_shaft_end`, M2 grids and
  `mount_grid_axis_offset`, `spline_boss_d` (P01 horn hole 13), `connector_window` (link -Y cheek).
- Knee: links touch at +-112.0 deg (leg assembly `joint.find_limits`, D28: bridge gap 6, chamfer 5 x 5, clevis skirt 8), config limit 110 deg.
- P08 at `shell.depth_x` 120: the inner skin meets the pelvis plate edge (5.6 mm3) because the rim (pelvis +
  rim_offset, 124.6 deep) is deeper than the widest line; clear at 125 and 130 (ID default, open decision).
  A deck envelope of plate + 15 mm parts touches the shell at the deck corners (deck part heights UNVERIFIED).
- Not built yet: P02/P03 hip brackets, P07 deck, P10 ears, P08 face insert and hatch door.
