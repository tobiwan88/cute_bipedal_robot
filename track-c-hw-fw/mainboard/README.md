# Main board (draft)

One 2-layer JLC PCBA board (D29) that carries the ESP32-S31-DevKitC-3 in hand-soldered sockets (D24) and everything SMD:
servo-rail load switch with gate network, 2 mOhm shunt + INA226, TVS, 2 A PTC + SS54, two TPS62933 bucks (5 V logic, 4.0 V ears),
LSM6DSV16X on SPI, 74HCT126 bus buffer for two servo chains, buzzer, 2 status LEDs, ear and bus connectors. Leg power leaves as
solder pads (hip and knee per leg); F1 and the loop key are harness parts. Status: proposal for the engineer, nothing decided here.
The Nucleo shield files in `../pcb-shield/` stay as the fall-back and are not updated.

## Files
| File | Content |
| :--- | :--- |
| `netlist.csv` | pin-level intent (net, from, to, notes); pin columns hold pin names, numbers come from the datasheets in KiCad |
| `pinmap_s31.md` | S31 GPIO proposal with DevKit header pins (U6 = J_DEVKIT_A, U8 = J_DEVKIT_B) and sources |

## Numbers (script runs, 2026-12-04)
- `tools/calc/power_harness.py`: stall 27.7 A; shunt 1.53 W at stall, INA226 full scale 41.0 A; F2 1.04 A of 2.0 A at 9.9 V;
  Vgs 12.0 V with the zener (24.4 V without); copper 6.5 mm for 15 A (pour >= 8 mm). power_harness: OK (WARN rows as in D26).
- `tools/calc/board_cost.py`: EUR 106.35 for 2 assembled boards, 16 Extended types (no J_DISP, one SS54).

## UNVERIFIED
- DevKitC-3 headers U6/U8 come from the engineer's schematic transcription (no Espressif page found); LM66200 back-feed
  blocking and SY8089 3V3 spare current not read.
- Datasheet values not re-read in this round: TPS62933 Vref, EN, RT, SS, BST; INA226 address table; LSM6DSV16X pin names and unused
  pins; SMBJ15A clamp; PTC hold/trip; MLT-5020 rating; 2812 LED VIH at 5 V; EM74HCT126PW VIH; P-FET (O38) Vgs max, Rds(on), SOA.
- Display cable pin order (SWIFT-LCD-20), DM-S0020 ear servo voltage (D17), XT30 / 5264 ratings.

## Next steps
1. Engineer accepts or changes pins and the open items in the report (connector, second TVS, Schottky part).
2. Check the U6/U8 pin numbers in `pinmap_s31.md` against the DevKitC-3 silkscreen when the board arrives.
3. Native KiCad schematic in `kicad/` (pcb-shield stage 3): `python3 .agents/skills/kicad-review/scripts/review.py --doctor`,
   `--qualify`, then the review with ERC and an intent file built from `netlist.csv` (`--expect`).
4. Layout and DRC after the schematic review; no Gerbers or order from this draft.
