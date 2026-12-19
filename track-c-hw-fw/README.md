# Track C: hardware and firmware

Skills: `.agents/skills/esp32-firmware`, `.agents/skills/kicad-review`. Pins: `fw-idf/main/pins.hpp` + `mainboard/kicad/bunny_mainboard.expected.json`. Wire format: `fw-common/include/bny_link.h`.

```bash
make -C fw-common test
make -C fw-app test
python3 -I bench/sts_bench.py --selftest   # with a servo: --port <port> scan, engineer's go only
```

Not obvious from source:
- Servo bus RX pins are not 5 V tolerant: RX only behind the 10 k / 20 k divider.
- STS register addresses are UNVERIFIED (`sts_bus.h`); no servo motion until the mainboard power path is verified.
