#!/usr/bin/env python3
"""Check that the printed number of every gold KPI occurs on the PDF page it cites.

This catches typos and wrong page numbers. It does not prove that the right row, year or
metric was labelled; that needs a person looking at the page.

    python scripts/check_gold.py --gold data/eval/gold --reports data/reports
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pymupdf


def printed_number(as_printed: str) -> str:
    """The value is the last number with two or more digits in the quoted text."""
    numbers = re.findall(r"\d[\d.,]*\d|\d", as_printed)
    long = [n for n in numbers if len(re.sub(r"\D", "", n)) >= 2]
    return (long or numbers or [""])[-1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gold", type=Path, default=Path("data/eval/gold"))
    parser.add_argument("--reports", type=Path, default=Path("data/reports"))
    args = parser.parse_args()

    checked = missing = skipped = 0
    for path in sorted(args.gold.glob("*.json")):
        gold = json.loads(path.read_text(encoding="utf-8"))
        pdf = args.reports / f"{gold['id']}.pdf"
        if not pdf.exists():
            print(f"{gold['id']}: PDF not found, skipped")
            skipped += 1
            continue
        with pymupdf.open(pdf) as doc:
            for kpi in gold["kpis"]:
                checked += 1
                number = printed_number(kpi["as_printed"])
                text = re.sub(r"\s+", "", doc[kpi["page"] - 1].get_text())
                if not number or number not in text:
                    missing += 1
                    print(f"{gold['id']}: {kpi['metric']} {kpi['year']} p{kpi['page']}: {number!r} not on page")
    print(f"{checked} values checked, {missing} not found, {skipped} reports skipped")
    return 1 if missing or skipped else 0


if __name__ == "__main__":
    sys.exit(main())
