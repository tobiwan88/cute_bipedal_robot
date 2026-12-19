# Cute variant V3 "Chunky paws"

Config variant for the cuteness rating, based on d1b94a8. Nothing here is a decision.

## Config diff (config/pebble_walker.json)
| key | base | V3 |
|---|---|---|
| foot.length | 110 | 96 |
| foot.width | 65 | 58 |
| foot.corner_r | 5 | 16 |
| foot.toe_chamfer_len | 20 | 16 |
| foot.ankle_aft_of_centre | 10 | 8 |
| ears.shape | box | ellipsoid |
| ears.size | [30, 6, 50] | [34, 8, 64] |
| ears.tilt_out_deg | 0 | 8 |
| ears.rise | 0 | -8 |

No shell key changed, so gen_shell.py was not run (P08_shell.json unchanged).

## Verdicts
- `tools/cad/sc_build.py`: `verdicts: PASS 32, KNOWN 3, FAIL 0, UNVERIFIED 0`, `sc_build: OK`
- `tools/cad/assembly_view.py`: `verdicts: PASS 32, FAIL 0, KNOWN 0, UNVERIFIED 0`, `assembly_view: OK`
- `track-b-sim/stand_test.py` (after gen_mjcf.py): `RESULT: PASS`; mass 1565 g, pelvis floor start 260.0 / min 239.1 /
  end 258.9 mm, max torso tilt 1.62 deg, peak knee torque 0.35 N m (stall 2.94). stand_test does not check the foot
  tab margin.

## Non-PASS checks (same as the baseline pins, not caused by the variant)
- P04_thigh and P05_shin: `check wire channel beyond the servo far end ... KNOWN ... 3.20 mm (min print_wire_channel = 10.00) pinned 3.2 +-0.05` (L1)
- P08_shell: `check P07 deck plate + 15 mm parts KNOWN overlap 14.3 mm3 (max 0.5) pinned 14.3 +-1.0` (deck envelope)

## Assembly view INFO lines (shell, ears, face_board)
- `info battery x face_board 979.2`; `info P07_deck x face_board 360.0`; `info shield x l_ear_servo 180.0`, same for r.
- All P08_shell pairs are clear (0.0), including face_board and both ear servos. The P10 ear stand-in is not in the
  overlap table; measured separately (below).
- The NOT_IN_CONFIG line still prints `ear_flap [30.0, 6.0, 50.0]`; the ellipsoid ear is drawn from config `ears`.

## Numbers (from script runs)
- P08 volume 108689.7 mm3, model 123.3 g (track-a-cad/out/parts_summary.json); shell unchanged from the base.
- P08 STL bbox (trimesh): depth_x 129.61, width_y 164.04, height 120.00 mm.
- P08 print_analysis: wall min 0.01, p5 1.45 mm, area < 1.2 mm 152.8 mm2 (corner rays under-read; p5 is the robust figure).
- P06 foot bbox 96.0 x 58.0 x 41.0 mm, 61.5 cm3, model 24.6 g.
- Deck envelope: KNOWN overlap 14.3 mm3 (pin unchanged).
- Crown: shell top world z 374.03 mm (torso origin 260.03 - 6 + STL top 120.00); ear tip world z 389.41 mm
  = ear centre z + sqrt(sum_i (R[2,i] s_i)^2) of the compiled `l_P10_ear` geom at keyframe `stand`; ear tip 15.38 mm
  above the shell top.
- Ear vs shell (ray parity on 0.5 mm z slices, 0.08 grid of the ellipsoid): 0 mm3 in the wall, 0 mm3 inside the outer
  envelope, nearest ear sample 0.50 mm off the outer skin: the ear base touches the skin at its lower tip (sits on it).
