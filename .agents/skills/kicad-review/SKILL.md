---
name: kicad-review
description: Reviews and checks native KiCad projects (.kicad_pro, .kicad_sch, .kicad_pcb) with kicad-cli ERC/DRC, XML netlist, BOM and SVG exports, an optional KiCad Monkey/Cruncher review bundle, tool-to-tool netlist parity and comparison against an approved pin-level intent file. Use when reviewing, editing or qualifying a KiCad schematic or board, checking connectivity, or preparing ECAD evidence for a design review. Not for choosing parts or making circuit decisions.
license: Unlicense
compatibility: KiCad 10 kicad-cli; Python 3.11+ (standard library); optional kicad-monkey/kicad-cruncher in an isolated venv (scripts/requirements.txt)
metadata:
  version: "1.0"
---

# KiCad review

Native KiCad files are the design source; the review script gathers evidence, people decide.
Existing tools first: plain `kicad-cli sch erc` / `pcb drc` and KiCad Monkey `kcr` (`kcr dr` review bundle, `kcr fab`, `kcr bom`) need no
wrapper. `scripts/review.py` only adds the qualification record, the native-vs-Monkey `parity` and the `intent` check.

## Run
Script: `scripts/review.py` (run it, do not read it unless it fails). Paths below are relative to this skill directory.
1. `python3 scripts/review.py --doctor` finds `kicad-cli` and `kcr`; `--selftest` runs its unit tests.
2. `python3 scripts/review.py --qualify` must PASS before relying on results, and again after any tool upgrade.
3. `python3 scripts/review.py <root>.kicad_sch [--layout] [--expect intent.json] [--native-only] [--out-dir DIR]`.
   `--layout` adds DRC with schematic parity on the same-name `.kicad_pcb`; `--expect` adds the intent check.
4. Read `status.json` in the printed directory, then `erc.json` / `drc.json`, `netlist.xml`, `schematics/*.svg`;
   for large designs `monkey/review_summary.json`, then `compilation.json` and `design_review_report.json`.

Setup, environment variables, output layout and the qualification record: [references/setup.md](references/setup.md).
Intent file format: [assets/fixtures/rdiv/rdiv.expected.json](assets/fixtures/rdiv/rdiv.expected.json) (every terminal as `REF.PIN`).

## Rules
- Native ERC/DRC and schematic parity are the rule-check authority; Monkey is secondary context.
- `parity` PASS means native and Monkey agree, not that the circuit is right: a wrong connection passes ERC and parity
  and fails only `intent`. Connectivity is accepted only against an approved intent file.
- A missing tool, board or report, a failed command or a skipped step is not a PASS; report it.
- ERC/DRC run at all severities with exit codes; never bypass, exclude or downgrade a violation without the owner's OK.
- Edit with native KiCad or qualified libraries in a branch; inspect the semantic diff and rerun the review.
  Do not silently rewrite libraries or project settings or enable remote IPC.
- Check symbols, pin numbers and footprints against manufacturer datasheets and drawings, not against the tool output.
- Evidence stays local (the output directory is git-ignored); never commit absolute paths or confidential designs.
- No fabrication output, order or purchase from this skill.
