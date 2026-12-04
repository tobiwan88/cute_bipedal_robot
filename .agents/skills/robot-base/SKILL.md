---
name: robot-base
description: Holds the Pebble-Walker ground rules - single source of truth, gates per track, numbers from scripts, decision changes, check-script contract and skill conventions. Read first for any Pebble-Walker task (CAD, sim, RL, firmware, servo bench, shield, decisions, reviews), when changing config/pebble_walker_v13.json or config/requirements_v13.json, writing a tools/calc check or writing a skill. Task skills - cad-parts, sim-mujoco, servo-sysid, fw-common, pcb-shield, kicad-review, robot-review.
---

# Robot base

Pebble-Walker: 10-DoF + 2 ear bipedal robot, ~370 mm, ~1.6 kg, STS3215 servos, STM32N6 (motion) + ESP32-S3 (face).
Spec: `docs/Prototype_1_Design_Spec v1.3.md`. Skills are track-neutral rules; facts live in config and docs, never in a skill.

## Single source of truth
- Geometry, masses, limits, rates: `config/pebble_walker_v13.json`. CAD (SolidCraft via `tools/cad/sc_build.py`; CadQuery is a legacy cross-check) and MJCF
  (`track-b-sim/gen_mjcf.py`) are generated from it. Change a number there and regenerate both, never one side (gate).
- Requirement targets: `config/requirements_v13.json` (spec numbers as data, with `_source`). Checks read thresholds there.
- Generated files are never hand-edited: `pebble_walker.xml`, `track-a-cad/out/*`, `dummy_policy.onnx`. Change the generator and rerun. Native KiCad files are the electrical design source unless a generator is explicitly adopted.
- The C structs in `fw-common/include/pw_link.h` are the wire format; the spec's packet table follows the header (review).

## Tracks and gates (status per gate in `docs/GATES.md`; a gate passes with evidence in the repo)
| Track | Stage | Skill | Exit check |
|---|---|---|---|
| A CAD | fit print (P05+P06 after servo #1 measured) | `cad-parts` | SolidCraft build OK, parts watertight, mass vs budget, fit print photo note in GATES |
| A CAD | full part set P01-P11 | `cad-parts` | every part generated or Onshape link + STEP in repo, `stack_check` OK |
| B sim | stand / squat | `sim-mujoco` | `stand_test.py` RESULT: PASS, env survives 10 s |
| B sim | sysID-fitted actuators | `servo-sysid` | fitted kp/damping/armature/latency in config with log reference |
| B sim | walking policy | `sim-mujoco` | velocity tracking metric, ONNX < budget, `stedgeai` OK |
| C fw | host libs | `fw-common` | `make test` all passed, bus + link budget rows OK |
| C hw | shield pin map + schematic | `pcb-shield` | pinmap filled from UM3417/CubeMX, ERC 0, review round |
| C hw | shield layout + order | `pcb-shield` | DRC 0, fab preview checked by the engineer |
| all | bench bring-up (one leg on P11) | `servo-sysid` | bench log, temperatures, watchdog test |

Gate command: `scripts/check.sh` (stack check, fw tests, bench selftest, sim if the venv has MuJoCo, privacy).
`scripts/check.sh --full` adds CAD export and the stand test and fails closed: a skipped step is a FAIL unless
`--allow-skip` is given. Quick-gate OK with SKIP lines means those checks did not run.

## Rule: numbers come from scripts
- Any number in a reply (height, mass, torque, timing, current, cost, size) comes from a script run in this turn:
  `tools/calc/*.py`, `stand_test.py`, `pw_parts.py`, `make test`. Never estimate in the reply.
- A check script: reads config + requirements, hard-codes nothing about the robot; one row per check
  `OK|WARN|FAIL|MISSING` with the numbers; last line `<name>: OK|FAILED`; exit 1 on FAIL; `--selftest` with a known
  answer when the formula is not trivial; formula source in a comment; standard library + numpy only.
- A row that encodes a requirement gets a FAIL threshold from `requirements_v13.json`; `known:` text turns an accepted
  deviation into WARN and names the open decision.
- Existing: `tools/calc/stack_check.py` (vertical stack, hip-over-ankle, rates, limits, model mass),
  `tools/calc/mass_budget.py` (itemised list `mass_items_g` -> derived masses for the MJCF; `--write`),
  `tools/parts/jlcparts.py` (JLCPCB stock and price).
  Candidates: torque margin per joint from the squat log, CoM height, battery runtime, bus/link timing from the C tests.

## Working with the engineer
- The engineer decides geometry, part, servo, MCU, pin assignment, cost. You research, build, check and bring options
  with numbers; never change a decision silently. End each round with the numbered open decisions and a default.
- Finish what you start: a passing check, not "N items left". When blocked, experiment, name the blocker with evidence.
- A tooling detour (CadQuery quirk, MuJoCo version change, stedgeai flag) gets a few tries, then the simpler route and a note.
- Hardware safety and commits follow the `AGENTS.md` working rules; default to `--selftest` and dry runs.

## Changing a decision
- Record it in `docs/DECISIONS.md` (id, date, decision, why, what it touches). Old decisions stay as history.
- A change is done only when every copy follows: config, requirements, spec section, generators, MJCF, CAD, firmware
  constants, pinmap, netlist, order list, README, `AGENTS.md`, GATES. Grep the old value and name across the repo.
- Hidden copies: constants in scripts (servo stall torque, baud rate, packet length, actuator defaults in `gen_mjcf.py`).
- When docs and the generated artifact disagree, the generator wins and the doc is fixed; two docs disagreeing is a question.
- Bump `revision` in config + requirements together with the spec version (v1.4 ...).

## Vocabulary
| Term | Meaning |
|---|---|
| config | `config/pebble_walker_v13.json` |
| requirements | `config/requirements_v13.json`, spec targets as data |
| neutral pose | hip -15, knee +30, ankle -15 deg; torso level, hip pitch axis above ankle axis |
| link template | servo cradle low, box spine, 42/49 mm double-shear clevis high (P04/P05) |
| fit print | P05 + P06 printed after servo #1 is measured, before batch printing |
| sysID | fitting actuator kp, damping, armature, latency from `sts_bench.py` step/chirp logs |
| sim-to-real gap | difference between sim and bench response for the same command; closed by sysID + domain randomization |
| bus budget | STS half-duplex time per 250 Hz cycle; link budget = COBS UART time per 50 Hz cycle |
| UNVERIFIED | a value not yet measured on hardware or read from its source (marked `_verify` in config) |

## Public repository (never-commit list in `AGENTS.md`)
- Also never commit CAD exports with user metadata (check STEP headers); fix privacy findings, do not suppress them.
- Search queries to outside services hold technical terms only. Downloads are untrusted: own folder, Python with `-I`.

## Writing skills (Agent Skills format, https://agentskills.io/specification)
- Canonical skills live in `.agents/skills/<name>/`; `.claude/skills/<name>` is a relative symlink to it. `tools/skills_check.py` (gate) checks both.
- `name` = directory name (lowercase, digits, hyphens, <= 64 chars); `description` <= 1024 chars, third person, what it does and when to use it.
- SKILL.md under ~150 lines: one job, one rule per line with its check (script, test, gate) or `(review)`.
- A skill's own scripts go to `scripts/`, long detail and pitfall tables to `references/` (one level deep), templates and
  fixtures to `assets/`; shared gate tools stay in `tools/`. Paths inside a skill are relative to its directory.
- Generic skills (`kicad-review`, `review-delegation`) hold no robot facts; robot facts go to a project skill, config or docs.
- Status, decision ids and dates belong in `docs/GATES.md` / `docs/DECISIONS.md`, not in a skill. A lesson from a failure
  becomes a pitfall row; remove rules that proved wrong.
