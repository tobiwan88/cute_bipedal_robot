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
| O41 | Sim actuator model: torque-speed clip, torque RMS metrics | implemented in `track-b-sim/bunny_env.py`; verify on bench |
| O42 | Main-board electrical fixes before schematic review: servo voltage headroom, gate soft-start RC, bus RX level, back-feed on DATA, hardware over-current | do before the schematic |
| O43 | Ears on the 5 V rail (drop the 4.0 V buck) | 5 V after the DM-S0020 rating is read |
| O44 | Connectors: XH is 2.50 mm; ear plugs 2.54 mm | plain headers for ears, XH for bus |
| O50 | Leg drawings: horn screw M3 x L and M2 x L, connector window position | after servo #1 |
| O52 | Yaw horn spline reach (boss 3.0 mm vs plate 4.0) | measure servo #1, then a counterbore |
| O58 | Ears count toward the height target? | not counted |
| O59 | Ear servo DM-S0020: size, shaft, horn, torque UNVERIFIED | measure on arrival |

## Taken
| Id | Decision |
|---|---|
| D1 | Spec v1.3: ~370 mm, 10 leg DoF + 2 ear servos, intersecting hip axes, 49 mm double-shear clevises |
| D2 | `config/bunny.json` is the single source of geometry; targets in `config/requirements.json` |
| D4 | Mass budget = itemised list `mass_items_g`; total target 1610 g, tolerance 50 g |
| D5 | Foot P06 with EPDM pad pocket and 15 deg toe chamfer |
| D6 | CAD in SolidCraft (direct `.json` recipes + `.agents/skills/solidcraft-cad/scripts/sc_build.py`); CadQuery removed |
| D8 | Ankle height 26 mm |
| D12 | IMU LSM6DSV16X on the main board |
| D13 | Face: ESP32-S31-DevKitC-3 (`35.52 x 78.74 mm`, `33.02 mm` row pitch, verified) + Waveshare 2.0 in `ST7789V` LCD (`58 x 35 mm`, 8-pin PH2.0: `VCC,GND,DIN,CLK,CS,DC,RST,BL`) |
| D14 | Servos: 11 Waveshare ST3215 12 V (10 + 1 spare); order 2 first; nothing moves a servo without the engineer's go |
| D16 | Battery 3S 2200 mAh 35C OVONIC (Deans T-plug; Deans-to-XT60/XT30 adapter for harness), `<= 108 x 36 x 28 mm`, rear slide-in through hatch |
| D17 | Ear servos DM-S0020, PWM, 4.0 V until the rating is verified |
| D18, D42 | XT60 loop key at the rear hatch; logic tap before the servo fuse F1 |
| D19 | Bench supply and 5264 crimp tool borrowed; charger SkyRC B6neo |
| D21 | Commands and soft e-stop from a phone over BLE; no gamepad, no ELRS |
| D22 | SERVO_EN load switch, buzzer, 2 status LEDs, INA226 ALERT in the BOM |
| D23 | Direction: scale 1.0 (373 mm), STS3215 12 V, 3S |
| D24 | First build: ESP32-S31-DevKitC-3 is the only controller. Nucleo and shield files removed (2026-12-06) |
| D26 | Power fixes: gate network on SERVO_EN, 2 mOhm shunt, SS54 reverse protection, reset leaves the robot limp |
| D28 | Knee 112 deg: bridge gap 6, chamfer 5 x 5, clevis skirt 8 |
| D30 | S31 pin map in `track-c-hw-fw/mainboard/pinmap_s31.md` |
| D34 | Right leg parts are mirrored |
| D35 | Thigh clevis top trimmed to clear the roll servo |
| D36 | Crown target 374 mm (373.5 mm with shell z = -6..114) |
| D39 | Links print X-down, closed 2.5 mm box spine |
| D40 | P01c yaw servo cap 4 mm |
| D41 | DFM weak-point fixes applied to P01, P01c, P04, P05, P06 |
| D45 | Camera is a round lens below the screen ("nose") |
| D46 | Horn diameter 19.2 (vendor) + named clearance 0.75 |
| D55 | Repo simplified (2026-12-06): build outputs and binaries untracked, vendor files and references local, research and review reports deleted, KNOWN pins replaced by WARN, Nucleo removed |
| D56 | Project renamed Pebble-Walker -> B.U.N.N.Y. (Bipedal Unit with Native Neural Yield); config `bunny.json`, MJCF `bunny*.xml`, `bunny_env.py`, firmware prefix `bny_` / `BNY_` |
| D57 | Skills are generic and carry their scripts (`solidcraft-cad`, `esp32-firmware`, `mujoco-rl`, `kicad-review`); project facts live in AGENTS.md and `track-*/README.md`; existing tools first |
| D59 | Prototype 1 bunny body v2: 2-piece smooth egg shell `P08a`/`P08b` (`138 x 176 x 120`, `2.0 mm` wall, flat-print on split face), 2-tone upright ears `P10`/`P10i`, KISS 1-piece arms `P12`, KISS cotton-tail hatch pull `P14`, rounded leg covers `P15`. Materials: PETG (4 walls / 25-35 % infill) for structural parts, Matte PLA for outer shell/ears/arms/tail/leg covers (ASA dropped for indoor P1S printing) |
| D60 | 4-layer JLCPCB mainboard (`60 x 90 mm`, `50 x 80 mm` 4x M3 grid, USB-C facing rear hatch) mounted on 1-piece PETG `P07_stack_carrier` bolting to `P01` inserts[4..7] from above (replaces loose deck + standoffs) |
| D61 | Shell, head, stack carrier, arms, tail and leg covers are direct SolidCraft `.json` recipes in `track-a-cad/solidcraft/`; legacy `gen_shell.py`, `gen_head.py`, `head_features.py`, `shell_model.py` removed |
| D62 | Completed Prototype 1 CAD: direct SolidCraft recipes for `P02_hip_yaw_bracket` (13.8 g PETG), `P03_hip_roll_bracket` (14.6 g PETG), `P07b_ear_bridge` (PETG, clears mainboard at `y = +-48.5`), and `P08c_rear_hatch` (6.7 g PLA, carries `P14_tail`); all 19 STLs watertight 1-body, 0 CAD overlaps |
| D63 | 4-layer mainboard schematic settled (`track-c-hw-fw/mainboard/kicad/bunny_mainboard.kicad_sch`, `jlcpcb_bom.csv`): `2x SN74LV4T125PWR` (`C90755`) TX/RX voltage level-shifter ICs with `Ioff` (replaces `74HCT126` + RX dividers), dedicated `AP2112K-3.3` (`C51118`) 3.3 V LDO from `V5_SYS`, `IPD50P04P4L-11` (`C5370996`) P-FET + `C_SS` + `JP_OC` jumper, 1x `LSM6DSV16X` (`C5267406`), 8-pin PH2.0 Waveshare LCD header (`C495548`), Qwiic JST-SH (`C160404`), and 2x8 sensor extension header `J_EXT` |
| D64 | P04/P05 print on the side: left `y_up`, right (mirror) `y_down`, supports on the build plate only. `x_down` bridged the 38 mm servo-pocket roof unsupported (Bambu floating-cantilever warning); plate-only supports cannot reach it there |
| D65 | Firmware app layer in C++ (IDF default `gnu++26`, no exceptions/RTTI) over the C11 fw-common core; zero heap in own code (PSRAM framebuffer = one boot-time alloc), IDF BLE/WiFi stacks excepted | `track-c-hw-fw/fw-app/` + `fw-idf/` (both build: host tests green, `idf.py --preview build` for esp32s31) |
| D66 | Policy behind one fn-pointer interface, two backends: existing INT8 MLP runner (reference, 0.00098 parity) and TFLite Micro (`espressif/esp-tflite-micro` 1.4.4, ELU op present); host bench + S31 gate O37 decide | step contract shared: obs stack + 0.75/0.25 EMA in the wrapper |
| D67 | Face display: own lean renderer on `esp_lcd` (ST7789 SPI2 DMA, logical 320x240), no LVGL/heap; expressions Idle/Happy/Sleep/Focus/Error/LowBatt | host-rendered sheet checked; partial flush pending |
| D68 | Commands: BLE (NimBLE GATT, `bny_cmd_t` 16 B payload -> transport-agnostic `CmdState`, 200 ms watchdog) first; WiFi later behind the same queue (LLM client outside) | D21 kept; `bny_link` COBS now only the payload-format contract |
| D69 | DevKitC-3 measured on bench (2026-12-19): ESP32-S31 rev v0.0, runtime clock 320 MHz (`cpu_start` log; esptool feature string says 300 MHz — discrepancy noted, IDF clock tree authoritative), 16 MB flash + 16 MB octal PSRAM @200 MHz (memtest OK) | `fw-idf` skeleton boots on target; display init + PSRAM framebuffer OK; no adapter/mainboard attached yet |
| D70 | BLE end-to-end verified from the Mac (`tools/ble_mac_test.py`, bleak): GATT services must register before the NimBLE host task starts (init-order bug: `ble_gatts_start()` precedes `sync_cb`), `os_mbuf_copydata` returns 0 on success, `nvs_flash_init` required | 6/6 commands (Stand/Walk/Walk-yaw/Sit/Estop/Stand) reach `CmdState` on target; SQUAT still has no wire value (2 = SIT on the wire) |
| D71 | Static gate: clang-format (`.clang-format`, `--dry-run --Werror`) + CodeChecker 6.29.3 clangsa with pinned checker list (`codechecker.yaml`) on host TUs (fw-common + fw-app), wired into `scripts/check.sh` | first run: 2 HIGH findings fixed by layer-chaining validation in `bny_policy` eval; fw-idf/main.cpp analysis (cross DB) is a follow-up |
| D72 | Target policy bench (S31 @320 MHz, real trained weights, 300 calls, cycle counter): hand INT8 runner 2571 µs/call (822.6k cycles, scratch 768 B) vs TFLite Micro 806 µs/call (257.4k cycles, arena 6768 B, model 55,872 B) — TFLM 3.2x faster, both far inside the 20 ms period | TFLM output parity vs INT8 still 0.51 rad max with synthetic representative data — recalibrate from sim rollouts before any control use; app partition raised to 2 MB |
| D73 | Backend decision: the hand INT8 runner stays the control backend. On-distribution host parity (sim obs): C runner max Δ0.038 vs ONNX float; TFLite (float-IO, int8 internals, sim-recalibrated) max Δ0.48 — per-tensor activation quantization over 135 heterogeneous dims is the structural cause; recalibration (D72 follow-up) did not close it (target bench 1.77 rad on synthetic obs) | TFLM backend + bench remain for speed reference; revisit only with weight-only/float-activation quantization. INT8 at 2571 µs = 13 % of the 20 ms period is acceptable |
| D74 | Initial ESP32 stack complete (plan S1–S8 executed sequentially with specialized subagents, each step benched + clang-format + CodeChecker + committed): drivers (IMU/INA226/servo-bus/ears), estimator+obs (sim parity 0.0 diff), control loop ~2.8 ms/step, BLE telemetry live | Remaining gates are hardware: mainboard power path (`3V3_BRD`, loose wiring) before IMU/INA/servo/display readback; no motion until then |
| D75 | Architecture v2 (plan R1–R5 in `docs/FIRMWARE.md` §7): split the 839-line `fw-idf/main/main.cpp` into owner modules/classes; event-driven tasks (IMU INT1 GPIO8, INA ALERT GPIO3, timer/notify events instead of polling); explicit SMP pinning on the 2 HP cores (core0 = BLE/face/IO since NimBLE+main are pinned there, core1 = IMU/estimator/control/PIE policy); use the S31 PIE SIMD (`esp.vmulas.s8.xacc` 128-bit dot, `CONFIG_SOC_CPU_HAS_PIE=y`, ESP-NN kernels already link) for the policy inner loop; replace feature `#ifdef` with CMake-generated `constexpr` capability flags; `consteval` tables + `static_assert` layout pinning | R1 first (behavior-preserving split), then R2 events/cores, R3 PIE kernel, R4 consteval, R5 bench-component isolation; per step: target bench, clang-format, CodeChecker, commit; no motion until hardware go |
| D76 | Face display uses composed parts, not whole-face sprites: one blank head + eyes (open/half/closed/happy), nose, mouths, blush from `fw-app/assets/face/sheet_*.png`, generated to RGB565+alpha by `gen_face_assets.py` (~178 KB, `bny_face_assets_gen.hpp` like `bny_config_gen.hpp`); blink swaps only eyes, look shifts eyes > features, Error/LowBatt overlay procedural marks on the head, no-assets build stays procedural | host tests + PPM sheet green; happy eyes/open mouth are the only parts sourced from an assembled cell (no part-basis equivalent) — re-measure placements in the generator if the panel reads differently |
| D77 | S31 perf pass (bench_task sub-rows measured on target): PIE eval 363µs/116k cyc -> 256µs/82k cyc via BSS-resident ELU LUT (flash LUT measured +24k cyc thrash vs weight stream; libm expm1f ~260 cyc/call), magic-round activation quantization, 16 B stride-padded weights (`stride` field, dot 185->106 cyc/row); face render 12.2->4.8 ms via PSRAM-resident sprites (flash reads ~15 MB/s vs PSRAM ~93 MB/s measured), run memcpy + border fill; parity sinks unchanged | ctrl step ~425->~308 µs (1.5% of 20 ms); remaining PIE split dot ~32k / act ~23k / quantize ~19k cyc — multi-row dot batching deferred (single xacc, ESP-NN-class kernel already) |
