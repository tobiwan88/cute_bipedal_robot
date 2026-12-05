# Gates

Status per gate (definitions in `.agents/skills/robot-base`). Evidence = a command and its result, or a note with date.
Gate command: `scripts/check.sh` (quick) / `scripts/check.sh --full` (adds CAD export and MJCF regeneration).

| Track | Gate | Status | Evidence / open items |
|---|---|---|---|
| all | starter runs on the MacBook | passed 2026-12-03 | `check.sh --full` OK: stand_test PASS (1615 g, peak knee 0.36 N m, tilt 1.63 deg), env 10 s, ONNX 122.7 KB, fw tests passed, 6 parts exported |
| A | servo #1 measured, config updated | open | body, `axis_from_shaft_end`, M2 grids, rear boss (O3) |
| A + B | actuator qualification (servo #1 + #2) | open | O39: rated and stall torque ratios, 30 min thermal run, loaded speed at 12.6 V / 10.5 V, backlash and spread, 2 buses at 250 Hz; `docs/REVIEW-2026-12-05.md` R8, R9; before the other 9 servos (D14) |
| A | fit print P05 + P06 | open | after servo #1; ankle clearance done (D8, ankle contact +-64.5 deg vs limit 45); foot 30.8 g (D5); knee contact +-112.0 deg vs 110 (D28, 2026-12-04); clevis root strip 32 x 11.08 mm (DFM margin 3.53 at stall, was 0.51); do not print P04/P05 before the rest of O33 (tip cut, pocket-ceiling supports, filled spine) |
| A | full part set P01-P11 | in progress | SolidCraft 2026-12-04: P01, P01c, P04, P05, P06 (30.8 g, D8), P08 shell (123.2 g, depth 130, D9), P11a/b built, `check.sh --full` OK; P02/P03, P07, P10 open; print-review drawings + print analysis in `docs/drawings/` (2026-12-04); drawings stage 2 (2026-12-05): all eight parts draw with 0 `drawing.check` findings on every sheet, datums, joint and hole-position dimensions, notes sheets; tool limits in `docs/drawings/README.md`; two independent stage-1 reviews in `docs/drawings/review/stage1-review.md`, geometry decisions O48-O54 held for the engineer, no geometry changed, STL byte-identical; CAD gate fail-closed 2026-12-04 (`tools/cad/verdict.py`): `check.sh --full` OK, sc_build PASS 24 / KNOWN 2 (knee O18 pinned +-95.8 deg, P08 deck envelope 12.0 mm3); after D28: PASS 26 / KNOWN 1 (deck envelope) / FAIL 0 / UNVERIFIED 0, assembly view PASS 32 |
| A | bunny head parts (D47-D54) | in progress | 2026-12-05 SolidCraft, after D54 (plush ears 34 x 16 x 60, oval arms 44 x 56 at z_frac 0.40, visor 84 x 60): P08 round shell (wall 1.8 along the normal, min 1.800 mm, p5 1.853; slicer 148.8 g, O61), P09 bezel 3.9 g, P10 ear 6.2 g (2 walls 5 %; the proposed 36 x 16 x 66 sliced 7.2 g), P10a 0.9 g, P10b 3.1 g, P12 arm 8.9 g, P12a 0.3 g, P13 fit coupon 14.0 g; `sc_build` head checks (D53) PASS except KNOWN: arm sweep 0.493 mm (O55), bezel rim under the lens seat 0.80 mm (O63); ear sweep 2.602 mm; assembly view PASS 106 / KNOWN 2: arm servo reserve overlaps the P07 deck plate 127.9 mm3 per side (O56, pivot moved up), arm vs legs 24.03 mm, press fits within print.friction_plug; open: P08 STL not watertight (O62, now 6 non-manifold edges at the crown cap and the left arm pad, B-rep closed: `stl_check` FAILS P08), ear servo and screw sizes UNVERIFIED until P13 is printed, driven arms O56; MuJoCo visual of P08 is the coarser `out/view/` copy (gate export over the 200000-face STL limit) |
| B | stand / squat | passed 2026-12-03 | `stand_test.py` RESULT: PASS |
| B | sysID-fitted actuators | open | needs bench logs (`servo-sysid`); sim has no torque-speed envelope (O41, REVIEW R10) |
| B | walking policy | open | stack proposal O13 (RSL-RL PPO on Mac, then mjlab on GPU); trainer not in repo; `stedgeai` not run |
| C | fw-common host libs | passed 2026-12-03 | `make test`: link 110 + 190 us / 50 Hz cycle; bus 1160 us budget per leg |
| C | main board pin map + schematic | in progress | D29 board decided, BOM `track-c-hw-fw/bom.csv` (`bom_total.py`), power `power_harness.py` OK; S31 pin map decided (D30), netlist v2 drafted in `track-c-hw-fw/mainboard/`, schematic open and to take O42 (REVIEW R1-R6) in; Nucleo `pinmap.md` is fall-back only |
| C | main board layout + order | open | 2-layer JLC PCBA, DRC 0, fab preview checked by the engineer |
| all | bench bring-up, one leg on P11 | open | STS register table UNVERIFIED |

## ECAD tooling (P0)

| Track | Gate | Status | Evidence / open items |
|---|---|---|---|
| C | Tool integration | passed 2026-12-04 (schematic) | `--doctor` OK: kicad-cli 10.0.7, kcr/kicad-monkey/wn-geometer 2026.12.4 in `.venv-ecad`; all wrapper flags exist in both CLIs; empty fixture `--layout`: DRC failure (exit 5) reported as FAIL; selftest 5/5 |
| C | Connectivity parity | in progress | `review.py --qualify` (fixture `kicad-review/assets/fixtures/rdiv`): ERC 0, parity PASS (4 nets), intent PASS; wrong-connection variant fails intent only. Open: hierarchical sheet, PCB parity, shield schematic + approved pin contract |
| C | Electrical release | open | relevant open decisions; ERC/DRC and independent review |
