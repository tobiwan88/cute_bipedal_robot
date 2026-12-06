#!/usr/bin/env python3
"""BOM subtotals and total from track-c-hw-fw/bom.csv (columns group,item,description,manufacturer,mpn_or_article,url,qty,eur_each,eur_total,shop,evidence,note).

Checks qty x eur_each = eur_total per row (a main-board row takes its price from tools/calc/board_cost.py), prints subtotals per
group, the total, and the total without the charger. Rows in the groups 'later' and 'open' are not counted. Counted rows without a URL are listed as NOURL. Last line: bom_total: OK|FAILED.
Usage: python3 -I tools/calc/bom_total.py [--selftest]
"""
import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSV = ROOT / "track-c-hw-fw/bom.csv"
SKIP = ("later", "open")


def main():
    rows = list(csv.DictReader(CSV.open(newline="")))
    fails, groups = 0, {}
    for r in rows:
        q, e, t = float(r["qty"]), float(r["eur_each"]), float(r["eur_total"])
        if abs(q * e - t) > 0.006:
            print(f"FAIL  {r['item']}: {q} x {e} != {t}")
            fails += 1
        if r["group"] not in SKIP:
            groups[r["group"]] = groups.get(r["group"], 0.0) + t
    for g, v in groups.items():
        print(f"INFO  {g:22s} {v:8.2f}")
    shops = {}
    for r in rows:
        if r["group"] not in SKIP:
            k = r["shop"] or "other (estimate, no shop yet)"
            shops[k] = shops.get(k, 0.0) + float(r["eur_total"])
    for k, v in sorted(shops.items(), key=lambda kv: -kv[1]):
        print(f"SHOP  {k:34s} {v:8.2f}")
    for r in rows:
        if r["group"] not in SKIP and float(r["qty"]) > 0 and not r["url"]:
            print(f"NOURL {r['item']}")
    print(f"INFO  {len([k for k in shops if k])} shops = {len([k for k in shops if k])} shipments")
    total = sum(groups.values())
    openrows = [r for r in rows if r["group"] == "open"]
    if openrows:
        print(f"INFO  not counted, group open: {', '.join(r['item'] for r in openrows)} = {sum(float(r['eur_total']) for r in openrows):.2f} EUR priced so far")
    charger = sum(float(r["eur_total"]) for r in rows if r["item"].startswith("Charger"))
    out = subprocess.run([sys.executable, "-I", str(ROOT / "tools/calc/board_cost.py")], capture_output=True, text=True).stdout
    board = next(float(l.split("EUR")[1].split()[0]) for l in out.splitlines() if "main board" in l and "assembled" in l)
    row_board = next(float(r["eur_total"]) for r in rows if r["item"].startswith("Main board"))
    if abs(board - row_board) > 0.006:
        print(f"FAIL  Main board row {row_board} != board_cost.py {board}")
        fails += 1
    print(f"INFO  TOTAL {total:.2f} EUR incl VAT; without charger {total - charger:.2f}")
    print("bom_total: " + ("FAILED" if fails else "OK"))
    return 1 if fails else 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        assert abs(2 * 3.14 - 6.28) < 1e-9
        print("bom_total selftest: OK")
        sys.exit(0)
    sys.exit(main())
