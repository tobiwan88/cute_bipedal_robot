# B.U.N.N.Y.

**B**ipedal **U**nit with **N**ative **N**eural **Y**ield — a compact (~373.5 mm tall, ~1.63 kg) 3D-printed bipedal robot built for sim-to-real reinforcement learning on a single `ESP32-S31` controller.

<p align="center">
  <img src="docs/images/bunny_render.png" alt="B.U.N.N.Y. 3D CAD assembly render" width="49%" />
  <img src="docs/images/mainboard_render.png" alt="B.U.N.N.Y. 4-layer mainboard PCB render" width="49%" />
</p>

## What does B.U.N.N.Y. mean?

- **Bipedal Unit** — 10 leg DoF (5 per leg: hip yaw, hip roll, hip pitch, knee pitch, ankle pitch) on 12 V `STS3215` serial bus servos plus 2 expressive ear servos (`DM-S0020`), powered by a 3S 2200 mAh LiPo and printed on a Bambu Lab P1S.
- **Native Neural Yield** — An RL locomotion policy trained in MuJoCo ([`track-b-sim/`](track-b-sim/)) and exported to run **natively** on the `ESP32-S31` at 50 Hz (with a 1 kHz IMU loop and 250 Hz servo bus), yielding compliant, natural gait and balance on low-cost position-controlled servos.

## Highlights

### Mechanical & CAD ([`track-a-cad/`](track-a-cad/))
- **Single source of truth ([`config/bunny.json`](config/bunny.json))**: Every dimension, joint limit, CMF colour, and mass item drives both the SolidCraft CAD recipes and the MuJoCo XML model.
- **2-piece pebble shell & expressive details**: `P08a`/`P08b` smooth egg shell (`138 x 176 x 120 mm`, Matte PLA, printed rim down with snug normal supports), 2-tone upright ears (`P10`/`P10i`), 2.0" `ST7789V` IPS face visor, passive paw arms (`P12`), and a cotton-tail pull knob (`P14`) on the rear battery/USB hatch (`P08c`).
- **Intersecting hip axes**: Hip yaw, roll, and pitch axes intersect cleanly (roll 26 mm above pitch, yaw horn 24 mm above roll) with double-shear U-clevises and `P01c` compression caps so leg loads do not pull on servo housing screws.
- **Rug-ready PETG legs**: Thigh (`P04`), shin (`P05`), and foot (`P06`) print flat in PETG for layer-line strength, dressed with rounded PLA leg covers (`P15`), a 15° front toe chamfer, and recessed EPDM foam sole pads.

### 4-Layer Mainboard PCB ([`track-c-hw-fw/mainboard/`](track-c-hw-fw/mainboard/))
- **4-layer EMI stackup (`60 x 90 mm`)**: `SIG+PWR / GND / GND / SIG+PWR` with two unbroken internal `GND` planes (`In1.Cu`, `In2.Cu`) and a heavy rear `VSERVO` copper pour (`B.Cu`) that mounts onto `P07_stack_carrier` with USB-C facing the rear hatch.
- **Dual 1 Mbps servo bus with `Ioff` protection (`U_TX_BUF`, `U_RX_BUF`)**: Two `SN74LV4T125PWR` level-shifting 3-state buffers (`3.3 V <-> 5 V`) with partial power-down protection—zero resistor dividers and zero back-feed onto the data lines.
- **Protected servo power & telemetry (`Q_LOAD`, `U_INA226`, `D_TVS`)**: `IPD50P04P4L-11` P-FET load switch with soft-start (`C_SS`) and a `SERVO_EN` pull-down (reset leaves the robot limp), `SMBJ15A` TVS, `2 mΩ` Kelvin shunt + `INA226` monitor, and a `470 µF` bulk cap.
- **Clean rails, IMU & expansion (`U_BUCK5`, `U_BUCK4`, `U_IMU`, `J_EXT`)**: Dual `TPS62933` bucks (5 V logic + 4 V ears), dedicated `AP2112K-3.3` LDO for `3V3_BRD` (alive on both battery and USB-only bench power), `LSM6DSV16X` 6-axis IMU on 1 kHz SPI3, 8-pin `ST7789V` LCD header, Qwiic I2C, and a `2x8` extension header.

## Documentation

| Area | Document | Summary |
|---|---|---|
| Mechanical / CAD | [docs/CAD.md](docs/CAD.md) | Config-driven SolidCraft parts, intersecting hip axes, flat-printed PETG/PLA design |
| Electronics / PCB | [docs/ELECTRONICS.md](docs/ELECTRONICS.md) | 4-layer `60 x 90 mm` mainboard, power protection, dual 1 Mbps `Ioff` servo bus |
| Sim & Training Loop | [docs/SIM_TRAINING_LOOP.md](docs/SIM_TRAINING_LOOP.md) | Two-loop curriculum (Loop 1 critic + Loop 2 DrEureka DR probe) and INT8 export |
| Firmware | [docs/FIRMWARE.md](docs/FIRMWARE.md) | C11 `fw-common` libraries (`bny_policy`, `sts_bus`, `bny_link`) and ESP-IDF bring-up plan |
| Assembly & Decisions | [docs/ASSEMBLY.md](docs/ASSEMBLY.md), [docs/DECISIONS.md](docs/DECISIONS.md) | Step-by-step assembly guide and engineering decision log |

## Repository Layout

| Path | Content |
|---|---|
| [`config/`](config/) | Single source of truth (`bunny.json`, `requirements.json`, `power.json`) |
| [`track-a-cad/`](track-a-cad/) | SolidCraft recipes and generators ([README](track-a-cad/README.md)) |
| [`track-b-sim/`](track-b-sim/) | MuJoCo model generator, stand test, PPO RL env ([README](track-b-sim/README.md)) |
| [`track-c-hw-fw/`](track-c-hw-fw/) | Firmware libraries, servo bench tool, 4-layer KiCad mainboard ([mainboard](track-c-hw-fw/mainboard/README.md)) |
| [`tools/`](tools/) | CAD assembly viewer/checks, Blender animation scripts, mass/power calculators |
| [`docs/`](docs/) | Design spec, engineering decisions ([DECISIONS.md](docs/DECISIONS.md)), assembly guide, renders |
| [`.agents/skills/`](.agents/skills/) | Area-specific agent skills, submodule of [tobiwan88/skills](https://github.com/tobiwan88/skills) (`.claude/skills` symlinks to them) |

## Setup (macOS)

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
scripts/check.sh            # quick gate; --full adds the SolidCraft build and the assembly view
```

## Common Commands

| Area | Command |
|---|---|
| CAD build | `.venv/bin/python .agents/skills/solidcraft-cad/scripts/sc_build.py` (needs SolidCraft) |
| CAD assembly | `.venv/bin/python tools/cad/assembly_view.py` (`mjpython ... --view` for the viewer) |
| Sim | `cd track-b-sim && python gen_mjcf.py && python stand_test.py` |
| Firmware | `cd track-c-hw-fw/fw-common && make test` |
| Servo bench | `python track-c-hw-fw/bench/sts_bench.py --selftest` |
| PCB review | `python3 .agents/skills/kicad-review/scripts/review.py --doctor` |

Generated outputs (`track-a-cad/out`, `track-a-cad/sc`, MJCF, ONNX, video frames) are not in git; the commands above regenerate them.
