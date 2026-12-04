# Decisions

Current state first. Each entry: id, date, decision, why, what it touches. Old entries stay as history.
Open decisions (O-numbers) are the engineer's; agents propose options, they do not close them.

## Open
Consolidated 2026-12-04 from the research round (`docs/research/2026-12-03-*.md`); default in the last column.
| Id | Raised | Question | Options | Default proposal |
|---|---|---|---|---|
| O3 | 2026-12-03 | Rear idler: MF105ZZ, F684ZZ or printed hub | decided by servo #1 rear boss diameter | measure servo #1 first |
| O4 | 2026-12-04 | Accept the pin map (`pinmap.md`): ESP32 link USART3 D0/D1, left bus UART5 A4/A5, right bus UART4 A1/D2, DIR_L D4, DIR_R D3; spec Zio/E5V do not exist on this Nucleo | accept; or left bus on D0/D1 (BOM report) with link on morpho | accept the pin map; verify A1-PC10 continuity on the board |
| O6 | 2026-12-04 | 5 V logic into the Nucleo (no E5V; VIN 7-12 V, 250 mA) | buck #1 via user USB-C CN8 sink (CN9 3-4, 1.5 A, 5.1 k CC); back-feed CN5 pin 5 with CN9 open (undocumented) | USB-C CN8 path; bench test with current limit first |
| O7 | 2026-12-04 | Face board | Waveshare ESP32-S3-LCD-2; ESP32-S31 Function-CoreBoard-1 + separate 2.0" SPI IPS (no display connector, no MIPI, ~2x cost); ESP32-P4 kit | keep ESP32-S3-LCD-2 for prototype 1; face insert in the shell keeps the choice open |
| O8 | 2026-12-04 | Adapter strategy | bare 2-layer shield 5 pcs (no JLC assembly) + plugged breakouts; JLC assembly of chips (pays off from ~2 robots); perfboard | bare shield + breakouts for prototype 1 |
| O9 | 2026-12-04 | IMU sourcing (ICM-42688-P breakouts scarce, ~88 USD) | chip on shield via JLC (USD 24.81); ICM-45686 (USD 8.50, pin check); BMI270 | decide with O8; ICM-45686 if the shield stays unassembled |
| O10 | 2026-12-04 | Servos: 12 x STS3215 C018 12 V source | Waveshare (check live, up to ~117 EUR cheaper); EU RobotShop 28.99; openelab 27.78 | C018 12 V, cheapest verified EU source |
| O11 | 2026-12-04 | Ear servos | MG90S (PWM, matches netlist); SCS0009 is a bus servo, not PWM | MG90S |
| O12 | 2026-12-04 | Power harness: fuse, switch, leg feed | keep 15 A fuse until a stall-current script runs (10 x ~2.7 A stall); 20 A DC switch, bulk cap + TVS, tap fuse F2; feed each leg at more than one 5264 contact (3 A) | write `tools/calc/power_harness.py` first |
| O13 | 2026-12-04 | Sim + RL stack | phase 1 Mac: C MuJoCo 4.1 + vec env + RSL-RL PPO (CPU); phase 2: mjlab on a rented RTX 4090 (~0.5 USD/run); fork Open_Duck_Playground | phase 1 now, phase 2 after sysID; drop Mujoco-mlx |
| O17 | 2026-12-04 | Shell width_y 164 (ID, was 155) | keep 164; revert to 155 | 164 |
| O19 | 2026-12-04 | P01c yaw servo cap: ribbed cap, bending margin 1.03 at 4 g | accept; 4 mm thick (+1.5 g); PETG / PA-CF | 4 mm thick |
| O20 | 2026-12-04 | Shell fastening: heat-set inserts in shell tabs, screws from below through P01 | accept; other | accept |
| O15 | 2026-12-04 | Links: print X-down, closed 2.5 mm box spine, floor stop removed (DFM) | as DFM; keep open C / Y-down | as DFM (builder applies, revert is one parameter) |
| O16 | 2026-12-04 | Camera position | inside the face area below the screen (ID); spec forehead hole | inside the face area |

## Taken
| Id | Date | Decision | Why | Touches |
|---|---|---|---|---|
| D1 | 2026-12-03 | Spec v1.3 locked: standing height ~370 mm, intersecting hip axes (roll +26, yaw horn +24), hip yaw -20/+35, 49 mm double-shear clevises, horizontal P07 deck, 74HCT126 + RX dividers, 5 mOhm INA226 shunt, servo power on an off-board harness, servo bus 250 Hz / IMU 1 kHz / policy 50 Hz | spec v1.3 change list | all tracks |
| D2 | 2026-12-03 | `config/pebble_walker_v13.json` is the single source of geometry; spec targets as data in `config/requirements_v13.json` | CAD and sim stay in sync; checks read thresholds | generators, `tools/calc/` |
| D3 | 2026-12-03 | Agent kit (`.claude/skills`, `.claude/agents`) adapted from the Christmas-Ornament hw-kit: gates, numbers from scripts, engineer decides | proven workflow | all work |
| D4 | 2026-12-04 | Mass budget = realistic itemised list `config/mass_items_g` (1609 g); requirement total 1610 g; derived values written by `tools/calc/mass_budget.py --write`; refine after the CAD is finished and parts are weighed | spec list did not match config or MJCF (old O1) | config, requirements, gen_mjcf, gate |
| D5 | 2026-12-04 | Foot P06: cut-outs where stability is kept (DFM proposal, ~30 g, tab margin 0.87 -> 1.81) | over budget (old O2) | track-a-cad, mass list |
| D6 | 2026-12-04 | CAD moves from CadQuery to SolidCraft; config stays the single source of truth | parametric app, URDF export | track-a-cad, cad-parts skill |
| D7 | 2026-12-04 | Serial ports from the Nucleo's own headers (Arduino + morpho), adjusted to the dev board | spec Zio pins do not exist | pinmap, netlist, spec s5 (see O4) |
| D8 | 2026-12-04 | Ankle height 26 mm (was 22): horn clears, floor under the servo 3 -> 7 mm, ~+0.8 g; CAD, MJCF and stack check regenerated | DFM review (old O5) | config `geometry.ankle_height`, P06, MJCF, stack height |
| D9 | 2026-12-04 | Shell depth 130 mm (was 120): no contact with the pelvis plate, deck envelope overlap 11.6 mm3 | ID/DFM clearance numbers (old O14) | config `shell.depth_x`, P08 |
| D10 | 2026-12-04 | Knee contact: chamfer the clevis bridge and cheek edges (~0.5 g) so the parts clear the full 0-110 deg range; recheck with the knee sweep, lower the limit only if the chamfer cannot clear it | keep the policy range (old O18, option A) | P04/P05 generators, knee clearance check |
