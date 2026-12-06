# Track C: hardware and firmware

Skills: `.agents/skills/esp32-firmware`, `.agents/skills/kicad-review`. Main board draft: [mainboard/README.md](mainboard/README.md).

## Firmware
- `fw-common/{include,src,test}`: `sts_bus` (STS3215 driver) and `bny_link` (COBS + CRC16 link for a second MCU, only needed then).
  The structs in `bny_link.h` are the wire format. Host tests: `make -C fw-common test`.
- Loop rates from config `rates_hz`: IMU 1 kHz, servo bus 250 Hz, policy 50 Hz. Watchdog: `timing_ms.cmd_watchdog` ms without a command -> zero velocity, hold stance.
- STS register addresses are UNVERIFIED (`sts_bus.h`). Servo bus RX pins are not 5 V tolerant: RX only behind the 10 k / 20 k divider.
- Servo bench: `python3 -I bench/sts_bench.py --selftest`; with a servo `--port <port> scan` (engineer's go).
- Pin map: `mainboard/pinmap_s31.md`. Observation and action layout: `../track-b-sim/README.md`.
