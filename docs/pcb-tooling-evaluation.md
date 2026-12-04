# P0: ECAD tooling evaluation for the shield

Goal: learn an agent-assisted engineering workflow on this personal project. Keep company data and designs out of the repo.

Tool, setup and qualification: skill `.agents/skills/kicad-review` (see its `references/setup.md`). From the repo root:

```sh
python3 .agents/skills/kicad-review/scripts/review.py --doctor
python3 .agents/skills/kicad-review/scripts/review.py --qualify
python3 .agents/skills/kicad-review/scripts/review.py track-c-hw-fw/pcb-shield/kicad/<root>.kicad_sch --layout --expect <intent>.json
```

## Plan
1. Extend the fixture: hierarchical sheet, power symbols, then a PCB; a deliberately wrong connection per case; repeat runs and compare semantic outputs.
2. Close or explicitly defer the shield decisions with the engineer. Reconcile the obsolete `netlist.csv` with the pinmap proposal into an approved intent file. Create the native project under `track-c-hw-fw/pcb-shield/kicad/` (planned). Keep off-board harness and any power board explicit.
3. Independent review roles across providers on the same evidence; measure accuracy, missed/wrong findings, context size, latency and effort. Keep tool versions, exact commit and fixture results.
4. Add tools only for a measured gap: Seeed KiCad MCP (firmware pin analysis), kicad-tools or native IPC (scoped editing), KiBot (release packaging). Native kicad-cli stays rule-check authority; no MCP dependency at P0.
