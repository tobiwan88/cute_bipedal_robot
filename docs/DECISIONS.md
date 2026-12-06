# Decisions

Taken: current state only, one line each. Open: the engineer decides; agents propose with a default.
Superseded and research text is deleted (git history keeps it). Servo, board and screw sizes marked UNVERIFIED are not measured yet.

## Open
| Id | Question | Default |
|---|---|---|
| O3 | Rear idler: MF105ZZ, F684ZZ or printed hub | measure servo #1 rear boss first |
| O13 | RL stack | phase 1 on the Mac: MuJoCo + vec env + RSL-RL PPO (CPU); phase 2: mjlab on a rented GPU after sysID |
| O30 | E-stop layers: loop key, phone stop over BLE, broadcast `Torque_Enable` 0, hardware over-current | as proposed |
| O32 | Sensors: foot FSR + ADS1115 in phase 2; ToF and camera in phase 3 | as stated |
| O37 | S31-only gate: IMU 1 kHz, bus 1 Mbps on 2 chains, display + BLE, small policy at 50 Hz | pass criteria before ordering more servos |
| O38 | Load-switch P-FET (SQJQ141EL is oversized) | measure servo input capacitance, read SOA, then pick |
| O39 | Actuator qualification: rated torque 0.98 N m (stall 2.94), hip-roll static need 0.93 N m | bench test with servo #1 |
| O40 | Comparison actuators in the first order | none |
| O41 | Sim actuator model: torque-speed clip, torque RMS metrics | add to the env now |
| O42 | Main-board electrical fixes before schematic review: servo voltage headroom, gate soft-start RC, bus RX level, back-feed on DATA, hardware over-current | do before the schematic |
| O43 | Ears on the 5 V rail (drop the 4.0 V buck) | 5 V after the DM-S0020 rating is read |
| O44 | Connectors: XH is 2.50 mm; ear plugs 2.54 mm | plain headers for ears, XH for bus |
| O46 | Mass list: remove old stack, add main board, DevKit, sockets | update with estimates |
| O47 | Main board: 2-layer 1 oz vs 4-layer / 2 oz; foot-sensor header | get a JLC quote |
| O50 | Leg drawings: horn screw M3 x L and M2 x L, connector window position | after servo #1 |
| O52 | Yaw horn spline reach (boss 3.0 mm vs plate 4.0) | measure servo #1, then a counterbore |
| O55 | Arm skin gap: 0.5 mm built, 1.0 mm rule over -100..+100 deg | accept or reduce reach |
| O56 | Driven 2-axis arms later: servo, GPIO or bus, mass, torque | volume reserve exists (D52) |
| O57 | Ear axis: fore/aft swing about the skin normal (ear leans 27.8 deg off the axis) | as built |
| O58 | Ears count toward the height target? Ear tip 33.2 mm above the crown | not counted |
| O59 | Ear servo DM-S0020: size, shaft, horn, torque UNVERIFIED | measure on arrival |
| O60 | USB position (no side port now) | rear hatch |
| O61 | Shell mass 148.8 g (PETG 4 walls) vs 123.2 g budget item | raise the budget |
| O62 | P08 STL is not watertight (few non-manifold edges, B-rep closed) | slicer test before print, report to SolidCraft |
| O63 | Lens rim under the lens seat 0.80 mm | camera_offset_z -21 or accept |

## Taken
| Id | Decision |
|---|---|
| D1 | Spec v1.3: ~370 mm, 10 leg DoF + 2 ear servos, intersecting hip axes, 49 mm double-shear clevises |
| D2 | `config/bunny.json` is the single source of geometry; targets in `config/requirements.json` |
| D4 | Mass budget = itemised list `mass_items_g`; total target 1610 g, tolerance 50 g |
| D6 | CAD in SolidCraft (recipes + `.agents/skills/solidcraft-cad/scripts/sc_build.py`); CadQuery removed |
| D12 | IMU LSM6DSV16X on the main board |
| D13 | Face: ESP32-S31-DevKitC-3 + SWIFT-LCD-20 2.0 in IPS |
| D14 | Servos: 11 Waveshare ST3215 12 V (10 + 1 spare); order 2 first; nothing moves a servo without the engineer's go |
| D16 | Battery 3S 2200 mAh >= 25C, XT60, <= 106 x 35 x 28 mm |
| D17 | Ear servos DM-S0020, PWM, 4.0 V until the rating is verified |
| D18, D42 | XT60 loop key at the rear hatch; logic tap before the servo fuse F1 |
| D19 | Bench supply and 5264 crimp tool borrowed; charger SkyRC B6neo |
| D21 | Commands and soft e-stop from a phone over BLE; no gamepad, no ELRS |
| D22 | SERVO_EN load switch, buzzer, 2 status LEDs, INA226 ALERT in the BOM |
| D23 | Direction: scale 1.0 (373 mm), STS3215 12 V, 3S |
| D24 | First build: ESP32-S31-DevKitC-3 is the only controller. Nucleo and shield files removed (2026-12-06) |
| D26 | Power fixes: gate network on SERVO_EN, 2 mOhm shunt, SS54 reverse protection, reset leaves the robot limp |
| D29 | One 2-layer main board, JLC PCBA, all SMD parts on it |
| D30 | S31 pin map in `track-c-hw-fw/mainboard/pinmap_s31.md` |
| D5 | Foot P06 with cut-outs (~30 g) |
| D8 | Ankle height 26 mm |
| D28 | Knee 112 deg: bridge gap 6, chamfer 5 x 5, clevis skirt 8 |
| D31 | Tree supports on the P04/P05 pocket ceiling only |
| D32 | Print profile 4 walls / 35 % infill |
| D33 | Shell screws from below through P01 into inserts in the P08 tabs |
| D34 | Right leg parts are mirrored |
| D35 | Thigh clevis top trimmed to clear the roll servo |
| D36 | Crown target 374 mm |
| D38 | Old stack replaced by DevKitC-3 and main-board placeholders (sizes UNVERIFIED) |
| D39 | Links print X-down, closed 2.5 mm box spine |
| D40 | P01c yaw servo cap 4 mm |
| D41 | DFM weak-point fixes applied to P01, P01c, P04, P05, P06 |
| D44 | Head up to +5 % width and depth (now 172 x 136), height 120 |
| D45 | Camera is a round lens below the screen ("nose") |
| D46 | Horn diameter 19.2 (vendor) + named clearance 0.75 |
| D47 | P08 shell: wall 1.8 along the normal, `plan_n_low` 3.6, side port and switch recess removed, tabs trimmed to the skin |
| D48 | Fit tolerances in `print` (slide_clearance, screw_locate_d, friction_plug, nyloc pocket); print the fit coupon P13 before the head |
| D49 | Arms P12 passive: oval paddle 44 x 56, M3 x 20 axle into a nyloc in the shell boss |
| D50 | Ears P10 on printed hubs P10a in P08 bosses; D-spigot break-away fit; servo in clip-on cradle P10b |
| D51 | Black visor bezel P09 (84 x 60 opening) with lens seat d14, 2 x M2 screws |
| D52 | Arm interface reserve: keyed hub socket `arms.interface`, free volume for a later servo |
| D54 | Plush ears 34 x 16 x 60, tilt 22 deg; arms z_frac 0.40, forward 30 deg; head rated 68/100 by the cuteness advisor |
| D55 | Repo simplified (2026-12-06): build outputs and binaries untracked, vendor files and references local, research and review reports deleted, KNOWN pins replaced by WARN, Nucleo removed |
| D56 | Project renamed Pebble-Walker -> B.U.N.N.Y. (Bipedal Unit with Native Neural Yield); config `bunny.json`, MJCF `bunny*.xml`, `bunny_env.py`, firmware prefix `bny_` / `BNY_`; the GitHub repo name is unchanged |
| D57 | Skills are generic and carry their scripts (`solidcraft-cad`, `esp32-firmware`, `mujoco-rl`, `kicad-review`); project facts live in AGENTS.md and `track-*/README.md`; existing tools first (SolidCraft MCP/CLI, kicad-cli, KiCad Monkey, `idf.py`); `sc_drawings` and `print_analysis` removed |
| D58 | Generated recipes are not in git: `project.json` lists the generators, `sc_build.py` runs them before the build (12 recipes, ~10k lines untracked) |
