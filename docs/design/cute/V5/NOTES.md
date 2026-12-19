# Cute variant V5 "Low cheeks pebble"

Config variant for the cuteness rating, based on d1b94a8. Nothing here is a decision.

## Config diff (config/pebble_walker.json)
| key | base | V5 |
|---|---|---|
| shell.width_y | 164 | 172 |
| shell.depth_x | 130 | 136 |
| shell.z_widest | 40 | 30 |
| shell.plan_n_rim | 10 | 7 |
| shell.plan_n_low | 4 | 3.5 |
| shell.crown_exp | 2.3 | 2.6 |
| shell.face_z_frac | 0.47 | 0.42 |
| shell.face_facet_depth | 4 | 5 |
| ears.shape | box | ellipsoid |
| ears.size | [30, 6, 50] | [34, 8, 64] |
| ears.tilt_out_deg | 0 | 8 |
| ears.rise | 0 | -8 |

`gen_shell.py` regenerated `track-a-cad/solidcraft/P08_shell.json`; its section table:
```
sections z [0, 15.0, 30, 50.4, 75.0, 97.5, 111.0, 120.0]
A [62.3, 66.6, 68.0, 67.4, 63.4, 53.1, 39.3, 18.5]
B [79.8, 84.5, 86.0, 85.3, 80.2, 67.2, 49.6, 23.5]
```

## Verdicts
- `tools/cad/sc_build.py`: `verdicts: PASS 29, KNOWN 2, FAIL 2, UNVERIFIED 0`, `sc_build: FAILED`. P08 builds (STL
  written, closed, 1 body); the leg assembly (knee/ankle range checks) is skipped by sc_build after any part FAIL, legs unchanged.
- `tools/cad/assembly_view.py`: `verdicts: PASS 31, FAIL 1, KNOWN 0, UNVERIFIED 0`, `assembly_view: FAILED`.
- No foot key changed: stand_test not run.

## Non-PASS checks
- P08_shell: `check pelvis plate inside the rim: FAIL overlap 35.1 mm3 (max 0.5)` (caused by the variant: the rounder
  rim, plan_n_rim 7, cuts the pelvis plate outline).
- P08_shell: `check P07 deck plate + 15 mm parts: FAIL overlap 2.0 mm3 (max 0.5)  moved off the pin 14.3 +-1.0`
  (less overlap than the base; it fails because the KNOWN pin no longer matches).
- P04_thigh, P05_shin: `check wire channel ... KNOWN ... 3.20 mm (min 10.00) pinned 3.2 +-0.05` (L1, as base).
- assembly_view: `FAIL  P01_pelvis_base x P08_shell 36.3` (same finding as the rim check).

## Assembly view INFO lines (shell, ears, face_board)
- `info battery x face_board 1795.2` (base 979.2: the face board sits lower with face_z_frac 0.42).
- P07_deck x face_board and shield x ear_servo pairs are no longer listed (base 360.0 and 180.0).
- All P08_shell pairs clear (0.0) except the pelvis plate above, including face_board and both ear servos.
- The P10 ear stand-in is not in the overlap table; measured separately (below).

## Numbers (from script runs)
- P08 volume 114893.5 mm3, model 129.6 g (parts_summary.json; its slicer_g 123.2 equals the base value, likely not recomputed: UNVERIFIED).
- P08 STL bbox (trimesh): depth_x 135.16, width_y 172.15, height 120.00 mm.
- P08 print_analysis: wall min 0.00, p5 1.48 mm, area < 1.2 mm 151.3 mm2 (corner rays under-read; p5 is the robust figure).
- Deck envelope: FAIL overlap 2.0 mm3 (base KNOWN 14.3).
- Crown: shell top world z 374.03 mm; ear tip world z 384.41 mm (ear tip 10.38 mm above the shell top; the ear base
  station z_ear drops from 80 to 75 with z_widest 30). Method as in V3/NOTES.md.
- Ear vs shell: 0 mm3 in the wall and inside the outer envelope; nearest ear sample 1.18 mm off the outer skin.
