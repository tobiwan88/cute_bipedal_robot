# Leg group drawing sheet: P04 thigh, P05 shin, P06 foot, leg assembly

Stage 1 (technical drawings) review sheet for the leg group. Drawings: `docs/drawings/P04_thigh.pdf` (+ `_sheet2`),
`docs/drawings/P05_shin.pdf` (+ `_sheet2`), `docs/drawings/P06_foot.pdf`. Geometry source: `track-a-cad/solidcraft/_link.json`
(P04/P05 template), `P06_foot.json`, `assemblies/leg.json`; numbers: `config/pebble_walker_v13.json`.
This sheet changes no geometry; geometry questions are listed as open decisions (section 6) for the engineer.

## 0. Evidence (commands run for this sheet, config revision at commit b5d68c9)

| # | Command | Result |
|---|---|---|
| E1 | `python3 -I tools/cad/sc_build.py P04 P05 P06` | `verdicts: PASS 15, KNOWN 0, FAIL 0, UNVERIFIED 0`, `sc_build: OK`; STEP/STL byte-identical to the committed ones |
| E2 | `.venv/bin/python -I tools/cad/sc_drawings.py P04 P05 P06` | P04/P05 `sheet1: 0 findings; sheet2: 0 findings`, P06 `sheet1: 0 findings`, `sc_drawings: OK` |
| E3 | `python3 -I tools/cad/sc_params.py <part> --table` | config keys and values per part (tables below) |
| E4 | `solidcraft-cli run` `parameters.list` + `inspect.hole_stacks` on `sc/P04_thigh.sc`, `sc/P06_foot.sc` | evaluated derived values, hole positions |
| E5 | `solidcraft-cli run` `joint.find_limits` on `sc/leg_assembly.sc` | knee contact -112.04 / +112.04 deg, ankle -64.47 / +64.48 deg |
| E6 | `.venv/bin/python -I tools/cad/stl_check.py` | P04, P05 watertight, 1 body, 43.30 cm3; P06 watertight, 1 body, 79.32 cm3; `stl_check: OK` |
| E7 | scratch probe: `out/sc_scripts/P06_foot.json` with and without step `HornRecess`, `P04_thigh.json` with and without `ClevisRootFillets` (`inspect.measure`) | foot 79311.75 mm3 both (the cut removes nothing); link 43297.98 vs 43203.40 mm3 (fillet acts) |
| E8 | scratch probe: derived numbers from config (python, formulas of the recipes) | values marked (E8) below |

Masses: `track-a-cad/out/slice_results.json` (Bambu Studio CLI, written by `slice_mass.py`, read by E1/E2) and the
sc_build model line (E1). Budget: config `mass_budget_g.per_leg`.

## 1. Frames and datums

| Part | Part frame (spec: +X forward, +Y left, +Z up) | Datum used by the recipe | Drawn on the sheet? |
|---|---|---|---|
| P04 thigh, P05 shin | link frame: lower (child) servo axis along Y at the origin, link along +Z, upper (parent) axis at z = `length` = `legs.thigh` / `legs.shin` (95); horn side +Y | A = lower axis (origin), B = upper axis (z = length), C = XZ mid plane y = 0 | no: no datum symbol, no origin mark, length 95 not dimensioned (defect D1, D2) |
| P06 foot | sole on z = 0, ankle axis along Y at (0, 0, `legs.ankle_height`) = 26, toe +X, horn side +Y; heel at x -45, toe at x +65 (E4 `x0`, `x1`) | A = sole plane, B = ankle axis, C = y = 0 | no (defect D1, D3). Note: the foot frame is not a "lower axis at origin" link frame; the assembly places the foot at the leg origin (sole) |
| leg assembly | sole on z = 0, ankle axis z = `legs.ankle_height`, knee axis z = `legs.ankle_height + legs.shin`; all joints 0 (straight leg) | part frames translated by `@ankle_z`, `@knee_z` (config) | n/a (no drawing of the assembly in this stage) |

P04 and P05 are the same geometry today (`legs.thigh` = `legs.shin` = 95, E3: the only parameter that differs is the
name). Both legs use the same part, horn on +Y (open decision O26, mirror right leg).

## 2. P04 thigh / P05 shin (template `_link.json`)

### 2.1 Drawn dimensions traced to config

| Drawn (sheet, view) | Value | Config key / expression | Status |
|---|---|---|---|
| overall X (s1, front) | 32.0 | `link.spine_depth_x` (= `link.clevis_depth_x`) | traced |
| overall Y (s1, top) | 49.0 | `2*py1` = `link.clevis_inner` + 2 x `print.wall` | traced (derived) |
| overall Z | 121.7 in the note only | lobe top `length + xc` (111.0) to trim circle at x = +-hw (-10.65) (E7 bbox) | not dimensioned (D2) |
| 4x Ø2.40 THRU M2 clearance (s1, front) | 2.4 | `print.m2_clear`; positions x +-10.25 = `mount_grid_top[1]/2`, z 29.0 = `zm2` = `mount_grid_axis_offset + mount_grid_top[0]` (E4) | Ø traced; positions not dimensioned (D4) |
| 4x Ø3.40 THRU M3 clearance (s1, extra horn view) | 3.4 | `print.m3_clear` | traced |
| BC 14.00 (s1, extra horn view) | 14.0 | `servo_sts3215.horn_bolt_circle` (UNVERIFIED) | traced |
| 1x Ø7.00 THRU horn screw relief | 7.0 | `servo_sts3215.horn_relief_diameter` (UNVERIFIED) | traced |
| 1x Ø10.10 THRU bearing seat (s1, front) | 10.1 | `print.bearing_seat_d` (coupon C1) | traced |
| section A 3.50 (s2) | 3.5 | `print.wall` (clevis plate) | traced |
| section A 6.00 (s2) | 6.0 | `print.wall` (bridge) + `link.spine_wall` (spine top wall) | traced (sum of two keys, two features read as one wall) |
| section A 2.50, section C 2.50 (s2) | 2.5 | `link.spine_wall` | traced |
| section A 3.00, section B 3.00 (s2) | 3.0 | `link.cheek_wall` | traced |
| section B 3.44 (s2) | 3.435 | `xo - hw` = `link.spine_depth_x/2 - (servo body[1]/2 + print.clearance)` | traced (derived; depends on UNVERIFIED body[1]) |

No drawn dimension lacks a config key. Generator literals that make geometry (not drawn):
- `ClevisRootFillets` edge picks `[0, +-21, 72.9104]` are literal coordinates; the bridge top is at `zb` = 73.028 (E4),
  0.118 off (E8). The pick still snaps (the fillet adds 94.6 mm3, E7), but the recipe `doc` text "z = zb (72.91 for
  length 95, gap 6)" is stale since D28 and the pick does not follow a parameter change (generator defect G1).
- Tool overcuts `1 mm`, `2 mm`, `+10 mm`, `6*xo`, `4*xo` are cut-through margins, not part sizes (accepted, but
  uncommented). Check bodies (`150 mm`, `162 mm`, `-69 mm`, `60 mm`) are keep-out tool sizes.

### 2.2 Interfaces

| Interface | Geometry (config keys; values E3/E4) | Drawn? |
|---|---|---|
| servo pocket | slide-in from below, no floor stop (O15); x 25.13 = body[1] + 2 x clearance, y 32.4 = main_body_height + 2 x clearance, z -10.31 (`z_lo`) to 35.32 (`z_hi`) (E4/E8) | outline only, no size (D4) |
| servo retention | far M2 pair through both cheeks, Ø2.4 at x +-10.25, z 29.0; cheeks 3.0 thick at \|y\| 16.2..19.2 (`hc`, `hco`) | Ø only (D4) |
| horn side (upper, +Y clevis plate) | 4x Ø3.4 on BC 14 at 45 deg (holes at x +-4.95, z 90.05 / 99.95, E4) + Ø7 relief at (0, 24.5, 95); plate 3.5 (`print.wall`) at y 21..24.5 | yes (holes, BC) |
| idler side (upper, -Y clevis plate) | Ø10.1 THRU seat at (0, -21, 95) in a 3.5 plate; no counterbore, no axial stop; bearing type open (O3); bearing width, flange and the servo rear boss are not in config | Ø yes, seat depth / fit not stated (D6) |
| clevis | inner 42 (`link.clevis_inner`), outer 49, lobe radius 16 (`xc`), bridge top `zb` 73.03, bridge gap 6 (`link.clevis_bridge_gap`), chamfer 5 x 5 (`link.bridge_chamfer`), skirt 8 (`link.clevis_skirt`), root fillet 3 (`link.clevis_root_fillet`) | none of these dimensioned (D5) |
| below-axis cradle trim | radius 16.47 = sweep 15.97 + `link.cradle_trim_gap` 0.5 (E4) | no (D5) |
| connector window (-Y cheek) | 14 x 16 (`servo_sts3215.connector_window`) centred at z 27 (`connector_window_z`), z 19..35 (E8) | outline only (D4) |
| wire channel under the pocket | none: `print.wire_channel` (10) is used by no generator (grep). Free space beyond the servo far end: 3.2 (servo end z 35.12, spine floor `zs0` 38.32, E8); wire path = side window + spine cap holes 11 x 7 (`link.spine_cap_hole`) at x -10.0 through spine floor and bridge | no; see open decision L1 |
| heat-set inserts | none in P04/P05 (no `print.insert_hole_m3` hole). Horn screws go through the plate into the horn, M2 into the servo; there is no printed-to-printed bolted joint in this group | n/a |
| zip-tie slots for the bus wire (spec P05 row) | not modelled | see L4 |

### 2.3 Print, tolerances, mass

- Orientation `x_down` (config `print.parts.P04_thigh.orient` / `P05_shin`): +X face on the build plate, supports none
  (config); O33 proposes tree supports on the pocket ceiling (+5.1 g waste, +29 min, not applied).
- Process: ASA, 0.20 mm layers, 3 walls, 15 % gyroid (config `print.parts`), Bambu Studio profile named "0.20mm Standard
  @BBL X1C" on the P1S 0.4 machine (`tools/cad/slice_mass.py` constants). Spec section 3 says 4 walls, 35 % gyroid:
  config follows the DFM proposal (`docs/research/2026-12-03-dfm.md`), no D-entry (L5).
- Clearances: `print.clearance` 0.2 per side on the pocket; `link.cradle_trim_gap` 0.5 beyond the servo sweep; child
  foot / shin cradle vs foot tabs 2.0 per side (42 - 38)/2 (E8); bearing seat 10.1 from coupon C1, transition fit
  <= 0.02 proposed in O33 (not applied).
- General tolerance on the title block "linear ±0.2 mm, angles ±0.5°, break edges 0.2" is the SolidCraft title-block
  default, not a config key or a decision (defect D9).
- Mass: slicer 31.5 g per link (65 min) vs `mass_budget_g.per_leg.thigh_P04` / `shin_P05` 31.5 g: margin 0.0 g
  (E1/E8; the budget was set from this slicer value). Model 31.0 g (ASA 3w15, E1). Assumption: 3 walls 15 % gyroid.
- Knee range: parts touch at +-112.04 deg (E5) vs config `joint_limits_deg.knee` [0, 110]: 2.0 deg margin (D28; parts
  only, no servo bodies in the assembly).

## 3. P06 foot

### 3.1 Drawn dimensions traced to config

| Drawn (view) | Value | Config key / expression | Status |
|---|---|---|---|
| overall X (front) | 110.0 | `foot.length` | traced |
| overall Y (top) | 65.0 | `foot.width` | traced |
| overall Z | 41.0 in the note only | `legs.ankle_height + foot.tab_half_x` (E8) | not dimensioned (D2) |
| 4x Ø3.40 THRU M3 clearance, BC 14.00 (extra horn view) | 3.4 / 14 | `print.m3_clear`, `servo_sts3215.horn_bolt_circle` | traced |
| 1x Ø7.00 THRU horn screw relief | 7.0 | `servo_sts3215.horn_relief_diameter` | traced |
| 1x Ø10.10 THRU bearing seat (front) | 10.1 | `print.bearing_seat_d` | traced |
| section A 4.50 | 4.5 | `foot.tab_wall` | traced |
| section B 10.00 | 10.0 | `foot.plate_thickness_outer - foot.pad_pocket_depth` | traced (derived) |
| section A 7.00 (note only, curved face) | 7.0 | floor under the ankle sweep relief: `legs.ankle_height - (sweep + 1 mm) - foot.pad_pocket_depth` (E8: relief floor z 9.03) | note only; contains the literal `1 mm` |

Generator literals that make geometry:
- `pk_x1 = x1 - foot_toe_chamfer_len - 2 mm`: the 2 mm gap between the pad pocket and the toe chamfer is a literal
  (pad pocket 85 x 59 x 2, E8; spec P06 row says 104 x 59 x 2) (G2, L3).
- `AnkleSweepRelief` radius `sweep + 1 mm`: the 1 mm clearance is a literal (G3).
- `PlateCorners` fillet picks `[65, +-32.5, 7]`, `[-45, +-32.5, 7]` are literal coordinates (= x1 / x0, width/2,
  thickness/2 at today's config); they do not follow a change of `foot.length`, `foot.width` or `foot.thickness` (G4).
- `HornRecess` removes no material (E7: 79311.75 mm3 with and without it; its cylinder bottom z 15.03 is above the
  plate top z 14 and the space is cut again by `AnkleSweepRelief`); `foot.horn_recess_gap` is a dead key (G5).
- Gusset sketch `0.5 mm` overlap and overcut `1 mm` are join / cut-through margins.
- Check `horn bolt heads (d5.5 x 3)` uses a literal M3 head size (check only).

### 3.2 Interfaces

| Interface | Geometry | Drawn? |
|---|---|---|
| ankle axis | z 26 (`legs.ankle_height`, D8), 45 from the heel (`foot.length/2 - foot.ankle_aft_of_centre`) | no (D3) |
| clevis tabs | inner gap 42 (`link.clevis_inner`), wall 4.5 (`foot.tab_wall`), outer 51, round top radius 15 (`foot.tab_half_x`), 45 deg gussets 3 (`foot.tab_root_fillet`) from x +-8.2 (`foot.tab_fillet_x_min`) | wall only (D3) |
| horn side (+Y tab) | 4x Ø3.4 on BC 14 + Ø7 relief, tab 4.5 thick, holes at x +-4.95, z 21.05 / 30.95 (E4) | yes |
| idler side (-Y tab) | Ø10.1 THRU at (0, -21, 26), tab 4.5, no axial stop; bearing open (O3) | Ø yes |
| ankle servo sweep | relief radius 16.97 (sweep + 1) over y +-21; floor 7.0 above the pad pocket; ankle contact +-64.5 deg vs limit +-45 (E5) | no |
| pad pocket | 85 x 59 x 2 (E8), inset 3 (`foot.pad_inset`), ends 2 mm before the toe chamfer (literal) | no (D3) |
| toe chamfer / thin plate | 15 deg over 20 (`foot.toe_chamfer_deg`, `_len`); plate 14 (`foot.thickness`) at the block +-17.6 (`foot.block_half_length`), 12 (`foot.plate_thickness_outer`) outside, 45 deg ramp | no (D3) |
| corners | R5 (`foot.corner_r`) | no |
| wire channel, inserts | none (no servo pocket in the foot; no insert holes) | n/a |

### 3.3 Print, tolerances, mass

- Orientation `z_up`: -Z (sole) on the build plate, supports from the build plate only under the pad pocket (config).
- Process as P04 (ASA, 0.20 mm, 3 walls, 15 % gyroid).
- Mass: slicer 30.8 g (83 min), 35.0 g / 97 min with supports vs `mass_budget_g.per_leg.foot_P06` 30.8 g: margin 0.0 g.
  Model 30.8 g (E1). O33 proposes tab wall 5.5 + root fillet 5 (+0.8 g in O33), which would exceed the budget.

## 4. Leg assembly (`assemblies/leg.json`)

All placements and limits are config expressions (`@knee_z = legs.ankle_height + legs.shin`, `@ankle_z`, joint limits
from `joint_limits_deg`); no literals except the zero translations. Contact angles (E5, parts only, no servo bodies):
knee +-112.04 deg (contact at the shin cheek outer face y 19.2 against the thigh), ankle +-64.47 deg. The assembly is
straight (all joints 0), not the neutral pose; there is no assembly drawing in this stage.

## 5. Drawing defects (A blocks review or manufacture, B misleading or incomplete, C cosmetic)

| # | Grade | File, view | Defect |
|---|---|---|---|
| D1 | A | all three, all views | no datum: the part frame origin (link lower axis; foot sole / ankle axis) is not marked and no dimension starts at a datum |
| D2 | A | P04/P05/P06 sheet 1, front + right | overall Z not dimensioned (`drawing.dimension.add overall` refuses: round lobe / tab top past the flat faces, E2 `not drawn`); 121.7 / 41.0 are only in the note |
| D3 | A | P04/P05 s1 front; P06 front | the kinematic dimensions are missing: link axis-to-axis 95 (`legs.thigh` / `legs.shin`); foot ankle height 26 and axis-to-heel 45; foot tab gap 42 |
| D4 | B | P04/P05 s1 front, right | servo pocket size, M2 hole positions (x +-10.25, z 29), connector window size and position, spine cap holes not dimensioned |
| D5 | B | P04/P05 s1, s2 section A | clevis inner 42, bridge gap 6, chamfer 5 x 5, skirt 8, root fillet 3, trim radius 16.47 not dimensioned (the D28 features cannot be checked on the drawing) |
| D6 | B | P04/P05/P06 hole callouts | bearing seat shown as "THRU" without fit or bearing; horn holes without the screw (M3 x length) |
| D7 | B | P04/P05 s1 note "KNEE" | stale text: "open decision O18 (D10 chamfer stopped)"; O18 is closed by D28 (2026-12-04). Hard-coded in `tools/cad/sc_drawings.py` `notes_text` |
| D8 | B | P04/P05 s1 top-centre extra view; P06 right-middle extra view | the extra view (horn face) has no label or direction; it sits above the right view, not in a third-angle position |
| D9 | B | all, title block | general tolerances are the SolidCraft default text, not from config or a decision; sheet 2 of P04/P05 has the field empty |
| D10 | B | P04/P05 s2, P06 sections | section views are labelled "VIEW A/B/C", not "SECTION A-A"; no cutting-plane line with arrows on the parent views (plane only in the note) |
| D11 | B | P04/P05 s1 extra view | the three hole-callout leaders start at one label stack and cross; one long leader appears to run to an M2 hole at z 29 across the part (read from the PDF render), so the callout-to-hole match is hard to read |
| D12 | C | P04/P05 s2, P06 section A | wall 6.00 in P04 section A is two features (bridge 3.5 + spine top wall 2.5) read as one wall; P06 7.00 floor wall only in the note (curved face) |
| D13 | C | P04/P05 s2 title block | "Document type" empty on sheet 2 |
| D14 | C | all, note "profile" | process name "0.20mm Standard @BBL X1C" on a P1S drawing reads like a wrong printer (it is the profile `slice_mass.py` uses on the P1S machine) |
| D15 | C | all, title block | revision "A" on every regeneration; not tied to the config `revision` or the commit (commit is in the note) |
| D16 | C | P04/P05/P06 views | drawing view names follow SolidCraft (front = looking along +Y) not the robot frame (+X forward); no frame triad on the sheet |

`drawing.check` reports 0 findings, so none of the above is caught by the tool (its coverage counts P04 sheet 1:
covered 9, not covered 16; P06: covered 9, not covered 8, `docs/drawings/drawing_check.json`, which category is not
covered is not in the JSON).

Generator defects (geometry source, not the drawing): G1 stale fillet pick and doc text in `_link.json`; G2 pad pocket
`2 mm` literal; G3 sweep relief `1 mm` literal; G4 literal corner fillet picks in `P06_foot.json`; G5 no-op
`HornRecess` and dead key `foot.horn_recess_gap`. Build warnings `CradleWallBack ... 2 separate pieces` and
`SpineHollow ... closed cavity 23351.31 mm3` are intermediate states (the cheeks join the piece, the wire holes open the
cavity; final STL is one watertight body, E6).

## 6. Open decisions touching the group (engineer's)

Existing: O3 rear idler (MF105ZZ / F684ZZ / printed hub; decided by the servo #1 rear boss), O15 links X-down + closed
spine (as built), O25 option c shorter links, O26 right-leg handedness (one part today), O27 thigh clevis top 16 above
the pitch axis vs the roll servo, O32 foot FSR in phase 2 (pad pocket / sensor seat), O33 DFM weak-point fixes (cradle
tip cut, pocket-ceiling supports, filled spine with wire tunnel, P06 tab wall 5.5 + root fillet 5, clevis root fillet
3 -> 5, bearing transition fit, washers under horn screws). D28 (knee) is taken; its features are built but not drawn (D5).

New, from this sheet (numbers E3/E4/E7/E8):

| # | Question | Options | Default |
|---|---|---|---|
| L1 | Spec section 3 asks >= 10 mm (`print.wire_channel`) recessed wire channel under every servo pocket; the link has 3.2 free above the servo far end and routes the 5264 connector through the -Y cheek window instead; no generator reads `print.wire_channel` | a accept the side window, record it in DECISIONS and drop or re-define the key; b raise `link.cradle_above` until the free space reaches 10 (the spine floor `zs0` rises by the missing 10 - 3.2, the closed spine gets that much shorter; axes unchanged); c decide after servo #1 shows where the sockets exit | c (connector position is UNVERIFIED) |
| L2 | Mass budget equals the slicer mass (margin 0.0 g for P04, P05, P06); any O33 fix adds mass | a raise the per-leg budget with O33; b offset with cut-outs; c accept over budget as WARN with O33 | a, decided together with O33 |
| L3 | Pad pocket 85 x 59 x 2 (2 mm literal gap to the toe chamfer) vs spec 104 x 59 x 2 | a add a config key for the gap and keep 85; b pocket into the chamfer zone; c update the spec row at v1.4 | a + c |
| L4 | Spec P05 row asks zip-tie slots for the bus wire; P05 has none (P05 = P04 template) | a add slots to the template (both links); b P05-only feature; c drop from the spec (wire goes through the spine holes) | decide with O33 "filled spine with wire tunnel" |
| L5 | Print profile 3 walls 15 % gyroid (config, DFM) vs spec section 3 / cad-parts skill "4 walls, 35 % gyroid"; no D-entry | a record 3w15 as a decision and fix the spec at v1.4 and the skill line; b go back to 4w35 (DFM 2026-12-03: P04 39.4 g, P06 44.3 g) | a |
| L6 | Bearing seat is a plain 10.1 THRU hole with no axial stop; bearing width / flange and the servo rear boss are not in config | a add bearing keys with O3 and model a flange counterbore / stop; b rely on the servo boss and the horn clamp | a, after servo #1 (O3) |

## 7. UNVERIFIED

- Every `servo_sts3215` number (body, main_body_height, axis_from_shaft_end, horn diameter / thickness / bolt circle /
  relief, mount grids and axis offset, connector window): no servo datasheet or drawing is in the repo (no
  `references/` folder); values come from reviewer quotes and the DFM notes. Config `_verify` asks for servo #1.
- Bearing seat 10.1 is from coupon C1; MF105ZZ dimensions are not in config.
- Horn thread (M3 into the horn) and screw lengths: not in config.
- ASA allowables behind the D28 margins (coupon C7 pending).
- Slicer masses are from the "0.20mm Standard @BBL X1C" process on the P1S machine profile; not weighed.
- Contact angles are parts-only (no servo bodies, horns or screw heads in the assembly).
