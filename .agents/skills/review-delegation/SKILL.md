---
name: review-delegation
description: Organises engineering work across agents - picks a role and capability for each job, runs independent read-only reviews, consolidates findings into ranked A/B/C lists, takes decisions to the owner, applies fix rounds and writes prompts for build and research agents. Use when planning a review, delegating a long build job, consolidating reviewer findings or writing a research prompt. Provider-neutral; not for the domain checks themselves.
license: Unlicense
metadata:
  version: "1.0"
---

# Review and delegation

The owner decides; agents find, build, check and report. Projects add their checklist, gate command and agent presets
in a project overlay skill or `AGENTS.md`.

## Roles
| Role | Capability | Job |
|---|---|---|
| Researcher | fast, source-grounded, web | one question; evidence table |
| Extractor | fast, source-grounded | one document -> values with section |
| Part lookup | fast, tool execution | one part: stock, price, alternate |
| Visual check | vision | one image, one question |
| Runner | tool execution | run commands, report numbers; no source edits |
| Builder | strong coding/design | one scoped long job with an exit check |
| Reviewer | strong reasoning, fresh context | independent read-only review |
| Re-reviewer | adequate reasoning, fresh context | only what changed in a fix round |

Use the smallest capable model. Without sub-agents, run the roles sequentially in fresh contexts.
Never claim independence when the same context built and reviewed.

## Review protocol
1. Builder finishes. Rerun the project gate yourself; a builder's "passes" is a claim, not a result.
2. Start reviewers in parallel, read-only, each with a scope, what changed and the questions that worry you.
3. Hold every fix until all reviews are in; findings can void each other.
4. Consolidate with [assets/review-template.md](assets/review-template.md). A = wrong or can damage hardware or
   hurt a person; B = thin margin or a corner case; C = naming, docs, cleanup.
5. Check findings that drive a decision against the source yourself (run the script, open the datasheet page).
6. Bring the owner numbered decisions with options, cost and a recommendation; record the answers where the project keeps decisions.
7. Apply decided fixes through one builder with the verbatim decisions; one commit per fix.
8. Re-review exactly what changed. Done when no A and no unexplained B remain.

## Delegating a build job
- The prompt carries: the job and its exit check (a command that prints OK), the paths it may change, decisions
  taken (verbatim, dated), decisions not to take, sources to use.
- One owner per file; two agents never edit the same file. Commit per step on a work branch.
- Builders do not edit the project's agent instructions, README or spec; they propose wording.
- Final report: commits, checks as run with output, open decisions, unverified items.

## Research prompts
- One question per agent; constraints and answer format; `page` / `snippet` / `estimate` per number; "not found" over a guess.
- Check every price and spec against a second source before it enters config or a decision.
- Queries to outside services hold technical terms only, never personal or project-identifying data.

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| Review is all style | reviewer read the builder's summary | make it rerun the generators and checks |
| Gate OK but a requirement is broken | check row without a threshold | threshold from the requirements data |
| Work lost at a usage limit | nothing committed | commit per step; resume from the recorded state |
| Reviewer confirms everything | only read docs | report must list what it ran itself |
