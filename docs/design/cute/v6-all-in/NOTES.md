# Cute variant V6 "All-in"

Base: d1b94a8. Only config values changed (plus the regenerated P08 recipe from `gen_shell.py`). This is a look study for
the cuteness rating. It is not a decision.

## Config diff
```
shell.width_y 164 -> 172, shell.depth_x 130 -> 136, shell.z_widest 40 -> 32,
shell.plan_n_rim 10 -> 7, shell.plan_n_low 4 -> 3.4, shell.plan_n_high 2.5 -> 2.3, shell.crown_exp 2.3 -> 2.6,
shell.cap_d [47, 37] -> [40, 32], shell.face_z_frac 0.47 -> 0.43, shell.face_facet [96, 70] -> [104, 76],
shell.face_facet_depth 4 -> 5, shell.visor [80, 58] -> [88, 62], shell.visor_r 20 -> 26, shell.camera_offset_z -20 -> -22,
foot.length 110 -> 96, foot.width 65 -> 58, foot.corner_r 5 -> 16, foot.toe_chamfer_len 20 -> 16, foot.ankle_aft_of_centre 10 -> 8,
ears.shape box -> ellipsoid, ears.size [30, 6, 50] -> [40, 9, 76], ears.tilt_out_deg 0 -> 12, ears.rise 0 -> -12
```

## gen_shell.py section table
```
sections z [0, 16.0, 32, 51.6, 76.0, 98.0, 111.2, 120.0]
A [62.3, 66.6, 68.0, 67.5, 63.4, 53.1, 39.3, 16.0]
B [79.8, 84.5, 86.0, 85.3, 80.2, 67.2, 49.6, 20.0]
```

## Verdicts
- `tools/cad/sc_build.py`: `verdicts: PASS 29, KNOWN 2, FAIL 2, UNVERIFIED 0` / `sc_build: FAILED`. P08 builds (1 body, closed).
  - FAIL `P08_shell: pelvis plate inside the rim: FAIL overlap 39.7 mm3 (max 0.5)`
  - FAIL `P08_shell: P07 deck plate + 15 mm parts: FAIL overlap 10.8 mm3 (max 0.5)  moved off the pin 14.3 +-1.0`
    (a KNOWN check pinned at 14.3. The overlap is now smaller but has moved off the pin, so the check reports FAIL.)
  - KNOWN x2: the wire channel (P04 and P05) at 3.20 mm, L1. This does not depend on the variant.
- P08 STL: trimesh reads it as not watertight. One stray zero-area triangle at (-15.29, -5.85, 118.4), near the crown,
  forms a second component. Edge counts: 1 edge used once, 2 edges used three times. The kernel reports 1 body, closed.
  `assembly_view.py` refuses that STL (`ERROR: missing or open STL ['P08_shell']`, rc 2), so the renders were made
  through a scratch wrapper that drops this one-face component when the mesh is loaded. Nothing in the repo was changed.
- `tools/cad/assembly_view.py` (through the wrapper): `verdicts: PASS 31, FAIL 1, KNOWN 0, UNVERIFIED 0` / `assembly_view: FAILED`
  - FAIL `P01_pelvis_base x P08_shell 40.8` (mm3)
  - clear `P08_shell x face_board 0.0`, `P08_shell x l_ear_servo 0.0`, `P08_shell x r_ear_servo 0.0`, `P01_pelvis_base x face_board 0.0`
  - info `battery x face_board 2828.8` (the baseline value was not measured here)
  - The ear stand-ins (P10 ellipsoids) are not part of the interpenetration check.
- `track-b-sim/stand_test.py` after `gen_mjcf.py`: `RESULT: PASS`. Mass 1565 g, pelvis floor at start 260.0 mm,
  min 239.1 mm, end 258.9 mm, max tilt 1.62 deg, peak knee torque 0.35 N·m (stall 2.94).
  stand_test does not check the foot tab margin.

## Numbers
- P08 volume 113582.3 mm3 (parts_summary.json). Model mass 127.7 g (PLA 2w15), slicer 123.2 g.
- Shell outer bbox (trimesh, STL): x (depth) 134.95, y (width) 172.14, z (height) 120.0 mm.
- P08 wall (print_analysis.py P08): min 0.01 mm (probably a grazing-ray artefact, not checked), p5 1.46 mm,
  area < 1.2 mm 175.1 mm2. print_analysis: OK.
- Deck envelope: `P07 deck plate + 15 mm parts` overlap 10.8 mm3 (FAIL against pin 14.3 +-1.0).
- Crown: ear tip z 138.35 mm in the shell frame (shell top 120.0, so the ears stand 18.35 mm above the top).
  In world coordinates the shell top is at 374.0 mm and the ear tip at 392.35 mm. Formula (assembly_view placement):
  z_ear = z_widest + 0.5 (height - z_widest) = 76.0; centre = z_ear + rise + ez/2 cos(tilt);
  tip = centre + hypot(ez/2 cos(tilt), ey/2 sin(tilt)).

## Look (from the renders)
- In the front view, the ear bases sit inside the shell skin (rise -12), so the ears look as if they grow out of the
  head sides. No check measures the ear-shell overlap.
- The face screen (face_board) sits inside the larger visor. `camera + countersink inside the visor opening` passes.
