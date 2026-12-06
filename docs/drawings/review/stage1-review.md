# CAD stage 1 review (drawings), 2026-12-05

Two independent reviewers (Opus, read-only, scratch rebuilds) checked the builders' sheets `leg-drawing-sheet.md` and
`pelvis-drawing-sheet.md`. Builder branches were based on b5d68c9 and merged into `cad/integration` (from f2837be); the
sheets still carry pre-D29/D30 wording (pelvis sheet lines ~85, ~188, ~194: D29 2-layer main board exists, D30 closed O36).
STL rebuilt by both reviewers are byte-identical to the committed ones. All servo sizes stay UNVERIFIED (no servo drawing).

## Leg group (P04, P05, P06)
Verdict: geometry fine, drawings not ready.
- A1 P04/P05 "Supports: none" is wrong: the -X cradle wall below the cheeks (38 x ~26.6 mm) prints attached on one edge at print z 28.56
  (ceiling 1724.8 mm2, span 38 mm; sc_build warns "CradleWallBack ... 2 separate pieces"). Slicer result 31.5 g / 65 min is without supports. Decision R1.
- A2 no datums, no joint dimensions 95 (axis to axis), 26 (ankle height), 45 (axis to heel), 42 (clevis), 32.4 (cheek gap); overall Z not drawn
  (tool refuses: "dimension what bounds it there"). Fix in `sc_drawings.py`.
- B1 (G1) `_link.json` fillet pick `[0, +-21, 72.9104]` vs bridge top 73.028: `legs_thigh=85` makes the build FAIL; `link_clevis_bridge_gap=3` silently drops the fillet.
- B2 drawings say "MF105ZZ" (`sc_drawings.py:77`, config `print._bearing_seat_d`) while O3 is open; seat has no fit (default +-0.2 vs DFM <= 0.02 interference).
- B3 `sc_drawings.py:417` prints "open decision O18 (D10 chamfer stopped)": D28 closed O18.
- B4 connector window z 19..35 vs sockets measured from a photo at link z ~11..16 (UNVERIFIED): check on servo #1 (R5).
- B5 horn screw length stated nowhere (stack 8.0 mm links / 9.0 mm foot). B6 D4-D10 drawing defects. B8 profile 3 walls / 15 % vs spec 4 / 35 % (L5).
- Generator: G2 literal `2 mm` pad pocket; G3 literal `sweep + 1 mm` (also in the link keep-out check); G4 literal corner-fillet picks;
  G5 `HornRecess` removes nothing (79311.75 mm3 with and without) so `foot.horn_recess_gap` is dead. Dead keys: `foot.pad_thickness`,
  `servo_sts3215.mount_grid_bottom`, `print.wire_channel` (no reader; free space above servo end 3.20 vs 10). Check named "+-45 deg sweep clear" tests 360 deg.
- Not defects: D12 (6.00 is one solid wall), D14 (X1C process profile also lists the P1S), D11 only legibility.
- Decisions: R1 supports (a tree supports on pocket ceiling [default], b rib, c print Y-down), R2 profile 3w15 vs 4w35 (+18.2 g per leg), R3 bearing label,
  R4 horn screws, R5 connector window, R6 general tolerance key, R7 rebase (done by integration). L1-L6 of the builder sheet stand.

## Pelvis group (P01, P01c, P08)
Verdict: drawings are print-review sheets without positions; three geometry problems need the engineer first.
- A PD-1 no screw path at the 4 shell joints: P01 (48, 66) is a blind M3 insert hole over 4 mm plate, P08 tab hole is Ø4.2 through; O20 says screws from below through P01.
  Default (a): P01 shell holes become `print.m3_clear` through holes, inserts pressed into the tab underside; split `pelvis.inserts` into shell and deck lists.
- A PD-3 yaw horn cannot reach the spline: boss 3.00 mm vs plate 4.0, spline tip 1.00 mm above the plate underside; Ø13 hole (DFM B10) vs spec Ø22, no D-entry;
  `stack_check` horn plane disagrees with the CAD. Options: (a) Ø20.35 counterbore (1.81 mm web to M2 holes), (b) back to Ø22 (0.99 mm web), (c) local thinning. Default: measure servo #1, then (a).
- B P08 tab ends `b0 - 1.5` (`gen_shell.py:130-131`): 0.3-0.4 mm slit at x 42.1..44 and a tab corner poking ~0.7 mm through the skin at x 53.9, z 19.9 (all 4 tabs).
- B loft wall 1.34-1.48 mm at z ~72 (superellipse corners) and z ~110: inner skin drifts between sections z3 = 56.4 and z4 = 80; fix with more sections or `solid.shell`.
- B PD-2 strap slot under deck bosses: 1.50 mm overlap, 0.9 mm web; move deck inserts to |y| >= 31.5 with the D29 deck redesign.
- B cap seat gap 0.2 mm above the servo top: the 4 M2 screws carry the leg load until it closes (DFM B9).
- B stale after D24/D29: `deck.size [84,140]` at 46 mm, `pelvis.inserts[4..7]` (+-28, +-30), `port_side*`, `switch_cut/switch_recess` (15 x 10 cut vs XT60-F face 15.50 x 8.10, `references/xt60-amass-spec.pdf` p1),
  `visor/face_facet` (ESP32-S3-LCD-2), mass items (O46). Mark as Nucleo fall-back until the DevKitC-3 drawing and main-board outline exist (both UNVERIFIED).
- Antenna keep-out >= 15 mm (`references/esp32-s31-hardware-design-guidelines.pdf` p31); module 22.0 x 30.0 x 3.5 mm (WROOM-3 datasheet v0.7 p3).
- Generator: `port_side_y_sign` never read, `shell.rim_plate_underside` never used, `bottom_r/top_r` unused; `cbx0/cbx1` +-1 literal copied into 3 recipes; tab insert dir;
  `xsw` uses half-depth at z_widest (C); P01c doc text says cap underside at pocket wall top (walls end at z 16, cap seats at z 36.2).
- B9 root cause: `sc_drawings.py:76` names a hole by matching its diameter against `HOLE_KEYS` instead of the recipe key.
- Drawing: positions from `inspect.hole_stacks` with one callout per interface; datums; L/R + qty 2 on P01c; "SECTION A-A" + cutting-plane lines; UNVERIFIED line on P08; title-block overflow; stale O18 text.
- Decisions: PD-1 (a), PD-3 (measure, then a), tab trim to skin, PD-2 move inserts, PD-4 board mounting (wait for DevKitC-3 drawing), PD-6 XT60 opening >= 15.9 x 8.5 in the hatch door, cap seat gap, loft sections, PD-5 ears.
