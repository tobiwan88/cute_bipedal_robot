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
