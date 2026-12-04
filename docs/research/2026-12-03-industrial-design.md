# Industrial design proposals for Pebble-Walker v1.3 (read-only round)

Date: 2026-12-03. Role: industrial designer (`.claude/agents/industrial-designer.md`). Status: these are proposals only.
No repo files were changed apart from this report, and SolidCraft was not used.
Inputs: spec v1.3 (including the ASCII front and side views), `config/pebble_walker_v13.json`, `config/requirements_v13.json`,
`track-a-cad/pw_parts.py`, the STLs in `track-a-cad/out/` and `docs/DECISIONS.md`.

**About the numbers.** Areas, masses and clearances come from scratch scripts run this turn
(`/private/tmp/claude-501/s/979149637702/scratchpad/scripts/id_numbers.py`, `render3.py` and `chk.py`). The shell is
modelled as an analytic surface: area × wall × PLA 1.24 g/cm3. Feet and ears are modelled as shapely extrusions, scaled so
the current foot matches the generator's 48.8 g. Some values are not computed and are marked as such: bosses, ribs,
the face insert, and all print times (nothing was sliced).

## Verdict on the current look (3 lines)
1. The config shell (155 × 120 × 120, rounded-rect plan R22, R22 bottom edge and R55 top edge) reads as a toaster on
   stilts. The plan is boxy, nothing is bottom-heavy, the face is not defined, and the ears sit at mid-height in the ASCII view.
2. The legs are about 250 mm of dark box-section links and black servos, while the body is a third of the height. The legs look
   mechanical and long. They will recede if they stay dark and the feet and head carry the character.
3. The kinematics and the link template are sound to build on. What is missing is one shape language: a pebble with a
   low widest line, joint lobes concentric with their axes, soft feet, and one accent colour.

## Renders I judged from
All renders are in `/private/tmp/claude-501/s/979149637702/scratchpad/renders/`. Each is a matplotlib view (front from +X,
side from +Y, iso at el 18 / az 35) of the real STLs placed at the neutral pose. In that pose the knee is at x = +24.4 and
the leg links are tilted 14.9 deg. Servos are drawn as boxes and the shell is translucent.
- `A_current_boxy_shell.png`: current config shell, literal reading.
- `C_legs_no_shell.png`: legs, hips and pelvis only.
- `G_rec_H120.png`: recommended pebble at the required 120 mm height, with ears, a face proxy and coral feet.
  The dark face box is a placement proxy and sticks out in the side view.
- `H_rec_H136.png`, `F_prop_H140.png`: taller-head variants (decision 4 below).
- `D_P04_thigh.png`, `D_P06_foot.png`, `D_P01_pelvis_base.png`: part close-ups.

---

## MUST (before P08–P10 are built)

### M1. Pebble shell form: low widest line, rim wraps the pelvis
**Why:** a bottom-heavy pebble is the main cue of the character. It also fits the hardware: the yaw servos sit at the outer
pelvis corners, up to about 40 mm above the rim, so the shell has to be widest there anyway.

The surface definition below is what the scratch model used. The builder can loft through the sections in the table.

| Parameter (config `shell`) | Proposed | Now | Note |
|---|---|---|---|
| `height` | 120 | 120 | rim at 249.5 gives a crown at 369.5, meeting `requirements.shell_crown` 370 ± 2 |
| `rim_drop_below_pelvis_floor` | 6.0 | (spec 255.5 − 249.5) | the rim laps the 4 mm P01 plate edge and ends 2 mm below its underside, which hides the plate seam |
| `rim_plan` | offset(P01 outline, `wall` + 0.3) = 158.8 × 123.8, R23.9 | — | a superellipse rim clashes with the P01 R22 corners (computed value 1.3 > 1) |
| `width_max` / `depth_max` | 164 / 130 | 155 / 120 | spec part table says 135 deep while config says 120; this is open decision 2 |
| `z_widest` (above rim) | 40 | — | at the yaw servo tops |
| `plan_n_high` (superellipse exponent from 0.5·crown up) | 2.5 | rounded rect | the plan goes from a rounded rect at the rim to a pebble at the crown |
| `plan_n_low` (rim → widest) | 4.0 | — | n = 3.2 clashes with the outer-rear corner of the yaw pocket (1.04); n = 4.0 gives 0.93 |
| `crown_exp` | 2.3 | — | half-widths above z_widest: f = (1 − t^2.3)^(1/2.3) |
| `wall` / `wall_lower_band` / `lower_band_h` | 1.6 / 2.0 / 45 | 1.6 (estimate) | the lower band takes the hits in falls |
| `split` | `none` (one-piece lift-off cover) | front / rear | see M2 |

Loft sections for SolidCraft (z above the rim, W × D, corner R; from the analytic model, corner R ≈ 0.30–0.5 × D):

| z | W × D | R |
|---|---|---|
| 0 | 158.8 × 123.8 | 23.9 (pelvis offset) |
| 40 | 164 × 130 | 39 |
| 80 | 148.6 × 117.8 | 42 |
| 100 | 119.6 × 94.8 | 38 |
| 112 | 84 × 67 | 30 |
| 118 | 47 × 37 | 18.5, then a flat cap to z = 120 |

**Clearance check** (`chk.py`; inner skin = outer − 2 mm; a value below 1 is clear). Outer-rear top corner of the yaw servo:
0.93. Front corner: 0.80. Top of the yaw pocket wall: 0.94. Deck corner (42, 70, +55): 0.81. The rear yaw corner is the
tight one, so the builder should re-check it in CAD after P02 exists.

**Rim keep-out for P02.** Hip yaw swings the roll servo out to y ≈ 80 at z ≤ 243.9, which is 5.6 mm below the rim. P02
must stay inside a radius of 17 mm from the yaw axis on its outboard side above z = 244.

**Grams.** Net skin with the openings below: 109 g at 1.6 mm, or 121 g with the 2.0 mm lower band. The literal boxy shell
would be 139 g at 1.6 mm. Bosses, the ear cradles and the hatch frame add an estimated 15–20 g (not computed), for about
136–141 g in total against the 150–160 g budget.

**Print time:** about 6–7 h (estimate, not sliced). **Touches:** P08/P09 (merged), P01 inserts (unchanged positions), MJCF
torso inertia (minor).

### M2. One-piece lift-off shell, printed rim-down
**Why:** there is no visible seam. Printed rim-down, every outer surface overhangs inward, so supports are only needed on the
inside, where nobody sees them. The part (164 × 130 × 120) fits the P1S's 256 mm build volume.

- Print settings: tree supports from the build plate, inside only. Use variable layer height, about 0.12 mm over the top 25 mm
  of the crown and 0.2 mm elsewhere, to avoid contour rings on the crown. Put the Z seam at the rear.
- Fixing: 4 internal tabs land on the existing P01 shell inserts (±48, ±66) with M3 screws. There are no outside screws.
- Service: the display, camera and ear servos all mount in the shell (see M3). Give the harness a service loop of at least 150 mm.
  Then there is one lead to unplug per device: a camera FPC extension, the display JST-XH, and 2 × 3-pin ear leads.
- If the engineer wants a split anyway, put it in the vertical plane through the ear pivots (x = `ear.pivot_x`). Make it a
  deliberate 0.8 mm V reveal so the seam passes under the ear hubs.

**Grams:** −4 to −6 g against a split shell, because no flange or screws are needed (estimate). **Touches:** P08/P09 →
one part plus the face insert, the harness lengths, and the spec part table.

### M3. Face: flat facet, large dark visor, separate black face insert
**Why:** the face carries the character. A dark visor about 2× the screen hides the screen's border, so the eyes read as
glowing in a dark face. A separate insert keeps the shell independent of the display choice. Today that choice is
Waveshare ESP32-S3-LCD-2, and it may change to a separate 2.0" SPI IPS plus an ESP32 core board.

| Parameter (config `face`) | Proposed |
|---|---|
| `facet_size` / `facet_depth` / `facet_blend_r` | 96 × 70 ellipse, flattened 4 mm behind the skin, R30 blend |
| `visor` / `visor_r` | 80 × 58 opening, R20 |
| `z_centre_frac` | 0.47 × shell height (56 mm above the rim, eyes below the head's midline for a baby face) |
| `display_orientation` | landscape (320 wide, so two eyes sit side by side) |
| `display_active` | 40.8 × 30.6 `_verify` (typical 2.0" 240 × 320 active area, not checked against a datasheet) |
| `display_offset_z` | +5 above the visor centre |
| `insert_lip` / `glass_setback` | 1.2 mm lip on the outer face of the insert, glass 1.5 mm behind the skin |
| `display_board`, `display_holes` | from the chosen module, `_verify`; only the insert P08f changes |
| insert material | matte black PLA, screwed from inside with 4 × M2.5 (spec count) |

- The visor top edge is a horizontal bridge of about 40 mm in a vertical wall when printed rim-down. A P1S handles that.
  The insert prints face-down and flat.
- The display stack has room: at face height the inner skin is at x ≈ 62 and the deck front edge is at x = 42.
- **Grams:** the visor removes about 5.8 g of skin. The insert adds an estimated 6–9 g (not computed).

### M4. Camera opening inside the visor, below the screen
**Why:** the spec's ⌀15 hole above the display reads as a third eye. Inside the black insert the camera disappears, or at most
reads as a small nose.

- `camera_offset_z` = −20 from the visor centre.
- `camera_d` = lens + 1 (`_verify`; 8 is a placeholder), with a 45° outward countersink to `camera_countersink_d` 14 against
  vignetting.
- 2 × M2 bosses on the insert.
- The FPC runs to the Nucleo through the service loop from M2.
- **Grams:** about 0. **Touches:** spec section 4 item 3 (wording), the face insert.

### M5. Hatches you can open without tools
- **Tail hatch for the battery.** The battery bay is 108 mm along X and lies between the yaw pockets, so the pack can slide out
  the back.
  - Opening: `hatch_rear` w 50 × h 38, bottom edge at the pelvis top (+6 above the rim), `corner_r` 10.
  - Hinge and latch: a bottom tongue under the pelvis edge, plus a cantilever snap latch with a thumb tab. Magnets
    (2 × ⌀6 × 3) are the alternative.
  - An inner rib on the hatch pushes the battery forward, so straps are optional.
  - The hatch prints rim-down like the shell, so it needs no supports.
  - The XT30 and fuse sit just inside the hatch.
- **Switch pocket.** A recessed pocket above the hatch: `switch_cut` 15 × 10 `_verify` (mini rocker), 4 mm deep in a
  scoop with R10. A fall cannot toggle it.
- **USB port strip.** One side opening, `port_side` 30 × 11 stadium, centred at deck height + 9 (≈ 61 above the rim, `_verify`
  against the Nucleo ST-LINK USB position). It sits on the side where the Nucleo's ST-LINK end points (the deck is 140 mm along Y),
  and has a printed slide door. Bring the ESP32 USB-C to the same opening with a short panel-mount pigtail (about +8 g, estimate),
  or mount the ESP32 core board so its port faces it.
- **Grams:** the openings remove about 2.5 g of skin. The frames, door and latch add an estimated 6–8 g (not computed).
- **Touches:** the battery retention on P01 (straps can stay), the harness, and the spec wording for the P09 side port.

## SHOULD

### S1. Ears: keep the spec X axis, pivot on the rear shoulders, magnetic breakaway
**Why:** an X-axis ear swings in the frontal plane, which reads clearly from the front. An X-axis shaft can only leave
the shell through a face whose normal is roughly ±X. Pivots on the rear-upper shoulder put the ears where animal ears sit,
behind the face, and keep the servo hidden.

| Parameter (config `ear`) | Proposed |
|---|---|
| `pivot` (above rim) | x −34, y ±50, z H − 26, on a local flat boss ⌀22 that stands 4–6 mm proud, normal −X |
| `neutral_tilt_out` | 25° |
| range | spec ±40°, to be confirmed by a CAD sweep with 3 mm clearance to the crown; else limit the inward travel in config |
| paddle | leaf or ellipse, 58 long × 34 wide, 4 thick at the root, domed outer face, 1.5 mm edge round, flat back on the bed |
| `hub_d` | 18, covers the shaft hole in the shell |
| breakaway | 2 × ⌀6 × 3 magnets between the hub and the paddle, so the paddle pops off in a fall instead of stripping the SCS0009 |
| accent | a 0.8 mm recess on the inner face for the accent colour (filament change by layer) |

- **Grams** (`id_numbers.py`): about 3.0 g per paddle at 3 walls and 15 % infill, plus about 1.2 g of magnets each.
  That is about 8.5 g for both, against 12 g of paddles in `mass_items_g`.
- **Print time:** about 25 min for both (estimate).
- **Touches:** ear servo cradles in the shell, and ear wiring.
- Alternative E2 (open decision 3): a radial axis through the shoulder normal. The ear then flicks forward and back, but this
  changes the spec axis.

### S2. Feet: soft shoes in the accent colour, and a lighter plate (helps O2)
| Parameter (config `foot`) | Proposed | Now |
|---|---|---|
| `thickness` | 10 (or 11) | 14 |
| `toe_r` (plan) | 40 | 5 (all corners) |
| `heel_r` | 15 | 5 |
| `top_edge_r` | 4 | 0 |
| `saddle_edge_r` | 2 (makes the ankle sweep relief look deliberate) | 0 |

- Ankle height stays 22, and the toe chamfer and pad pocket stay as they are.
- **Grams:** about 32 g at 10 mm, or about 35 g at 11 mm. Now 48.8 g against a 30 g budget.
- The rounded inner toe also adds clearance at hip yaw −20°.
- **Engineer check:** the floor under the sweep relief stays about 2.9 mm, the same as today. Sole stiffness is a question for
  design-reviewer. If O5 raises the ankle to 26, the trough nearly disappears.
- **Touches:** P06, and the MJCF foot geom if it reads `thickness`.

### S3. One edge language for P01–P06 and the new P02/P03
- Fillet edges that stand perpendicular to the bed, chamfer edges that lie on the bed, and fillet top edges lightly.
  Proposed config `link`: `edge_r_vertical` 4 (spine front edges and cradle outer edges), `edge_chamfer_bed` 0.8,
  `edge_r_top` 1.5.
- Every joint is a lobe concentric with its axis, R = `clevis_depth_x`/2 = 15, as the clevises already are. Apply the same
  rule to the P02/P03 outer outlines (roll lobe and pitch lobe).
- Mirror P04/P05/P06 for the right leg so the horn side (screw heads) faces outboard on both legs. Today the horn is always +Y.
- **Grams:** about −1 g per link (estimate). **Print time:** about 0. **Touches:** `pw_parts.py` / SolidCraft features only.

### S4. Colour, material and finish
| Part | Colour / material |
|---|---|
| Shell, ear outer faces | warm ivory, matte PLA (hides layer lines) |
| Face insert | matte black PLA |
| Legs, P01–P03, P07 | charcoal ASA/PETG (recedes, matches the black servos) |
| Feet, ear inner faces | one accent, coral or warm orange (PETG/ASA for the feet) |
| Hardware, foot pads | black oxide screws, black EPDM pads |

- Finish: Z seams at the rear, no fuzzy skin, a textured PEI plate is fine (the rim face is hidden).
- Firmware: draw a pure-black background and keep the backlight moderate so the IPS black matches the insert.
  A tint film on the visor is optional (could).

## COULD
- **C1. Taller head.** Shell `height` 136, `width_max` 166, `depth_max` 132, `z_widest` 44 gives a crown of 385.5. Net skin
  is 133 g with the 2 mm band, about +12 g. The proportions improve clearly (`H_rec_H136.png`), but it breaks
  `shell_crown` 370 ± 2 and is a requirement change (open decision 4).
- **C2. Joint caps.** Snap-on caps ⌀24 × 2 mm over the horn screws on the 12 visible leg joints, in the accent or ivory.
  About 10 g in total (estimate), adds leg inertia, about 40 min to print.
- **C3. Speaker grille.** 5 horizontal slots, 2 × 18 mm, on the rear-left lower band. They print as bridges. About 0 g.
- **C4. Shin fairings.** 1.2 mm clip-on covers on the spine front face, about 8 g each (estimate). I would skip them for
  prototype 1 because of the leg inertia.

## Open decisions for the engineer (default in brackets)
1. One-piece lift-off shell, or a front/rear split [one piece, M2].
2. Shell depth: config 120, spec table 135, proposal 130 at the widest line [130].
3. Ear axis: keep X with rear-shoulder pivots, or a radial fore/aft flick [keep X, S1].
4. Taller head, 136 mm with a crown at 385 mm [no for P1; revisit after the first walk].
5. Foot thickness 14 → 10 together with O2 [10, after the stiffness review].
6. Camera position: inside the visor below the screen, or the spec's forehead hole [inside the visor].
7. Face module: Waveshare or a separate SPI IPS plus ESP32 core [either; the insert P08f isolates the choice. Choose
   landscape].
8. Accent colour [coral].

## What goes into config (summary)
- `shell`: height, rim_drop, rim_offset, width_max, depth_max, z_widest, plan_n_low, plan_n_high, crown_exp, wall,
  wall_lower_band, lower_band_h, split.
- `face`: facet_*, visor, visor_r, z_centre_frac, display_*, insert_lip, glass_setback, camera_*.
- `ear`: pivot, neutral_tilt_out, paddle_*, hub_d, magnets.
- `hatch_rear`, `switch_cut`, `port_side`.
- `foot`: toe_r, heel_r, top_edge_r, saddle_edge_r, thickness.
- `link`: edge_r_vertical, edge_chamfer_bed, edge_r_top.
- New `mass_items_g` source for the shell once the CAD exists: about 140 g (skin 121 + bosses and frames estimate).
