---
name: robot-review
description: Coordinate provider-neutral engineering research, builds, independent reviews and evidence-based decision ownership.
---

# Review and delegation

Read `robot-base`. The engineer owns decisions; agents find, build, check and report.

## Roles and capabilities
| Role | Capability | Job |
|---|---|---|
| Researcher / datasheet / parts | Fast, source-grounded | Narrow question, evidence |
| Visual check | Vision | Inspect one render or plot |
| Runner | Tool execution | Run checks, no edits |
| Builder | Strong coding/design | Scoped implementation |
| Reviewer / DFM / consistency | Strong reasoning, fresh context | Independent read-only review |
| Re-reviewer | Appropriate reasoning | Verify changed findings |

Use the smallest capable model. Claude presets in .claude/agents/ are optional; other providers use their own delegation or sequential roles. Never claim independence when the same context performs both roles.

## Review protocol
1. Builder finishes. You rerun `scripts/check.sh` yourself; a builder's "passes" is a claim, not a result.
2. Start reviewers in parallel, read-only, each with a scope, what changed, and the questions that worry you:
   consistency (config <-> spec <-> MJCF <-> CAD <-> firmware <-> pinmap), design (loads, torque margins, fits,
   electrical against datasheets).
3. Hold every fix until all reviews are in; findings can void each other.
4. Consolidate into `docs/REVIEW-<date>.md`: id, rank, where, finding, evidence, proposed fix, cost, decision, status.
   A = wrong or can damage (servo, battery, MCU, person); B = thin margin or a corner case; C = naming, docs, cleanup.
5. Check findings that drive a decision against the source yourself (run the script, open the datasheet page).
6. Bring the engineer numbered decisions with options, cost and a recommendation; record answers in `docs/DECISIONS.md`.
7. Apply decided fixes through one builder with the verbatim decisions; one commit per fix.
8. Second round with a suitable reviewer on exactly what changed. Done when no A and no unexplained B remain.

## What reviews must cover
- Kinematics: axes, signs and zero offsets agree between config, CAD, MJCF and firmware joint mapping.
- Loads: peak torque per joint vs stall with margin, hip roll heat, foot clearance, double shear present.
- Mass and CoM against budget; part masses after infill.
- Electrical: 5 V never on an MCU pin, fusing and wire gauge vs stall current, brown-out isolation, watchdog default.
- Interfaces: packet layout identical on both MCUs, obs/action layout identical in sim and firmware, pin map vs CubeMX.
- Safety on the bench: limits enforced in firmware, e-stop path, behaviour when the link or a servo drops.
- Stale text: README, spec, GATES and AGENTS.md still describe the current state.

## Delegating a build job
- The prompt carries: the job and its exit check (a command that prints OK), the paths it may change, decisions taken
  (verbatim, dated), decisions not to take, sources to use.
- One owner per file; two agents never edit the same file. Commit per step on the work branch; resume from recorded evidence and context when supported.
- Agents do not edit `AGENTS.md`, README or the spec; they propose wording, you apply it in the same round.
- Final report in the `robot-builder` format: commits, checks as run, open decisions, unverified items.

## Research prompts
- One question per agent; constraints and answer format; `page` / `snippet` / `estimate` per number; "not found" over a guess.
- Sanity-check every price and spec against a second source before it enters config or a decision.
- Queries hold technical terms only, never personal or project-identifying data.

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| Review is all style | reviewer read the builder's summary | make it rerun the generators and checks |
| Gate OK but a requirement is broken | row without threshold | threshold from `requirements_v13.json` |
| Work lost at a usage limit | nothing committed | commit per step; resume from the recorded state |
| Reviewer confirms everything | only read docs | report must list what it ran itself |
