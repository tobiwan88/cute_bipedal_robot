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
| O9 | 2026-12-04 | IMU chip on the shield (ICM-42688-P USD 24.81 at JLC) | ST LSM6DSV16X C5267406 USD 2.86, 17569 stock, noise 2.8 mdps/rtHz (same as ICM), SPI 10 MHz; LSM6DSOX C481766 USD 3.61; ISM330DHCX USD 5.45; keep ICM-42688-P | LSM6DSV16X; pinout differs from the ICM, fix before layout (`docs/research/2026-12-04-bom-challenge.md`) |
| O10 | 2026-12-04 | Servos: 12 x STS3215 12 V 30 kg source | Botland Waveshare ST3215 EUR 23.90 (page, check consumer ordering); AliExpress ST-3215-C018 EUR 16.99 (search page); DFRobot USD 19.90 + customs; EU RobotShop 28.99 (backorder) | Botland after the consumer check; servos ship with cable, horn, screws |
| O11 | 2026-12-04 | Ear servos | MG90S (PWM, matches netlist); SCS0009 is a bus servo, not PWM | MG90S |
| O12 | 2026-12-04 | Power harness: fuse, leg feed | keep 15 A fuse until a stall-current script runs (10 x 2.7 A = 27 A stall); bulk cap + TVS; 2 A fast fuse instead of the F2 PTC (16 V max); feed each leg at hip and knee (one 5264 contact carries 13.5 A at stall) | write `tools/calc/power_harness.py` first |
| O13 | 2026-12-04 | Sim + RL stack | phase 1 Mac: C MuJoCo 4.1 + vec env + RSL-RL PPO (CPU); phase 2: mjlab on a rented RTX 4090 (~0.5 USD/run); fork Open_Duck_Playground | phase 1 now, phase 2 after sysID; drop Mujoco-mlx |
| O17 | 2026-12-04 | Shell width_y 164 (ID, was 155) | keep 164; revert to 155 | 164 |
| O19 | 2026-12-04 | P01c yaw servo cap: ribbed cap, bending margin 1.03 at 4 g | accept; 4 mm thick (+1.5 g); PETG / PA-CF | 4 mm thick |
| O20 | 2026-12-04 | Shell fastening: heat-set inserts in shell tabs, screws from below through P01 | accept; other | accept |
| O15 | 2026-12-04 | Links: print X-down, closed 2.5 mm box spine, floor stop removed (DFM) | as DFM; keep open C / Y-down | as DFM (builder applies, revert is one parameter) |
| O16 | 2026-12-04 | Camera position | inside the face area below the screen (ID); spec forehead hole | inside the face area |
| O21 | 2026-12-04 | Kill switch: Carling 20 A rocker needs a 36.8 x 21.1 mm cut, shell has 15 x 10 | XT30 loop key at the rear hatch; 15 x 10 mini rocker driving a high-side MOSFET switch; enlarge the shell cut to 37 x 21 | XT30 loop key |
| O22 | 2026-12-04 | Where the leg shunt, TVS, bulk cap and F2 sit (netlist puts the shunt on the INA226 module, sized for 0.82 A) | small power board in the same JLC order; shunt on the module | power board |
| O23 | 2026-12-04 | Logic tap position: after F1/SW/shunt today, so a blown servo fuse kills Nucleo and ESP32 | XT30 -> SW -> {F1 -> shunt -> legs; F2 -> bucks}; keep (logic current measured) | tap before F1 |
| O24 | 2026-12-04 | Motion MCU board | NUCLEO-N657X0-Q (EUR 79.99, ST-LINK on board, pin map done); RA8P1 Titan Mini (EUR 26.79 AliExpress DE, M85 1 GHz + Ethos-U55, no on-board debugger, headers/power undocumented) (`docs/research/2026-12-04-ra8p1.md`) | Nucleo for prototype 1; Titan Mini only as a side evaluation |
| O18 | 2026-12-04 | Knee contact at +-95.8 deg vs limit 110 (D10 chamfer alone reaches 97-98 deg). Cause: shin clevis bridge swings into the thigh servo-cradle wall; the knee servo body sits right behind it | A bridge chamfer 14 x 5 (110.1 deg, 0.1 deg margin, bridge top 4 mm, ~1.9 mm wall at the spine corner; branch `wip/d10-knee-chamfer`); B `link.clevis_bridge_gap` 2 -> 6 + chamfer 5 x 5 (112.0 deg, spine 4 mm shorter, ~0.9 g lighter); C gap 8, no chamfer (112.0 deg, clevis plates 6 mm longer); D chamfer 5 x 5 + knee limit ~98 deg (policy range) | B + `link.clevis_skirt` 8 (DFM 2026-12-04: clevis root strip margin 0.51 today, A 0.11, B 0.35, C 0.51; B + skirt 3.53, 31.5 g, knee clear to 112.5 deg) |
| O25 | 2026-12-04 | Shell crown after D8: 373.5 mm vs spec ~370 (tol 2); axis rows raised +4 mm in requirements | a crown target 374; b shell height 120 -> 116 (ID); c shorter links (kinematics) | a |
| O26 | 2026-12-04 | Right-leg handedness P04/P05/P06 (CAD: one part, horn on +Y for both legs; spec qty "2 (L/R)") | keep one part; mirror the right leg (ID, horn outboard; `assembly_view.py --mirror-right-leg`) | mirror (spec) |
| O27 | 2026-12-04 | Thigh clevis top (16 mm above the pitch axis) reaches the roll servo placeholder, 93.5 mm3 per leg (assembly view); constrains P02/P03 | turn the roll servo (body up / outward); trim the clevis top; change the roll-pitch axis offset (geometry) | decide in the P02/P03 design |
| O28 | 2026-12-04 | Placeholder sizes not in config (battery 105x34x25, deck 3 mm, Nucleo height, shield z, face board, MG90S, ear flap), hard-coded UNVERIFIED in `assembly_view.py` | add config keys and read them; keep in the script | add config keys |
| O29 | 2026-12-04 | RC / e-stop path | a ELRS CRSF RX on N6 UART7_RX PE7 (morpho CN15 header on the shield); b USART2_RX A2 (boot-pin caveat); c BLE gamepad on the ESP only (bench, not safety) | a |
| O30 | 2026-12-04 | E-stop chain L0-L3 (`docs/research/2026-12-04-sensors.md`): servo-rail load switch on the power board, `SERVO_EN` on D7 with pull-down, torque-off on fall / e-stop / ALERT, INA226 ALERT on D8, pw_cmd flags estop_latched / rc_link_ok | accept; parts of it | accept |
| O31 | 2026-12-04 | Ear servos (moving ears, ear_deg already in pw_cmd_t) | 2.1 g micro servo (4-pack 13.19); MG90S (13.4 g, O11); Feetech SC-0002 bus servo; 2 axes per ear | 2.1 g micro servo, 1 axis; PWM from the N6 as wired |
| O32 | 2026-12-04 | Sensor phases | foot FSR + ADS1115 in phase 2; ToF and camera in phase 3 (CN6, B-CAMS-IMX or OV9281); no external encoders | as stated |
| O33 | 2026-12-04 | DFM weak-point fixes (`docs/research/2026-12-04-dfm-weakpoints.md`) before the fit print | P04/P05: clevis skirt 8 (+0.6 g), cradle tip cut 1.0 (-0.05 g), tree supports painted on the pocket ceiling only (+5.1 g waste, +29 min), filled spine with wire tunnel (-0.8 g); P06 tab wall 5.5 + root fillet 5 (+0.8 g, margin 1.82 -> 2.59); clevis root fillet 3 -> 5; P01c cap rib 10 (+1.2 g); P08 tab gussets (+0.6 g), shell in ASA or PETG (not PLA) + TPU crown pad; M3 insert torque 0.3 N m; bearing seat transition fit <= 0.02 mm from coupon C1-H; washers under horn screws | apply all; a subset | apply all, one builder, then re-slice and recheck |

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
| D10 | 2026-12-04 | STOPPED 2026-12-04, back to open O18: a chamfer of about 0.5 g reaches only 97-98 deg (measured, `joint.find_limits`); knee limit unchanged. Was: Knee contact: chamfer the clevis bridge and cheek edges (~0.5 g) so the parts clear the full 0-110 deg range; recheck with the knee sweep, lower the limit only if the chamfer cannot clear it | keep the policy range (old O18, option A) | P04/P05 generators, knee clearance check |
| D11 | 2026-12-04 | Shield chips go on the board via JLC Economic PCBA (IMU, INA226, 74HCT126, bucks, passives); 2 or 4 layers as the layout needs | engineer: layer count and in-stock JLC parts cost about the same; `tools/calc/shield_cost.py` 66.08 (2-layer) / 71.55 (4-layer) vs 68.01 / 73.49 bare + breakouts for 2 boards | shield, order list (old O8) |
