# Cute variant V2 "Big round head"

Base commit d1b94a8. Look study only, nothing decided. Renders: `assembly_front.png`, `assembly_side.png`, `assembly_iso.png`
(`tools/cad/assembly_view.py`, ear stand-in from config `ears`).

## Config diff (config/pebble_walker.json)
| key | base | V2 |
|---|---|---|
| shell.width_y | 164 | 172 |
| shell.depth_x | 130 | 136 |
| shell.plan_n_low | 4.0 | 3.4 |
| shell.plan_n_high | 2.5 | 2.2 |
| shell.crown_exp | 2.3 | 2.5 |
| shell.face_z_frac | 0.47 | 0.43 |
| shell.face_facet | [96, 70] | [104, 76] |
| shell.face_facet_depth | 4 | 5 |
| shell.visor | [80, 58] | [88, 62] |
| shell.visor_r | 20 | 24 |
| shell.camera_offset_z | -20 | -22 |
| ears (E1) | box [30, 6, 50], tilt 0, rise 0 | ellipsoid [34, 8, 64], tilt_out 8, rise -8 |

gen_shell.py sections: z [0, 20, 40, 51.6, 80, 100, 112, 120], A [62.3, 66.6, 68.0, 67.8, 62.9, 52.1, 37.9, 18.5],
B [79.8, 84.5, 86.0, 85.7, 79.6, 65.8, 47.9, 23.5].

## Verdicts
- `tools/cad/sc_build.py`: PASS 30, KNOWN 2, FAIL 1, UNVERIFIED 0 (`sc_build: FAILED`).
  - FAIL `P08_shell: P07 deck plate + 15 mm parts`: overlap 0.0 mm3 (max 0.5), "requirement met but marked known ... drop
    the known note". The deck envelope now clears the inner skin (base: 14.3 mm3 pinned KNOWN); the gate fails only
    because the KNOWN pin is stale for this shell. Not changed (variant data).
  - KNOWN (both P04 and P05, unchanged by the variant): wire channel 3.20 mm (min 10.00), L1.
- `tools/cad/assembly_view.py`: PASS 32, FAIL 0, KNOWN 0, UNVERIFIED 0 (`assembly_view: OK`). Shell rows all clear/OK
  (face_board, ear servos, deck, nucleo, shield, battery: 0.0 mm3); `info battery x face_board 2828.8` (placeholders).
  The ear stand-ins are primitive geoms and are not in the overlap check.

## Numbers (script runs)
- P08 volume 115659.4 mm3 (parts_summary.json), model 129.8 g (PLA 2w15), slicer 123.2 g.
- P08 STL bbox (outer) x 134.8 (depth) y 172.1 (width) z 120.0 mm, watertight.
- print_analysis P08: wall min 0.00 p5 1.32 mm, area < 1.2 mm 832.9 mm2, overhang 12813.4 mm2, bridge 36.4 mm.
- Ear vs shell (section sampling of the compiled MJCF ear geom against the P08 STL): 0.0 % of the ear volume inside the
  outer skin, min gap ear surface to outer skin 0.50 mm (sampling resolution): the ear touches the skin, no penetration.
- Ear z 72.0..135.4 mm in the shell frame; shell top 374.0 mm world, ear tip 389.4 mm world, ear tip 15.4 mm above the
  shell top.
