# Pelvis group: drawing review sheet (CAD stage 1)

Parts: P01_pelvis_base, P01c_yaw_servo_cap, P08_shell. Drawings: `docs/drawings/P01_pelvis_base.pdf`,
`docs/drawings/P01c_yaw_servo_cap.pdf`, `docs/drawings/P08_shell.pdf` (2 sheets; SVG per sheet next to them).
Geometry state: config and recipes at commit b5d68c9 (D28). Nothing in geometry, config, generators or recipes was
changed for this sheet; geometry problems are listed as proposed open decisions (PD-n) for the engineer.

## Evidence (commands run for this sheet)
| Command | Result (last line / key rows) |
|---|---|
| `python3 -I tools/cad/sc_build.py P01 P08` | P01 bbox 120.0 x 155.0 x 36.2, vol 98.5 cm3, slicer 72.9 g; P01c 67.6 x 31.1 x 11.0, 7.9 cm3, slicer 5.6 g; P08 129.6 x 164.0 x 120.0, 108.3 cm3, slicer 123.2 g; verdicts PASS 6, KNOWN 1 (P07 deck + 15 mm parts, 12.0 mm3 pinned), FAIL 0, UNVERIFIED 0; `sc_build: OK` |
| `tools/cad/sc_drawings.py P01 P08` (repo venv for trimesh) | P01 1:2, 6 views, 10 dims; P01c 2:1, 6 views, 5 dims; P08 1:2 + sections 1:1, 6 views, 2 dims; drawing.check 0 findings on every sheet; `sc_drawings: OK` |
| drawing.check coverage (`drawing_check.json` of that run) | P01 covered 10 / not covered 42; P01c covered 3 / not covered 4 / unknown 1; P08 sheet 1 covered 2 / not covered 16, sheet 2 not covered 18 |
| `python3 tools/cad/sc_params.py <part> --table` | parameter tables used for the traces below |
| `inspect.hole_stacks` + `inspect.measure` on copies of `track-a-cad/sc/*.sc` (read only) | hole positions and bboxes quoted below |
| ray probes on `track-a-cad/out/*.stl` + config arithmetic (read only, scratch script) | PD-1, PD-2, PD-3 numbers |
| `python3 -I tools/cad/part_checks.py` | P01c cap bending: static 1 g margin 4.13, fall 4 g margin 1.03; `part_checks: OK` |
| `python3 -I tools/calc/stack_check.py` | shell_crown 373.5 vs 370.0 WARN (O25); `stack_check: OK` |
| `python3 -I tools/calc/battery_check.py` | overlander-2200 105.0 x 34.0 x 25.0 fits bay 108.0 x 36.0; `battery_check: OK` |

"0 findings" from drawing.check means the drawn items are consistent; the coverage counts show that most model
features carry no dimension. The drawings are print-review drawings (overall size, hole callouts, section walls), not
yet interface drawings: see the defect list.

---

## P01_pelvis_base

**Frame and datum.** Origin at the plate centre, z = 0 on the plate underside (bed face), +X forward, +Y left, +Z up.
Yaw axes vertical at (0, +-60) = `legs.hip_spacing`/2. Datum A = plate underside, B = XZ plane (centre), C = YZ plane
through the yaw axes. None of these is marked on the drawing (defect A2).

**Drawn dimensions and their source.**
| Drawn (view) | Value | Config key / expression | Status |
|---|---|---|---|
| overall X (front) | 120.0 | `pelvis.depth_x` | traced |
| overall Y (top) | 155.0 | `pelvis.width_y` | traced |
| overall Z (front) | 36.2 | `pelvis.thickness` + `servo_sts3215.main_body_height` + `print.clearance` (cap boss top) | traced; UNVERIFIED (servo) |
| 8x Ø2.40 THRU (top) | 2.40 | `print.m2_clear` | traced |
| 12x Ø4.20 DEPTH 8.0 (top) | 4.20 / 8.0 | `print.insert_hole_m3`; depth = `pelvis.insert_boss[1]` (8 bosses) and `pelvis.cap_boss[1]` (4 cap bosses) | traced; one callout covers three interfaces (defect B5) |
| 2x Ø13.00 THRU (top) | 13.00 | `pelvis.horn_hole_d` (= `spline_boss_d` + 3 per config `_doc`) | traced |
| Section A wall 3.00 / 4.00 | 3.0 / 4.0 | `pelvis.yaw_wall` / `pelvis.thickness` | traced |
| Section B wall 3.00 / 4.00 | 3.0 / 4.0 | `pelvis.yaw_wall` or `pelvis.rail_wall` (both 3, cut crosses both) / `pelvis.thickness` | traced, ambiguous key |
| not drawn: boss wall 2.40 (section A, curved) | 2.4 | (`pelvis.cap_boss[0]` - `print.insert_hole_m3`)/2 | in notes only |

Section planes: A = XZ at y = 60 (yaw axis, `hs`), B = YZ at x = -12.50 (mid pocket, `(xa + xb)/2`).

**Literals in the generator that set drawn geometry** (`track-a-cad/solidcraft/gen/gen_pelvis.py`):
- line 32: corner fillet edge picks `[+-60, +-77.5, 2]` are numbers from depth 120 / width 155; a config change moves
  the plate edges away from the picks (they snap to the nearest edge, which may be another edge).
- lines 25-26 and 74-75: `+ 1 mm` / `- 1 mm` in `cbx0` / `cbx1` (cap boss overlaps the pocket wall by 1 mm). This
  literal sets the cap screw positions x -41.82 / 16.81 (pitch 58.63) in P01 and P01c.
- line 42: rib length `yin - yrail + 1 mm` (1 mm overlap into the rail; hidden in the union, cosmetic).
- `hw`, `xa`, `xb`, `cbx0`, `cbx1` are written three times (P01 derived, P01c derived, P08 derived): one formula per
  recipe, kept in step by hand.

**Interfaces** (positions from `inspect.hole_stacks` on the built design).
| Interface | Geometry (model) | Keys | Notes |
|---|---|---|---|
| Hip yaw servo pockets (2) | pocket x -35.32 .. 10.31 (45.63), width 25.13, walls 3 high 12 (z 4 .. 16), servo stands shaft-down on the plate top | `servo_sts3215.body`, `axis_from_shaft_end`, `print.clearance`, `pelvis.yaw_wall`, `yaw_wall_height` | check "yaw servo body fits each pocket" PASS 0.0 mm3. Clearance 0.2 per side. UNVERIFIED servo numbers |
| Yaw horn hole (2) | Ø13 at (0, +-60) | `pelvis.horn_hole_d` | check "spline boss passes the horn holes" PASS. Horn Ø19.95 cannot pass: horn fitted after the servo is in. PD-3 |
| Yaw servo M2 screws (4 per pocket) | Ø2.4 THRU at x -8.30 / -29.00, y +-10.25 about the axis; radius from the axis 13.19 / 30.76 | `mount_grid_top`, `mount_grid_axis_offset`, `print.m2_clear` | heads under the plate, in the P02 sweep (P02 not designed). UNVERIFIED |
| Cap boss columns (2 per pocket) | Ø9 bosses z 4 .. 36.2, M3 insert Ø4.2 depth 8 at (-41.82, +-54) and (16.81, +-60) | `pelvis.cap_boss`, `cap_boss_dy`, `print.insert_hole_m3` | cap seat 0.2 above the servo top (`print.clearance`) |
| Shell mounts (4) | Ø9 x 8 bosses, blind M3 insert Ø4.2 depth 8 at (+-48, +-66); plate solid below (probe) | `pelvis.inserts[0..3]`, `insert_boss` | **conflicts with O20 and the P08 tab inserts: PD-1** |
| Deck standoff mounts (4) | same bosses at (+-28, +-30) | `pelvis.inserts[4..7]` | positions from the Nucleo deck (spec P01/P07 rows): stale after D24, PD-4. Strap slots run under these bosses: PD-2 |
| Battery bay | rails 108 long, wall 3, high 8, inner faces at y +-18 (bay 108 x 36) | `pelvis.battery_bay`, `rail_wall`, `rail_height` | D16 pack 105 x 33 x 20 (max 106 x 35 x 28): margin 2.0 in x, 1.0 in y (battery_check OK). No end stop in x |
| Strap slots (4) | 20 x 4 through the plate at x +-30, y +-23 .. +-27 | `pelvis.strap_slot` | config `_doc` says "gap from the rail", generator measures from the bay edge (rail inner face): 2 mm from the rail outer face. PD-2 |
| Ribs (4) | 3 x 8 at x -15 / 12 from the rail to the pocket wall (|y| 21 .. 44.435) | `pelvis.rib`, `rib_x` | |
| Cable pass (2) | 12 x 10 at x 24 .. 36, centred on y +-60 | `pelvis.cable_pass` | 2.69 mm from the front cap boss |
| DevKit / main board mounting | none in P01 (deck P07 not designed) | none | PD-4 |
| Hatch, display window, ear mounts | not on P01 | | see P08 |

**Print.** Orientation `z_up` (`print.parts.P01_pelvis_base.orient`): plate underside on the bed, no supports.
ASA, 4 walls, 35 % gyroid (matches spec section 3). Print analysis (committed `print_analysis.json`, same geometry):
flat ceilings 27.5 mm2, max bridge 1.5 mm at z 5.0 = the strap slots under the deck bosses.

**Mass.** Slicer 72.9 g (Bambu Studio CLI, `track-a-cad/out/slice_results.json`), 159 min = config `mass_items_g`
"P01 pelvis base" 72.9. `mass_budget_g` has no per-part torso key (only `torso_without_legs` 673.5); against the
spec v1.3 item "pelvis_and_deck" 110 (`requirements_v13.json`): P01 72.9 + 2 x P01c 5.6 + P07 estimate 29.0 = 113.1
(+3.1 g; P07 is an estimate).

**UNVERIFIED.** Every servo-derived size (pocket, M2 grid, cap seat height, horn hole basis): no servo datasheet or
measurement in `references/` yet (GATES "servo #1 measured" open). Deck boss positions (deck not designed).

**Open decisions touching P01.** O20 (shell fastening, PD-1), O33 (insert torque 0.3 N m), O36/O37 (S31 board, deck
content), O28 (battery/deck placeholder sizes not in config), O3 (rear idler of the hip chain, below P01, via P02).

---

## P01c_yaw_servo_cap

**Frame and datum.** Origin on the yaw axis, z = 0 on the cap underside (= pocket wall top seat, bed face), +X
forward, +Y left. Drawn for the left (+Y) pocket; the right cap is the same part mirrored in Y (recipe doc). Datums
not marked (A2); L/R note and quantity 2 not on the sheet (B4).

**Drawn dimensions and their source.**
| Drawn (view) | Value | Config key / expression | Status |
|---|---|---|---|
| overall Y (top) | 31.1 | 2 x (`servo_body[1]`/2 + `print.clearance` + `pelvis.yaw_wall`) = 31.13 | traced; UNVERIFIED (servo) |
| overall Z (front) | 11.0 | `pelvis.cap_thickness` + `pelvis.cap_rib[1]` | traced |
| 2x Ø3.40 THRU (top) | 3.40 | `print.m3_clear` | traced |
| Section A wall 3.00 | 3.0 | `pelvis.cap_thickness` | traced |
| Section B wall 3.00 | 3.0 | `pelvis.cap_thickness` (ear at the front boss) | traced |
| not drawn: overall X | 67.6 (x -46.32 .. 21.31) | `cbx1` - `cbx0` + `pelvis.cap_boss[0]` | tool could not place it (defect A5) |

Section planes: A = XZ at y 0, B = YZ at x 16.81 (`cbx1`). Generator literals: the `+- 1 mm` in `cbx0`/`cbx1`
(gen_pelvis.py lines 74-75), shared with P01.

**Interfaces.**
| Interface | Geometry (model) | Keys | Notes |
|---|---|---|---|
| Yaw pocket / servo top | plate 51.63 x 31.13 x 3 over the pocket and walls; seat 0.2 above the servo top | `pelvis.cap_thickness`, `yaw_wall`, servo keys | leg load into the cap in compression (recipe doc) |
| Screws to the P01 boss columns | 2x Ø3.4 THRU at (-41.82, -6) and (16.81, 0); pitch 58.63, offset 6 in y | `print.m3_clear`, `pelvis.cap_boss_dy` | matches P01 inserts at (-41.82, 54) / (16.81, 60) for the left pocket |
| Ribs | 2 ribs 5 x 8 along X on the outer edges | `pelvis.cap_rib` | O19 / O33 propose 4 mm plate or rib 10 |
| Connector window | 33.63 x 13.13 through | `pelvis.cap_rim` | sized from the servo outline, connector position UNVERIFIED |

**Print.** `z_up`: cap underside on the bed, ribs up, no supports (no overhang in the print analysis). ASA, 3 walls,
15 % gyroid (`print.parts`): differs from spec section 3 (4 walls, 35 %) for P01-P06; the 3w15 choice is the DFM
print plan, not a recorded decision for P01c.

**Mass.** Slicer 5.6 g each, 16 min (= `mass_items_g` "P01c yaw servo caps" 2 x 5.6). No own budget key; counted in
"pelvis_and_deck" above. Bending (part_checks): fall 4 g margin 1.03 (allowable UNVERIFIED until a coupon).

**Open decisions.** O19 (cap 4 mm, default), O33 (cap rib 10, +1.2 g).

---

## P08_shell

**Frame and datum.** Origin at the rim centre, z = 0 on the rim plane (bed face), +X forward (face), +Y left; P01
plate top at z 6 (`shell.bottom_below_pelvis_floor`), plate underside at z 2. Yaw axes at y +-60. Datums not marked
(A2). Model bbox x -64.95 .. 64.69 (face flat in front, switch recess behind), y +-82.02, z 0 .. 120.

**Drawn dimensions and their source.**
| Drawn (view) | Value | Config key / expression | Status |
|---|---|---|---|
| overall Z (front) | 120.0 | `shell.height` | traced |
| 4x Ø4.20 THRU (bottom view) | 4.20 | generator uses `shell.tab_insert_hole`; the drawing label says `print.insert_hole_m3` (same value, other key) | traced to two keys (duplicate source) |
| not drawn: overall X 129.6, Y 164.0 | | `shell.depth_x` (minus face flat / switch recess), `shell.width_y` | tool could not place them (A5) |
| not drawn: walls 1.7 / 1.9 / 2.0 / 2.1 (section A, curved) | | `shell.wall` 1.6 / `shell.wall_lower_band` 2.0 (normal to the skin, slope factors) | notes only |

Section A was planned at x 0 and moved to x 30 by the tool (SolidCraft could not hatch the cut); section B (XY at
z_widest 40) not drawn (open fill loop): A4.

**Literals in the generator that set drawn geometry** (`track-a-cad/solidcraft/gen/gen_shell.py`):
- lines 130-131: tab inner end `b0 - 1.5 mm` (tab stops 1.5 mm inside the rim line).
- line 81: switch recess centre `zh1 + 4 mm + ...` (4 mm above the hatch top).
- line 109 / 122: switch recess corner radius `6 mm`.
- line 118: inner face flat ellipse `+ 3 mm` over the outer face flat.
- lines 26-29, 63, 67: loft fractions 0.25 / 0.5 / 0.75 / 0.9 (shape constants, no config key).
- line 73: slope factors are numbers frozen into the recipe from config at generation time (rerun the generator after
  any shell config change).
- construction-only literals (cut lengths, sketch offsets: lines 106, 111, 139, 143, 147-151) do not reach a drawn size.
- checks, lines 168-171: deck plate `3 mm` and envelope `18 mm` (15 mm parts assumed, UNVERIFIED).
- config keys not read: `shell.rim_plate_underside` (2.0, a second copy of `bottom_below_pelvis_floor` -
  `pelvis.thickness`; listed in the recipe params, unused), `shell.port_side_y_sign` (the port side is fixed by the
  sketch plane at line 148; probe: opening on +Y, material on -Y at x 0, z 61), `shell.bottom_r` / `top_r` (legacy,
  config `_doc`).

**Interfaces.**
| Interface | Geometry (model) | Keys | Notes |
|---|---|---|---|
| Rim around P01 | superellipse n 10 around the pelvis outline + 2.3 | `shell.rim_offset`, `plan_n_rim`, `pelvis.*` | check "pelvis plate inside the rim" PASS 0.0 mm3 |
| Shell tabs (4) onto the P01 bosses | 12 x 6 tabs, z 14 .. 20, Ø4.2 THRU at (+-48, +-66) | `shell.tab_size`, `tab_insert_hole`, `pelvis.inserts[0]` | insert in the tab and insert in the P01 boss: no screw path, PD-1. No gussets (O33) |
| Yaw servos, pocket walls, caps | keep-out up to the cap top | | check PASS 0.0 mm3 |
| Deck (P07) | plate 84 x 140 at P01 + 46 (z 52) clear; + 15 mm parts: 12.0 mm3 KNOWN (pinned) | `deck.size`, `deck.height_above_pelvis` | deck sized for the Nucleo-144 (stale, PD-4) |
| Display window (visor) | 80 x 58, R 20, centre z 56.4 (z 27.4 .. 85.4), face flat 96 x 70 x 4 deep | `shell.visor`, `visor_r`, `face_facet`, `face_facet_depth`, `face_z_frac` | display SWIFT-LCD-20 (D15) size UNVERIFIED; spec bezel was for the ESP32-S3-LCD-2; face insert with 4x M2.5 not built |
| Camera | Ø14 countersink at z 36.4 inside the visor | `shell.camera_offset_z`, `camera_countersink_d` | check PASS; O16 default (inside the face area); camera bosses not built |
| Rear hatch | 50 wide, z 6 .. 44, R 10 | `shell.hatch_rear`, `hatch_r` | battery 20 high (max 28) sits z 6 .. 26 (34): passes; hatch door not built |
| Power switch | cut 15 x 10 in a recess 26 x 20 x 4, centre z 58, rear | `shell.switch_cut`, `switch_recess` | D18 made the switch an XT30 loop key at the rear hatch: PD-6 |
| Side USB port | 30 x 11 on +Y, centre z 61 (deck + 9) | `shell.port_side`, `port_side_dz_above_deck` | for the Nucleo ST-LINK USB-C (spec P09): stale after D24, PD-4 |
| Ear mounts | none | none | spec P08 "integrated ear servo mounts", D17 DM-S0020: PD-5 |
| DevKit / main board | none (P07) | none | PD-4 |

**Print.** `z_up`: rim on the bed, tree supports inside only (`print.parts.P08_shell`). PLA, 2 walls, 15 %. Slicer
123.2 g / 168 min without supports, 257.1 g / 345 min with supports (`slice_results.json`). Print analysis: overhang
11540 mm2, flat ceiling 2585 mm2, largest bridge 36.2 mm at z 118.4 (inner crown cap), ceilings at z 14 (tab
undersides). Wall p5 1.44 mm vs nominal 1.6 (thinnest 1 % median at (42.1, 18.3, 72.2), probably the face-flat edge, not checked); ray minimum
is an artefact (README). O33 proposes ASA or PETG instead of PLA.

**Mass.** Slicer 123.2 g = `mass_items_g` "P08 pebble shell" 123.2; spec v1.3 item "shell" 150 (-26.8 g). A change to
ASA/PETG (O33) changes this number; not sliced.

**UNVERIFIED.** Yaw keep-out (servo numbers), deck part height 15 mm, display and camera module sizes, DevKitC-3
outline and USB position, ear servo size.

**Open decisions.** O17 (width 164), O20 (fastening, PD-1), O25 (crown 373.5 vs 370; shell height 120 -> 116 is
option b), O16 (camera), O33 (tab gussets, ASA/PETG, TPU crown pad), O28 (placeholder sizes), O36/O37 (S31 board).

---

## Stale references after D24 (Nucleo/shield -> ESP32-S31-DevKitC-3 on perfboard)

D24 (DECISIONS) says perfboard, no shield PCB; the job brief speaks of a 2-layer main board. No decision for a
2-layer main board is recorded in `docs/DECISIONS.md`: question for the engineer.

| Where | What | Why stale |
|---|---|---|
| config `deck.size` [84, 140] | P07 plate | sized for the Nucleo-144 133.3 x 70 (spec P07 row) |
| config `deck.height_above_pelvis` 46 | deck height, also drives `zport` in gen_shell.py line 83 and the P08 deck checks lines 168-171 | Nucleo + shield stack (spec s3 "Internal Weight Stacking") |
| config `pelvis.inserts[4..7]` (+-28, +-30) | deck standoffs in P01 | spec P01 row "4 deck standoffs" for the Nucleo deck |
| config `shell.port_side`, `port_side_dz_above_deck`; gen_shell.py lines 83, 148-151 | side port | "side port for Nucleo ST-LINK USB-C" (spec P09) |
| gen_shell.py line 170 check text, `known` | "deck parts height UNVERIFIED (15 mm assumed)" | envelope from the Nucleo/shield stack |
| config `shell.visor`, `face_facet` | display window | spec P08 bezel for the ESP32-S3-LCD-2; D13/D15 changed the display |
| config `mass_items_g` "NUCLEO-N657X0-Q" 55, "Adapter shield + IMU/INA226 breakouts" 42, "Face display + MCU (ESP32-S31-Zero ...)" 30 | torso mass | D24: DevKitC-3, no Nucleo, no shield (outside this group, affects torso mass) |
| `tools/cad/assembly_view.py` lines 53-55, 256-259 | Nucleo, shield, ESP32-S3-LCD-2 placeholders | O28 (outside this group) |
| spec rows P07, P08, P09 and s3 stacking text | Nucleo, shield, ESP32-S3-LCD-2, ST-LINK port | spec stays v1.3 until the bump |
| config `shell.switch_cut`, `switch_recess` | rocker switch opening | D18 loop key (PD-6) |

Also stale, outside this group: `tools/cad/sc_drawings.py` line 416-417 writes "open decision O18 (D10 chamfer
stopped)" on the P04/P05 sheets; D28 closed O18.

---

## Drawing defects
A = blocks the review / a reader cannot get the interface from the drawing; B = misleading or incomplete; C = cosmetic.

| Id | Class | Drawing, view | Defect |
|---|---|---|---|
| A1 | A | all three, all views | No location dimensions for any interface: pockets, M2 grid, cap bosses, shell and deck bosses, rails, ribs, slots, cable pass (P01); screw pitch, window, ribs (P01c); tabs, visor, face flat, hatch, switch, port, camera (P08). drawing.check coverage: P01 10 covered / 42 not, P01c 3 / 4, P08 2 / 16 and 0 / 18 |
| A2 | A | all three | No datum or origin marked (plate underside + yaw axes for P01, yaw axis for P01c, rim plane + centre for P08); notes state "part frame" only |
| A3 | A | P08 sheet 1, front / right / top / bottom views | Loft isoparametric curves drawn as dense line fields; visor, hatch, port and tabs are hard to read at 1:2 |
| A4 | A | P08 sheet 2 | Section B (XY at z 40) missing (hatch failure); section A moved from x 0 to x 30, so the centreline wall, crown and lower band are not cut; curved walls only in the note |
| A5 | A | P08 front / top; P01c front | Overall X (129.6) and Y (164.0) of P08 and overall X (67.6) of P01c not dimensioned (tool refused: part bulges past flat faces) |
| B1 | B | P08 sheet 1, upper middle view | Extra bottom view (added for the tab hole callout) has no label and sits above the right view, where third angle puts a projection of that view |
| B2 | B | all three | View names follow the tool: "front" looks along +Y (robot right side), "right" is the robot's front; no view labels say so |
| B3 | B | all sections | Sections labelled "VIEW A / VIEW B" instead of "SECTION A-A"; cutting-plane line not visible at the 110 dpi preview of P01 top view (check in the PDF) |
| B4 | B | P01c sheet | No L/R note (print one mirrored in Y for the right pocket) and no quantity 2 |
| B5 | B | P01 top view | One callout "12x Ø4.20 DEPTH 8.0" for three interfaces (4 shell, 4 deck, 4 cap inserts); its leader crosses the "8.0" text; one leader per group touches one hole only |
| B6 | B | P01 section B (rotated) | Lower "3.00" wall dimension text overprinted by its extension line |
| B7 | B | P01 section A; P08 section A | Boss wall 2.4 (P01) and shell walls 1.7-2.1 (P08) not dimensioned, notes only |
| B8 | B | all three | No interface notes (P08 tab on P01 boss, P01c on the boss columns, servo seat gap 0.2) and no reference to the mating part |
| B9 | B | P08 notes | Hole label traces Ø4.2 to `print.insert_hole_m3`; generator uses `shell.tab_insert_hole` |
| B10 | B | P08 notes | No UNVERIFIED line (deck envelope 15 mm, display, camera) and no mention of the KNOWN deck check |
| C1 | C | P01c title block | Identification number text runs past the cell border |
| C2 | C | P08 title block | Mass "123.2 g sliced" overflows its cell; sheet 2 has empty "Document type" and "General tolerances" |
| C3 | C | all notes | Process profile named "0.20mm Standard @BBL X1C" while the printer is the P1S |
| C4 | C | P01c section A | "3.00" dimension placed far left of the section, detached from it |
| C5 | C | P01 notes | UNVERIFIED line lists "connector window", which P01 does not have (it is on P01c) |

---

## Proposed open decisions (for `docs/DECISIONS.md`; the engineer decides, ids to be assigned)

| Id | Question | Options and cost | Default |
|---|---|---|---|
| PD-1 | Shell fastening (O20): P01 has blind M3 insert holes at the 4 shell positions (+-48, +-66) with 4 mm plate solid below (probe), and the P08 tabs also take M3 inserts there; no screw can pass | a) P01 shell positions become `print.m3_clear` through holes (screw from below, insert in the P08 tab, as O20 says); needs a config split of `pelvis.inserts` into shell and deck lists, about 0 g; screw head under the plate at 48.37 from the yaw axis must clear P02 (not designed). b) keep P01 inserts, tabs get `m3_clear`, screw from above: not reachable with the shell on. c) another fastening | a |
| PD-2 | Strap slots (z -1 .. 5) cut under all 4 deck insert bosses: boss r 4.5 at 3.00 from the slot = 1.50 mm overlap; probe: no plate under the boss edge at (+-28, +-26), boss bridges from z 5 (print analysis bridge 1.5 mm at z 5.0); about 0.9 mm between slot edge (y 27) and insert hole edge (y 27.9) at the boss foot | a) move the deck inserts out by >= 1.5 in y when P07 is redone (PD-4), 0 g; b) move the slots in x clear of the bosses; c) accept | a, with PD-4 |
| PD-3 | Yaw spline engagement: spline boss height `body[2]` - `main_body_height` = 3.00 vs `pelvis.thickness` 4.0, so the spline ends 1.00 mm inside the Ø13 horn hole, and the Ø19.95 horn cannot enter that hole | a) counterbore from below around the horn (new key, depth >= 1 mm); b) thinner plate locally; c) accept if the horn hub reaches in (measure servo #1) | measure servo #1, then a |
| PD-4 | Board mounting after D24: no key or feature for the DevKitC-3 / perfboard (or a 2-layer main board, not recorded); deck 84 x 140 at 46, standoffs (+-28, +-30) and side port z 61 come from the Nucleo stack | a) new config keys for board outline, holes, USB position, then P07 + side port + deck checks; b) keep the Nucleo geometry as the fall-back layout | a, after the DevKitC-3 drawing is in `references/` |
| PD-5 | Ear mounts missing in P08 (spec "integrated ear servo mounts", D17 DM-S0020) | a) mounts in the shell sides (config keys: position, pocket from the measured servo); b) bolt-on ear pods on the crown; both after the servo is measured | a |
| PD-6 | Switch cut 15 x 10 + recess 26 x 20 x 4 above the hatch, while D18 made the power switch an XT30 loop key at the rear hatch | a) drop the cut, loop key in the hatch door; b) resize to an XT30 panel opening (size UNVERIFIED) | b, with the hatch door design |

---

## Where a reviewer should look first
1. PD-1: shell fastening. Open `P01_pelvis_base.pdf` callout "12x Ø4.20 DEPTH 8.0" and `P08_shell.pdf` "4x Ø4.20 THRU":
   both ends of the same screw are insert holes.
2. A1/A2: the drawings carry overall sizes and hole diameters only; interface positions are in this sheet (from
   `inspect.hole_stacks`), not on the drawings.
3. PD-3 (spline engagement) and every servo-derived number: UNVERIFIED until servo #1.
4. PD-4 / stale table: deck, side port and display window still follow the Nucleo / ESP32-S3-LCD-2 layout.
