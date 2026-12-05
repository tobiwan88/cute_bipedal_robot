# Face board, servo sources and battery, 2026-12-04

Status 2026-12-05: sections 1 (S31-Zero proposal O34, replaced by the DevKitC-3, D13 / D24 / D30), 2 (servo sources, D14) and
3 (battery, D16; the BOM now lists one 35C pack, see REVIEW R14) are history. Section 4 judges torque against stall; the rated-torque view and
the actuators it missed (HL-2915, ST3020, ST3025, XC330-T288) are in `docs/REVIEW-2026-12-05.md` (O39, O40). Masses here are old snapshots (1579.7 g);
current: `tools/calc/mass_budget.py`.

Follow-up to `2026-12-04-bom-challenge.md` after the engineer's round: IMU = LSM6DSV16X (D12), face = ESP32-S31 + separate
AliExpress display (D13), "what battery and how large", "another servo research".
Evidence: `page` = product page text read in the in-app browser today, `search` = AliExpress DE search-result text,
`snippet` = web-search result text. Prices EUR incl VAT as shown for delivery to Germany, snapshot 2026-12-04, no shipping
unless stated. Battery numbers: `python3 -I tools/calc/battery_check.py` (inputs in `config/battery_candidates.json`).

## 1. Face: ESP32-S31 board + 2.0" display

Chip facts (CNX Software, Waveshare S31-Zero article, `snippet`): ESP32-S31 dual-core RISC-V HP 320 MHz, WiFi 6,
BLE 5.x, 802.15.4, up to 32 MB PSRAM. Arduino does not support it yet (snippet): the face firmware is ESP-IDF only.
No hands-on review of any S31 board was found: new silicon, treat as UNVERIFIED until the first board runs.

| Board | AliExpress price | Size / pins | Note |
|---|---|---|---|
| **Waveshare ESP32-S31-Zero** (N32R16) | **26.59** (search; 26.59-27.79 across three listings) | 28 x 18 mm, 2 x 9 header = 15 GPIO + UART + 6 ADC, 5 V in, USB-C, 40-pin B2B for RGB LCD (page: CNX) | Waveshare's own store lists USD 10.99 (CNX, `snippet`), but it ships from China with customs; AliExpress is the EU-VAT route |
| ESP32-S31-DevKitC-3 (S31-WROOM-3 N16R16) | 33.39 (search, 166 sold, 4.6) | full IO breakout, larger | Espressif reference devkit; more pins than needed |
| ESP32-S31-Function-CoreBoard-1 | 52.39 / 72.39 (search) | Gigabit Ethernet, USB OTG, audio | was USD 19.70 in May; now 2.5-4x. Not worth it for a face |
| 1.8" / 4.3" / 7" S31 display boards | 32.19-64.69 (search) | integrated | wrong size for the shell face facet |

Display (all `search` unless noted):
| Module | Price | Evidence for IPS | Note |
|---|---|---|---|
| **SWIFT-LCD-20, 2.0" IPS ST7789 240x320, 3.3-5 V, GH1.25 cable** | **5.19** (81 sold, 4.5) | title says IPS (page) | cable included; default variant on the page is "SWIFT LCD 13": pick the 2.0" variant at checkout |
| 2.0" IPS 8-pin SPI ST7789 3.3 V | 4.89 (36 sold) | title says IPS | plain header |
| Estardyn 2.0" ST7789 SPI/parallel | 6.19 (389 sold, 4.9, page) | page title says TFT, not IPS | reviewer: SPI works; viewing angle unknown |
| bare 12/22-pin 2.0" panels | 1.69-4.39 | mixed | need a flex/solder adapter: skip |

Proposal (O34): **S31-Zero + SWIFT-LCD-20**. EUR 26.59 + 5.19 + 2.00 wiring (estimate) = 33.78 (script), against 27.34 for
the ESP32-S3-LCD-2 (variant A) and 36.77 for the old variant B. Fallback: DevKitC-3 instead of the Zero = 40.58.
The Zero is about 3 g and fits behind the display; its 15 GPIO cover SPI display (6), UART to the N6 (2) and spares.
UNVERIFIED: S31 SPI display driver in ESP-IDF for ST7789, backlight pin, and 3.3 V logic on the module.

## 2. Servos: new source check

| Source | Price x1 | Stock / lead | Evidence | Verdict |
|---|---|---|---|---|
| **Berrybase.de, Waveshare ST3215 12 V 30 kg.cm** (WS-22414) | **25.00** | 100+ in stock, 1-3 days, DE consumer shop, VAT in price | page | **buy here** |
| Botland.de | not listed | search "ST3215" shows only adapters / drivers | page | **the old default (O10: Botland 23.90) is not available to consumers: drop it** |
| AliExpress "STS3215-C018" listing (551 sold, 4.1, 13 reviews, 2 x 1 star "customer service") | **23.19** for C018 | ships from China, "duties calculated at checkout" | page, variant clicked | saves 1.81 per servo (21.72 for 12 vs Berrybase) |
| same listing, default variant | 16.99 | | page | **that price is variant C066, not C018**: the BOM line of 16.99 in the last round was wrong |
| AliExpress 10 x STS3215 12 V 30 kg | 254.99 = 25.50 each (70 sold, 5.0) | | search | no saving |
| AliExpress generic 30.99 / 11.39 / 75-217 listings | mixed | | search | variant unclear, skip |
| Fruugo / OnBuy marketplace | 29.76-33.95 + shipping | | snippet | dearer |

12 servos: Berrybase 300.00, AliExpress C018 278.28, old BOM line 286.80 (script).
C018 and C047 are both 12 V 30 kg, 1:345 (snippet: servodatabase, reseller datasheet); C001 is 7.4 V 19.5 kg.cm, so a
listing must say 12 V. Counterfeits/clones: no source separates genuine from clone. Each servo needs measuring anyway
(gate "servo #1 measured"), and the Waveshare ST3215 register compatibility with `sts_bus` is UNVERIFIED until servo #1.
Proposal (O10): Berrybase, 2 servos first (servo #1 for the measurement gate + one spare), the other 10 after the fit
print passes. Skip AliExpress for 21.72 EUR.

## 3. Battery: what and how large

Constraints from config (script): bay 108 x 36 mm, height under the deck 43 mm, listed pack 185 g, robot 1579.7 g
(limit 1660 g incl 50 g tolerance), stall 27.2 A (10 x 2.7 A + logic). Runtime inputs are estimates: no measured current.
| Pack (snippet data) | l x w x h mm | g | C x Ah = A | stall margin | min at 3 A / 4 A | verdict |
|---|---|---|---|---|---|---|
| Align 1300 XT30 | 74 x 36.5 x 21 | 115 | 30 x 1.3 = 39 | 1.43x WARN | 21 / 16 | too small, only XT30 pack found |
| Zippy EC 1500 20C | 103 x 35 x 18 | 146 | 30 | 1.10x WARN | 24 / 18 | thin margin |
| Lumenier / Bancroft 1800 35C | 104 x 34 x 20 | 140 / 136 | 63 | 2.32x | 29 / 22 | fits, lightest 1800 |
| Tattu 1800 45C | 106 x 35.5 x 20.8 | 158 | 81 | 2.98x | 29 / 22 | 2 mm and 0.5 mm margin in the bay |
| Helios 2000 50C | 86 x 34 x 27 | 152 | 100 | 3.68x | 32 / 24 | short: 22 mm spare bay length |
| **Ovonic 2200 25C** | 105 x 33 x 20 | 168 | 55 | 2.02x | **35 / 26** | **fits flat, -17 g vs listed 185 g** |
| Zippy Compact 2200 25C | 107 x 34 x 24 | 181 | 55 | 2.02x | 35 / 26 | 1 mm margin on length |
| Turnigy HD 2200 60C | 109 x 35 x 25 | 178 | 132 | 4.85x | 35 / 26 | **does not fit** (109 > 108) |

Proposal (O35): **3S 2200 mAh, >= 25C, XT60, at most 106 x 35 x 28 mm and 185 g**; pick Ovonic 2200 25C (dimensions
from one listing: check the pack when it arrives). 2200 mAh gives about 35 min at 3 A, 26 min at 4 A (estimate inputs),
for 17 g less than the pack in the budget. Fallback: Helios 2000 50C (-33 g, shorter). Rules: set the low-voltage warning
at 3.5 V/cell and the cut at 3.3 V/cell (9.9 V) from the INA226 voltage, LiPo bag and 1-8S alarm already in the BOM.
Replace the average-current scenarios by a bench log (`servo-sysid`) before sizing again.

## 4. Servo alternatives (2026-12-04, after the engineer asked)

Torque ratio = stall torque / 0.93 N m (spec hip-roll static need); stall is not continuous (Feetech rates the STS3250
at 16 kgf.cm continuous vs 50 stall, page). stand_test peak knee 0.36 N m = 1/8.2 of the STS3215 stall. Robot mass swaps
10 servos in `mass_items_g` (1579.7 g now, limit 1660 g). Prices EUR incl VAT, 12 servos; USD x 0.92 x 1.19.
| Option | Stall N m (x hip) | Body mm | g | 12 x EUR | Robot g | Evidence | Verdict |
|---|---|---|---|---|---|---|---|
| **STS3215 12 V 30 kg (Berrybase)** | 2.94 (3.16) | 45.2 x 24.7 x 35 | 55 | 300 | 1579.7 | page | current choice |
| STS3215 C001 7.4 V 19.5 kg | 1.91 (2.06) | same | 55 | ~233 (AliExpress 6 x 116.39) | 1579.7 | search | needs 2S, 35 % less torque, saves about 5 EUR each |
| ST3215-HS 12 V 20 kg, 106 RPM | 1.96 (2.11) | same | 55 | price not found | 1579.7 | snippet | faster, weaker; sim kp changes |
| STS3235 12 V 30 kg (iron-core, steel gears) | 2.94 (3.16) | same | ~71 | AliExpress 15-52, variants unclear | +160 g | snippet | same torque, heavier, not better |
| STS3250 12 V 50 kg | 4.90 (5.27) | same | ~75 | 1247 (openelab 103.95, 0 stock) | 1775.7 | page | drop-in mechanically, 4x price, 116 g over the mass limit |
| Feetech HL-3935 12 V 35 kg, constant-force (torque) mode | 3.43 (3.69) | 40 x 20 x 40 (double shaft) | 85 | 1182 (aifitlab USD 90) | 1879.7 | page | torque mode is useful for RL, but new CAD, +300 g, 4x price |
| Dynamixel XL430-W250-T | 1.50 (1.61) | 28.5 x 46.5 x 34 | 57.2 | 514 (Funduino 42.81) | 1601.7 | snippet | best software, half the torque, new CAD, new protocol |
| Dynamixel XL330-M288-T | 0.52 (0.56) | small | 18 | 482 (40.20) | n/a | snippet | below the hip-roll need |
| Brushless bus servo (Feetech SM40BL 40 kg.cm RS485) | ~3.9 | bigger | n/a | ~1300 (108.69 each) | n/a | search | too dear and big |
| PWM hobby servos (DS3235 35 kg, 27-34 EUR) | 3.4 | 40 x 20 x 40 | ~60 | ~340 | n/a | search | no bus, no position/current readback: rejected |
Not covered (no data found): Hiwonder LX-224/HTD, Unitree and CubeMars actuators.
Result: nothing found beats the STS3215 at its price in this body size. Only the STS3250 is a drop-in, and it costs 4x.
HL-3935 is the one worth a single test unit if constant-torque control is wanted later (UNVERIFIED that the HLS3935M
exposes the same mode).
