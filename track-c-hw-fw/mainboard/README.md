# Main board (draft)

One 2-layer JLC PCBA board (D29) with sockets for the ESP32-S31-DevKitC-3 (D24) and all SMD parts: servo-rail load switch with gate network,
2 mOhm shunt + INA226, TVS, PTC + SS54, two TPS62933 bucks, LSM6DSV16X on SPI, 74HCT126 bus buffer for two servo chains, buzzer,
2 status LEDs, ear and bus connectors. Leg power leaves as solder pads; fuse F1 and the loop key are harness parts. Nothing is decided here.

| File | Content |
|---|---|
| `netlist.csv` | pin-level intent (net, from, to, notes) |
| `pinmap_s31.md` | S31 GPIO proposal with DevKit header pins and sources |
| `../bom.csv` | parts and shops |

## UNVERIFIED
- DevKitC-3 headers U6/U8 come from a schematic transcription: check against the silkscreen on arrival.
- Datasheet values not re-read: TPS62933 pins, INA226 address table, LSM6DSV16X pin names, SMBJ15A clamp, PTC, 74HCT126 VIH, P-FET (O38).
- Display cable pin order, DM-S0020 voltage (D17), XT60 / 5264 ratings.

## Next
1. Engineer accepts or changes pins and open items (O38, O42-O44, O47).
2. Native KiCad schematic in `kicad/`: `review.py --doctor`, `--qualify`, then the review with ERC and an intent file built from `netlist.csv` (`--expect`).
3. Layout and DRC after the schematic review. No Gerbers or order from this draft.

Electrical checks: `python3 -I tools/calc/power_harness.py` (config `config/power.json`).
