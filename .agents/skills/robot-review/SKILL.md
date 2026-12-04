---
name: robot-review
description: Adds the Pebble-Walker specifics to review-delegation - which robot agent preset fills each role, what a CAD, sim, firmware or shield review must cover, and where reviews and decisions are recorded. Use together with review-delegation when reviewing or delegating work on this robot.
---

# Robot review overlay

Follow `review-delegation` for roles, protocol and prompts; this file adds the robot specifics.
Gate: `scripts/check.sh` (`--full` after geometry changes). Reviews: `docs/REVIEW-<date>.md`; decisions: `docs/DECISIONS.md`.

## Presets (optional, Claude Code `.claude/agents/`)
| Role | Preset |
|---|---|
| Researcher / extractor / part lookup | `robot-researcher`, `datasheet-extractor`, `hw-part-lookup` |
| Visual check | `visual-check` |
| Runner | `check-runner` |
| Builder | `robot-builder` (final report in its format) |
| Reviewer | `consistency-reviewer`, `design-reviewer` |
| DFM / industrial design | `dfm-reviewer`, `industrial-designer` |
| Re-reviewer | any reviewer preset with a smaller model |

## What reviews must cover
- Consistency: config <-> spec <-> MJCF <-> CAD <-> firmware <-> pin contract <-> native schematic.
- Kinematics: axes, signs and zero offsets agree between config, CAD, MJCF and firmware joint mapping.
- Loads: peak torque per joint vs stall with margin, hip roll heat, foot clearance, double shear present.
- Mass and CoM against budget; part masses after infill.
- Electrical: 5 V never on an MCU pin, fusing and wire gauge vs stall current, brown-out isolation, watchdog default.
- Interfaces: packet layout identical on both MCUs, obs/action layout identical in sim and firmware, pin map vs CubeMX.
- Safety on the bench: limits enforced in firmware, e-stop path, behaviour when the link or a servo drops.
- Stale text: README, spec, GATES and `AGENTS.md` describe the current state.
