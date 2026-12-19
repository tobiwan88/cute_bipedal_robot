# Track C: hardware and firmware

Skills: `.agents/skills/esp32-firmware`, `.agents/skills/kicad-review`. Main board draft: [mainboard/README.md](mainboard/README.md).

## Firmware
- `fw-common/{include,src,test}`: `sts_bus` (STS3215 driver) and `bny_link` (COBS + CRC16 link for a second MCU, only needed then).
  The structs in `bny_link.h` are the wire format. Host tests: `make -C fw-common test`.
- `fw-app/{include,src,test}`: C++ app layer (D65-D68): generated config from `config/*.json`, policy interface
  (INT8 + TFLite Micro backends), face renderer, `CmdState` watchdog queue. Host tests + bench: `make -C fw-app test`.
- `fw-idf/`: ESP-IDF project (esp32s31 preview): display + BLE command skeleton, no servo motion yet.
  Needs the IDF py3.13 env on PATH, then `idf.py --preview build` (see `docs/FIRMWARE.md`).
  Bench-verified 2026-12-19 (D69/D70): boots on the DevKit, BLE commands from the Mac reach `CmdState`.
- `tools/`: `ble_mac_test.py` (Mac BLE command test, bleak), `gen_compile_db.py` + `codecheck.sh` (CodeChecker gate, D71).
  Static rules: `.clang-format` + `codechecker.yaml` (pinned), enforced by `scripts/check.sh`.
  Policy bench on target (D72): `fw-idf` boot task measures INT8 vs TFLite Micro (model via `track-b-sim/export_tflite.py`, header gitignored).
- Loop rates from config `rates_hz`: IMU 1 kHz, servo bus 250 Hz, policy 50 Hz. Watchdog: `timing_ms.cmd_watchdog` ms without a command -> zero velocity, hold stance.
- STS register addresses are UNVERIFIED (`sts_bus.h`). Servo bus RX pins are not 5 V tolerant: RX only behind the 10 k / 20 k divider.
- Servo bench: `python3 -I bench/sts_bench.py --selftest`; with a servo `--port <port> scan` (engineer's go).
- Pin map: `mainboard/pinmap_s31.md`. Observation and action layout: `../track-b-sim/README.md`.
