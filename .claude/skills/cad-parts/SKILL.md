---
name: cad-parts
description: Use for track A mechanical work on Pebble-Walker - CadQuery parts in track-a-cad/pw_parts.py (P01 pelvis, P04/P05 links, P06 foot, P11 bench stand), new parts (P02/P03 hip brackets, P07 deck, P08-P10 shell), servo measurement updates, print settings, fit prints, part mass vs budget, STEP/STL export, Onshape hand-off. Read robot-base first.
---

# CAD parts (track A)

Read `robot-base`. Generator: `track-a-cad/pw_parts.py`; output `track-a-cad/out/` (STEP + STL, generated).
Run: `cd track-a-cad && ../.venv/bin/python pw_parts.py [P05 P06]`, which prints bbox and mass per part.

## Rules
- Every dimension comes from config (`servo_sts3215`, `print`, `link`, `foot`, `pelvis`, `shell`, `deck`); a literal in
  the generator is a bug unless it is a fillet or a cosmetic radius with a comment (review).
- Frames follow the spec: +X forward, +Y left, +Z up; link frame = lower axis at origin, link along +Z (`pw_parts.py` docstring).
- Servo numbers are UNVERIFIED until servo #1 is measured: body, `axis_from_shaft_end`, M2 grids, rear boss diameter.
  Update config, regenerate, print P05 + P06 as the fit print before any batch print (gate A1).
- Rear boss diameter decides the idler: MF105ZZ, F684ZZ or printed hub; record the choice in `docs/DECISIONS.md`.
- Double shear on every leg joint: horn side 4x M3 on the bolt circle + relief hole, idler side bearing (review).
- Leave >= `print.wire_channel` under every servo pocket for the bottom-exit 5264 sockets (review).
- Print flat so bending runs along layers; 0.2 mm layers, 4 walls, 35 % gyroid, M3 heat-set inserts (spec section 3).
- Clearances: `print.clearance` per side on pockets; hole sizes from `print` (`m3_clear`, `insert_hole_m3`, `m2_clear`).
- Mass: compare each part with `mass_budget_g`; the generator's estimate uses infill, so state the assumption.
  Over budget = an open item with options (cut-outs, thinner walls, lighter infill), not a silent change.
- Each exported STL must be watertight and a single body (check with trimesh or CadQuery `isValid`; add to the gate).
- Kinematics stay in step with sim: a change to an axis position or a link length is a config change that also
  regenerates the MJCF and reruns `stand_test.py` (`sim-mujoco`).
- Onshape parts (P02/P03, shell): keep the STEP export in `track-a-cad/onshape/` with the document link and the config
  values used in a `README`; strip author metadata from the STEP header before commit (privacy check).

## Checks
| Check | Command |
|---|---|
| parts build, bbox, mass | `pw_parts.py` |
| stack and mass budget | `python3 -I tools/calc/stack_check.py` |
| sim still stands after geometry change | `cd track-b-sim && python gen_mjcf.py && python stand_test.py` |
| fit print | engineer's note in `docs/GATES.md` (what fit, what was filed, measured gaps) |

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| Ankle servo end hits the foot floor | ~16 mm sweep radius, ~3 mm floor left | raise `ankle_height` 22 -> 26 mm (v1.4) and regenerate sim + CAD |
| Horn screw head proud of link | relief hole missing or too small | `horn_relief_diameter` relief in every link |
| P06 heavier than budget | solid plate estimate | infill cut-outs; record new mass |
| Toe-in collision at hip yaw -20 deg | feet too wide / hip spacing | check clearance in sim collision or CAD; spec says 7 mm |
