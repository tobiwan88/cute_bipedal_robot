#!/usr/bin/env python3
"""Bill of materials from config/parts/*.json. A part lists the parts it is built from in its own "bom".

Usage: bom.py [check | tree | csv | order | json | jlc] [--root PN]
  check  validate the parts against print plates and mainboard schematic (default)
  tree   structure below --root
  csv    indented BOM with maker, price and links, for a spreadsheet
  order  shopping list with packs, prices and links
  json   resolved parts, quantities and order list
  jlc    JLCPCB assembly BOM as CSV

Part numbers never change meaning and are not reused. First letter: A assembly, P printed, E electronics,
W wiring, H hardware, M material, T bench and tools, B mainboard component.
kind: assembly | printed | exact (only this maker part) | generic (anything that meets "spec").
offers: the first one is ordered, further ones are alternatives.
model: 3D data; found automatically for P parts and KiCad footprints, null = none available.
included_with: comes with another part, "qty" pieces per pack.
status: open (undecided, reason in note) | unused (not in the structure).
"""

import argparse
import csv
import json
import math
import re
import sys
from collections import Counter
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAINBOARD = ROOT / "track-c-hw-fw/mainboard/kicad/bunny_mainboard"
KICAD_MODELS = "https://gitlab.com/kicad/libraries/kicad-packages3D/-/raw/master/"
ROBOT = "A00"
ROOTS = (ROBOT, "A90", "A91", "A92")
PART_KEYS = {
    "name",
    "kind",
    "description",
    "spec",
    "manufacturer",
    "mpn",
    "datasheet",
    "model",
    "offers",
    "included_with",
    "spare",
    "status",
    "note",
    "bom",
}
OFFER_KEYS = {
    "supplier",
    "manufacturer",
    "mpn",
    "sku",
    "url",
    "pack_qty",
    "price",
    "currency",
    "price_date",
}
LINE_KEYS = {"pn", "qty", "step", "refdes", "note"}


def schematic() -> dict[str, dict[str, str]]:
    found = {}
    text = MAINBOARD.with_suffix(".kicad_sch").read_text()
    for block in text.split("\n  (symbol (lib_id ")[1:]:
        props = dict(re.findall(r'\(property "(\w+)" "([^"]*)"', block))
        if not props["Reference"].startswith("#"):
            props["in_bom"] = "yes" if "(in_bom yes)" in block else "no"
            found[props["Reference"]] = props
    return found


def board_models() -> dict[str, str]:
    """STEP link per designator, from the KiCad library model of its footprint."""
    found = {}
    text = MAINBOARD.with_suffix(".kicad_pcb").read_text()
    for block in re.split(r"\n\s*\(footprint ", text)[1:]:
        ref = re.search(r'"Reference" "([^"]+)"', block)
        model = re.search(r'\(model "\$\{KICAD\d+_3DMODEL_DIR\}/([^"]+)"', block)
        if ref and model:
            found[ref[1]] = KICAD_MODELS + model[1]
    return found


def print_config() -> dict:
    return json.loads((ROOT / "config/bunny.json").read_text())["print"]


def first_offer(part: dict) -> dict:
    return (part.get("offers") or [{}])[0]


def maker(part: dict) -> str:
    source = part if part["kind"] == "exact" else first_offer(part)
    names = (source.get("manufacturer"), source.get("mpn"))
    return " ".join(n for n in names if n)


def spec_text(part: dict) -> str:
    texts = []
    for key, value in part.get("spec", {}).items():
        if isinstance(value, list):
            value = " x ".join(map(str, value))
        name, _, unit = key.rpartition("_")
        if unit in ("mm", "a"):
            texts.append(f"{name.replace('_', ' ')} {value} {unit.replace('a', 'A')}")
        else:
            texts.append(f"{key.replace('_', ' ')} {value}")
    return ", ".join(texts)


class Bom:
    def __init__(self, parts: dict[str, dict]):
        self.parts = parts
        self.lines = [
            {"assembly": pn, **line}
            for pn, part in parts.items()
            for line in part.get("bom", [])
        ]
        self.models = self.find_models()

    @classmethod
    def load(cls) -> "Bom":
        parts: dict[str, dict] = {}
        for path in sorted((ROOT / "config/parts").glob("*.json")):
            for pn, part in json.loads(path.read_text()).items():
                if pn in parts:
                    raise ValueError(f"duplicate part number {pn} in {path.name}")
                parts[pn] = part
        return cls(parts)

    def find_models(self) -> dict[str, str]:
        """3D model per part: own link, local STEP export of printed parts, or the footprint model."""
        models = {pn: p["model"] for pn, p in self.parts.items() if "model" in p}
        for name in print_config()["parts"]:
            if name.startswith("P"):
                models.setdefault(name.split("_")[0], f"track-a-cad/out/{name}.step")
        board = board_models()
        for line in self.lines:
            for ref in line.get("refdes", []):
                if ref in board:
                    models.setdefault(line["pn"], board[ref])
        return {pn: link for pn, link in models.items() if link}

    def walk(self, root: str = ROBOT) -> Iterator[tuple[int, dict, int]]:
        """Depth, structure line and total quantity of everything below root."""

        def step(pn: str, count: int, path: tuple[str, ...]):
            if pn in path:
                raise ValueError(f"assembly loop: {' > '.join((*path, pn))}")
            for line in self.parts[pn].get("bom", []):
                total = count * line["qty"]
                yield len(path) + 1, line, total
                yield from step(line["pn"], total, (*path, pn))

        yield from step(root, 1, ())

    def usage(self, root: str = ROBOT) -> list[tuple[dict, int]]:
        return [(line, qty) for _, line, qty in self.walk(root)]

    def totals(self, *roots: str) -> Counter[str]:
        total: Counter[str] = Counter()
        for root in roots or ROOTS:
            for line, qty in self.usage(root):
                total[line["pn"]] += qty
        return total

    def step(self, num: str) -> list[tuple[str, int]]:
        """Parts first used in a manual step, merged by part number."""
        total: Counter[str] = Counter()
        for root in ROOTS:
            for line, qty in self.usage(root):
                if line.get("step") == num and qty and not line["pn"].startswith("A"):
                    total[line["pn"]] += qty
        return list(total.items())

    def bought(self, pn: str) -> bool:
        part = self.parts[pn]
        return part["kind"] in ("exact", "generic") and "included_with" not in part

    def piece_cost(self, pn: str) -> dict[str, Decimal]:
        """Cost of one piece or one assembly at pack price, without unused rest."""
        part = self.parts[pn]
        cost: dict[str, Decimal] = {}
        for line in part.get("bom", []):
            for currency, value in self.piece_cost(line["pn"]).items():
                total = cost.get(currency, Decimal(0))
                cost[currency] = total + value * line["qty"]
        offer = first_offer(part)
        if self.bought(pn) and "price" in offer:
            cost[offer["currency"]] = Decimal(offer["price"]) / offer["pack_qty"]
        return cost

    def order(self) -> list[dict]:
        rows = []
        for pn, qty in self.totals().items():
            if not qty or not self.bought(pn):
                continue
            part, offer = self.parts[pn], first_offer(self.parts[pn])
            pack = offer.get("pack_qty", 1)
            packs = math.ceil((qty + part.get("spare", 0)) / pack)
            price = offer.get("price")
            rows.append(
                {
                    "pn": pn,
                    "name": part["name"],
                    "kind": part["kind"],
                    "maker": maker(part),
                    "spec": spec_text(part),
                    "supplier": offer.get("supplier", ""),
                    "sku": offer.get("sku", ""),
                    "need": qty,
                    "spare": part.get("spare", 0),
                    "pack_qty": pack,
                    "packs": packs,
                    "price": price or "",
                    "total": str(Decimal(price) * packs) if price else "",
                    "currency": offer.get("currency", ""),
                    "price_date": offer.get("price_date", ""),
                    "status": part.get("status", "ok"),
                    "url": offer.get("url", ""),
                    "note": part.get("note", ""),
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

    def table(self, root: str) -> list[dict]:
        rows = []
        for depth, line, total in self.walk(root):
            part = self.parts[line["pn"]]
            offer = first_offer(part)
            rows.append(
                {
                    "level": depth,
                    "pn": line["pn"],
                    "name": part["name"],
                    "kind": part["kind"],
                    "qty": line["qty"],
                    "total_qty": total,
                    "refdes": " ".join(line.get("refdes", [])),
                    "step": line.get("step", ""),
                    "maker": maker(part),
                    "spec": spec_text(part),
                    "supplier": offer.get("supplier", ""),
                    "sku": offer.get("sku", ""),
                    "piece_cost": cost_text(self.piece_cost(line["pn"])),
                    "included_with": part.get("included_with", {}).get("pn", ""),
                    "status": part.get("status", "ok"),
                    "url": offer.get("url", ""),
                    "datasheet": part.get("datasheet", ""),
                    "model": self.models.get(line["pn"], ""),
                    "note": line.get("note") or part.get("note", ""),
                }
            )
        return rows

    def check(self) -> tuple[list[str], list[str]]:
        errors = []
        for line in self.lines:
            where = f"{line['assembly']} > {line.get('pn')}"
            if line.get("pn") not in self.parts:
                errors.append(f"{where}: unknown part number")
            if extra := line.keys() - LINE_KEYS - {"assembly"}:
                errors.append(f"{where}: unknown fields {sorted(extra)}")
            if not isinstance(line.get("qty"), int):
                errors.append(f"{where}: qty must be a whole number")
            elif line.get("note") != "DNP" and "refdes" in line:
                errors += self.check_refdes(where, line)
        used = {line.get("pn") for line in self.lines} | set(ROOTS)
        for pn, part in self.parts.items():
            errors += [f"{pn}: {e}" for e in self.check_part(pn, part, pn in used)]
        if errors:
            return errors, []
        errors += self.check_print()
        board_errors, warnings = self.check_board()
        return errors + board_errors, self.shortages() + warnings

    @staticmethod
    def check_refdes(where: str, line: dict) -> list[str]:
        if len(line["refdes"]) == line["qty"]:
            return []
        return [f"{where}: qty does not match the designators"]

    def check_part(self, pn: str, part: dict, used: bool) -> Iterator[str]:
        if not re.fullmatch(r"[APEWHMTB]\d\d[a-z]?", pn):
            yield "bad part number"
        if missing := {"name", "kind"} - part.keys():
            yield f"missing {sorted(missing)}"
            return
        if extra := part.keys() - PART_KEYS:
            yield f"unknown fields {sorted(extra)}"
        kind, status = part["kind"], part.get("status", "ok")
        if kind not in ("assembly", "printed", "exact", "generic"):
            yield f"bad kind {kind!r}"
        if ("bom" in part) != (kind == "assembly"):
            yield "exactly the assemblies have a bom"
        if ("spec" in part) != (kind == "generic"):
            yield "exactly the generic parts have a spec"
        if kind != "exact" and part.keys() & {"manufacturer", "mpn"}:
            yield "maker belongs into the offer unless kind is exact"
        if status not in ("ok", "open", "unused"):
            yield f"bad status {status!r}"
        if used == (status == "unused"):
            yield "status and use in the structure disagree"
        if status != "ok" and not part.get("note"):
            yield "note must say what is open"
        source = part.get("included_with")
        if source and source["pn"] not in self.parts:
            yield f"included_with unknown part {source['pn']}"
        for offer in part.get("offers", []):
            if extra := offer.keys() - OFFER_KEYS:
                yield f"unknown offer fields {sorted(extra)}"
            if missing := {"supplier", "url", "pack_qty"} - offer.keys():
                yield f"offer without {sorted(missing)}"
            if "price" in offer:
                if not re.fullmatch(r"\d+(\.\d+)?", offer["price"]):
                    yield f"bad price {offer['price']!r}"
                if not {"currency", "price_date"} <= offer.keys():
                    yield "price needs currency and price_date"
        if status == "ok" and self.bought(pn):
            offer = first_offer(part)
            if "price" not in offer:
                yield "no offer with a price"
            if kind == "exact" and not (part.get("mpn") or offer.get("sku")):
                yield "exact part without mpn or sku"

    def check_print(self) -> Iterator[str]:
        config = print_config()
        profiles = {k.split("_")[0] for k in config["parts"] if k.startswith("P")}
        printed = {pn for pn, p in self.parts.items() if p["kind"] == "printed"}
        for pn in sorted(profiles ^ printed):
            yield f"{pn}: only in {'print.parts' if pn in profiles else 'config/parts'}"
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
        board = {r: line["pn"] for line in self.lines for r in line.get("refdes", [])}
        symbols = schematic()
        for ref in sorted(symbols.keys() - board.keys()):
            if symbols[ref]["in_bom"] == "yes":
                errors.append(f"{ref}: in the schematic, not in the BOM")
        for ref in sorted(board.keys() - symbols.keys()):
            errors.append(f"{ref}: in the BOM, not in the schematic")
        for ref, pn in board.items():
            offer = first_offer(self.parts[pn])
            lcsc = symbols.get(ref, {}).get("LCSC")
            if lcsc and lcsc != offer.get("sku"):
                text = f"{ref}: schematic {lcsc}, {pn} {offer.get('sku')}"
                (errors if offer.get("supplier") == "JLCPCB" else warnings).append(text)
        return errors, warnings

    def shortages(self) -> list[str]:
        totals = self.totals()
        packs = {row["pn"]: row["packs"] for row in self.order()}
        result = []
        for pn, part in self.parts.items():
            source = part.get("included_with", {})
            if "qty" not in source or not totals[pn]:
                continue
            have = packs[source["pn"]] * source["qty"]
            if totals[pn] > have:
                result.append(
                    f"{pn} {part['name']}: need {totals[pn]}, "
                    f"{packs[source['pn']]}x {source['pn']} supplies {have}"
                )
        return result


def cost_text(cost: dict[str, Decimal]) -> str:
    return " + ".join(
        f"{v:.4f} {k}" if v < Decimal("0.1") else f"{v:.2f} {k}"
        for k, v in sorted(cost.items(), key=lambda c: (c[0] != "EUR", c[0]))
    )


def write_csv(rows: list[dict]) -> None:
    writer = csv.DictWriter(sys.stdout, rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def jlc_rows(bom: Bom) -> list[dict]:
    symbols = schematic()
    return [
        {
            "Comment": bom.parts[line["pn"]]["name"],
            "Designator": ", ".join(line["refdes"]),
            "Footprint": symbols[line["refdes"][0]]["Footprint"],
            "LCSC Part #": first_offer(bom.parts[line["pn"]])["sku"],
            "Part Number": line["pn"],
        }
        for line in bom.lines
        if "refdes" in line
        and line.get("note") != "DNP"
        and bom.parts[line["pn"]].get("included_with", {}).get("pn") == "E06"
    ]


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="check",
        choices=("check", "tree", "csv", "order", "json", "jlc"),
    )
    parser.add_argument("--root", default=ROBOT)
    args = parser.parse_args()
    bom = Bom.load()
    if args.root not in bom.parts:
        parser.error(f"unknown part number {args.root}")
    errors, warnings = bom.check()
    for text in warnings:
        print(f"WARN {text}", file=sys.stderr)
    for text in errors:
        print(f"FAIL {text}", file=sys.stderr)
    if errors:
        sys.exit(1)
    if args.command == "tree":
        root = bom.parts[args.root]
        print(f"{args.root} {root['name']}  {cost_text(bom.piece_cost(args.root))}")
        for depth, line, _ in bom.walk(args.root):
            part = bom.parts[line["pn"]]
            cost = cost_text(bom.piece_cost(line["pn"]))
            print(
                f"{'  ' * depth}{line['qty']}x {line['pn']} {part['name']}  [{part['kind']}]  {cost}"
            )
    elif args.command == "csv":
        write_csv(bom.table(args.root))
    elif args.command == "order":
        write_csv(bom.order())
        print(f"total {cost_text(bom.cost())}", file=sys.stderr)
    elif args.command == "json":
        document = {
            "parts": {
                pn: part | ({"model": bom.models[pn]} if pn in bom.models else {})
                for pn, part in bom.parts.items()
            },
            "quantities": {root: bom.totals(root) for root in ROOTS},
            "order": bom.order(),
            "cost": {k: str(v) for k, v in bom.cost().items()},
        }
        json.dump(document, sys.stdout, indent=1, ensure_ascii=False)
    elif args.command == "jlc":
        write_csv(jlc_rows(bom))
    else:
        kinds = Counter(p["kind"] for p in bom.parts.values())
        still_open = sum(p.get("status") == "open" for p in bom.parts.values())
        print(
            f"bom: {len(bom.parts)} parts {dict(kinds)}, {still_open} open, {len(bom.models)} with 3D model"
        )


if __name__ == "__main__":
    main()
