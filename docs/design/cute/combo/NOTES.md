# Combo: V2 head + V3 feet + mini ears + simple arms

Branch `cute/combo` (from cad/integration 381fd35). Config-only change plus the removed stale deck pin in `gen_shell.py`.

- Head (V2): shell width 172, depth 136 (+5 %), softer plan superellipse (3.4 / 2.2), crown_exp 2.5, face lowered (face_z_frac 0.43),
  larger face facet 104 x 76, visor 88 x 62 r24, camera nose below the screen (camera_offset_z -22), hatch r16.
- Feet (V3): 96 x 58, corner r16, toe chamfer 16, ankle 8 aft of centre.
- Ears: mini ellipsoid 38 x 14 x 46, tilt 20 deg, rise -8, crown_t 0.7, x_offset -6 (stand-in, real part P10 later).
- Arms: simple ellipsoid stand-ins (`arms.enabled`), 32 x 20 x 52, rest 12 deg out / 20 deg forward (stand-in, real part P12 and shell boss later).

Checks: sc_build PASS 33 / KNOWN 2 / FAIL 0; assembly_view OK (PASS 32); stand test PASS.
Not checked: arm sweep versus legs, arm versus shell/ears, print_analysis of the new P08.
Renders: `opaque_*` (shell alpha 1.0), `clear_*` (transparent shell).
