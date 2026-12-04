# Technical drawings and print analysis

Generated, do not edit: `tools/cad/sc_drawings.py` (SolidCraft drawings, PDF + SVG) and `tools/cad/print_analysis.py` (this table, `print_analysis.json`, the PNG maps). Source: `track-a-cad/out/*.stl` and `track-a-cad/sc/*.sc` at commit `e17b033`.

Thickness = ray from the surface along the inward normal (area-uniform samples, also the PNG maps; `face_centre_min_mm` in the JSON is the per-face value from the face centres). A ray that ends at a sharp corner or a thin edge under-reads, so `min` is often a corner artefact: read `p5`. Thresholds: 1.2 mm = 3 perimeters at a 0.4 nozzle; perimeter-only wall = 2 x (outer + (walls - 1) x inner line width) of the slicer profile; print.wall from config. Overhang: down-facing faces steeper than 45 deg from vertical in the print orientation, build plate excluded. Bridge span = short side of a flat ceiling region (estimate). Layer vs load: in-layer when the main stress runs square to the print-up axis (load cases from the DFM report 2026-12-03). Knee: the links touch at -95.8 / 95.8 deg in the leg assembly (joint.find_limits), config limit [0.0, 110.0] deg: open decision O18 (D10 chamfer stopped, docs/DECISIONS.md); P04/P05 are drawn as built.

| Part | Orient (bed face) | Min / p5 wall mm | Area < 1.2 mm | Area < perim. wall | Overhang mm2 | Max bridge mm | 1st layer mm2 | Height mm | Thinnest tall feature | Layer vs load | Sliced g | drawing.check | Files |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| P01_pelvis_base | z_up (-Z face) | 0.91 / 2.41 | 13.5 | 14856.1 (< 3.54) | 27.5 | 1.5 | 17322.7 | 36.2 | h 12.0 / t 3.0 = 4.0 at [-13.5, 75.6, 8.7] | across layers: yaw pocket wall / boss column, leg load | 72.9 | sheet1: 0 findings | [pdf](P01_pelvis_base.pdf) [svg](P01_pelvis_base.svg) [thick](P01_pelvis_base_thickness.png) [overhang](P01_pelvis_base_overhang.png) |
| P01c_yaw_servo_cap | z_up (-Z face) | 2.79 / 3.0 | 0.0 | 0.0 (< 2.64) | 0.0 | 0.0 | 1266.9 | 11.0 | none | all in-layer | 5.6 | sheet1: 0 findings | [pdf](P01c_yaw_servo_cap.pdf) [svg](P01c_yaw_servo_cap.svg) [thick](P01c_yaw_servo_cap_thickness.png) [overhang](P01c_yaw_servo_cap_overhang.png) |
| P04_thigh | x_down (+X face) | 0.0 / 2.5 | 234.5 | 9584.6 (< 2.64) | 3359.6 | 38.0 | 3253.0 | 32.0 | h 32.0 / t 2.5 = 12.8 at [0.0, 19.0, 46.2] | all in-layer | 31.3 | sheet1: 0 findings; sheet2: 0 findings | [pdf](P04_thigh.pdf) [svg](P04_thigh.svg) [svg 2](P04_thigh_sheet2.svg) [thick](P04_thigh_thickness.png) [overhang](P04_thigh_overhang.png) |
| P05_shin | x_down (+X face) | 0.0 / 2.5 | 246.0 | 9705.1 (< 2.64) | 3359.6 | 38.0 | 3253.0 | 32.0 | h 32.0 / t 2.5 = 12.8 at [0.0, 19.0, 46.2] | all in-layer | 31.3 | sheet1: 0 findings; sheet2: 0 findings | [pdf](P05_shin.pdf) [svg](P05_shin.svg) [svg 2](P05_shin_sheet2.svg) [thick](P05_shin_thickness.png) [overhang](P05_shin_overhang.png) |
| P06_foot | z_up (-Z face) | 1.81 / 4.5 | 0.0 | 78.5 (< 2.64) | 6459.9 | 59.0 | 824.1 | 41.0 | none | across layers: foot tab bending, lateral load at the tab root | 30.8 (35.0 w/ sup.) | sheet1: 0 findings | [pdf](P06_foot.pdf) [svg](P06_foot.svg) [thick](P06_foot_thickness.png) [overhang](P06_foot_overhang.png) |
| P08_shell | z_up (-Z face) | 0.01 / 1.44 | 149.9 | 60364.7 (< 1.74) | 11540.2 | 36.2 | 1108.4 | 120.0 | h 46.1 / t 1.6 = 28.8 at [60.3, 4.3, 42.2] | across layers: shell wall, handling / drop on the crown | 123.2 (257.1 w/ sup.) | sheet1: 0 findings; sheet2: 0 findings | [pdf](P08_shell.pdf) [svg](P08_shell.svg) [svg 2](P08_shell_sheet2.svg) [thick](P08_shell_thickness.png) [overhang](P08_shell_overhang.png) |
| P11a_bench_clamp | y_down (-Y face) | 2.43 / 6.8 | 0.0 | 2.0 (< 3.54) | 733.3 | 20.4 | 3468.4 | 34.0 | none | all in-layer | 62.6 | sheet1: 0 findings | [pdf](P11a_bench_clamp.pdf) [svg](P11a_bench_clamp.svg) [thick](P11a_bench_clamp_thickness.png) [overhang](P11a_bench_clamp_overhang.png) |
| P11b_bench_leg_mount | z_up (-Z face) | 3.0 / 3.0 | 0.0 | 3444.5 (< 3.54) | 440.8 | 20.4 | 5133.5 | 38.0 | h 12.0 / t 3.0 = 4.0 at [-9.1, 15.6, 12.1] | across layers: leg weight on the socket block | 43.4 | sheet1: 0 findings | [pdf](P11b_bench_leg_mount.pdf) [svg](P11b_bench_leg_mount.svg) [thick](P11b_bench_leg_mount_thickness.png) [overhang](P11b_bench_leg_mount_overhang.png) |

Worst feature per part (thinnest 1 % of the samples, median position in the part frame, and the widest ceiling):

- **P01_pelvis_base**: thinnest at [-24.5, -0.0, 9.4] (p5 2.41 mm); widest flat ceiling span 1.5 mm x 6.7 at print z 5.0; supports in config: none.
- **P01c_yaw_servo_cap**: thinnest at [-38.4, -2.5, 1.5] (p5 3.0 mm); no flat ceiling; supports in config: none.
- **P04_thigh**: thinnest at [12.6, 0.1, -9.8] (p5 2.5 mm); widest flat ceiling span 38.0 mm x 49.0 at print z 28.56; supports in config: none.
- **P05_shin**: thinnest at [12.6, -1.0, -9.8] (p5 2.5 mm); widest flat ceiling span 38.0 mm x 49.0 at print z 28.56; supports in config: none.
- **P06_foot**: thinnest at [-2.0, 23.2, 1.2] (p5 4.5 mm); widest flat ceiling span 59.0 mm x 85.0 at print z 2.0; supports in config: build plate only, under the pad pocket.
- **P08_shell**: thinnest at [42.1, 18.3, 72.2] (p5 1.44 mm); widest flat ceiling span 36.2 mm x 46.3 at print z 118.4; supports in config: tree, inside only (rim down).
- **P11a_bench_clamp**: thinnest at [42.3, -1.5, 5.5] (p5 6.8 mm); widest flat ceiling span 20.4 mm x 29.2 at print z 27.2; supports in config: none.
- **P11b_bench_leg_mount**: thinnest at [-2.6, 1.8, 11.0] (p5 3.0 mm); widest flat ceiling span 20.4 mm x 20.4 at print z 32.0; supports in config: none.

Load cases and verdicts are in `print_analysis.json` (`loads`). Numbers only: the DFM reviewer judges reinforcements.
