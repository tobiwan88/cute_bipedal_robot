# KiCad review: setup and qualification

## Contents
- Install
- Environment variables
- Output
- Qualification record

## Install
- KiCad 10 from https://www.kicad.org/download/; record the exact version (`kicad-cli version`).
- Optional Monkey/Cruncher, isolated from other Python environments, from the project root:

```sh
uv venv --python 3.12 .venv-ecad
uv pip install --python .venv-ecad/bin/python -r <skill>/scripts/requirements.txt
python3 <skill>/scripts/review.py --doctor
```

Windows: `.venv-ecad/Scripts/python.exe`, and `python` or `py` instead of `python3`.
Upgrade the pinned packages together, then rerun `--qualify`.

## Environment variables
| Variable | Meaning | Default |
|---|---|---|
| `KICAD_CLI` | kicad-cli executable | PATH, standard macOS / Windows install |
| `KCR_CLI` | Cruncher (`kcr`) executable | `<project>/.venv-ecad`, then PATH |
| `ECAD_REVIEW_DIR` | evidence base directory | `<project>/.artifacts/ecad` (`<project>` = git top level of the schematic) |

## Output
Each run makes a fresh directory with one `.log` per command and `status.json` (steps, exit codes, missing reports,
PASS/FAIL/SKIP). Native: `erc.json`, `netlist.xml` (kicadxml), `bom.csv`, `schematics/*.svg`, with `--layout` `drc.json`.
Monkey: `monkey/` bundle with `source_documents/*_netlist.json`. Checks: `parity` (native vs Monkey terminal groups),
`intent` (native vs `--expect` file). The base directory contains a `.gitignore` of `*`.

## Qualification record
Fixture `assets/fixtures/rdiv/`: 4 resistors, local labels, one no-connect, `Device:R` from the KiCad 10 library.
2026-12-04, KiCad 10.0.7, kicad-monkey/cruncher 2026.12.4: ERC 0, parity PASS (4 nets), intent PASS. A variant with
R3.1 moved from MID to VIN passed ERC and parity and failed intent. An empty board with `--layout` reported the DRC
violation (exit 5) as FAIL.

Not yet qualified: hierarchical sheets, buses, power symbols, PCB parity on a routed board. Extend the fixture before
using the review as a release gate.

References: [Monkey install](https://wavenumber-eng.github.io/kicad_monkey/guides/install.html),
[review command](https://wavenumber-eng.github.io/kicad_monkey/cli/commands/design.html),
[kicad-cli](https://docs.kicad.org/10.0/en/cli/cli.html).
