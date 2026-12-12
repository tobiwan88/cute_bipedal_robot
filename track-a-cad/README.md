# Track A: CAD (SolidCraft)

Parts are generated from `config/bunny.json`. No robot number lives in a recipe: every size is a SolidCraft parameter
named after its config key (`foot.length` -> `foot_length`, see `.agents/skills/solidcraft-cad/scripts/sc_params.py`) or a named expression of them.

## Build
- One part = one recipe `solidcraft/<part>.json`: `params` (config keys), `derived`, `steps` (SolidCraft commands), `checks`.
  Long recipes come from `solidcraft/gen/gen_*.py` (listed in `project.json`; `sc_build.py` runs them first, `--no-gen` skips) and are
  not in git (`solidcraft/.gitignore`). Hand-written: P04, P05, P06, `_link.json` (the P04/P05 template), `assemblies/`.
- `python3 -I .agents/skills/solidcraft-cad/scripts/sc_build.py [part]` runs a recipe with `solidcraft-cli` (no app window needed), saves `sc/<part>.sc`,
  exports `out/<part>.step|.stl`, measures and checks. Parametric rebuild:
  `solidcraft-cli run --in sc/P06_foot.sc --param "legs_ankle_height=26 mm" --out foot.stl`.
- `out/` and `sc/` are generated and not in git. Mass: `.agents/skills/solidcraft-cad/scripts/slice_mass.py` (Bambu Studio CLI); fallback model `print.mass_model`.
  The SolidCraft `eval` mass and URDF inertials use density 1.29: use the MJCF (`gen_mjcf.py`) for simulation.
- Gate rows: PASS, WARN (known deviation, decision id in the text), FAIL.

## Project rules
- `project.json` names the config, work dir and recipes for the skill scripts. Skill: `.agents/skills/solidcraft-cad`.
- Frames: +X forward, +Y left, +Z up; link frame = lower axis at origin, link along +Z.
- Servo sizes are UNVERIFIED until servo #1 is measured (body, `axis_from_shaft_end`, M2 grids, rear boss). Then update config,
  regenerate, print P05 + P06 as the fit print before any batch print.
- [P1S print plan](../docs/ASSEMBLY.md). The plate generator reads `print.p1s` and `print.parts` from the config.
  After generation, run `.venv/bin/python -I .agents/skills/solidcraft-cad/scripts/check_3mf.py track-a-cad/out/plates/*.3mf` from the repository root.
  Compare the reported preset names and part list with the plan. Inspect critical support contacts in Preview.
- Clearances come from `print` keys (`clearance`, `slide_clearance`, `m3_clear`, `insert_hole_m3`, `m2_clear`, `friction_plug`).
- Kinematics stay in step with the sim: an axis or link length change is a config change; regenerate the MJCF and run `stand_test.py`.
- Assembly view: `.venv/bin/python tools/cad/assembly_view.py` (reads `assembly.json`; supports `--only`, `--exclude`, `--no-checks`, `--view`; checks in `tools/cad/assembly_checks.py`).
- Every link has a `horn_relief_diameter` (horn screw head would stand proud). URDF masses use density 1.29: take masses from config.

## Parts
P01 pelvis base, P01c yaw servo cap, P04 thigh, P05 shin, P06 foot (right leg mirrored), P08 shell, P09 visor bezel,
P10 ear + P10a hub + P10b cradle, P12 arm + P12a hub, P11a/b bench parts, P13 fit coupon. Not built: P02/P03 hip brackets, P07 deck.

## Head assembly (P08, P09, P10, P12)
Servo power or centering needs the engineer's go (marked below).
1. Print P13 first (PETG, same profile as the shell): arm boss with nyloc pocket, 40 deg ear boss with bores 8.2 / 8.3 / 8.4,
   hubs 8.0 with D-spigots at -0.05 / 0 / +0.05 / +0.1, arm stub. Pick the fits that work, set the `print.*` keys, regenerate.
2. Print: P08 (rim down, snug normal supports inside only), P09 (black, face down), P10 x2 (right mirrored), P10a x2, P10b x2 (right mirrored),
   P12 x2, P12a x2.
3. Hardware: 2 x M3x20 DIN 912 + 2 M3 nyloc (arms); 4 x M2x6 (2 horn screws with d5 washers, 2 bezel screws); 2 ear servos DM-S0020
   (size UNVERIFIED); 4 M3 shell screws. Tools: 2.5 mm hex key, 1.5 mm hex or PH0, pliers for the nylocs.
4. Shell off, upside down. Press the nylocs into the arm boss pockets.
5. Push the ear hubs through the ear bosses from outside. Clip the cradles onto the teardrop pins; slide the servos in, cable through the floor slot.
6. **Engineer's go:** centre both ear servos in firmware. Put the horns on, fix with M2x6 + washer. Keep a 150 mm cable loop per servo.
7. Bezel from inside: tabs behind the wall, ring in the visor opening, lens in its seat, two M2x6.
8. Fit the shell on the pelvis plate with 4 screws from below. Plug the ears on the D-spigots (they break away by hand on purpose).
9. Arms: press P12a into the keyed socket of P12; M3x20 through the arm into the nyloc; tighten until the arm holds a pose and still turns by hand
   over -20..+100 deg.

Later upgrade: driven 2-axis arms (O56). A servo hub replaces P12a on the same D-plug (`arms.interface`); `arms.reserve` keeps the volume behind each boss free.

## Known items
- Servo-dependent numbers are UNVERIFIED (servo #1): body, `axis_from_shaft_end`, M2 grids, `spline_boss_d`, `connector_window`.
- Open: O55 arm skin gap, O62 P08 mesh not watertight, O63 lens rim, O59 ear servo size. See `docs/DECISIONS.md`.
