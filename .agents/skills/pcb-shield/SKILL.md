---
name: pcb-shield
description: Design and verify the robot Nucleo adapter shield, pin map, power interfaces, components, schematic, layout and manufacturing readiness.
---

# Robot adapter shield

Read robot-base and kicad-review. Source material is in track-c-hw-fw/pcb-shield/; native project belongs in its kicad/ directory.

## Decision ownership
- docs/DECISIONS.md is authoritative for accepted choices. O4/O6/O9/O12/O22/O23/O29/O30 and other open decisions are proposals, not authorization.
- pinmap.md is a researched proposal; netlist.csv is historical intent with implicit terminals and obsolete E5V, SPI1 and generic USART names. Never generate the shield from it as-is.
- D11 specifies assembled components via Economic PCBA; do not assume breakouts, a fixed layer count or obsolete order quantities.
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
