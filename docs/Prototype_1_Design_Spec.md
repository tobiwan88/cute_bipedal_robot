# Prototype 1 Design Blueprint — Pebble-Walker (Concept B) · v1.3 (locked 2026-12-03)

> **Update 2026-12-06 (D24, D13, D29):** the controller is the ESP32-S31-DevKitC-3 on one 2-layer main board. Sections on the Nucleo, the adapter shield, the dual-MCU split and the ESP32-S3-LCD-2 face are history. Current state: `docs/DECISIONS.md`.

> **v1.3 changes:** standing height ≈ 370 mm; hip axes intersect (roll 26 mm above pitch, yaw horn 24 mm above roll); hip yaw −20°/+35°; 49 mm double-shear clevises; P07 becomes a horizontal deck; 74HCT126 + RX dividers; 5 mΩ INA226 shunt; servo power on an off-board harness; servo bus at 250 Hz (IMU 1 kHz, policy 50 Hz). Drawings: PW-DS-013.

This document defines the exact geometry, kinematic chain, 3D-printable CAD part list, dual-MCU architecture, and KiCad adapter shield netlist so **CAD (Track A)**, **MuJoCo-MLX (Track B)**, and **KiCad/Firmware (Track C)** stay 100% synchronized.

---

## 1. Master Kinematic & Proportions Sketch (Units: mm)

```text
          FRONT VIEW                                 SIDE VIEW (15 deg Knee Bend)
     ____________________                             _________________
    /   (o) Camera Prep  \                           /                 \
   |  +----------------+  | <-- 120 mm              | [ESP32-S3 + LCD]  |
  [E] |   2.0" IPS     | [E]    Shell H             |  [Adapter Shield] |
   |  |  (  o    o  )  |  |                         | [Nucleo N657 flat]|
    \ +----------------+ /                          |  [3S LiPo Base]   |
     \__________________/                            \_________________/
       |    120 mm    |                                      |  <-- Hip Pitch
      [HY]          [HY]  <-- Hip Yaw (Z)                   [HP]
      [HR]          [HR]  <-- Hip Roll (X)                   /  95 mm Thigh
      [HP]          [HP]  <-- Hip Pitch (Y)                 /
       |              |                                   [KP] <-- Knee Pitch
       | 95 mm        |                                     \
      [KP]          [KP]                                     \  95 mm Shin
       |              |                                       \
       | 95 mm        |                                      [AP] <-- Ankle Pitch
      [AP]          [AP]                                     __|____
    [======]      [======] <-- 110x65 mm Foot               /_______| 15 deg Toe Chamfer
       ^              ^                                     ^^^^^^^^^ 3 mm EPDM Pad
```

### Coordinate Frame Convention (Right-Handed, Z-Up)
- **+X:** Forward (direction the face screen points)
- **+Y:** Left
- **+Z:** Up
- **Standing Neutral Pose:** Hip Pitch $= -15^\circ$, Knee Pitch $= +30^\circ$, Ankle Pitch $= -15^\circ$ (keeps torso level and avoids knee singularity).

### Vertical Stack at Neutral Pose (v1.3)
| Datum | Height above ground |
| :--- | ---: |
| Ankle axis | 22.0 mm |
| Knee axis | 113.8 mm |
| Hip pitch axis | 205.5 mm |
| Hip roll axis (+26) | 231.5 mm |
| Pelvis floor / yaw horn (+24) | 255.5 mm |
| Shell bottom | ≈ 249.5 mm |
| Shell crown (120 mm shell) | **≈ 370 mm** |
| Centre of mass (budget) | ≈ 182 mm |

- **Axis rule:** hip yaw axis passes through the roll–pitch line; at neutral pose the hip pitch axis is directly above the ankle axis.
- **Mass budget:** ≈ 1,575 g (10× STS3215 550 g, printed legs 260 g, LiPo 185 g, shell 150 g, pelvis + deck 110 g, Nucleo 75 g, hardware 70 g, wiring 60 g, shield + breakouts 55 g, LCD 30 g, ears 20 g, pads 10 g).

---

## 2. Joint & Link Specifications (10-DoF Locomotion + 2-DoF Ears)

| Joint Index | Name | Axis | Range of Motion | Actuator | Notes |
| :---: | :--- | :---: | :---: | :--- | :--- |
| 0 / 5 | L/R Hip Yaw | Z | $-20^\circ$ (toe-in) to $+35^\circ$ (toe-out) | `STS3215` | Vertical in **P01**; toe-in limited by foot collision (7 mm clear at 20°) |
| 1 / 6 | L/R Hip Roll | X | $-25^\circ$ to $+35^\circ$ | `STS3215` | Axis 24 mm below yaw horn; body runs inboard. Highest load (≈0.93 N·m static) — log temperature |
| 2 / 7 | L/R Hip Pitch | Y | $-60^\circ$ to $+60^\circ$ | `STS3215` | Axis 26 mm below roll axis; body horizontal, aft of axis; drives thigh clevis |
| 3 / 8 | L/R Knee Pitch | Y | $0^\circ$ to $+110^\circ$ | `STS3215` | In **P04** cradle; drives shin clevis |
| 4 / 9 | L/R Ankle Pitch | Y | $-45^\circ$ to $+45^\circ$ | `STS3215` | In **P05** cradle; drives foot clevis |
| 10 / 11 | L/R Ear Flaps | X | $-40^\circ$ to $+40^\circ$ | `SCS0009` / `MG90S` | Side-mounted inside upper pebble shell |

---

## 3. Bambu Lab P1S CAD Part List & Structural Rules

### STS3215 Master CAD Reference (Verify on 1 Physical Servo Before Batch Printing)
- **Body Envelope:** $45.23 \times 24.73 \times 35.0\text{ mm}$ ($32\text{ mm}$ main body; $35\text{ mm}$ across top/bottom bosses), mass $55\text{ g}$.
- **Output Axis:** $10.11\text{ mm}$ from shaft end, centered across the $24.73\text{ mm}$ width.
- **25T Horn Interface:** $\varnothing 19.95\text{ mm} \times 4.5\text{ mm}$ thick, 4× M3 holes on a $14\text{ mm}$ bolt circle; include a $\varnothing 7\text{ mm}$ center relief hole in every link for the horn screw head ($1.8\text{ mm}$ proud).
- **Mounting Holes:** 4× M2 on a $20.7 \times 20.5\text{ mm}$ grid (top face) and $24.45 \times 20.5\text{ mm}$ grid (bottom face), shaft-side pair $8.3\text{ mm}$ from output axis.
- **Cable Clearance:** Both 3-pin 5264 bus sockets exit the bottom face—leave $\ge 10\text{ mm}$ of recessed wire channel beneath every servo pocket.

### Structural Print Rules
1. **Link template (v1.3):** servo cradle at the lower end (front/back walls on the M2 grid, 45.6 × 25.1 mm pocket), 38 × 31.8 mm box-section spine, clevis at the upper end with **42 mm inner gap / 49 mm outer** (3.5 mm walls).
2. **Double-Shear Every Leg Joint:** Wrap every link as a U-clevis around both sides of the dual-shaft `STS3215` (front bolted to 25T horn; rear supported by an `MF105ZZ` / `F684ZZ` flanged bearing or printed idler hub).
3. **Flat Print Orientation:** Print `P01`–`P06` flat so bending loads run parallel to layer lines (`0.2 mm` layers, 4 walls, 35% gyroid infill, M3 brass heat-set inserts at structural bolted joints).
4. **No TPU Required:** Feet feature a $2.0\text{ mm}$ bottom recess for stick-on $3.0\text{ mm}$ self-adhesive EPDM/neoprene foam rubber pads ($1.0\text{ mm}$ proud cushion) and a $15^\circ$ front toe chamfer for low-pile rugs.

### Complete Printable Part Tree (11 Unique Parts)

| ID | Part Name | Qty | Material (P1S) | Print Orientation & Key Geometry | Hardware / Notes |
| :---: | :--- | :---: | :--- | :--- | :--- |
| **P01** | **Pelvis Base** | 1 | ASA / PETG HF | Flat. $155 \times 120\text{ mm}$, doubles as shell bottom ring (corner R22). Yaw pockets at $y = \pm 60$, ⌀22 horn holes, $108 \times 36\text{ mm}$ battery bay between them. | 8× M3 heat-set inserts (4 shell, 4 deck standoffs at $\pm 28, \pm 30$) |
| **P02** | **Hip Yaw-to-Roll Bracket** | 2 (L/R) | ASA / PETG HF | Flat. Bolts to Hip Yaw horn ($14\text{ mm}$ BC) and cradles Hip Roll servo in a rigid U-cage. | 2× M3×8 + rear `MF105ZZ` or printed idler hub |
| **P03** | **Hip Roll-to-Pitch Clevis** | 2 (L/R) | ASA / PETG HF | Flat. Double-shear U-bracket linking Hip Roll output to Hip Pitch servo housing. | 4× M3×8 + M2 servo screws |
| **P04** | **Thigh Link ($95\text{ mm}$)** | 2 (L/R) | ASA / PETG HF | Flat. Link template: knee servo cradle (lower), 38 mm spine, 49 mm clevis on hip pitch (upper). | Horn side 4× M3 on $14\text{ mm}$ BC + ⌀7 relief; idler side `MF105ZZ` |
| **P05** | **Shin Link ($95\text{ mm}$)** | 2 (L/R) | ASA / PETG HF | Flat. Same template as **P04**: ankle servo cradle (lower), clevis on knee servo (upper). | Zip-tie slots for bus wire |
| **P06** | **Foot Plate (Rug-Ready)** | 2 (L/R) | ASA / PETG HF | Flat. $110 \times 65 \times 14\text{ mm}$, $15^\circ$ toe chamfer over front $20\text{ mm}$, $104 \times 59 \times 2\text{ mm}$ pad pocket, clevis tabs $42\text{ mm}$ apart. | Ankle axis $22\text{ mm}$ above sole, $45\text{ mm}$ from heel ($10\text{ mm}$ aft of center) |
| **P07** | **Electronics Deck** | 1 | ASA / PETG HF | Flat, **horizontal**. $140 \times 84\text{ mm}$ plate on 4 standoffs $46\text{ mm}$ above **P01**, above the battery. Nucleo-144 ($133.3 \times 70$) lies flat; shield on Zio headers above it. | Nucleo holes per `UM3417` drawing; IMU at robot centre; ST-LINK USB via side hatch |
| **P08** | **Pebble Shell — Front** | 1 | Matte PLA | Front face down or $45^\circ$ with tree supports. $155 \times 135 \times 120\text{ mm}$ pebble profile; bezel for `ESP32-S3-LCD-2`, $\varnothing 15\text{ mm}$ camera cutout, speaker grille. | 4× M2.5 display screws; 2× M2 camera bosses; integrated ear servo mounts |
| **P09** | **Pebble Shell — Rear** | 1 | Matte PLA | Open side down. Rear hatch for power switch and XT30 battery swap; side port for Nucleo ST-LINK USB-C. | 4× M3 screws into **P01** |
| **P10** | **Expressive Ear Flaps** | 2 (L/R) | Matte PLA | Flat. Lightweight hollow pebble-ear paddles bolted to `SCS0009` / `MG90S` micro-servo horns on **P08**. | Mounted symmetrically on upper sides |
| **P11** | **Bench Test Stand** | 1 | PLA / PETG | Simple desk clamp holding **P01** + 1 leg $25\text{ cm}$ off the desk for safe $1\text{ kHz}$ bring-up. | Print first on Day 1 |

---

## 4. Dual-MCU Architecture & Single-Battery Power Tree

### Internal Weight Stacking (Lowest CoM First)
1. **Bottom Layer ($Z = 0$ to $30\text{ mm}$ above hip axis):** `3S 2200 mAh LiPo` ($\sim 185\text{ g}$) strapped horizontally inside the pelvis cradle.
2. **Middle Layer:** `NUCLEO-N657X0-Q` lying **flat** on the **P07** deck (board at $46\text{ mm}$ above shell floor), with the bare **$80 \times 90\text{ mm}$ JLCPCB Adapter Shield** on its Zio headers above it ($\approx 72\text{ mm}$). IMU breakout at the robot centreline.
3. **Front Bezel:** `Waveshare ESP32-S3-LCD-2` (2.0" $240 \times 320$ IPS + ESP32-S3R8) connected to the shield via a single 4-wire JST-XH cable (`5V`, `GND`, `TX`, `RX`), with a $\varnothing 15\text{ mm}$ camera cutout directly above it (routed later to the Nucleo's onboard FPC camera port).
4. **Top/Sides:** 2× micro-servo ear flaps + optional $28\text{ mm}$ speaker.

### Power & Data Block Diagram (v1.3 — servo power off the shield)
```text
[3S LiPo 11.1-12.6V] --> [XT30 + 15A Fuse + Switch] --> [INA226, 5 mOhm shunt (16 A)] --> [18 AWG harness] --> [L / R leg 5264 leads]
                                                              |
                                          +-------------------+-------------------+
                                          v                                       v
                                  [Buck #1: 5V 3A]                         [Buck #2: 5V 2A]
                                  (clean logic)                            (ears, noisy)
                                     |        |                                   |
                       E5V --> [NUCLEO-N657X0-Q]  [ESP32-S3-LCD-2]          [2x ear servos]
                                 |   |   |   \_____ UART 2 Mbps COBS+CRC16 ____/
                     SPI 1 kHz --+   |   +-- 2x USART + DIR --> [74HCT126 + 10k/20k RX dividers] --> DATA (1 Mbps half-duplex)
              [ICM-42688-P]          +-- I2C --> [INA226]
```
- **Loop rates:** IMU + estimator 1 kHz; servo sync-write / sync-read 250 Hz per bus (≈1.25 ms busy per cycle at 1 Mbps, return delay = 0); policy 50 Hz.

### Inter-MCU UART Protocol ($2\text{ Mbps}$, COBS + CRC16, $50\text{ Hz}$)
- **ESP32-S3 $\rightarrow$ STM32N6 (`CmdPacket`, 16 bytes):** `vx`, `vy`, `yaw_rate`, `mode` (Stand / Walk / Sit / E-Stop), `ear_target[2]`.
- **STM32N6 $\rightarrow$ ESP32-S3 (`TelemPacket`, 32 bytes):** `pitch`, `roll`, `yaw_rate`, `battery_v`, `current_a`, `fall_flag`, `robot_state`.
- **Watchdog:** If STM32N6 receives no valid `CmdPacket` for $> 200\text{ ms}$, it zeros velocity commands and holds a balanced stance.

---

## 5. KiCad ST Zio / Arduino Uno V3 Netlist ($80 \times 90\text{ mm}$ 2-Layer Shield)

*Plugs into the `NUCLEO-N657X0-Q` ST Zio / Arduino Uno V3 headers (`CN7`, `CN8`, `CN9`, `CN10`). Verify exact STM32N657 port mappings in STM32CubeMX against `UM3417` before final Gerber export.*

| Shield Function | Breakout / Connector | Zio / Arduino Header Signal | Notes |
| :--- | :--- | :--- | :--- |
| **Clean 5 V Power In** | Buck #1 (`5V_LOGIC`) | `CN8` Pin 9 (`E5V` / `5V_EXT`) + `GND` | Set Nucleo power jumper to `E5V` when untethered |
| **IMU ($1\text{ kHz}$ SPI)** | `ICM-42688-P` Breakout | `D13` (`SCK`), `D12` (`MISO`), `D11` (`MOSI`), `D10` (`CS`) | Powered from Nucleo `3V3` pin; add `D9` for `IMU_INT1` |
| **Battery Monitor (I2C)** | `INA226` Breakout | `D15` (`I2C_SCL`), `D14` (`I2C_SDA`) | Powered from `3V3`; **replace R100 shunt with $5\text{ m}\Omega$ 2512**; Kelvin sense lines only on shield |
| **Left Leg Bus ($1\text{ Mbps}$)** | `74HCT126` Gate A/B $\rightarrow$ Molex 3-pin | USART not shared with ST-LINK VCP (check `UM3417`), `D2` (`DIR_L`) | $10\text{ k}\Omega$ pull-up to `5V` on DATA; RX via $10\text{ k}/20\text{ k}$ divider; $10\text{ k}$ pull-down on DIR |
| **Right Leg Bus ($1\text{ Mbps}$)** | `74HCT126` Gate C/D $\rightarrow$ Molex 3-pin | `CN9` Zio `UART2_TX`, `UART2_RX`, `D3` (`DIR_R`) | Same divider + pull-down; 250 Hz cycle ≈ 1.25 ms busy |
| **ESP32-S3 Link ($2\text{ Mbps}$)** | `JST-XH` 4-pin (`5V`, `GND`, `TX`, `RX`) | `CN10` Zio `UART3_TX`, `UART3_RX` | Cross `TX <-> RX` to ESP32-S3; powered by `5V_LOGIC` |
| **Ear Servos (2× PWM)** | 2× 3-pin $2.54\text{ mm}$ Servo Headers | `D5` (`EAR_L_PWM`), `D6` (`EAR_R_PWM`) | Power pins fed by **Buck #2** (`5V_SERVO`), shared `GND` |
| **12 V Servo Power Bus** | `XT30` $\rightarrow$ 15 A Fuse $\rightarrow$ shunt $\rightarrow$ 18 AWG harness $\rightarrow$ 2× Molex | *Off the shield* | Shield carries only buck inputs (fused tap) and shunt sense lines || **Test Points** | Pads per bus | `TX`, `RX`, `DIR` + 3-pin sniffer header | For USB-TTL bus debugging |
