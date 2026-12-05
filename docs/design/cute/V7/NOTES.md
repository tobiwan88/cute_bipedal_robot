# Cute variant V7 "Big face"

Look study only: config values varied, nothing decided. Base commit d1b94a8.

## Config diff (config/pebble_walker.json)
| key | base | V7 |
|---|---|---|
| shell.width_y | 164 | 172 |
| shell.depth_x | 130 | 136 |
| shell.face_z_frac | 0.47 | 0.42 |
| shell.face_facet | [96, 70] | [108, 80] |
| shell.face_facet_depth | 4 | 5 |
| shell.visor | [80, 58] | [92, 66] |
| shell.visor_r | 20 | 28 |
| shell.camera_offset_z | -20 | -24 |
| ears.shape | box | ellipsoid |
| ears.size | [30, 6, 50] | [34, 8, 64] |
| ears.tilt_out_deg | 0 | 8 |
| ears.rise | 0 | -8 |

gen_shell.py sections: z [0, 20, 40, 50.4, 80, 100, 112, 120], A [62.3, 66.6, 68.0, 67.7, 61.6, 49.6, 34.9, 18.5],
B [79.8, 84.5, 86.0, 85.7, 77.9, 62.7, 44.1, 23.5].

## Verdicts
- `tools/cad/sc_build.py`: PASS 30, KNOWN 2, FAIL 1, UNVERIFIED 0 -> `sc_build: FAILED`
  - FAIL P08_shell `check P07 deck plate + 15 mm parts: FAIL overlap 0.0 mm3 (max 0.5)  requirement met but marked known (...): drop the known note`
    = the deck envelope now clears the inner skin; the FAIL is the stale KNOWN pin (14.3 mm3) in the generator, not a clash.
  - KNOWN P04/P05 wire channel 3.20 mm (pinned, L1; unchanged by the variant)
- `tools/cad/assembly_view.py`: PASS 32, FAIL 0, KNOWN 0, UNVERIFIED 0 -> `assembly_view: OK`
  - shell: clear against battery, deck, nucleo, shield, face_board, both ear servos (0.0 mm3)
  - info (placeholder boxes): battery x face_board 3699.2 mm3 (lower, taller face board), shield x l/r_ear_servo 54.0 mm3
  - the P10 ear stand-ins are not in the overlap list of assembly_view.py

## Numbers (script runs)
- P08 volume 113697.6 mm3 (parts_summary.json), model 128.7 g PLA 2w15
- P08 STL bbox (trimesh): depth x 134.83, width y 172.02, height z 120.00 mm; watertight
  (depth below 136: the face flat cuts the front)
- print_analysis.py P08: wall min 0.01, p5 1.29 mm, area < 1.2 mm 966.2 mm2, overhang 12778.4 mm2, bridge 36.3 mm
- crown (scratch script mirroring the assembly_view ear formula): shell top 120.00, ear tip 135.38 (shell frame),
  ear tip +15.38 mm above the shell top; world: shell top 374.03, ear tip 389.41 mm above the floor
- ear vs shell outer hull: no ear surface sample inside the hull, closest gap 0.09 mm (ears touch)
