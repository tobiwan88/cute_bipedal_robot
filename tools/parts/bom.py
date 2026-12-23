#!/usr/bin/env python3
"""Bill of materials: config/parts.csv (one row per part number) and config/bom.csv (assembly, part, quantity).

Usage: bom.py [check | order | json | jlc]
  check  validate the catalogue against the structure, print plates and mainboard schematic (default)
  order  shopping list with packs, prices and links
  json   resolved parts, structure, quantities and order list
  jlc    JLCPCB assembly BOM as CSV

Part numbers never change meaning and are not reused. First letter: A assembly, P printed, E electronics,
W wiring, H hardware, M material, T bench and tools, B mainboard component.
supplied_by "H20:40" = 40 pieces come with each H20, "E06" = included with E06.
status: ok | open (undecided, reason in note) | unused (not in the structure).
"""

import argparse
import csv
import json
import math
import re
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMATIC = ROOT / "track-c-hw-fw/mainboard/kicad/bunny_mainboard.kicad_sch"
ROBOT = "A00"
ROOTS = (ROBOT, "A90", "A91", "A92")


def read(name: str) -> list[dict[str, str]]:
    with (ROOT / "config" / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def refs(row: dict[str, str]) -> list[str]:
    return [r.strip() for r in row["refdes"].split(",") if r.strip()]


def schematic() -> dict[str, dict[str, str]]:
    found = {}
    for block in SCHEMATIC.read_text().split("\n  (symbol (lib_id ")[1:]:
        props = dict(re.findall(r'\(property "(\w+)" "([^"]*)"', block))
        if props.get("LCSC"):
            found[props["Reference"]] = props
    return found


class Bom:
    def __init__(self, parts: list[dict[str, str]], lines: list[dict[str, str]]):
        self.rows = parts
        self.parts = {p["pn"]: p for p in parts}
        self.lines = lines
        self.children: dict[str, list[dict[str, str]]] = {}
        for line in lines:
            self.children.setdefault(line["assembly"], []).append(line)

    @classmethod
    def load(cls) -> "Bom":
        return cls(read("parts.csv"), read("bom.csv"))

    def usage(self, root: str = ROBOT) -> list[tuple[dict[str, str], int]]:
        """Every structure line below root with its total quantity."""

        def walk(pn: str, count: int, path: tuple[str, ...]):
            if pn in path:
                raise ValueError(f"assembly loop: {' > '.join((*path, pn))}")
            for line in self.children.get(pn, []):
                total = count * int(line["qty"])
                yield line, total
                yield from walk(line["pn"], total, (*path, pn))

        return list(walk(root, 1, ()))

    def totals(self, *roots: str) -> Counter[str]:
        total: Counter[str] = Counter()
        for root in roots or ROOTS:
            for line, qty in self.usage(root):
                total[line["pn"]] += qty
        return total

    def step(self, num: str) -> list[tuple[dict[str, str], int]]:
        """Parts first used in a manual step, merged by part number."""
        total: Counter[str] = Counter()
        for root in ROOTS:
            for line, qty in self.usage(root):
                if line["step"] == num and qty and not line["pn"].startswith("A"):
                    total[line["pn"]] += qty
        return [(self.parts[pn], qty) for pn, qty in total.items()]

    def bought(self, part: dict[str, str]) -> bool:
        return (
            part["pn"][0] not in "AP"
            and not part["supplied_by"]
            and part["pn"] not in self.children
        )

    def order(self) -> list[dict]:
        rows = []
        for pn, qty in self.totals().items():
            part = self.parts[pn]
            if not qty or not self.bought(part):
                continue
            packs = math.ceil((qty + int(part["spare"])) / int(part["pack_qty"] or 1))
            price = Decimal(part["price"]) if part["price"] else None
            rows.append(
                {
                    "pn": pn,
                    "name": part["name"],
                    "manufacturer": part["manufacturer"],
                    "mpn": part["mpn"],
                    "supplier": part["supplier"],
                    "sku": part["sku"],
                    "need": qty,
                    "spare": int(part["spare"]),
                    "pack_qty": int(part["pack_qty"] or 1),
                    "packs": packs,
                    "price": None if price is None else str(price),
                    "total": None if price is None else str(price * packs),
                    "currency": part["currency"],
                    "price_date": part["price_date"],
                    "status": part["status"],
                    "url": part["url"],
                    "note": part["note"],
                }
            )
        return sorted(rows, key=lambda r: (r["supplier"] or "~", r["pn"]))

    def cost(self) -> dict[str, Decimal]:
        total: dict[str, Decimal] = {}
        for row in self.order():
            if row["total"]:
                cur = row["currency"]
                total[cur] = total.get(cur, Decimal(0)) + Decimal(row["total"])
        return total

    def check(self) -> tuple[list[str], list[str]]:
        errors = [
            f"duplicate part number {pn}"
            for pn, n in Counter(p["pn"] for p in self.rows).items()
            if n > 1
        ]
        for line in self.lines:
            for pn in (line["assembly"], line["pn"]):
                if pn not in self.parts:
                    errors.append(f"bom.csv: unknown part number {pn}")
            if not re.fullmatch(r"\d+", line["qty"]):
                errors.append(f"bom.csv: bad quantity {line}")
            placed = refs(line) if line["note"] != "DNP" else []
            if placed and len(placed) != int(line["qty"]):
                errors.append(f"{line['pn']}: qty does not match the designators")
        if errors:
            return errors, []
        used = {line["pn"] for line in self.lines} | set(ROOTS)
        for pn, part in self.parts.items():
            errors += [f"{pn}: {e}" for e in self.check_part(part, pn in used)]
        errors += self.check_print()
        board_errors, warnings = self.check_board()
        return errors + board_errors, self.shortages() + warnings

    def check_part(self, part: dict[str, str], used: bool):
        if not re.fullmatch(r"[APEWHMTB]\d\d[a-z]?", part["pn"]):
            yield "bad part number"
        if part["status"] not in ("ok", "open", "unused"):
            yield f"bad status {part['status']!r}"
        if used == (part["status"] == "unused"):
            yield "status and use in bom.csv disagree"
        if part["status"] != "ok" and not part["note"]:
            yield "note must say what is open"
        if part["price"]:
            if not re.fullmatch(r"\d+(\.\d+)?", part["price"]):
                yield f"bad price {part['price']!r}"
            if not (part["currency"] and part["price_date"] and part["pack_qty"]):
                yield "price needs currency, price_date and pack_qty"
        source = part["supplied_by"].split(":")[0]
        if source and source not in self.parts:
            yield f"unknown supplied_by {part['supplied_by']}"
        if part["status"] == "ok" and self.bought(part):
            missing = [k for k in ("supplier", "url", "price") if not part[k]]
            if not (part["mpn"] or part["sku"]):
                missing.append("mpn or sku")
            if missing:
                yield f"missing {', '.join(missing)}"

    def check_print(self):
        config = json.loads((ROOT / "config/bunny.json").read_text())["print"]
        profiles = {k.split("_")[0] for k in config["parts"] if k.startswith("P")}
        printed = {pn for pn in self.parts if pn.startswith("P")}
        for pn in sorted(profiles ^ printed):
            yield f"{pn}: only in {'print.parts' if pn in profiles else 'parts.csv'}"
        plates = Counter(
            token.rstrip("LR")
            for rows in config["p1s"]["plates"].values()
            for row in rows
            for token in row.split()
        )
        totals = self.totals()
        for pn in sorted(printed):
            if plates[pn] != totals[pn]:
                yield f"{pn}: {plates[pn]} on the print plates, {totals[pn]} in the BOM"

    def check_board(self) -> tuple[list[str], list[str]]:
        errors, warnings = [], []
        board = {r: line for line in self.lines for r in refs(line)}
        symbols = schematic()
        for ref in sorted(symbols.keys() - board.keys()):
            errors.append(f"{ref}: in the schematic, not in bom.csv")
        for ref, line in board.items():
            part = self.parts[line["pn"]]
            lcsc = symbols.get(ref, {}).get("LCSC")
            if lcsc and lcsc != part["sku"]:
                text = f"{ref}: schematic {lcsc}, {part['pn']} {part['sku']}"
                (errors if part["supplier"] == "JLCPCB" else warnings).append(text)
        return errors, warnings

    def shortages(self):
        totals = self.totals()
        packs = {row["pn"]: row["packs"] for row in self.order()}
        result = []
        for part in self.parts.values():
            source, _, count = part["supplied_by"].partition(":")
            if count and totals[part["pn"]] > (have := packs[source] * int(count)):
                result.append(
                    f"{part['pn']} {part['name']}: need {totals[part['pn']]}, "
                    f"{packs[source]}x {source} supplies {have}"
                )
        return result


def write_csv(rows: list[dict]) -> None:
    writer = csv.DictWriter(sys.stdout, rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="check",
        choices=("check", "order", "json", "jlc"),
    )
    command = parser.parse_args().command
    bom = Bom.load()
    errors, warnings = bom.check()
    for text in warnings:
        print(f"WARN {text}", file=sys.stderr)
    for text in errors:
        print(f"FAIL {text}", file=sys.stderr)
    if errors:
        sys.exit(1)
    if command == "order":
        write_csv(bom.order())
        for currency, total in bom.cost().items():
            print(f"total {total:.2f} {currency}", file=sys.stderr)
    elif command == "json":
        document = {
            "parts": bom.rows,
            "structure": bom.lines,
            "quantities": {root: bom.totals(root) for root in ROOTS},
            "order": bom.order(),
            "cost": {k: str(v) for k, v in bom.cost().items()},
        }
        json.dump(document, sys.stdout, indent=1, ensure_ascii=False)
    elif command == "jlc":
        symbols = schematic()
        write_csv(
            [
                {
                    "Comment": bom.parts[line["pn"]]["name"],
                    "Designator": line["refdes"],
                    "Footprint": symbols[refs(line)[0]]["Footprint"],
                    "LCSC Part #": bom.parts[line["pn"]]["sku"],
                    "Part Number": line["pn"],
                }
                for line in bom.lines
                if refs(line)
                and line["note"] != "DNP"
                and bom.parts[line["pn"]]["supplied_by"] == "E06"
            ]
        )
    else:
        state = Counter(p["status"] for p in bom.rows)
        print(f"bom: {len(bom.rows)} parts, {len(bom.lines)} lines, {dict(state)}")


if __name__ == "__main__":
    main()
