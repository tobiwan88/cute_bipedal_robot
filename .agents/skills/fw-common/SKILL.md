---
name: fw-common
description: Develops Pebble-Walker firmware - the shared C99 libraries in track-c-hw-fw/fw-common (pw_link COBS + CRC16 inter-MCU protocol, sts_bus STS3215 driver), their host unit tests, packet layout changes, bus and link timing budgets, watchdog and control-loop rates, and integration into the STM32N6 (CubeIDE) and ESP32-S3 (ESP-IDF) projects. Use for any firmware change on this robot. Read robot-base first.
---

# Firmware (track C)

Read `robot-base`. Shared code: `track-c-hw-fw/fw-common/{include,src,test}`; host tests: `make test` in `fw-common`.

## Rules
- C11, no heap, no OS calls in `fw-common`; builds with `-Wall -Wextra -Werror` on host gcc/clang (Makefile).
- Hardware access goes through callbacks/ports supplied by the target project, so the same file runs on STM32N6,
  ESP32-S3 and the host test (review).
- Packet structs in `pw_link.h` are the wire format: fixed-size little-endian fields, explicit layout, a version or
  length check. A field change updates both MCUs, the spec section 4 table and the tests in the same commit.
- Every change to `src/` comes with a test in `test/`: round trip, corrupted CRC, truncated frame, max length, and a
  servo that does not answer (must not desync the others).
- Timing budgets are test rows with thresholds from `requirements_v13.json`: STS bus busy per 250 Hz cycle
  (`timing_ms.servo_bus_busy_max`), link time per 50 Hz cycle at 2 Mbps. Print the numbers; fail above the limit.
- Loop rates come from config `rates_hz`: IMU 1 kHz, servo bus 250 Hz, policy 50 Hz; DMA for every UART.
- Watchdog: no valid `CmdPacket` for `timing_ms.cmd_watchdog` ms -> zero velocity, hold stance; tested on the host with
  a fake clock and on the bench (`servo-sysid`).
- STS register addresses are UNVERIFIED (see `sts_bus.h`); EEPROM writes need the engineer's go.
- Policy inference: the ONNX from `sim-mujoco` via stedgeai; observation build and action scaling in firmware match
  `pebble_env.py` exactly (order, scale, decimation); add a host test with a recorded obs/action pair from sim.
- Pins used by firmware come from an engineer-approved pin contract. `pinmap.md` is a proposal pending O4; compare accepted mappings with CubeMX and native schematic (review).
- Target projects (CubeIDE, ESP-IDF) live in `track-c-hw-fw/fw-stm32n6/` and `fw-esp32s3/` when created; they include
  `fw-common/src` instead of copying it. Generated CubeMX code is regenerated from the `.ioc`, not hand-edited.

## Checks
| Check | Command |
|---|---|
| libs + budgets | `cd track-c-hw-fw/fw-common && make test` |
| bench tool | `python3 -I track-c-hw-fw/bench/sts_bench.py --selftest` |
| target build | CubeIDE / `idf.py build` (engineer's toolchain), warnings as errors |

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| Struct size differs between MCUs | padding / enum size | packed explicit serialisation, size asserted in a test |
| Bus desync after a missing reply | read waits for the full timeout per servo | per-servo timeout, resync on header |
| UART pin from the spec does not exist | spec named Zio UARTs; this Nucleo has Arduino + morpho only, VCP is USART1 on morpho | use `pinmap.md` (from UM3417 / DS14791) |
| RX pin damaged | bus RX pins are not 5 V tolerant | RX only behind the 10 k / 20 k divider |
