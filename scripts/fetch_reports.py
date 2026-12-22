#!/usr/bin/env python3
"""Download the evaluation PDFs from their publishers and check each SHA-256.

The PDFs are copyrighted and are not part of this repository. Publishers sometimes move or
replace files; those reports are listed at the end and have to be found by hand.

    python scripts/fetch_reports.py --out data/reports
    python scripts/fetch_reports.py --index data/eval/index_holdout.csv --out data/reports_holdout
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
import urllib.request
from pathlib import Path


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch(row: dict[str, str], out: Path, timeout: float) -> str:
    """Return "ok", "cached" or a reason for failure. Only verified files are saved."""
    dest = out / f"{row['id']}.pdf"
    if dest.exists() and sha256(dest.read_bytes()) == row["sha256"]:
        return "cached"
    request = urllib.request.Request(row["url"], headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read()
    except (OSError, ValueError) as exc:
        return f"download failed: {exc}"
    if sha256(data) != row["sha256"]:
        return "checksum mismatch (the publisher changed the file, or blocked the download)"
    dest.write_bytes(data)
    return "ok"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--index", type=Path, default=Path("data/eval/index.csv"))
    parser.add_argument("--out", type=Path, default=Path("data/reports"))
    parser.add_argument("--only", nargs="*", help="report ids to fetch (default: all)")
    parser.add_argument("--timeout", type=float, default=60)
    args = parser.parse_args()

    with args.index.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if not args.only or r["id"] in args.only]
    args.out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for row in rows:
        status = fetch(row, args.out, args.timeout)
        failed += status not in ("ok", "cached")
        print(f"{row['id']:28s} {status}", flush=True)
    print(f"{len(rows) - failed}/{len(rows)} reports verified in {args.out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
