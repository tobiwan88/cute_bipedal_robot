---
name: solidcraft-cad
description: Config-driven parametric CAD for printed parts with SolidCraft - design and inspect through the SolidCraft MCP, rebuild reproducibly with solidcraft-cli recipes (scripts/sc_build.py), PASS/WARN/FAIL checks, STL check, slicer mass with Bambu Studio CLI. Use for any mechanical part or CAD change.
---

# SolidCraft parametric CAD

Project layout and values live in the project: `track-a-cad/project.json` names the config, the work dir and the recipes
(override with `$CAD_PROJECT`; root = git top level or `$PROJECT_ROOT`). Project rules: `track-a-cad/README.md`.

## Tools: use the product first
- **SolidCraft MCP** (`mcp__solidcraft__*`) is the default for designing and debugging: `skill_reference` (read `solidcraft-modeling` first),
  `batch` with `dry_run` / `expect`, `measure`, `body_topology`, `check_parameters`, `inspect_design`, `screenshot`.
- **solidcraft-cli** (`run --params-file`, `eval`, `snapshot`, `check`, `export-snapshot`) rebuilds without a window: same command lists as the MCP.
- Our scripts only add what the product lacks: config -> parameters, a PASS/WARN/FAIL gate, a slicer mass. Do not wrap a CLI feature again.

## Scripts (`scripts/`, run from anywhere in the repo)
| Script | Job |
|---|---|
| `sc_params.py <part> [--table]` | config keys of a recipe -> SolidCraft parameters (`--params-file` format) |
| `sc_build.py [part ...] [--no-export] [--no-checks]` | build recipes, export STEP/STL, write `cad_gate.json`; `--selftest` |
| `sc_checks.py` | recipe keep-out, gap, radius, probe and assembly limit checks (called by `sc_build.py`) |
| `stl_check.py` | each STL watertight, one body, volume within 1 % of SolidCraft (needs trimesh) |
| `slice_mass.py [--fit --write]` | Bambu Studio CLI slicer mass per part, refit of the config mass model |
| `verdict.py` | PASS / WARN / FAIL rows; `--selftest` |

## Rules
- Every size comes from the config; a literal in a generator is a bug (cosmetic fillet with a comment excepted).
- A recipe lists its config keys under `params`; a key becomes a parameter named after it (`foot.length` -> `foot_length`).
- Generators named in `project.json` write the long recipes; `sc_build.py` runs them first. Edit the generator or a hand-written recipe,
  never generated recipes, `.sc` or `out/*` (all not in git).
- A check fails or warns. A known deviation is a WARN with a decision id; no pins. A collision or fit bug becomes one recipe check
  that fails on the old geometry. Keep checks few.
- Builds run with `--param-check strict`, STL `--quality fine`; STEP headers carry no author (`sc_build.clean_step`).
- A kernel upgrade moves volumes by tenths of a percent: re-check thresholds, never exact volumes.

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| Unitless parameter rejected | needs `unit: ""` | set it in `sc_params` |
| Thin part mass too low | volume x density ignores walls | slicer mass or the config mass model |
| Mesh refused by MuJoCo | STL over 200k faces | coarse copy in `out/view/` |
| Pick lands on the wrong edge | pick is a world point snapped to the nearest edge | check with `body_topology` |
