# Main board (4-layer JLCPCB PCBA)

Source of truth in this directory: `kicad/bunny_mainboard.kicad_sch`, `jlcpcb_bom.csv`, `kicad/bunny_mainboard.expected.json` (pin-level intent), `netlist.csv`. Firmware pins: `../fw-idf/main/pins.hpp`.

Verify:
```bash
python3 .agents/skills/kicad-review/scripts/review.py \
  track-c-hw-fw/mainboard/kicad/bunny_mainboard.kicad_sch \
  --expect track-c-hw-fw/mainboard/kicad/bunny_mainboard.expected.json
python3 -I tools/calc/power_harness.py
```
