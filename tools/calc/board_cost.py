#!/usr/bin/env python3
"""Main-board cost: JLC Economic PCBA of the SMD-only parts, per number of assembled boards.

Rule behind it: every Extended part type costs one setup fee, so only parts that cannot be hand-soldered go on the PCBA
(power FET, 2512 shunt, TVS, zener, LGA IMU, VSSOP INA226, TSSOP buffer); passives are Basic. Bucks, buzzer, LEDs,
connectors and the DevKit sockets are bought and hand-soldered. USD from jlcparts.py lookups (2026-12-04); EUR = USD x FX x VAT.
Rows marked estimate: shipping, 2-layer price, FX. Check a live JLC quote before the order.
Usage: python3 -I tools/calc/board_cost.py [--boards N] [--selftest]
"""
import argparse

FX, VAT = 0.92, 1.19
FIXED_USD = {"pcb_2layer_5pcs": 2.0, "shipping": 15.0, "setup": 8.18, "stencil": 1.53}   # estimate (JLC page, shipping)
EXT_FEE_USD = 3.07   # per Extended part type (JLC page; tracker mentions 1.50, not relied on)
# part: (LCSC, USD each, qty per board, extended)
PARTS = {
    "LSM6DSV16XTR IMU": ("C5267406", 2.863, 1, True),
    "INA226AIDGSR": ("C49851", 0.6654, 1, True),
    "EM74HCT126PW buffer": ("C49188191", 0.1384, 1, True),
    "SQJQ141EL-T1 P-FET (placeholder, O38)": ("C5121455", 3.6611, 1, True),
    "2 mOhm 2512 3 W shunt": ("C2994640", 0.0687, 1, True),
    "SMBJ15A TVS": ("C113988", 0.0586, 1, True),
    "BZT52C12 zener": ("C173429", 0.0163, 1, True),
    "2N7002 + SS54 (Basic)": ("C8545 C22452", 0.0151 + 0.0436, 1, False),
    "Basic passives (about 30 pcs, estimate)": ("C25804 C4184 C25803 C23162 C15850 C14663", 0.15, 1, False),
}
MODULE_EUR = {"LSM6DSV16X": 8.39, "INA226": 4.87, "74HCT126 DIP": 0.64}   # order_list: IMU660RC-class, LaskaKit, DigiKey


def eur(usd):
    return usd * FX * VAT


def cost(boards):
    types = sum(1 for p in PARTS.values() if p[3])
    fixed = sum(FIXED_USD.values()) + types * EXT_FEE_USD
    per = sum(p[1] * p[2] for p in PARTS.values())
    return eur(fixed + boards * per), types


def marginal(name, boards):
    """EUR of putting one extended part on the PCBA (fee + boards x price) for the whole order."""
    return eur(EXT_FEE_USD + boards * PARTS[name][1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--boards", type=int, default=2)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        assert abs(eur(10.0) - 10.948) < 1e-9
        c, t = cost(2)
        assert t == 7 and 60 < c < 90, (c, t)
        print("board_cost selftest: OK")
        return
    total, types = cost(a.boards)
    print(f"INFO  2-layer main board, {a.boards} assembled, {types} Extended types: EUR {total:.2f}")
    for name, mod in (("LSM6DSV16XTR IMU", MODULE_EUR["LSM6DSV16X"]), ("INA226AIDGSR", MODULE_EUR["INA226"]),
                      ("EM74HCT126PW buffer", MODULE_EUR["74HCT126 DIP"])):
        m = marginal(name, a.boards)
        print(f"INFO  {name:22s} on the PCBA EUR {m:5.2f} vs bought separately EUR {mod:5.2f} ({m - mod:+.2f})")
    print("board_cost: OK (estimate rows: shipping, 2-layer price, passives; check a live JLC quote)")


if __name__ == "__main__":
    main()
