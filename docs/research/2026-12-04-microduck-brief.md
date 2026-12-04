# Brief: Microduck-class cheaper path (2026-12-04)

One brief for every advisor (the opus advisor in this repo, and any other agent the engineer runs in parallel, e.g. Antigravity)
so the answers can be compared. Read-only: do not edit tracked files; scratch work in a temp folder; numbers from scripts or
pages you read, each with an evidence level (`page`, `snippet`, `estimate`); search queries hold technical terms only, no
project or personal details. You gather and recommend; the engineer decides.

## Question
The engineer points at **Microduck**: a bipedal robot of similar size with moving ears, cute, and a screen as the face.
Aim for the **cheaper** way to a walking, cute biped. Is Microduck (or a derivative, or Open Duck Mini v2) a better starting
point than our own Pebble-Walker design, and what would the cheapest sensible build be?

## Engineer's constraints (added 2026-12-04)
- Keep an **own design**, only **inspired by** Microduck / Open Duck Mini: not a copy, not a kit build. Reuse ideas and
  open files only where the license allows. Variant A below is a reference, variant B is the main answer.
- Consider the **ESP32-S31 alone** as the single controller for the first version (no NUCLEO-N657X0-Q, no custom shield
  PCB at first): can it run the IMU at about 1 kHz, a small policy at 50 Hz, the servo bus at 1 Mbps, the display and the
  BLE phone link? Cheapest IMU and bus interface? Give the BOM without the Nucleo and shield, the risk (new silicon,
  ESP-IDF only) and a fall-back to the Nucleo path.

## Our project today (repo-relative paths)
- Pebble-Walker spec v1.3: about 373 mm, 1563.9 g mass list, 10 leg DoF on Feetech/Waveshare STS3215 12 V (stall 2.94 N m,
  55 g, 25 EUR each, 11 chosen), 2 ear servos (2.1 g, PWM), 3S 2200 mAh LiPo, NUCLEO-N657X0-Q (79.99 EUR) for motion at 50 Hz policy
  rate with the policy on the N6 NPU, ESP32-S31-Zero + 2.0 in IPS SPI display as face, phone over BLE for commands,
  4-layer shield PCB with an LSM6DSV16X IMU (71.55 EUR), parts printed on a Bambu P1S.
- BOM total **727.66 EUR** (`track-c-hw-fw/pcb-shield/order_list_proposed.csv`): servos 275, Nucleo 79.99, shield PCB 71.55,
  charger 39.95, filament 44, battery 23.59, ear servos 13.19, face 33.78.
- Status: CAD built for P01, P01c, P04, P05, P06, P08, P11; MuJoCo stand test passes; no servo measured, nothing ordered,
  no policy trained. Decisions: `docs/DECISIONS.md`. Gates: `docs/GATES.md`. Research: `docs/research/`
  (`2026-12-04-face-servo-battery.md`, `2026-12-04-bom-challenge.md`).

## Deliver
1. **Microduck facts**: who makes it, license and what is open (CAD STEP/STL, URDF/MJCF, trained policy, firmware, BOM,
   build guide), height, mass, DoF (legs, ears, head/neck), servo model and count and torque, supply voltage, battery,
   compute board, IMU, screen, ears mechanism, price of the kit and of a self-sourced BOM, whether it walks today with RL
   (evidence), community. Same for **Open Duck Mini v2** and any other small cute RL biped you find with open files.
2. **Cheapest sensible build**, as a BOM with a script-computed total, in two variants:
   - A: build Microduck (or Open Duck Mini) as published, sourced in Germany/EU;
   - B: our Pebble-Walker design, cut to the cheapest parts that still work (state which, e.g. smaller servos, 2S battery,
     a cheaper compute board than the Nucleo, no custom shield PCB).
   Compare cost, cost-to-first-walk (money and weeks), risk, and what is reusable from our repo (sim, CAD, shield work).
3. **What we lose or gain** by adopting Microduck files: control stack (their policy and runtime vs our N6 + stedgeai path),
   cuteness (ears, screen), serviceability, license limits for a public repo.
4. **Recommendation** with a default and one alternative, as numbered decisions the engineer can accept or reject, each with
   the number behind it. Say clearly if our current direction should change.

Final message: the report, at most 1500 words, tables preferred, sources as links.
