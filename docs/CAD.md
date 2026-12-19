# Mechanical & CAD (`track-a-cad/`)

B.U.N.N.Y.'s mechanical design is config-driven in SolidCraft (`track-a-cad/solidcraft/`) and verified against MuJoCo kinematics (`tools/cad/`). For build recipes and assembly steps, see [track-a-cad/README.md](../track-a-cad/README.md) and [docs/ASSEMBLY.md](ASSEMBLY.md).

## Design Principles
- **Single source of truth ([`config/bunny.json`](../config/bunny.json))**: All dimensions, joint limits, print clearances, CMF colours, and mass items live in one JSON file. SolidCraft recipes read them as parameters, and `track-b-sim/gen_mjcf.py` generates the matching simulation model.
- **Coordinate frame**: Right-handed, `+X` forward (face visor), `+Y` left, `+Z` up.
- **Vertical stack (neutral pose)**: Ankle axis `26.0 mm`, knee axis `117.8 mm`, hip pitch axis `209.5 mm`, hip roll axis `235.5 mm`, pelvis floor `259.5 mm`, shell crown `373.5 mm` (excl. ears).

## Key Architectural Features
- **Intersecting hip axes (`P01`–`P03`)**: Hip yaw (`Z`), roll (`X`), and pitch (`Y`) axes intersect cleanly (`roll` 26 mm above `pitch`, `yaw` horn 24 mm above `roll`). `P01c` yaw servo caps load the pelvis in compression rather than pulling on M2 housing screws.
- **Double-shear box-spine legs (`P04`, `P05`, `P06`)**: Printed flat in PETG so bending loads run along layer lines. Every leg joint wraps both sides of the dual-shaft `STS3215` (horn side + rear `MF105ZZ` idler/hub), with `P15` rounded Matte PLA covers.
- **Rug-ready feet (`P06`)**: `96 x 58 mm` footprint with a `15°` front toe chamfer and a `2.0 mm` recessed pocket for `3.0 mm` stick-on EPDM foam pads.
- **2-piece pebble shell (`P08a`/`P08b`) & expressive features**: `138 x 176 x 120 mm` smooth egg shell printed on the `x = 0` rim in Matte PLA with snug normal supports, housing the 2.0" `ST7789V` face visor, 2-tone upright ears (`P10`/`P10i`) on `P07b`, passive paw arms (`P12`), and rear battery/USB hatch (`P08c`) with cotton-tail pull (`P14`).
- **4-layer board carrier (`P07_stack_carrier`)**: 1-piece PETG carrier bolting to `P01` from above, holding the `60 x 90 mm` mainboard at `z = 52 mm` above the `3S 2200 mAh` LiPo bay.

## Verification Pipeline
- **Part build & checks**: `.venv/bin/python .agents/skills/solidcraft-cad/scripts/sc_build.py [part]`
- **Assembly, GLB & overlap checks**: `.venv/bin/python tools/cad/assembly_view.py`
- **Slicer mass fit**: `.agents/skills/solidcraft-cad/scripts/slice_mass.py` (Bambu Studio CLI, P1S 0.4 mm profile)
