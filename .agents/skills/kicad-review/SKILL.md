---
name: kicad-review
description: Use for native KiCad schematic and board work, connectivity evidence, ERC/DRC, KiCad Monkey review bundles, visual inspection, controlled edits and tool qualification.
---

# Native ECAD review

Read robot-base; for this robot also read pcb-shield. No provider-specific MCP is required.

- Native KiCad source (.kicad_pro, .kicad_sch, .kicad_pcb and project libraries) is canonical. Keep changes scoped, readable and in Git.
- Install KiCad 10 and the isolated pinned Monkey/Cruncher packages per docs/pcb-tooling-evaluation.md.
- Run python3 tools/ecad/review.py --doctor; run python3 tools/ecad/review.py path/to/root.kicad_sch, adding --layout when the same-name board exists. --native-only explicitly skips Monkey.
- Read status.json and native ERC, XML netlist and schematic SVG. For large designs read monkey/review_summary.json, then compilation.json, per-sheet SVG/layout sidecars and design_review_report.json.
- Native ERC/DRC and schematic parity are rule-check authority. Monkey is secondary context; compare terminal sets (reference and actual pin number) against native XML and approved intent before relying on its graph. Resolve discrepancies.
- Inspect source, datasheets, manufacturer drawings and reports for decisions. Review exclusions, missing footprints/models, connectivity, power and ground, safety, board stack-up, routing and mechanical constraints.
- Make edits in a worktree using native KiCad or explicitly qualified libraries; inspect semantic changes and rerun checks. Do not silently rewrite libraries or project settings, enable remote IPC or bypass violations.
- Review evidence under .artifacts/ecad/ is local by default. Never commit private paths or company material. A missing tool, missing board, failed command or absent report is not a PASS.
- Qualify on a synthetic fixture before using results as a release gate. Retain the existing checks; no automatic fabrication or purchase.
