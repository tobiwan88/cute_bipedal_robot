# ST3215 vendor CAD against config (2026-12-05)

Source: the Waveshare ST3215 2D drawing (DXF/PDF, WL Zhang 2022/6/8) and 3D model (STEP) the engineer put in `docs/ST3125/`
(not committed: vendor files, public repo). Both are vendor CAD, not a measurement of the part in hand: a MATCH means
"config equals the vendor drawing"; every `servo_sts3215` size stays UNVERIFIED until servo #1 is measured.
Script: `tools/cad/servo_vendor_check.py --dxf ST3215.dxf --step ST3215.step` (read-only, selftest).

```
check                            config      DXF     STEP  verdict
body length                       45.23    45.22    45.22  MATCH DXF=STEP
body width                        24.73    24.72    24.72  MATCH DXF=STEP
body height                       35.00    35.00           MATCH 
main body height                  32.00    32.00           MATCH 
horn axis to nearer end           10.11    10.11    10.11  MATCH DXF=STEP
horn bolt circle                  14.00    14.00           MATCH 
horn diameter                     19.95    19.20    19.20  DIFF -0.75 DXF=STEP
mount grid, wide view (x)         24.45    24.45           MATCH 
mount grid, narrow view (x)       20.70    20.70           MATCH 
mount grid (z)                    20.50    20.50           MATCH 
mount grid to horn axis            8.30     8.30           MATCH 
horn hub / spline boss            10.00             10.60  DIFF +0.60 
servo_vendor_check: 12 checks, 2 DIFF (vendor CAD, not a measurement of the part in hand; servo #1 still decides)
```

## Reading
- Body 45.22 x 24.72, heights 35 / 32, horn axis 10.11 from the nearer end, bolt circle 14, both M2 grids (24.45 and 20.7 mm
  wide, 20.5 deep) and the 8.3 mm offset of the grid to the horn axis: DXF and STEP agree with config.
- `horn_diameter` 19.95 vs vendor 19.20 (DXF = STEP, DXF also shows 18.8): config is 0.75 larger. It feeds the horn relief in
  P04/P05 (`_link.json`), P06 and the assembly view. Probably horn + clearance, but no note says so: engineer's call whether
  19.95 stays as a deliberate clearance or becomes 19.2 + a named clearance key.
- `spline_boss_d` 10.0 vs a Ø10.6 hub on the horn side of the STEP (also Ø10.0 on the opposite face): feeds the pelvis horn
  hole (O52, Ø13 hole, so no clearance problem at 10.6; the spline itself is NOT modelled in the STEP: the output shaft is a
  plain Ø6.0 with a Ø5.2 to 6.2 hub, so PD-3 and O52 still need servo #1).
- Rear side (O3): shaft Ø6.05 stub and Ø8.9 / Ø10 hub on the opposite face, horn-style Ø19.2 disc with centre screw Ø2.6.
  A Ø5 x Ø10 bearing (MF105ZZ) would sit on a Ø10 hub, an F684ZZ (4 x 9) would not; the STEP does not show a bearing seat,
  so O3 stays open until servo #1.
- Not in the vendor files: connector window position (O50), screw lengths (O50), spline (O52), the STS register table
  (the protocol manual points to a per-model memory table that is not included).
- Correction: an earlier chat remark that the output axis sits 9.61 mm from the body end was wrong; the STEP's axis at x = 0 is
  the encoder/motor side, the horn axis is at x = -25.5 and 10.11 from the end, as config says.

## After D46
`horn_diameter` is 19.2 (MATCH); the 0.75 mm sits in the new key `horn_clearance`, relief diameter unchanged (19.95).
