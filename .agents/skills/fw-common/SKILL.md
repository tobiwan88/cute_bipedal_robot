---
name: fw-common
description: Firmware for Pebble-Walker on the ESP32-S31 (ESP-IDF) - shared C99 libraries in track-c-hw-fw/fw-common (sts_bus STS3215 driver, pw_link COBS + CRC16 link for a second MCU), host unit tests, timing budgets, watchdog, servo bench tool. Use for any firmware change. Read robot-base first.
---

# Firmware

Shared code: `track-c-hw-fw/fw-common/{include,src,test}`; host tests: `make test` in `fw-common`. Pin map: `track-c-hw-fw/mainboard/pinmap_s31.md`.

## Rules
- C11, no heap, no OS calls in `fw-common`; builds with `-Wall -Wextra -Werror` on host gcc/clang.
- Hardware access goes through callbacks supplied by the target project, so the same file runs on the ESP32 and in the host test.
- Packet structs in `pw_link.h` are the wire format: fixed-size little-endian fields, explicit layout, length check.
  `pw_link` is needed only when a second MCU is added.
- Every change in `src/` comes with a test in `test/`: round trip, bad CRC, truncated frame, max length, a servo that does not answer
  (must not desync the others).
- Timing budgets are test rows with limits from `requirements.json`: servo bus busy per 250 Hz cycle, link time per 50 Hz cycle. Print the numbers.
- Loop rates come from config `rates_hz`: IMU 1 kHz, servo bus 250 Hz, policy 50 Hz; DMA for every UART.
- Watchdog: no valid command for `timing_ms.cmd_watchdog` ms -> zero velocity, hold stance; test with a fake clock.
- STS register addresses are UNVERIFIED (`sts_bus.h`). EEPROM writes and any servo motion need the engineer's go.
- Observation build and action scaling match `pebble_env.py` exactly (order, scale, decimation); test with a recorded sim pair.
- The ESP-IDF project includes `fw-common/src`; it does not copy it.

## Commands
- `cd track-c-hw-fw/fw-common && make test`
- `python3 -I track-c-hw-fw/bench/sts_bench.py --selftest`; with a servo: `--port <port> scan` (engineer's go).
- Target build: `idf.py build`, warnings as errors.

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| Struct size differs between targets | padding, enum size | explicit serialisation, size asserted in a test |
| Bus desync after a missing reply | read waits the full timeout per servo | per-servo timeout, resync on header |
| RX pin damaged | bus RX pins are not 5 V tolerant | RX only behind the 10 k / 20 k divider |
