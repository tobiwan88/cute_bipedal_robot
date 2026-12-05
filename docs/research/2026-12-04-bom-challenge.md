# BOM challenge and IMU options, 2026-12-04

Status 2026-12-05: history. The Nucleo shield BOM (`order_list_proposed.csv`, 729.09 EUR), `shield_cost.py` and the shield chip-down
plan were replaced by D24 and D29 (one main board, `track-c-hw-fw/bom.csv`, `board_cost.py`, `bom_total.py`). Kept: the IMU table and
findings A2-A5 as background for the main-board design. Current review: `docs/REVIEW-2026-12-05.md`.

Sources: an independent opus BOM review (read-only, ran stack_check, mass_budget, jlcparts and its own stall/shunt/wire
calcs), two haiku research runs (ST IMU chips; IMU breakouts and shops), one haiku price check of the 14 top lines, and
spot checks of AliExpress search pages in a browser. Evidence: `page` = product page or datasheet read, `snippet` =
search result text, `estimate` = no source. Prices are snapshots, EUR incl VAT unless stated.

Result: `order_list_proposed.csv` variant A goes from 845.26 to **729.09 EUR** (689.14 without the charger), with the
corrections below already in the CSV, the shield chip-down at JLC (D11) and the open lines at their default
(O9, O10, O12, O21-O23 in `docs/DECISIONS.md`).

## A: wrong, can damage or blocks the build (corrected in the CSV)
| Id | Finding | Evidence | Fix in the CSV / decision |
|---|---|---|---|
| A1 | Power switch Carling V2D2S00B needs a 36.8 x 21.1 mm cutout; the shell has `switch_cut` 15 x 10; 0 stock, 16 weeks | DigiKey DE page; config `shell` | XT30 loop key at the rear hatch (O21) |
| A2 | 5 V into the Nucleo: "USB-C breakout with 5.1 k CC pull-downs" is the sink signature; the Nucleo CN8 is the sink (DRP port), so the buck end must present Rp | UM3417 s7.10; USB Type-C Rp/Rd roles | USB-A-to-C cable (56 k Rp in the plug) on buck #1; firmware never selects UCPD source mode |
| A3 | Netlist puts the leg shunt on the INA226 module (replace R100): module traces are sized for its 0.82 A full scale; leg current 9 A rated, 27 A stall | netlist.csv VBAT_LOAD; 81.92 mV / 0.1 Ohm | small separate power board (shunt, TVS, bulk cap, F2) in the same JLC order (O22) |
| A4 | Headers: CN4 missing (A1/A4/A5 carry both bus TX and the left RX); stacking headers not needed; KF2510 is 2.54 mm, servo cables are Molex 5264 2.50 mm | pinmap.md rows 44-47; jlcparts C49023814 | plain strips incl. CN4, 2x 5264-3P |
| A5 | One 5264 contact (3 A) at the start of a leg chain carries 13.5 A at stall (5 x 2.7 A) | calc; JLC listing rating | feed each leg at hip and knee (housings + crimps; O12) |
| A6 | IMU line priced JLC assembly (2x USD 24.81) but no PCBA fees, while O8 defaults to a bare board; LGA-14 is not hand-solderable | CSV; boards report fees | LSM6DSV16X chip on the shield, JLC Economic PCBA (D11, O9) |

## B: money or margin
| Id | Finding | Change |
|---|---|---|
| B1 | Servos: Botland Waveshare ST3215 12 V 30 kg EUR 23.90 (page, in stock; .store needs a VAT ID); AliExpress ST-3215-C018 EUR 16.99 (search page, 500+ sold, variant price unconfirmed); DFRobot USD 19.90 + shipping/customs | 347.88 -> 286.80 (O10) |
| B2 | Bearings: 8 idlers needed (4 per leg), 24 bought | 28.80 -> 8.00 (10 pcs, after O3) |
| B3 | Each servo ships with a 15 cm 5264 cable, horn and screws (DFRobot, Botland pages): cables and spare horns double-counted | 18.25 -> 2.75 |
| B4 | Shunt 3.645 W at 27 A stall > 2 W part | 3 W LR2512-23R005F4 (C154688) |
| B5 | Logic tap sits after F1/SW1/shunt: a blown servo fuse also kills Nucleo and ESP32 (no log, no fall state) | O23 |
| B6 | Buck #1 peak ~1.27 A (estimate) vs cheap "3 A" modules really 1.5-2 A, CN8 path 1.5 A; F2 PTC is 16 V max | load-test buck #1 at 1.5 A; 2 A fast fuse instead of PTC |
| B7 | SkyRC B6neo has no AC input (PD 12-20 V or DC 10-28 V) | supply needed, or 0 if a charger is owned |
| B8 | No current-limited supply for one-leg bring-up | PD 12 V trigger + limited supply, or a lab supply |
| B9 | 3S 2200 packs ship with XT60, harness is XT30 | XT60 adapter |
| B10 | Battery: Ovonic 3S 2200 25C XT60 2-pack EUR 23.59 (AliExpress search page); dimensions not verified | 28.00 -> 23.59 for two packs |

Kept: Nucleo at DigiKey DE 79.99 incl VAT (ST eStore USD 75.53; DigiKey IE 49.66 is ex VAT, Irish VAT applies). Charger
44.90 at Conrad/eBay is above the BOM 39.95.

## IMU: ST chip
| Part | Gyro noise mdps/rtHz | Gyro / accel FS | SPI | JLC C# | JLC USD | JLC stock |
|---|---|---|---|---|---|---|
| **LSM6DSV16X** | 2.8 (page DS13510) | 4000 dps / 16 g | 10 MHz (page) | C5267406 | 2.86 | 17569 |
| LSM6DSOX | 3.8 (page DS12814) | 2000 dps / 16 g | 10 MHz | C481766 | 3.61 | 9399 |
| ISM330DHCX | 5 typ (page DS13012) | 4000 dps / 16 g | 10 MHz | C2655101 | 5.45 | 6802 |
| ICM-42688-P (old pick) | 2.8 | 2000 dps / 16 g | 24 MHz | C1850418 | 24.81 | 2235 |
| BMI270 | < 7 | 2000 dps / 16 g | 10 MHz | C2836813 | 2.39 | 20012 |
JLC rows rechecked with `tools/parts/jlcparts.py` (all Extended). The LSM6DSV16X matches the ICM-42688-P noise at about
1/8 of the JLC price; 10 MHz SPI is plenty for 1 kHz (12 bytes per sample). Same LGA-14 2.5 x 3 outline but a different
pinout: choose before the layout. Shield notes: VDD and VDDIO from the Nucleo 3V3 (100 nF each + 10 uF), SPI mode 3,
CS pulled up and I2C disabled in a register, INT1 push-pull at VDDIO (3.3 V safe).

Shield cost (`python3 -I tools/calc/shield_cost.py`, 2 assembled boards): bare + breakouts EUR 68.01 (2-layer) /
73.49 (4-layer) vs JLC chip-down 66.08 / 71.55, so chip-down from the first order (D11). One board alone would favour
breakouts (+14.43), but Economic PCBA starts at 2 boards.

Where to buy a breakout (bench tests, or if the shield is late):
| Board | Chip | Where | Price | Evidence | Note |
|---|---|---|---|---|---|
| IMU660RC / LSM6DSV16XTR SPI modules | LSM6DSV16X | AliExpress | EUR 8.39-15.39 | search page | check the chip marking in photos; SPI + INT pins to confirm per listing |
| SparkFun SEN-21325 | LSM6DSV16X | SparkFun / DigiKey | USD 24.54 | snippet | SPI via jumper |
| Adafruit 4438 | LSM6DSOX | Adafruit, Pimoroni EU | USD 11.95 | page | SPI + 2 INT, regulator, level shifter |
| Pololu 2798 | LSM6DSO | Pololu | USD 19.95 | page | SPI, INT1/2 broken out |
| X-NUCLEO-IKS4A1 | LSM6DSV16X + others | DigiKey DE | EUR 37.68 | page | Arduino shield, not practical |
EU shops (Berrybase, Reichelt, Botland, TinyTronics, Kiwi) were not reachable from the research tools; check them
directly before ordering.

## Open
- Waveshare ESP32-S3-LCD-2 SKU and live price (Touch-LCD-2 is a different SKU at about USD 51).
- Battery dimensions vs the 108 x 36 x 27 mm bay.
- Botland consumer price (botland.de) for the servos; AliExpress servo variant (12 V C018) per listing.
- Fuse curve (ATM) vs servo inrush: from a script (O12).
