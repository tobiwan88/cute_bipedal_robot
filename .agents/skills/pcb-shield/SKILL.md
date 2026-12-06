---
name: pcb-shield
description: Guides the Pebble-Walker adapter shield on the NUCLEO-N657X0-Q (Arduino + morpho headers) - pin contract (pinmap.md vs UM3417/CubeMX), power interfaces and harness, parts and JLC assembly (IMU, INA226, 74HCT126, bucks), native KiCad schematic and layout, BOM/CPL and manufacturing readiness. Use for any shield hardware question or change on this robot; the KiCad checks themselves are kicad-review. Read robot-base first.
---

# Robot adapter shield

Read robot-base; run the KiCad checks with kicad-review. Source material is in track-c-hw-fw/pcb-shield/; the native project is planned in its kicad/ directory.

## Decision ownership
- docs/DECISIONS.md is authoritative for accepted choices. Open shield decisions (pins, 5 V path, IMU, harness, power board, e-stop) are proposals, not authorization.
- pinmap.md is a researched proposal; netlist.csv is historical intent with implicit terminals and obsolete E5V, SPI1 and generic USART names. Never generate the shield from it as-is.
- D29 specifies one 2-layer main board with Economic PCBA; do not assume breakouts, a shield on the Nucleo or obsolete order quantities.
- NUCLEO-N657X0-Q uses Arduino and morpho connectors, not Zio/E5V. Check UM3417, DS14791, board schematic and CubeMX; verify unresolved solder bridges, supply path, clock/DMA and PWM assumptions.

## Stages
1. Resolve pins, supply, IMU, harness, safety chain and mechanical envelope; engineer approves explicit pin-level intent. Record exact terminal numbers and source references.
2. Check part numbers, symbols, pin numbers, footprint land patterns, manufacturer drawings, availability and actual order cost. Identify off-board interfaces.
3. Create native KiCad schematic; compare connectivity to approved intent, run ERC and independent electrical review. Keep native sources authoritative unless a generator is explicitly adopted.
4. Verify connector positions, mounting holes, camera/USB clearance and stack-up; high-current separation, returns, decoupling, Kelvin sense, test points and signal integrity. Run DRC with schematic parity and inspect renders.
5. Export fab outputs only from an approved revision. Review Gerbers/drill/BOM/CPL and mechanical fit. Engineer approves and orders.

## Electrical safety
- Keep servo load current off the logic shield; exact harness, fuse, shunt, tap and stop chain await decisions.
- Verify voltage tolerance and RX level shifting, direction reset state, stall current, fuse/wire/connector rating, shunt dissipation and brownout behavior; use datasheets and measured/derived evidence.
- Do not energize hardware or move servos without engineer approval.
- Accepted pin changes update the contract, schematic, pinmap, intent and CubeMX/firmware together.
- Run kicad-review and report missing checks explicitly. ERC/DRC alone is not electrical approval.

## Design rules (each checked by review unless a script is named)
- 5 V never reaches an MCU pin: bus RX level-shifted to 3V3, 74HCT126 driven from 3V3-compatible inputs, DIR pulled to the safe state.
- Current numbers (fuse, wire gauge, shunt power, buck rating) come from a script in `tools/calc/` with stall currents and sim duty, not from memory.
- INA226: shunt and calibration register computed by script; Kelvin sense traces only; one star ground point near the shunt.
- Test points on every bus TX / RX / DIR plus a sniffer header.
- Parts and cost: `tools/parts/jlcparts.py` (stock, class, price) or the part-lookup role; `tools/calc/board_cost.py` and `tools/calc/bom_total.py` for the order.
- KiCad user state (`*.kicad_prl`, backups, fab output) stays ignored; check silk text and file metadata before commit (privacy check).

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| Shield does not seat | header offsets from a generic Arduino footprint | positions from UM3417 drawing; 1:1 paper print |
| Nucleo browns out on servo stall | logic 5 V shares the servo rail | separate logic buck; servo current off the shield (O22/O23) |
| Bus RX dead | wrong level shifting for the 74HCT126 output | verify against datasheets; scope it |
