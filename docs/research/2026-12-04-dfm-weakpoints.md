# DFM weak points, strength and reinforcements, 2026-12-04 (P01, P01c, P04, P05, P06, P08, P11a/b)

Read-only review of the D8/D9 geometry (`track-a-cad/out/*.stl`, `docs/drawings/`, `print_analysis.json`) and of the
open knee decision O18. Nothing in the repo was changed except this file. Variants were built from copies of the
generated SolidCraft scripts in the scratchpad (solidcraft-cli, no repo writes), sliced with the Bambu Studio CLI
(P1S 0.4, 0.20 mm, ASA 3 walls 15 % gyroid, the `slice_mass.py` profiles) and checked with ray sections.
Every number below comes from a script run in this round (list at the end).

**Material allowables are estimates, no TDS read** (same as the DFM round 2026-12-03): ASA E 1.8 GPa, in-layer
30 MPa, across-layer tension 12 MPa, in-layer shear 15 MPa, interlayer shear 10 MPa (estimate, new in this round);
PLA E 2.5 GPa, in-layer 40, across 15 (estimate, brittle). Margin = allowable / applied. Flag below 2 in-layer and
below 3 across layers (the lead's rule). Check against the Bambu TDS or coupon C7 (below) before trusting margins.

## Loads used

| Load | Value | Source |
|---|---|---|
| Servo stall torque | 2.94 N m | config `servo_sts3215.stall_torque_nm` |
| Stand test peak (knee) | 0.36 N m (hip pitch 0.05, ankle 0.06) | `track-b-sim/stand_test.py` RESULT: PASS |
| Hip roll static | 0.93 N m | spec section 2 table (hip roll row) |
| Robot mass, CoM height | 1.58 kg, 220.1 mm | MJCF keyframe 0 (`pebble_walker.xml`), stack_check 1580 g |
| Inertia about the CoM | Ixx 0.0185, Iyy 0.0154 kg m2 | MJCF, summed body inertias |
| Crown height | 373.5 mm | `stack_check.py` (O25) |
| Side topple (pivot outer foot edge) | 2.14 J, shell contact 2.14 m/s, m_eff 0.93 kg | computed (`wp_calcs.py`) |
| Forward topple (pivot toe) | 2.40 J, face contact 2.05 m/s, m_eff 1.14 kg | computed |
| Dropped on the crown from 370 mm | 5.79 J, 2.71 m/s | computed |
| Lateral load on a clevis | 47 N along the axis (3 g, DFM assumption) | DFM 2026-12-03 B7 |
| P01c cap / boss | 100 N static, 400 N at 4 g per cap | DFM B9, `part_checks.py` |

## 1. Ranked weak points (all parts)

A = cannot be made or will break; B = works with low margin or high cost; C = cleanup.
Mass deltas: slicer (Bambu Studio CLI, part without supports) where a variant was built, else volume x the
added volume x density as solid (thin features print as perimeters; the `print.mass_model` shell/core
fit under-reads them), marked "solid est."; shell material swap by density ratio.

| # | Rank | Part | Feature | Measured value | Load case | Margin | Proposed parameter fix | Mass delta |
|---|---|---|---|---|---|---|---|---|
| 1 | **A** | P04/P05 | Clevis root strip y 19..21 (the only material between spine side wall y 19 and horn plate y 21: the 3.5 mm bridge + fillet) | section 32 x 3.90 mm (ray section at y 19.5) | stall 2.94 N m through the horn plate = torsion of that strip; max shear 19.6 MPa runs on the X-down layer planes (interlayer) | **0.51** (O18-A 0.11, O18-B 0.35, O18-C 0.51) | new `link.clevis_skirt` = 8: box y yo..py1, x +-xo, z zs1-8..zs1 under the bridge on both sides (plate continues straight down into the spine side wall) -> 2.5 MPa, margin 4.03; with O18-B 2.83 MPa, 3.53 | +0.6 g per link (31.9 vs 31.3 slicer); with O18-B +0.2 g vs today |
| 2 | **A** | P04/P05 | Servo-pocket ceiling, X-down | flat ceiling 38 x 49 mm at print z 28.56; the part below the cheeks (link z -10.65..15.97, 26.6 mm) hangs on one edge only | printability (config says `supports: none`) | n/a | `print.parts.P04/P05.supports` = "tree, painted enforcer on the servo-pocket ceiling only, blocker in the spine"; better with fix 11 (filled spine: no trapped support) | waste +5.1 g, +29 min per link (filled spine); +8.0 g / +45 min of which ~2.9 g trapped in the closed spine if supports "everywhere" on today's hollow spine |
| 3 | **A** (PLA) | P08 | Shell under a fall | 1.6 mm crown flat cap 47 x 37, 2.0 mm lower band | topple 2.1-2.4 J, crown drop 5.8 J | elastic capacity 0.003-0.010 J; spring-only peak 1150-1290 N vs 43-54 N allowable (factor ~0.04, order of magnitude) | `print.parts.P08_shell.material` PLA -> ASA (or PETG HF): ductile, dents instead of cracking; `shell.crown_pad` 1 mm recess + 3 mm TPU pad on the flat cap; fall harness for policy tests | ASA -19 g (density 1.05 vs 1.24), PETG +3 g; TPU pad ~5 g est |
| 4 | B | P06 | Horn tab root, sole-down (sigma_z across layers) | 30 x 4.5 mm, R3 fillets at abs(x) > 8.2 (Kt 1.51 est) | stall 2.94 N m in-plane | **1.82** | `foot.tab_wall` 4.5 -> 5.5 (horn side) + `tab_root_fillet` 3 -> 5 -> 2.59; margin 3.33 needs `tab_half_x` 15 -> 17 too | +0.8 g (solid est.); +2.5 g for both tabs at 17 x 5.5 |
| 5 | B | P04/P05 | Clevis plate out-of-plane root (lateral fall) | 32 x 3.5, arm 18.0 (O18-B 22.0, O18-C 24.0) | 47 N along the axis, Kt 1.5 est | 1.55 (B 1.27, C 1.16) | `link.clevis_root_fillet` 3 -> 5 (Kt ~1.3 est, x1.15); plate 3.5 -> 4.2 gives 1.82 in O18-B | fillet ~+0.1 g; plate 4.2 ~+1.3 g per link (solid est.) |
| 6 | B | P01, P01c, P08 | Heat-set M3 insert pull-out under screw preload | hole 4.2, insert type not in config (assumed M3 x 5.7, knurl 4.6) | M3 tightened 0.5 N m = 833 N preload vs ~659 N pull-out (estimate) | **0.79** (at 0.3 N m: 1.32; service 4 g 200 N: 3.29) | torque spec 0.3 N m for every M3 into an insert (assembly note, no geometry); add `print.insert_m3` = part number + length; coupon C2 pull test | 0 |
| 7 | B | P04/P05 | Cradle wall below the cheeks + feathered tips | wall 38 x 3.44, free 24 mm below the cheeks; tip thinner than 1.2 mm over the last 1.6 mm (z -9.06..-10.65 at x +-12.6) | stall torque on the walls if the servo rocks (contact lever 40) | 1.27 (M2 path 2.51) | new `link.cradle_tip_min` = 1.0: flat cut where the trim arc leaves less than 1.0 mm (z -9.34); servo #1: lower the cheek start to the boss keep-out (z 12) | -0.05 g |
| 8 | B | P04/P05/P06 | MF105ZZ seat hoop (seat axis horizontal in print, hoop across layers at top/bottom) | Ø10.10, ligament to lobe edge 11 mm | press fit 0.05 / 0.10 mm diametral | 1.72 / 0.86 | transition fit (<= 0.02 interference, margin 4.3) + retaining compound; set `print.bearing_seat_d` from coupon C1-H | 0 |
| 9 | B | P01c | Cap bending at 4 g | ribs 5 x 8 + 3 plate | 400 N (point load as part_checks / distributed over the 45.2 servo top) | 1.03 / 1.68 | `pelvis.cap_rib` height 8 -> 10 (check deck clearance, P07 not built) -> 1.44 / 2.35 | +1.2 g per cap (solid est.) |
| 10 | B | P08 | Shell tabs (4x, at the P01 inserts) | 12 x 18.3 flat ceilings at z 14 (194.5 mm2 each) need support; tab-wall junction on a 2.0 mm wall | lifted by the shell, 2 g: 7.8 N per tab, arm 12.3 | 2.10 across layers | `shell.tab_gusset` = 45 deg rib 1.6 mm under each tab (support-free, moment spread over the wall) | +0.6 g total (solid est.) |
| 11 | C | P04/P05 | Closed spine hollow: 33 mm internal bridge (print z 29.5), 2.5 mm walls = not a multiple of the 0.42/0.45 lines (2.64 for 3 loops) | 33 x 39.7 ceiling | printability, trapped supports | n/a | new `link.spine_hollow` = false (15 % gyroid core + 11 x 7 wire tunnel), or keep the box and set inner wall line width 0.42 (6 x 0.42 = 2.52) | -0.8 g (30.5 vs 31.3 slicer); twist at stall 0.24 deg vs 0.11 deg |
| 12 | C | P01 | Cap boss column in tension across layers | Ø9 / Ø4.2, 49.8 mm2, free 20 mm above the 12 mm yaw wall | 4 g 200 N | 2.99 (1 g: 11.9) | keep; if coupon C2 fails, boss 9 -> 10 | +0.5 g per boss (solid est.) |
| 13 | C | P01, P04/P05 | First layer / warping, ASA | P01 17,323 mm2 over 120 x 155; P04/P05 3,253 mm2 over 121.7 x 49 with 3.5 mm clevis edges on the bed | warping (P1S enclosed, no chamber heater) | n/a | brim 5 mm on P01 and on the clevis end of P04/P05, bed 100 deg C, 10 min chamber warm-up; PETG HF for P01 if corners lift | brim waste ~1-2 g |
| 14 | C | P08 | 1.6 mm wall with 2 loops (needs 1.74 = 0.42 + 0.45 x 2 x 2) | 46.1 x 1.6 flat face wall | gap fill in every wall | n/a | process: wall line width 0.40 (4 x 0.40 = 1.60) for P08 | 0 |
| 15 | C | P04/P05 | Clevis lobe bottom arc printed X-down: > 45 deg overhang for the first 4.7 mm above the bed (10.4 mm2 x 2) | lobe R 16 | cosmetic curl | n/a | `link.lobe_print_flat`: 45 deg tangent flat on the bed side of the lobe | ~0 |

Not weak (margins OK, computed this round): clevis plate in-plane root at stall 4.9 MPa (6.1, in-layer); spine box
bending at stall 0.95 MPa (31.7); spine torsion 0.56 MPa / 0.11 deg (26.7, `part_checks`); horn M3 bearing 10.0 MPa
link (3.0) / 7.8 MPa foot (3.9); cheek M2 bearing 12 MPa (2.5); foot tab lateral force to reach the allowable 68 N
per tab; insert service load (3.3). P11a/P11b: bench loads are small and the operator is present; the yaw servo
hangs on 4 M2 in tension as on P01 before the cap (accepted for one leg, C).

### Horn screw preload (assembly note, P04/P05/P06)
Bolt force at stall 105 N. Friction alone carries the stall torque only if each M3 holds about 290 N: under a
5.5 mm head that is 20 MPa on the plastic (creeps), friction torque 2.47 N m < 2.94. With a Ø7 washer: 588 N at
20 MPa, 4.94 N m, tightening torque 0.35 N m. Use Ø7 washers on the horn screws; the bearing check (margin 3.0)
covers the case where the screws bear. The ligament between a horn bolt hole and the Ø7 relief is 1.80 mm (not loaded
in the torque direction; do not enlarge the relief).

## 2. Per part

### P04 thigh / P05 shin (same template)
Verdict: **not ready to print as configured** (findings 1, 2). Everything else is B/C.
- Strip torsion (finding 1) is a load-path gap, not a thickness problem: the spine side wall ends at y 19, the horn
  plate starts at y 21, and the plane y 20 cuts only the bridge (ray section: one segment z 73.53..77.43 at every x).
  All of the horn torque crosses that 32 x 3.9 mm section as torsion; on X-down layers the largest shear runs on the
  layer planes. The DFM round checked only the in-plane plate root (fine, 6.1). This also explains why the bridge
  chamfer of O18-A is dangerous: it cuts the same strip down to 23.6 x 2.1 mm.
- Skirt sizes (slicer mass / interlayer margin at stall): 4 mm 31.6 g / 1.92; 6 mm 31.8 g / 2.90; 8 mm 31.9 g / 4.03.
  The skirt stays inside the spine's xz footprint below the bridge, so it cannot meet the thigh cradle before the bridge
  does (knee sweep: O18-B + skirt 8 clear to 112.5 deg, so the skirt costs no knee range).
- Pocket ceiling (finding 2): the slicer confirms the need (tree supports everywhere: 31.3 -> 39.3 g, 64 -> 109 min;
  normal 45.4 g / 90 min). With a filled spine the support is pocket-only: 30.5 -> 35.6 g, 63 -> 92 min. The back
  cradle wall's inner face is the servo seat: use tree supports with 0.2 mm top Z distance and file the contact marks,
  or print coupon C8 first.
- Walls vs lines: spine 2.5 (3 loops need 2.64), plate 3.5 (8 x 0.42 = 3.36 + gap fill), cradle 3.44. With all wall
  line widths at 0.42 the spine becomes 6 clean lines; or follow fix 11.
- Thin walls: p5 2.5 mm (spine walls). The min 0.0 is the feathered cradle tip (finding 7), real, at x +-12.6, z -10.65.

### P06 foot
Verdict: **printable** with the configured pad-pocket support (30.8 g, 35.0 g with supports, 83 / 97 min).
- Horn tab root across layers (finding 4), margin 1.82. The horn torque is constant along the tab between the bolts
  and the root, so every layer interface below the lowest bolt (z 14..21) sees the full 4.4 MPa nominal; a root flare
  only removes the Kt part. Thickness and width are the levers.
- Pad pocket ceiling 59 x 85 mm at print z 2.0: supported (build plate only), +4.2 g, +14 min. Option to drop the
  support: `foot.pad_pocket_depth` 2 -> 0 and glue the pad on the flat sole (stands 2 mm taller: MJCF/stack change).
- Thinnest p5 4.5 mm (tabs), min 1.81 at the pocket edge (ray artefact class). First layer 824 mm2 only (pocket):
  low warping risk, but use a 3 mm brim because the contact is a thin ring around the pocket.
- Seat and bolts: see findings 8 and the horn preload note.

### P01 pelvis base
Verdict: **printable**; B/C items only.
- p5 2.41 mm = the insert boss walls (Ø9 around Ø4.2: 2.4 mm, all perimeters at 4 walls: good for inserts).
  The "thinnest 1 %" position [-24.5, 0, 9.4] in the README is in air (ray probe: material only z 0..4 there): the
  median of scattered samples, a tool artefact (see section 5).
- Across layers: cap boss columns 4.0 MPa at 4 g (2.99), yaw walls only locate the servo since the cap (DFM B9).
- Warping: finding 13; insert torque: finding 6.

### P01c yaw servo cap
Verdict: **printable**; strength B (finding 9). The `part_checks` point-load model is conservative by 1.6x; the
cap sits on the servo top face. O19 (4 mm thick) gives (12/11)^2 = 1.19x; ribs 8 -> 10 give 1.40x for less mass.

### P08 shell
Verdict: **printable at high support cost; will crack in PLA on the first hard fall** (finding 3).
- Supports: 123.2 g part, 257.1 g with the configured tree supports inside, 168 -> 345 min. The crown flat cap
  (36 x 46 ceiling at print z 118.4) and the upper dome need them. Not changed in this round; a split crown cap
  or an organic-tree profile is worth a slicer comparison (UNVERIFIED).
- Tall thin wall 46.1 x 1.6 at the face facet (aspect 28.8): flat, prints fine, but the visor frame is the face's
  impact edge in a forward fall (contact on the face at z_widest): protect the screen with the bumper.
- Load case defined here: topple sideways / forward from standing (2.1 / 2.4 J) and drop on the crown from
  370 mm (5.8 J); the shell spring alone cannot store that (0.003-0.010 J to the allowable), so the shell must yield
  plastically (ASA/PETG) or a soft part (TPU) must take the energy.

### P11a clamp / P11b leg mount
Verdict: **printable**, C only. P11b socket ceiling 20.4 mm bridges fine. Bench loads (one leg, hip stall reacted
through the yaw servo's 4 M2 in tension: about 71 N per screw at stall, servo case thread UNVERIFIED).

## 3. O18 knee options, structural check

Variants built from copies of the generated scripts (A = wip branch 14 x 5 chamfer; B = gap 6 + chamfer 5 x 5;
C = gap 8), sliced, ray-sectioned at y 19.5, knee contact swept in 0.5 deg steps (thigh surface samples inside the
shin; the sweep finds first contact at 96.5 deg for today's part vs 95.8 deg from `joint.find_limits`, so +-1 deg).

| Option | Knee contact (lead / this sweep) | Strip section at y 19.5 | Strip shear at stall | Interlayer margin | Lateral plate margin | Spine-corner wall | Slicer mass |
|---|---|---|---|---|---|---|---|
| today | 95.8 / 96.5 | 32 x 3.90 | 19.6 MPa | 0.51 | 1.55 | 2.5 | 31.3 g |
| A chamfer 14 x 5 | 110.1 / not swept | 23.6 x 2.11 | 88.7 MPa | **0.11** | 1.55 | ~1.9 (lead) | 30.6 g |
| B gap 6 + chamfer 5 x 5 | 112.0 / not swept | 29.0 x 3.38 | 28.7 MPa | 0.35 | 1.27 | 2.5 | 30.8 g |
| C gap 8 | 112.0 / not swept | 32 x 3.90 | 19.6 MPa | 0.51 | 1.16 | 2.5 | not sliced |
| A + skirt 6 | not swept | 32 x 7.56 | 5.7 MPa | 1.75 | 1.55 | | 31.3 g |
| C + skirt 6 | not swept | 32 x 9.90 | 3.5 MPa | 2.90 | 1.16 | | 31.2 g |
| B + skirt 6 | not swept | 32 x 9.07 | 4.1 MPa | 2.47 | 1.27 | | 31.4 g |
| **B + skirt 8** | clear to 112.5, contact at 113.0 | 32 x 11.07 | **2.8 MPa** | **3.53** | 1.27 (1.82 with 4.2 plates) | 2.5 | **31.5 g** |
| B + skirt 8 + tip cut + filled spine | clear to 112.5, contact at 113.0 | 32 x 11.07 | 2.8 MPa | 3.53 | 1.27 | n/a | 30.5 g (35.6 g with pocket supports) |

**Recommendation: O18-B plus `link.clevis_skirt` = 8.** No option is structurally acceptable alone: all three
leave the horn-torque strip at margin <= 0.51, and A cuts it to 0.11 (and keeps only 0.1 deg of knee margin). B with an
8 mm skirt reaches margin 3.53 at stall, 2 deg of knee margin, and costs +0.2 g per link against today (+0.7 g
against B alone). C has the same strip as today and the longest plate lever (lateral margin 1.16). If the filled
spine (fix 11) and the tip cut (fix 7) are taken in the same step, the link is 30.5 g, 0.8 g lighter than today.

## 4. Coupons to print first (ASA, about 1.5 h)
- C1 / C1-H bearing ladder (DFM 2026-12-03), now with the target "transition fit, <= 0.02 interference".
- C2 insert ladder + **pull test** (hang a known weight or use a luggage scale on an M3 eye bolt) and a torque test at
  0.3 / 0.5 N m: sets the insert torque spec (finding 6).
- C5 bridge strip: 33 mm (spine) and 59 mm (pad pocket) in ASA.
- **C7 interlayer coupon (new)**: two 32 x 10 x 3.5 mm bars printed X-down (layers across the bar) and in-plane,
  three-point bend to failure; gives the real across-layer / interlayer allowables for every margin above.
- **C8 pocket-ceiling coupon (new)**: the link cradle only (z -14 .. 40, spine cut off), X-down with tree supports,
  check the servo seat face after support removal and the feathered tips; 6-8 g.

## 5. Drawings (docs/drawings): good enough for an overview review, not for signing off the weak points
Looked at: P04 sheets 1-2, P06, P08 sheets 1-2, P01 (PDF pages rendered with pdftoppm/sips), the P04 thickness and
overhang PNGs.

Good: A3 title block with material, orientation, supports, sliced mass and UNVERIFIED notes; hole callouts with the
config source (Ø10.10 seat, 4x Ø3.40 on BC 14.00, Ø7 relief, M2 grid); P04 sections A-C with wall dimensions; the
PNG maps show the feathered tips (red) and the pocket ceiling (black) clearly.

Missing or misleading:
1. The kinematic dimension axis-to-axis 95.00 and the overall length are not on P04/P05/P06 ("not_drawn" in
   `drawing_check.json`); P08 has no width/depth. The engineer cannot check the key sizes.
2. No tolerances on functional features: the bearing seat shows Ø10.10 under the general +-0.2 mm (needs a fit
   from coupon C1-H); no position tolerance for the horn bolt circle and the M2 grid relative to the axis; clevis inner
   42.0 and cheek spacing 32.4 not dimensioned.
3. No section through the clevis root strip (add an XZ section at y 20 and a 4:1 detail of the bridge / plate /
   spine-wall corner) and none through the cradle tips and pocket (XZ at y 0). These are findings 1, 2 and 7.
4. Print orientation only as a note: add a build-direction arrow per view and mark the support regions
   (pocket ceiling, pad pocket, P08 interior) and the bridge spans.
5. The insert callout (Ø4.20 DEPTH 8) does not name the insert, its length or press depth.
6. P08: surface iso-lines of the loft clutter every view; the sheet-2 section could not be hatched (cut moved
   +30 mm) and the walls are listed as text. Hide tangent/seam edges and add sections at z_widest and through a tab.
7. `drawing.check` "0 findings" while coverage shows 14 of 22 (P04 sheet 1) and 18 of 18 (P08 sheet 2) items not
   covered: report coverage in the README table so "0 findings" is not read as "complete".
8. `print_analysis.py` "thinnest 1 % median position" is the median of scattered points: for P01 it lands in air.
   Use the centroid of the largest cluster.

## 6. What I ran (scratch: /private/tmp/claude-501/s/979149637702/scratchpad/wp/)
- `tools/cad/part_checks.py` (spine torsion margin 26.7, cap 1.03 at 4 g), `tools/calc/stack_check.py` (crown 373.5,
  mass 1580 g), `track-b-sim/stand_test.py` (PASS, knee peak 0.36 N m).
- MJCF CoM and inertia (MuJoCo, keyframe 0).
- `rays.py`, `sec.py`, `p01.py`: numpy ray sections of the STLs (trimesh has no rtree here).
- `build_var.py`: link variants from copies of `out/sc_scripts/P05_shin.json` and the wip branch script
  (skirts 4/6/8, O18 A/B/C, tip cut, filled spine), solidcraft-cli run + eval, all single closed bodies.
- `slice_sup.py`, `slice_any.py`: Bambu Studio CLI slices (no support / normal everywhere / tree everywhere).
- `strip.py`, `wp_calcs.py`: strip torsion and all hand calculations in this report (`wp_calcs.out`).
- `knee.py`: knee contact sweep (validated against 95.8 deg).
- Drawings: `pdftoppm` / `sips` page renders.

UNVERIFIED: all material allowables (estimates; coupon C7), Kt values (1.3-1.51, estimates), the 47 N lateral and 4 g
fall factors (DFM assumptions), insert type and pull-out (659 N estimate), shell impact model (spring-only, no floor
compliance; order of magnitude), knee angles of the skirt variants (sampling sweep, +-1 deg, not
`joint.find_limits`), servo-dependent geometry (servo #1), P08 support alternatives, mass deltas marked "solid est.".
No FEA.
