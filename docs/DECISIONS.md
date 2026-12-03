# Decisions

Current state first. Each entry: id, date, decision, why, what it touches. Old entries stay as history.
Open decisions (O-numbers) are the engineer's; agents propose options, they do not close them.

## Open
| Id | Raised | Question | Options | Default proposal |
|---|---|---|---|---|
| O1 | 2026-12-03 | Mass budget does not add up: spec list 1575 g, config `mass_budget_g` 1515 g (torso 685 + legs 2x140 + 10 servos 550), MJCF model 1615 g (`stack_check.py`) | a) itemise the spec list in config and derive torso/leg masses from it; b) accept 1615 g as the v1.3 model mass and raise the spec budget; c) keep as is | a), then regenerate MJCF |
| O2 | 2026-12-03 | P06 foot ~49 g vs 30 g budget (`pw_parts.py`) | infill cut-outs in generator; accept and move budget | cut-outs in generator |
| O3 | 2026-12-03 | Rear idler: MF105ZZ, F684ZZ or printed hub | decided by servo #1 rear boss diameter | measure servo #1 first |
| O4 | 2026-12-03 | Left leg bus USART (not the ST-LINK VCP pins) | from UM3417 / CubeMX | fill `pinmap.md` |
| O5 | 2026-12-03 | Ankle height 22 mm vs 26 mm (ankle servo clearance) | keep 22; raise to 26 in v1.4 | decide after the fit print |

## Taken
| Id | Date | Decision | Why | Touches |
|---|---|---|---|---|
| D1 | 2026-12-03 | Spec v1.3 locked: standing height ~370 mm, intersecting hip axes (roll +26, yaw horn +24), hip yaw -20/+35, 49 mm double-shear clevises, horizontal P07 deck, 74HCT126 + RX dividers, 5 mOhm INA226 shunt, servo power on an off-board harness, servo bus 250 Hz / IMU 1 kHz / policy 50 Hz | spec v1.3 change list | all tracks |
| D2 | 2026-12-03 | `config/pebble_walker_v13.json` is the single source of geometry; spec targets as data in `config/requirements_v13.json` | CAD and sim stay in sync; checks read thresholds | generators, `tools/calc/` |
| D3 | 2026-12-03 | Agent kit (`.claude/skills`, `.claude/agents`) adapted from the Christmas-Ornament hw-kit: gates, numbers from scripts, engineer decides | proven workflow | all work |
