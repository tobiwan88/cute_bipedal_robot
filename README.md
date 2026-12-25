<p align="center"><img src="docs/showcase/hero.webp" alt="B.U.N.N.Y., a small walking robot with bunny ears and a face on its display" width="100%"></p>

# B.U.N.N.Y.

A small 3D-printed bipedal robot: 47 cm to the tip of its ears, ten serial bus servos, an ESP32-S31 and a face.

<p align="center"><img src="docs/showcase/turntable.webp" alt="The robot turning once around" width="420"></p>

| Folder | Content |
|---|---|
| [config](config) | Dimensions and parts catalogue, the source for everything else |
| [track-a-cad](track-a-cad) | Parametric printed parts |
| [track-b-sim](track-b-sim) | MuJoCo model and walking policy |
| [track-c-hw-fw](track-c-hw-fw) | Mainboard and firmware |
| [tools](tools) | BOM, assembly manual and pictures |

```sh
scripts/check.sh                                    # all checks
.venv/bin/python tools/parts/bom.py order           # shopping list
.venv/bin/python tools/cad/build_assembly_manual_html.py   # picture manual
```

Work in progress. The pictures are renderings.

The two pictures in `docs/showcase` are the only generated binaries in git. `tools/cad/render_showcase.py` makes them.

[Public domain](LICENSE).
