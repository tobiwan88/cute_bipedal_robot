# B.U.N.N.Y. Prototype 1 — Print & Assembly Guide

Target: **1634 g**, **373.5 mm** crown height (**458 mm** ear tips).

## 1. Bambu Lab P1S print plan

Run `.venv/bin/python tools/cad/print_plates.py` after the STL build. Pass a plate name without the extension to build just that project.
Open the resulting `.3mf` in `track-a-cad/out/plates/` as a project. Keep its placement and verify the loaded filament.
The projects use a textured PEI plate, Bambu PETG Matte or PLA Matte, and one filament per plate.
Bambu lists the shared PETG Matte preset under P1P. It also supports the P1S. Keep the printer set to P1S.
For contrasting ear inserts or a white tail, select the matching objects and reslice separately.

| Project | Bed face and supports |
|---|---|
| `petg_35_pelvis` | Flat base down. No supports. |
| `petg_25_hip` | Yaw horn plate down on both brackets. No supports. |
| `petg_25_hip_roll` | Broad saddle side down. Normal supports can start on the part to reach the opposite cheek. Clear the servo pocket before fitting. |
| `petg_15_small` | Caps flat and ear bridge top down. No supports. |
| `petg_15_support` | Thighs and shins on their sides. Bed supports under the cheeks and clevis. The internal roofs bridge. Check the servo seats before assembly. |
| `petg_15_feet` | Soles down. Remove normal supports from the pad recesses before bonding. |
| `petg_15_carrier` | All feet flat on the bed. Snug normal supports under the deck and across the display opening. Remove supports before fitting the board. |
| `petg_25_bench` | Clamp on its side and mount flat. Remove normal supports from the post sockets. |
| `pla_2w5_ears` | Ears, inserts and tail flat. No supports. |
| `pla_3w15_small` | Covers upright with an outer brim, hatch outside down and paws flat. No supports. |
| `pla_4w15_shell_front`, `pla_4w15_shell_rear` | Split rim down with an outer brim. Snug normal supports from the bed under the inner roof. |

## 2. Hardware & Pre-Assembly Bench Prep

- **Fasteners & Bearings:** `M3 × 8/10/12/16` SHCS, `19× M3` heat-set inserts (`Ø4.2 mm` bores), `M2 × 8` servo screws, `M2.5 × 8` display screws, `8× MF105ZZ` flanged bearings (`5 × 10 × 4 mm`).
- **Servos:** Pre-assign IDs `1–10` on the `10× STS3215` (12 V) servos and center all horns to `2048` on the bench before mechanical assembly.

## 3. Step-by-Step Assembly

### Step 1 — Heat-Set Inserts (Open Bench)
1. Press `12× M3` inserts into `P01_pelvis_base`: 4× on the central carrier bosses `(±28, ±30)`, 4× on the yaw cap boss columns, and 4× on the outer shell-tab bosses `(±48, ±66)`.
2. Press `4× M3` inserts into the top mainboard bosses of `P07_stack_carrier` (`50 × 80 mm` grid).
3. Press `2× M3` inserts into the bottom leg bores of `P07b_ear_bridge` (`y = ±48.5 mm`).
4. Press `1× M3` insert into the flat base of `P14_tail` (PLA ~195 °C).

### Step 2 — Legs (Left & Mirrored Right)
1. **Feet (`P06`):** Press `1× MF105ZZ` into the `-Y` idler tab (`Ø10.1 mm` seat) and bond the `3 mm` EPDM pad into the `2 mm` sole pocket.
2. **Shins (`P05`) & Thighs (`P04`):** Slide each `STS3215` in from below, route the 5264 bus lead through the `-Y` cheek window, and secure with `4× M2`. Press `1× MF105ZZ` into each upper clevis idler tab.
3. **Link Joints & Covers:** Bolt `P06` onto the ankle horn (`4× M3`), slide `P15_leg_cover` sleeves vertically over `P05` and `P04` **before** coupling the knee, then bolt `P05` onto the knee horn (`4× M3`).
4. **Hip-Pitch Bracket (`P03`):** Fit the hip-pitch servo into `P03_hip_roll_bracket`, press `1× MF105ZZ` into `P03` rear roll tab, and bolt `P04` upper clevis onto the pitch horn (`4× M3`). (Keep `P02` empty until Step 3 so the hip-yaw bolts remain accessible.)

### Step 3 — Pelvis & Open-Access Electronics Core
1. **Pelvis (`P01` + `P01c` + `P02`):** Drop both hip-yaw servos shaft-down into `P01`, secure from below (`4× M2` each), fit the 25T horns under the plate, and bolt `P01c_yaw_servo_cap` on top (`2× M3 × 12` each). Bolt the **empty** `P02` brackets onto the yaw horns first (`4× M3 × 8` each), then insert the hip-roll servos (`4× M2` each), route the leg bus cables up through `P01` `cable_pass`, and bolt `P03` onto the roll horns (`4× M3 × 8`).
2. **Stack Carrier (`P07`):** Drop `P07_stack_carrier` onto `P01`'s 4 central bosses from above and fasten with `4× M3 × 12` through the 4 deck access holes.
3. **Mainboard & Display:** Bolt the 4-layer `60 × 90 mm` mainboard onto `P07` (`4× M3 × 8`, **USB-C facing `-X` rear hatch**). Plug in `ESP32-S31-DevKitC-3` and fasten `SWIFT-LCD-20` to the front `P07` LCD frame (`4× M2.5`).
4. **Ear Bridge (`P07b`):** Bolt `P07b_ear_bridge` onto `P07`'s outer deck edges (`y = ±48.5 mm`) from below with `2× M3 × 10` into the `P07b` inserts, and mount both `DM-S0020` ear servos at `y = ±28 mm`.
5. **Open-Core Test:** Wire leg servo chains, ear servos, display, and XT60 loop-key harness in the open. Verify IMU, bus telemetry, display, and neutral pose before closing the shell.

### Step 4 — Bunny Clamshell & Accessories
1. **Ears (`P10` + `P10i`):** Press `P10i_ear_inner` into `P10_ear`.
2. **Clamshell (`P08a` + `P08b`):** Close front and rear halves around the tested core, fasten the 4 internal bottom tabs to `P01` corner inserts (`4× M3 × 8`), align top ear holes over the `DM-S0020` shafts, and attach the ears.
3. **Arms (`P12`):** Bolt each `P12_arm` through the `P08a` side axle holes (`x = 6 mm, z = 22 mm`) with `1× M3 × 16` + nylon washer + M3 Nyloc nut (held through the rear hatch before battery insertion).
4. **Battery & Cotton-Tail Hatch (`P08c` + `P14`):** Fasten `P14_tail` onto `P08c_rear_hatch` from the inside (`1× M3 × 10`). Slide the 3S 2200 mAh LiPo into the `P01` bay under `P07`, plug in the XT60 loop key, and close the rear hatch.
