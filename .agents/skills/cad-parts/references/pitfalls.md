# CAD parts: pitfalls

Status and decision ids in this table are history; the current state is in `docs/GATES.md` and `docs/DECISIONS.md`.

| Symptom | Cause | Fix |
|---|---|---|
| Ankle servo end hits the foot floor | ~16 mm sweep radius, ~3 mm floor left | done: ankle height 26 (D8), contact +-64.5 deg |
| Horn screw head proud of link | relief hole missing or too small | `horn_relief_diameter` relief in every link |
| P06 heavier than budget | solid plate estimate | DFM cut-outs (done: 29.9 g sliced) |
| Link cradle hits the foot at 0 deg | cradle below the axis too big | trim to sweep radius + 0.5 |
| Shin rubs the foot | sweep relief narrower than the clevis gap | relief spans the full gap |
| Thin part mass too low | volume x density ignores walls | slicer mass or calibrated mass model |
| Unitless parameter rejected | SolidCraft needs `unit: ""` | set it in sc_params |
| URDF masses wrong | URDF inertials use default density 1.29 | take masses from config, not the URDF |
| Drawing note missing from the PDF | a note over 20 000 curves is dropped silently | one note per line (sc_drawings does it) |
| No hole callout | `drawing.hole_callout` not supported in this SolidCraft build (issue #4896) | radial dimension with override text |
| P08 section hatch fails | open fill loop at x 0 / z 40 | section moved to x 30, stated on the sheet |
| Knee stops early (after D8) | shin clevis bridge hits the thigh cradle wall at 95.8 deg; a 0.5 g chamfer gives 98 | done: D28 gap 6 + chamfer 5 x 5 + clevis skirt 8, contact +-112.0 deg |
| Toe-in collision at hip yaw -20 deg | feet too wide / hip spacing | check clearance in sim collision or CAD; spec says 7 mm |
