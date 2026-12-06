---
name: esp32-firmware
description: Embedded C firmware for ESP32 with ESP-IDF - portable C libraries with callbacks for hardware, host unit tests (scripts/host_test.sh), timing budgets, watchdog, wire formats. Use for any firmware change.
---

# ESP32 firmware

Project libraries, pins and protocol facts: `track-c-hw-fw/README.md`.

## Tools
- Host tests: `scripts/host_test.sh <dir with a Makefile 'test' target>` (retries with an older macOS SDK when linking fails).
- Target: `idf.py build`, warnings as errors. ESP-IDF v6+ ships `idf.py mcp-server` (set_target, build, flash, clean): use it when the project builds on ESP-IDF.

## Rules
- Shared libraries are C11, no heap, no OS calls; they build with `-Wall -Wextra -Werror` on host gcc/clang.
- Hardware access goes through callbacks from the target project, so the same file runs on the ESP32 and in the host test.
- Wire formats are fixed-size little-endian structs with explicit layout and a length check; assert the size in a test.
- Every change in `src/` comes with a test: round trip, bad CRC, truncated frame, max length, a device that does not answer
  (must not desync the others).
- Timing budgets are test rows with limits from the requirements file; print the numbers.
- Loop rates come from config; DMA for every UART. Watchdog: no valid command in time -> safe state; test with a fake clock.
- Register addresses and pins stay UNVERIFIED until checked against the datasheet. EEPROM writes and any actuator motion need the engineer's go.
- The ESP-IDF project includes the library sources; it does not copy them.

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| Struct size differs between targets | padding, enum size | explicit serialisation, size test |
| Bus desync after a missing reply | read waits the full timeout per device | per-device timeout, resync on header |
| RX pin damaged | pin not 5 V tolerant | level shift or divider |
