# P0: provider-neutral ECAD tooling

Goal: learn an agent-assisted engineering workflow on this personal project. Keep company data and designs out of the repo.

## Setup

Install native KiCad 10 from https://www.kicad.org/download/ (10.x is the trial baseline; record the exact installed version). The script finds kicad-cli on PATH or in the standard macOS app. Set KICAD_CLI to an executable path for other installations.

Keep ECAD dependencies isolated from CAD, simulation and ML:

```sh
uv venv --python 3.12 .venv-ecad
uv pip install --python .venv-ecad/bin/python -r requirements-ecad.txt
python3 tools/ecad/review.py --doctor
python3 tools/ecad/review.py --selftest
```

On Windows use .venv-ecad/Scripts/python.exe and python instead of python3. KCR_CLI can override the Cruncher executable; the default is the isolated environment, then PATH. Versions are recorded; no automatic installation or native patch-version enforcement.

```sh
python3 tools/ecad/review.py path/to/root.kicad_sch
python3 tools/ecad/review.py path/to/root.kicad_sch --layout
python3 tools/ecad/review.py path/to/root.kicad_sch --native-only
python3 tools/ecad/review.py path/to/root.kicad_sch --expect intent.json
```

Each run creates a fresh local .artifacts/ecad/ directory with command exit codes, logs, status.json, ERC JSON, native XML netlist, SVG and BOM; layout mode adds native DRC with schematic parity. The Monkey bundle adds context; read its report and manifest. Native violation exit codes remain failures. Missing tools or reports fail explicitly, except requested --native-only marks Monkey skipped. With Monkey, a `parity` step compares terminal groups (reference + pin) between native XML and Monkey's netlist; `--expect` adds an `intent` step against an approved terminal-group file. Parity means the tools agree, not that the circuit is right. A zero exit code does not establish release readiness.

## Qualification

Fixture `tools/ecad/fixtures/rdiv.kicad_sch` (4 resistors, labels, one no-connect, real `Device:R` from KiCad 10) and its intent `rdiv.expected.json` are qualified (2026-12-04, KiCad 10.0.7, Monkey/Cruncher 2026.12.4): ERC 0, parity and intent PASS; a variant with R3.1 moved from MID to VIN passed ERC and parity and failed intent.

1. Extend the fixture (open): passive parts, power/no-connect, named nets, hierarchical sheet, then PCB. Record expected terminal groups and a deliberately wrong connection. Compare native XML netlist with the expected groups and Monkey's graph, accounting for hierarchical scope and off-board interfaces. Exercise ERC/DRC failures and missing tools. Repeat on the same input and compare semantic outputs.
2. Close or explicitly defer relevant engineering decisions with the engineer. Reconcile obsolete netlist.csv and pinmap proposal. Create the shield native project under track-c-hw-fw/pcb-shield/kicad/. Keep off-board harness and any power board explicit. No generated circuit is approved by this tooling commit.
3. Use independent review roles across providers on the same evidence; measure accuracy, missed/wrong findings, context size, latency and effort. Keep tool versions, exact commit and fixture results.
4. Add tools only when they solve a measured gap: Seeed KiCad MCP for firmware pin analysis; kicad-tools or native IPC for scoped editing; KiBot for release packaging. Native KiCad CLI remains rule-check authority. No MCP dependency at P0.

References: [Monkey installation](https://wavenumber-eng.github.io/kicad_monkey/guides/install.html), [review command](https://wavenumber-eng.github.io/kicad_monkey/cli/commands/design.html), [native KiCad CLI](https://docs.kicad.org/10.0/en/cli/cli.html).
