# Firmware Architecture & Bring-Up (`track-c-hw-fw/`)

> **Status:** Initial ESP32 stack complete and bench-verified on the DevKitC-3 (2026-12-19, plan §5); architecture v2 (plan §7, R1–R5) also complete: owner modules instead of monolithic `main.cpp`, event-driven tasks with SMP core pinning (core1 = IMU/estimator/control, core0 = BLE/face/IO), PIE-SIMD policy kernel (256 µs/call, ctrl step ~0.31 ms; perf pass D77), `consteval` span tables + layout `static_assert`s, bench/weights isolated in own IDF components. No servo motion until the mainboard power path is verified and the engineer gives the go.

For current build/test commands and pin assignments, see [track-c-hw-fw/README.md](../track-c-hw-fw/README.md) and [pinmap_s31.md](../track-c-hw-fw/mainboard/pinmap_s31.md).

## 1. Control Loop & Timing Budget
All loop rates come from `config/bunny.json` (`rates_hz`):
- **IMU (`1000 Hz` / `1 ms`)**: `LSM6DSV16X` on SPI3 (`INT1`-driven) for body angular rate and gravity/orientation estimation.
- **Servo Bus (`250 Hz` / `4 ms`)**: Dual `1 Mbps` half-duplex UART chains (left leg / right leg) via `sts_bus`. One 5-servo leg cycle is `~1160 µs` inside the `4000 µs` budget.
- **RL Policy (`50 Hz` / `20 ms`)**: `bny_policy` runs the `135-128-128-64-10` INT8 MLP (`44.6 KB` weights in internal HP SRAM, zero `malloc`). Control backend is the PIE INT8 kernel (R3, perf pass D77): measured on target (300 calls, real weights) 256 µs/call; the portable C INT8 runner is the reference at 2635 µs/call and TFLite Micro measures 880 µs/call (float-IO) — all far inside the 20 ms period (bench table in §5).
- **Watchdog & Safety**: Reset keeps `SERVO_EN` low (robot limp). Command watchdog zeros velocity and holds stance if commands stall; BLE phone link provides soft e-stop and broadcast `Torque_Enable = 0`.

## 2. Implemented C11 Libraries (`track-c-hw-fw/fw-common/`)
- **`bny_policy.h` / `bny_policy.c`**: Column-factored INT8 policy runner matching `track-b-sim/export_esp32.py` (`max FP32 vs INT8 diff = 0.00098`).
- **`sts_bus.h` / `sts_bus.c`**: Hardware-independent `STS3215` packet encoder/decoder with callbacks (also wrapped by `track-c-hw-fw/bench/sts_bench.py` for host bench testing).
- **`bny_link.h` / `bny_link.c`**: COBS + CRC16 binary command/telemetry framing (`22 B` cmd, `38 B` telem).

Run host tests with:
```bash
cd track-c-hw-fw/fw-common && make test
cd track-c-hw-fw/fw-app && make test   # C++ layer: config/cmd/face tests + bench rows
```

## 3. Planned ESP-IDF Bring-Up (After Hardware Arrival)
1. **Board bring-up**: Verify `3V3_BRD`, `V5_SYS`, `SERVO_EN` soft-start, and `INA226` telemetry on the mainboard.
2. **Servo #1 bench**: Measure `STS3215` register map, `kp`/`kv`, deadband, and bus turnaround with `sts_bench.py` (with engineer's go).
3. **Peripheral drivers**: SPI3 `LSM6DSV16X` (`1 kHz`), dual UART DMA `sts_bus` (`250 Hz`) — still to wire in `fw-idf/`. Skeleton already builds: `ST7789V` face display (`fw-app` renderer + `esp_lcd`) and BLE control/e-stop service (NimBLE -> `CmdState`).
4. **Closed-loop validation**: Run `bny_policy` at `50 Hz` on the HP core, log telemetry, and feed measured servo/IMU parameters back into `track-b-sim/`.

## 5. Stack Completion Plan (sequential, per-step gates)

Executed in order with specialized subagents; per step: host/target bench numbers → clang-format clean → CodeChecker clean → commit.
Motion stays disabled until mainboard power path is verified and the engineer gives the go.

- [x] **S1 IMU driver** (`fw-common`, C11, HAL callbacks): LSM6DSV16X over SPI — who-am-I, config, accel/gyro decode. Host tests with fake SPI register file. Register map beyond WHO_AM_I `0x0F=0x70` marked UNVERIFIED until the board answers.
- [x] **S2 INA226 driver** (`fw-common`, C11, HAL callbacks): IDs (`0xFE=0x5449`, `0xFF=0x2260`), bus/shunt voltage, current/power scaling (2 mOhm shunt, D26). Host tests with fake I2C.
- [x] **S3 Estimator + obs assembly** (`fw-app`, C++): attitude from IMU, 45-dim obs per `bunny_env.py` layout; parity fixtures generated from the sim; host bench µs.
- [x] **S4 TFLM recalibration**: representative dataset from sim rollouts (like `export_esp32.py` samples) → reconvert → target parity + speed re-bench (closes the D72 0.51 rad caveat).
- [x] **S5 fw-idf bindings**: IMU task (1 kHz), INA slow task, dual servo-bus UART+DMA driver (log-only, no torque), ear LEDC (log-only), 50 Hz control loop (policy step, targets logged, watchdog-fed), telemetry filled with real state.
- [x] **S6 Face partial flush**: stripe flush via `esp_lcd` + on-target render bench (µs/frame).
- [x] **S7 CodeChecker cross-DB**: analyze `fw-idf` TUs from the IDF compile DB; fix or document findings.
- [x] **S8 Close-out**: bench table + driver status in `DECISIONS.md`, this file's status line updated.

### Measured bench table (2026-12-19, S31 @320 MHz, real weights)

| Item | Measured | Budget |
|---|---|---|
| Policy INT8 C runner (target, reference) | 2635 µs/call (843k cycles) | 20 ms period |
| Policy PIE kernel (target, control backend) | 256 µs/call (82.0k cycles, 1.9 cyc/MAC) | 20 ms period |
| Policy PIE breakdown (bench_task sub-rows) | dot ~32k cyc, ELU-LUT+tanh ~23k (libm expm1f was ~44k), quantize-magic ~19k (was ~25k) | — |
| Policy TFLite Micro (target) | 880 µs/call float-IO (arena 7.1 KB) | 20 ms period |
| Control step total (snapshot+assemble+policy) | ~0.31 ms EMA | 20 ms period |
| Estimator update / obs assemble / stack push (target) | 896 / 744 / 652 cycles (2.8 / 2.3 / 2.0 µs) | — |
| CPU busy, 20 s boot window (run-time stats, DevKit only: no IMU/BLE conn) | core0 1.38% (face 0.41, ina 0.22, bus 0.15, btdm ~0.6), core1 9.77% (imu 8.18 SPI polling fallback, ctrl 1.59) | — |
| Face render 320×240 parts (target bench, PSRAM sprites+fb) | 3.8–4.8 ms/call by expression (was 12.2 ms flash sprites, ~3.0 ms procedural) | 200 ms tick |
| Face flush per 320×40 stripe | ~5 ms SPI; idle EMA ~4.4 ms (0–1 stripes) | full frame ~31 ms |
| Servo bus cycle (5 servos, 1 Mbps) | 1160 µs calc (host test) | 4000 µs @250 Hz |

Driver status: IMU/INA226/servo-bus/ears code complete + host-tested; on-target reads pending mainboard power (`3V3_BRD` path, loose wiring). BLE command path verified end-to-end from the Mac (D70). Static gates: clang-format + CodeChecker clean on host and fw-idf TUs (D71, S7).

## 7. Architecture v2 Plan (R1–R5, sequential per-step gates: bench → clang-format → CodeChecker → commit)

Measured starting point (2026-12-19): `main.cpp` 839 lines / 11 feature-ifdefs, 75× `constexpr`, 0× `consteval`/`static_assert`; all tasks created unpinned (`xTaskCreate`) although the target is 2-core SMP (`CONFIG_SOC_CPU_CORES_NUM=2`, main+NimBLE pinned core0); IMU INT1 (GPIO8) and INA ALERT (GPIO3) interrupts unused; INT8 policy 19.4 cycles/MAC despite linkable PIE SIMD kernels.

- [x] **R1 Modular split, behavior-preserving**: `main.cpp` → composition root + owner classes (`BleService`, `FaceDisplay`, `ImuTask`/`InaTask`, `BusService`, `CtrlTask`, `BenchTask`, `SharedState` mailboxes, `pins.hpp` constexpr map). Same priorities/stacks/log strings. Bench/TFLM presence moves to a CMake-generated `bny_caps.hpp` (`constexpr bool`, no `#ifdef` in production TUs). `gen_compile_db_idf.py` covers all `fw-idf/main/*.cpp`.
- [x] **R2 Event-driven + core pinning**: Estimator moves into `imu_task` (consumes every sample; INT1 GPIO8 event + FIFO/timer fallback), publishes snapshot to `ctrl_task` pinned core1 (seqlock/double-buffer, no mux copy); core0 = BLE/face/INA/bus. `CmdState` gets a seqlock snapshot (fixes the unlocked cross-task read). Face renders on change-events (blink/look/expr), INA on ALERT/timer events.
- [x] **R3 PIE policy kernel**: own INT8 dot with `esp.vmulas.s8.xacc` (128-bit, hw-loop, software-pipelined; technique as in the linked ESP-NN PIE FC kernel), per-layer activation quantization once (455 converts vs 42.5k), float bias/ELU/tanh only on activations. Parity vs C runner measured on sim obs; target <300 µs/call. Manual 2-core row split only if single-core PIE misses budget (ESP-NN dual-core claim is S3/P4-only: `ESP_NN_DUAL_CORE_SUPPORTED=0` on S31).
- [x] **R4 consteval hardening**: `consteval` span tables (face disc/ellipse), single-source action-scale table, `static_assert` pin-uniqueness and obs/policy dimension chains (135→128→128→64→10 dims stay runtime-validated; generated weights header has no hand-owned copy). CRC16 table skipped (bitwise cost negligible at link rates; C11 has no `consteval` and there is no codegen table); estimator approximations deferred (1 kHz cost acceptable, sim-parity must not regress).
- [x] **R5 Bench isolation**: bench moved to `components/bny_bench` (real `bench_task.cpp` only when a generated weights/model header exists by CMake EXISTS, else stub TU; `bny_bench_start()` called unconditionally from `app_main`); generated arrays isolated in `components/bny_weights` (`bny_weights_i8()`/`_q0()`/`_tflm()`, gen/stub TU per header, nullptr when absent, CtrlTask stub-policy fallback unchanged). Production TUs carry zero `BNY_BENCH_*`/`__has_include`/generated-header conditionals; `bny_caps` keeps only `kHasPie`. Both build paths verified (headers present / moved aside + fresh reconfigure).
