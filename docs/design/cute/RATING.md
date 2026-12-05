# Cuteness variants V0-V7 (2026-12-05)

Variant branches (local, not merged): `cute/V1`, `cute/V2`, `cute/V3`, `cute/V4`, `cute/V5`, `cute/v6-all-in`, `cute/V7`, each from d1b94a8
(config diff, regenerated P08 recipe, renders and NOTES.md in `docs/design/cute/<variant>/`). Sheets here: V0..V7 in a 4 x 2 grid.
Rubric: 10 criteria of the baby schema, 100 points (advisor, Opus), scored from the renders only; the shell renders transparent, so
C2 (outline) and C5 (cheeks) are only partly judgeable. Looks are not a gate; the build column is.

| Var | Idea | Score (predicted) | Build result |
|---|---|---|---|
| V0 | baseline, box ears | 44 (48) | gates green |
| V1 | soft round-up, E1 ears | 52 (56) | deck overlap 22.5 mm3 FAIL |
| V2 | big round head (+5 % w/d), low large face, E1 | 58 (66) | deck clear (stale pin only) |
| V3 | chunky paws (foot 96 x 58, r 16), E1 | 55 (61) | all gates green, stand_test PASS |
| V4 | bunny ears first (E2, 42 x 9 x 80), cap 42 x 34 | 54 (57) | all gates green |
| V5 | low cheeks (z_widest 30, plan_n_rim 7) | 54 (68) | pelvis plate cut 35 mm3 FAIL |
| V6 | all-in | 68 (79) | pelvis plate cut 40 mm3 FAIL, STL not watertight |
| V7 | big face | 58 (64) | deck clear; face board x battery 3699 mm3 (placeholders) |

Findings: legs dominate every variant (head about a third of the height; +5 % is hardly visible); the ears and the lower larger face
give most of the gain; V5/V6 rim (plan_n_rim 7) adds little and cuts into the pelvis plate. Advisor pick: V2 head + V3 feet + V4 ears
(gate-clean merge), then thicker plush ears (ears.size y 9 -> ~16-18 mm, new key ears.x_offset) and an opaque shell render (CMF).
