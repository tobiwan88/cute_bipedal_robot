# Cute variant V1 "Soft round-up"

Look study only: config values varied, nothing decided. Base commit d1b94a8.

## Config diff (config/pebble_walker.json)
| key | base | V1 |
|---|---|---|
| shell.plan_n_high | 2.5 | 2.2 |
| shell.crown_exp | 2.3 | 2.5 |
| shell.cap_d | [47, 37] | [40, 32] |
| shell.visor_r | 20 | 24 |
| shell.face_facet_depth | 4 | 5 |
| ears.shape | box | ellipsoid |
| ears.size | [30, 6, 50] | [34, 8, 64] |
| ears.tilt_out_deg | 0 | 8 |
| ears.rise | 0 | -8 |

gen_shell.py sections: z [0, 20, 40, 56.4, 80, 100, 112, 120], A [62.3, 64.3, 65.0, 64.5, 60.1, 49.8, 36.2, 16.0],
B [79.8, 81.5, 82.0, 81.4, 75.9, 62.8, 45.7, 20.0].

## Verdicts
- `tools/cad/sc_build.py`: PASS 30, KNOWN 2, FAIL 1, UNVERIFIED 0 -> `sc_build: FAILED`
  - FAIL P08_shell `check P07 deck plate + 15 mm parts: FAIL overlap 22.5 mm3 (max 0.5)  moved off the pin 14.3 +-1.0`
  - KNOWN P04/P05 wire channel 3.20 mm (pinned, L1; unchanged by the variant)
- `tools/cad/assembly_view.py`: PASS 32, FAIL 0, KNOWN 0, UNVERIFIED 0 -> `assembly_view: OK`
  - shell: clear against battery, deck, nucleo, shield, face_board, both ear servos (0.0 mm3)
  - info (placeholder boxes, unchanged by the variant): battery x face_board 979.2, P07_deck x face_board 480.0,
    shield x l/r_ear_servo 126.0 mm3
  - the P10 ear stand-ins are not in the overlap list of assembly_view.py

## Numbers (script runs)
- P08 volume 110321.9 mm3 (parts_summary.json), model 125.1 g PLA 2w15
- P08 STL bbox (trimesh): depth x 129.62, width y 164.01, height z 120.00 mm; watertight
- print_analysis.py P08: wall min 0.01, p5 1.39 mm, area < 1.2 mm 135.3 mm2, overhang 11615.0 mm2, bridge 31.5 mm
- crown (scratch script mirroring the assembly_view ear formula): shell top 120.00, ear tip 135.38 (shell frame),
  ear tip +15.38 mm above the shell top; world: shell top 374.03, ear tip 389.41 mm above the floor
- ear vs shell outer hull: no ear surface sample inside the hull, closest gap 0.61 mm (ears touch, do not sink or float)
