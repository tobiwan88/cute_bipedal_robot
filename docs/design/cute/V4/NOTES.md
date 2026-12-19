# Cute variant V4 "Bunny ears first"

Base commit d1b94a8. Look study only, nothing decided. Renders: `assembly_front.png`, `assembly_side.png`, `assembly_iso.png`
(`tools/cad/assembly_view.py`, ear stand-in from config `ears`).

## Config diff (config/pebble_walker.json)
| key | base | V4 |
|---|---|---|
| shell.cap_d | [47, 37] | [42, 34] |
| ears (E2) | box [30, 6, 50], tilt 0, rise 0 | ellipsoid [42, 9, 80], tilt_out 14, rise -12 |

gen_shell.py sections: z [0, 20, 40, 56.4, 80, 100, 112, 120], A [62.3, 64.3, 65.0, 64.3, 58.9, 47.4, 33.3, 17.0],
B [79.8, 81.5, 82.0, 81.1, 74.3, 59.8, 42.0, 21.0].

## Verdicts
- `tools/cad/sc_build.py`: PASS 32, KNOWN 3, FAIL 0, UNVERIFIED 0 (`sc_build: OK`). KNOWN lines:
  - P04 and P05 wire channel 3.20 mm (min 10.00), L1 (unchanged by the variant).
  - `P08_shell: P07 deck plate + 15 mm parts` overlap 14.2 mm3 (pinned 14.3 +-1.0), D9 deck corners vs inner skin.
- `tools/cad/assembly_view.py`: PASS 32, FAIL 0, KNOWN 0, UNVERIFIED 0 (`assembly_view: OK`). Shell rows all clear/OK
  (face_board, ear servos, deck, nucleo, shield, battery: 0.0 mm3). Placeholder INFO lines: battery x face_board 979.2,
  P07_deck x face_board 480.0, shield x l_ear_servo 180.0, shield x r_ear_servo 180.0 (mm3). The ear stand-ins are
  primitive geoms and are not in the overlap check.

## Numbers (script runs)
- P08 volume 108762.0 mm3 (parts_summary.json), model 123.2 g (PLA 2w15), slicer 123.2 g.
- P08 STL bbox (outer) x 129.6 (depth) y 164.0 (width) z 120.0 mm, watertight.
- print_analysis P08: wall min 0.00 p5 1.46 mm, area < 1.2 mm 145.9 mm2, overhang 11521.5 mm2, bridge 33.3 mm.
- Ear vs shell (section sampling of the compiled MJCF ear geom against the P08 STL): 0.0 % of the ear volume inside the
  outer skin, min signed gap -0.51 mm (surface samples graze the skin by about the sampling resolution): touching.
- Ear z 68.0..145.6 mm in the shell frame; shell top 374.0 mm world, ear tip 399.6 mm world, ear tip 25.6 mm above the
  shell top.
