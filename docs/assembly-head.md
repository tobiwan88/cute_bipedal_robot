# Head assembly (P08 shell, P09 bezel, P10 ears, P12 arms)

Order of work for the bunny head (D47-D52). Part numbers and sizes come from `config/pebble_walker.json` and the
recipes in `track-a-cad/solidcraft/`; nothing here sets a size. Servo moves need the engineer's go (AGENTS.md hardware
safety): every step that powers or centres a servo is marked **engineer's go**.

## Print first: fit coupon P13
Print `P13_fit_coupon` (PETG, the same profile as the shell) before the shell. It holds the arm boss with its nyloc
pocket and 3.2 mm locating bore, the 40 deg ear boss with bores 8.2 / 8.3 / 8.4, loose hubs 8.0 with D-spigots at
-0.05 / 0 / +0.05 / +0.1 mm per side and a 20 mm arm stub. Check: the nyloc presses in square and holds, the M3 x 20
centres in the 3.2 bore, the hub turns freely but without play in one of the bores, the spigot fit that holds the ear
and still breaks away by hand. Change the `print.*` tolerance keys (slide_clearance, screw_locate_d, friction_plug,
m3_nyloc_pocket) to the measured fits, regenerate, then print the parts.

## Parts and hardware
| Item | Qty | Note |
|---|---|---|
| P08 shell | 1 | PETG 4 walls, rim down, tree supports inside only |
| P09 bezel | 1 | black PETG, face down, supports under the two tabs |
| P10 ear | 2 | left as built, right printed mirrored; PETG 2 walls 5 %, slicer 6.2 g (mass limit 6.8 g; plush 34 x 16 x 60, D54) |
| P10a ear hub | 2 | inner end down |
| P10b ear cradle | 2 | left as built, right mirrored; lugs down |
| P12 arm | 2 | oval paddle 44 x 56 (D54), friction face down; slicer 8.9 g |
| P12a arm hub (bushing) | 2 | friction face down; pressed into the keyed socket of P12 (D52) |
| M3 x 20 DIN 912 + M3 nyloc | 2 + 2 | arm axles (screw from outside, nyloc pressed into the boss pocket inside) |
| M2 x 6 + washer d5 | 2 | servo horn onto the hub inner end |
| M2 x 6 | 2 | bezel tabs onto the bezel bosses |
| Ear micro servo (DM-S0020) + horn | 2 | size UNVERIFIED (listing 16.2 x 8.2 x 16.5), horn interface UNVERIFIED |
| M3 x L shell screws | 4 | from below through P01 into the tab inserts (as before) |

Tools: 2.5 mm hex key (M3 DIN 912), 1.5 mm hex or PH0 (M2), flat pliers or a vice with soft jaws to press the
nylocs, 1.6 mm drill to clean the M2 pilots, side cutter for the tab supports.

## Steps
1. Shell off the robot and upside down on a soft cloth (rim up).
2. Press the two M3 nylocs into the hex pockets at the inner end of the arm bosses (nylon ring toward the inside).
3. Push the ear hubs P10a through the ear bosses from outside (flange on the skin) and hold them in place.
4. Clip the ear cradles P10b onto the two teardrop pins of each ear boss (teardrop points down; the right cradle is the
   mirrored print). Slide each ear servo into its cradle, shaft toward the hub, cable through the floor slot.
5. **Engineer's go:** centre both ear servos in firmware (neutral pulse) before the horn goes on. Nothing in this
   document commands a servo.
6. Put the horn on the servo spline, line it up with the hub end and fix it with the M2 x 6 and the d5 washer into the
   hub pilot. Keep a 150 mm service loop on each servo cable so the shell lifts off without strain.
7. Bezel P09 from inside (visor 84 x 60, D54; the rim under the lens seat is 0.8 mm, O63): tabs behind the wall, ring into the visor opening (front flush with the face flat), lens in
   its seat; two M2 x 6 through the tabs into the bezel bosses.
8. Fit the shell over the pelvis plate and fix it with the 4 screws from below (into the tab inserts).
9. Plug the ears P10 onto the hub D-spigots from outside (flat to flat, press until the collar sits on the hub
   flange; they break away by hand on purpose).
10. Arms P12: press the bushing P12a into the keyed socket (flat to flat, flush with the friction face); M3 x 20 through the arm (head in the counterbore), friction face toward the shell pad, into the nyloc;
    tighten until the arm stays where it is put and still turns by hand over -20..+100 deg.

## Checks after assembly
- Ears turn over `ears.range_deg` without touching the skin (gate: sweep check, 1.0 mm clearance).
- Arms swing over `arms.range_deg`; skin gap at the paddle is `arms.skin_gap` (0.5 mm, below the 1.0 mm sweep rule:
  open decision O55).
- Shell lifts off with the ears and arms fitted (cables in their service loops).

## Later upgrade: driven arms (D52, open O56)
The arms are passive in v1. Each paddle P12 carries a keyed D-socket (`arms.interface`: d, flat, depth) on its pivot;
v1 fills it with the printed bushing P12a that the M3 axle runs through. A driven version replaces P12a with a hub /
servo-horn adapter of the same D-plug, so the paddle and the P08 outer stay. Inside the shell a volume behind each arm
boss is kept free for a micro servo plus a second axis (`arms.reserve`, servo size = the ear servo placeholder,
UNVERIFIED); `assembly_view` checks it against the deck, battery, face board, ear cradles and the shell wall
(`arm servo reserve volume` rows), and the arm sweep is also checked over `arms.reserve_range_deg` (+-100 deg). The boss
wall round a later interface bore (d + 2 x slide clearance) is a gap rule in the P08 recipe. Servo choice, pins or bus,
mass and torque are open (O56).
