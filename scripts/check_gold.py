#!/usr/bin/env python3
"""Check that the printed number of every gold KPI occurs on the PDF page it cites.

This catches typos and wrong page numbers. It does not prove that the right row, year or
metric was labelled; that needs a person looking at the page.

    python scripts/check_gold.py --gold data/eval/gold --reports data/reports
"""

from __future__ import annotations

import argparse
import contextlib
import json
import re
import sys
from pathlib import Path

import pymupdf

# printed unit -> canonical unit (t, MWh, m3): kt, Mt, GJ, TJ, PJ, toe, ...
FACTORS = (1, 1e3, 1e6, 1e9, 1 / 3.6, 1e3 / 3.6, 1e6 / 3.6, 11.63, 1e-3)
NUMBER = re.compile(r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?(?!\d)|\d[\d.,]*\d|\d")


def _readings(number: str) -> set[float]:
    """Both ways to read a printed number: 1.234,5 and 1,234.5."""
    digits = re.sub(r"\s", "", number)
    out = set()
    for thousands, decimal in ((".", ","), (",", ".")):
        with contextlib.suppress(ValueError):
            out.add(float(digits.replace(thousands, "").replace(decimal, ".")))
    return out


def printed_number(as_printed: str, value: float) -> str:
    """The number in the quoted text that gives the labelled value after unit conversion.

    Thousands may be separated by spaces ("35 213 600"). Falls back to the last number when
    none converts to the value (US gallons, for example).
    """
    numbers = NUMBER.findall(as_printed)
    # "2022: 39 476 400" and "Scope 2 84 800" can also be read without joining groups
    numbers += re.findall(r"\d[\d.,]*\d|\d", as_printed)
    fits = [
        n
        for n in numbers
        if any(abs(r * f - value) <= 0.006 * abs(value) for r in _readings(n) for f in FACTORS)
    ]
    if fits:
        return re.sub(r"\s", "", max(reversed(fits), key=lambda n: len(re.sub(r"\D", "", n))))
    return numbers[-1] if numbers else ""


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
                number = printed_number(kpi["as_printed"], kpi["value"])
                text = re.sub(r"\s+", "", doc[kpi["page"] - 1].get_text())
                if not number or number not in text:
                    missing += 1
                    print(
                        f"{gold['id']}: {kpi['metric']} {kpi['year']} p{kpi['page']}: {number!r} not on page"
                    )
    print(f"{checked} values checked, {missing} not found, {skipped} reports skipped")
    return 1 if missing or skipped else 0


if __name__ == "__main__":
    sys.exit(main())
