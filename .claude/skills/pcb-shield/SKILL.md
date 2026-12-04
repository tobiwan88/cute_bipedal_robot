---
name: pcb-shield
description: Use for the Pebble-Walker KiCad adapter shield (80 x 90 mm, 2-layer, Nucleo-N657 Arduino + morpho headers) - filling pinmap.md from UM3417/CubeMX, netlist.csv, parts and breakouts (ICM-42688-P, INA226, 74HCT126, bucks), schematic, layout, power harness, BOM and order_list.csv, JLCPCB fab files and order. Read robot-base first. Deeper PCB practice - the hw-kit skills of the Christmas-Ornament repo (kicad-schematic, kicad-layout, hw-parts, hw-fab-order).
---

# Adapter shield (track C hardware)

Read `robot-base`. Files: `track-c-hw-fw/pcb-shield/` (`pinmap.md`, `netlist.csv`, `order_list.csv`); KiCad project
goes to `track-c-hw-fw/pcb-shield/kicad/` when started. Spec section 5 is the intent; `netlist.csv` is the netlist.

## Stages (gate per stage in `docs/GATES.md`)
1. Pin map: fill every `?` in `pinmap.md` from UM3417 and a CubeMX project for the N657; decide the left-bus USART
   (not the ST-LINK VCP pins). Check the three rules under the table: DMA streams + baud from kernel clock, no clash with
   camera FPC / Ethernet RMII / boot pins, every 5 V RX behind the 10 k / 20 k divider. Engineer accepts the map.
2. Parts: every line of the order list and the shield BOM with maker part number, datasheet section checked, fab stock
   number when assembled, price at the order quantity. Breakout modules: footprint and pin order measured or from
   the module's drawing, marked UNVERIFIED until a module is in hand.
3. Schematic from `netlist.csv` (a generator script that writes the KiCad files is preferred; then never hand-edit them).
   ERC 0; net intent check: KiCad netlist == `netlist.csv`; review round (`robot-review`).
4. Layout: outline, header positions and mounting holes from the Nucleo drawing (UM3417); keep-out for the camera FPC
   and ST-LINK USB; DRC 0 at all severities; renders read; review round.
5. Fab: Gerbers, drill, BOM, CPL; preview checked by the engineer; order is the engineer's (payment, account).

## Rules
- The NUCLEO-N657X0-Q has Arduino Uno V3 (CN4/CN5/CN13/CN14) and morpho headers, no Zio and no E5V; pins come
  from `pinmap.md`, which cites UM3417 / DS14791 per row (decisions O4, O6).
- JLCPCB orders are 5 boards minimum: price the order, not one board; assembly pays off only with several robots (O8).
- Servo 12 V power stays off the shield: XT30 -> fuse -> switch -> shunt -> 18 AWG harness to the legs; the shield
  carries only the fused buck tap and Kelvin shunt sense lines (decision in spec v1.3).
- 5 V never reaches an MCU pin: bus RX via divider, 74HCT126 driven from 3V3-compatible inputs, DIR pulled down (review).
- Ground return: buck GND and servo GND meet at one star point near the shunt (review).
- Current numbers (fuse, wire gauge, shunt power, buck rating) come from a script in `tools/calc/` with the servo
  stall currents and duty from the sim log, not from memory (`robot-base` rule).
- INA226: 5 mOhm 2512 shunt, calibration register computed by script; Kelvin traces only (review).
- Test points on every bus TX / RX / DIR and a 3-pin sniffer header (spec section 5).
- The pin map is shared with firmware: a pin change updates `pinmap.md`, `netlist.csv`, the CubeMX `.ioc` and firmware
  in the same commit (`fw-common`).
- Generated KiCad user files (`*.kicad_prl`, backups, fab output) stay ignored; check silk text and metadata before
  commit (privacy check).

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| Shield does not seat | header pitch / offset from a generic Arduino footprint | positions from UM3417, check with a 1:1 print |
| Nucleo browns out on servo stall | logic 5 V on the servo rail | separate buck #1, harness off-shield |
| Bus RX dead | divider ratio wrong for 74HCT126 output | 10 k / 20 k to 3V3 level, scope it |
