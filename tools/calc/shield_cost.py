#!/usr/bin/env python3
"""Shield cost: bare board + plugged breakouts (P1) vs JLC Economic PCBA chip-down (P4), per order.

Inputs are the figures from docs/research/2026-12-03-boards.md (JLC assembly price page) and jlcparts.py lookups
(2026-12-04). USD; EUR = USD * FX * VAT. Run: python3 -I tools/calc/shield_cost.py [--boards N] [--layers 2|4]
"""
import argparse

FX, VAT = 0.92, 1.19                  # assumed USD->EUR, German VAT
JLC = {                              # USD, JLC PCBA price page (boards report rows 107-110)
    "pcb_5pcs": {2: 2.0, 4: 7.0},    # 4-layer 5 pcs promo price: estimate, check the live quote
    "ship": 15.0,                    # estimate
    "setup": 8.18, "stencil": 1.53,
    "extended_per_type": 3.07,       # JLC page; tracker says 1.50 since 2025-12-19
}
CHIP_DOWN = {                        # part: (USD each, qty per board, extended?)  jlcparts.py 2026-12-04
    "LSM6DSV16X C5267406": (2.863, 1, True),
    "INA226AIDGSR C49851": (0.67, 1, True),
    "EM74HCT126PW C49188191": (0.14, 1, True),
    "TPS62933DRLR C3200405": (0.47, 2, True),
    "inductors, passives, connectors (estimate)": (3.0, 1, True),   # ~2 extended types
}
EXTRA_EXT_TYPES = 1                  # passives/inductor types beyond the line above (estimate)
BREAKOUTS_EUR = {                    # per board, EUR incl VAT: order_list_proposed.csv
    "IMU breakout (LSM6DSV16X module, AliExpress)": 12.19,
    "INA226 breakout": 4.87,
    "buck modules x2": 4.00,
    "74HCT126 DIP": 0.64,
    "passives": 3.00,
}

def eur(usd):
    return usd * FX * VAT

def p1(n, layers):
    return eur(JLC["pcb_5pcs"][layers] + JLC["ship"]) + n * sum(BREAKOUTS_EUR.values())

def p4(n, layers):
    types = sum(1 for v in CHIP_DOWN.values() if v[2]) + EXTRA_EXT_TYPES
    fixed = JLC["pcb_5pcs"][layers] + JLC["ship"] + JLC["setup"] + JLC["stencil"] + types * JLC["extended_per_type"]
    per = sum(p * q for p, q, _ in CHIP_DOWN.values())
    return eur(fixed + n * per), types

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--boards", type=int, default=2)
    ap.add_argument("--layers", type=int, choices=(2, 4), default=2)
    a = ap.parse_args()
    for layers in sorted({2, a.layers, 4}):
        c1 = p1(a.boards, layers)
        c4, types = p4(a.boards, layers)
        print(f"{layers}-layer, {a.boards} boards: P1 bare+breakouts EUR {c1:6.2f} | "
              f"P4 JLC chip-down EUR {c4:6.2f} ({types} extended types) | P4-P1 {c4 - c1:+.2f}")
    print("RESULT: OK (estimate rows: 4-layer price, shipping, passives; check a live JLC quote)")

if __name__ == "__main__":
    main()
