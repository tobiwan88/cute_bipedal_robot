---
name: robot-review
description: Use to organise reviews and subagents on Pebble-Walker - which agent and model (haiku / sonnet / opus) for a job, independent reviews of CAD, sim, firmware and shield against config, spec and datasheets, consolidating findings (A/B/C), taking decisions to the engineer, applying a fix round, delegating long build jobs, writing research prompts. Read robot-base first; agents are in .claude/agents.
---

# Review and delegation

Read `robot-base`. The engineer owns decisions; agents find, build, check and report.

## Roles and model choice
| Role | Agent | Model | Job |
|---|---|---|---|
| researcher | `robot-researcher` | haiku | one question (part, servo spec, paper, reference design); evidence table |
| datasheet extractor | `datasheet-extractor` | haiku | one datasheet -> JSON values with section |
| one-image check | `visual-check` | haiku | one render / screenshot / plot, one question |
| industrial designer | `industrial-designer` | opus | look, proportions, shell, face, ears; proposals as parameters |
| DFM reviewer | `dfm-reviewer` | opus | printability, layer strength, tolerances, assembly, print time |
| part lookup | `hw-part-lookup` | haiku | one JLCPCB/LCSC part: stock, class, price, alternate |
| runner | `check-runner` | sonnet | run commands, set up venvs/toolchains, report numbers; no source edits |
| builder | `robot-builder` | opus | one long job (new CAD part, trainer, firmware module, schematic generator) |
| reviewers | `consistency-reviewer`, `design-reviewer` | opus | independent, read-only, fresh context |
| re-reviewer | any reviewer with `model: sonnet` | sonnet | only what changed in a fix round |
Default to the smallest model that can do the job; strong models for design, review and anything that writes code.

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
8. Second round with a sonnet reviewer on exactly what changed. Done when no A and no unexplained B remain.

## What reviews must cover
- Kinematics: axes, signs and zero offsets agree between config, CAD, MJCF and firmware joint mapping.
- Loads: peak torque per joint vs stall with margin, hip roll heat, foot clearance, double shear present.
- Mass and CoM against budget; part masses after infill.
- Electrical: 5 V never on an MCU pin, fusing and wire gauge vs stall current, brown-out isolation, watchdog default.
- Interfaces: packet layout identical on both MCUs, obs/action layout identical in sim and firmware, pin map vs CubeMX.
- Safety on the bench: limits enforced in firmware, e-stop path, behaviour when the link or a servo drops.
- Stale text: README, spec, GATES and CLAUDE.md still describe the current state.

## Delegating a build job
- The prompt carries: the job and its exit check (a command that prints OK), the paths it may change, decisions taken
  (verbatim, dated), decisions not to take, sources to use.
- One owner per file; two agents never edit the same file. Commit per step on the work branch; resume the same agent
  by id after a cut-off instead of starting cold.
- Agents do not edit `CLAUDE.md`, README or the spec; they propose wording, you apply it in the same round.
- Final report in the `robot-builder` format: commits, checks as run, open decisions, unverified items.

## Research prompts (haiku)
- One question per agent; constraints and answer format; `page` / `snippet` / `estimate` per number; "not found" over a guess.
- Sanity-check every price and spec against a second source before it enters config or a decision.
- Queries hold technical terms only, never personal or project-identifying data.

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| Review is all style | reviewer read the builder's summary | make it rerun the generators and checks |
| Gate OK but a requirement is broken | row without threshold | threshold from `requirements_v13.json` |
| Work lost at a usage limit | nothing committed | commit per step; resume the agent |
| Reviewer confirms everything | only read docs | report must list what it ran itself |
