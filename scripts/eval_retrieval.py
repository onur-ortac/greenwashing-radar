"""Lexical vs HNSW-hybrid retrieval on the development reports (no LLM call).

Two questions, both scored against the page numbers in the gold labels:
  1. hit@k: for a (report, metric) query, is a page that prints the labelled value in the top k?
  2. context: does the excerpt block that Radar would send to Claude (`build_context`, as shipped)
     contain that page, and does it contain the printed number itself? Reported separately for
     labels the rules got wrong or missed, since those are the ones Claude could still fix.

    python scripts/eval_retrieval.py --reports data/reports --out results/retrieval_dev.json

Reports are split over --workers processes. Uses the development gold only; the hold-out set
stays out on purpose.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from multiprocessing import get_context
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_gold import printed_number  # noqa: E402

GOLD = Path(__file__).resolve().parents[1] / "data/eval/gold"

# Same bilingual queries as bench/radar_retrieval.py in hnsw-from-scratch, unchanged.
QUERIES = {
    "scope1": "Scope 1 direct GHG emissions tCO2e | Kapsam 1 doğrudan sera gazı emisyonları ton CO2e",
    "scope2": "Scope 2 indirect GHG emissions from purchased electricity tCO2e | Kapsam 2 dolaylı sera gazı emisyonları",
    "scope2_market": "Scope 2 market-based emissions tCO2e | Kapsam 2 pazar bazlı emisyonlar",
    "scope2_location": "Scope 2 location-based emissions tCO2e | Kapsam 2 konum bazlı emisyonlar",
    "scope3": "Scope 3 other indirect value chain emissions tCO2e | Kapsam 3 diğer dolaylı emisyonlar değer zinciri",
    "total_ghg": "total GHG emissions Scope 1 and 2 tCO2e | toplam sera gazı emisyonları Kapsam 1+2",
    "energy": "total energy consumption MWh GJ | toplam enerji tüketimi",
    "renewable_share": "share of renewable electricity percentage | yenilenebilir enerji payı yüzde",
    "water_withdrawal": "total water withdrawal m3 megalitres | toplam su çekimi m3",
    "water_consumption": "total water consumption m3 | toplam su tüketimi",
    "waste": "total waste generated tonnes hazardous non-hazardous | toplam atık miktarı ton tehlikeli tehlikesiz",
}
KINDS = ("lexical", "hnsw")


def one_report(args) -> dict:
    gold_path, reports = args
    from greenradar.analyzer import analyze_document
    from greenradar.evaluation import kpi_match
    from greenradar.llm.extractor import build_context
    from greenradar.pdf import load_pdf
    from greenradar.rag import get_retriever

    g = json.loads(Path(gold_path).read_text(encoding="utf-8"))
    doc = load_pdf(Path(reports) / f"{g['id']}.pdf")
    pred = analyze_document(doc)  # rules only
    rule_pages = [k.page for k in pred.kpis if k.page]
    row = {"id": g["id"], "queries": [], "labels": [], "context_chars": {}, "index_s": {}}
    ctx_pages = {}
    ranks: dict[str, dict] = {}
    pages_by_metric: dict[str, set[int]] = {}
    for k in g["kpis"]:
        pages_by_metric.setdefault(k["metric"], set()).add(int(k["page"]))
    for kind in KINDS:
        t = time.perf_counter()
        retr = get_retriever(doc, kind)
        row["index_s"][kind] = round(time.perf_counter() - t, 2)
        row["n_chunks"] = len(retr.chunks)
        for m, pages in pages_by_metric.items():
            hits = [c.page for c, _ in retr.search(QUERIES[m], k=10)]
            ranks.setdefault(m, {})[kind] = next(
                (i + 1 for i, p in enumerate(hits) if p in pages), None
            )
        ctx = build_context(doc, kpi_pages=rule_pages, retriever=kind)
        row["context_chars"][kind] = len(ctx)
        ctx_pages[kind] = {}  # page -> its excerpt text without whitespace
        for block in ctx.removeprefix("EXCERPTS:\n").split("\n\n---\n\n"):
            if m := re.match(r"\[page (\d+)", block):
                body = re.sub(r"\s", "", block)
                ctx_pages[kind][int(m[1])] = ctx_pages[kind].get(int(m[1]), "") + body
    row["queries"] = [{"metric": m, "rank": r} for m, r in ranks.items()]
    for k in g["kpis"]:
        _, ok = kpi_match(pred, k["metric"], k["year"], k["value"], 0.01)
        row["labels"].append(
            {
                "metric": k["metric"],
                "year": k["year"],
                "page": k["page"],
                "rules_ok": ok,
                "in_context": {kind: int(k["page"]) in ctx_pages[kind] for kind in KINDS},
                "number_in_context": {
                    kind: printed_number(k["as_printed"], k["value"])
                    in ctx_pages[kind].get(int(k["page"]), "")
                    for kind in KINDS
                },
            }
        )
    return row


def summarize(rows: list[dict]) -> dict:
    qs = [q for r in rows for q in r["queries"]]
    labels = [x for r in rows for x in r["labels"]]
    todo = [x for x in labels if not x["rules_ok"]]

    def mean(xs):
        xs = list(xs)
        return round(sum(xs) / len(xs), 3) if xs else None

    out = {
        "n_reports": len(rows),
        "n_chunks": sum(r["n_chunks"] for r in rows),
        "n_queries": len(qs),
        "n_labels": len(labels),
        "n_labels_rules_wrong_or_missed": len(todo),
    }
    for kind in KINDS:
        rk = [q["rank"][kind] for q in qs]
        out[kind] = {f"hit@{k}": mean(r is not None and r <= k for r in rk) for k in (1, 3, 5, 10)}
        out[kind] |= {
            "mrr@10": mean(1 / r if r else 0 for r in rk),
            "label_page_in_context": mean(x["in_context"][kind] for x in labels),
            "label_page_in_context_rules_wrong_or_missed": mean(
                x["in_context"][kind] for x in todo
            ),
            "label_number_in_context": mean(x["number_in_context"][kind] for x in labels),
            "label_number_in_context_rules_wrong_or_missed": mean(
                x["number_in_context"][kind] for x in todo
            ),
            "mean_context_chars": round(mean(r["context_chars"][kind] for r in rows)),
            "index_s_per_report": mean(r["index_s"][kind] for r in rows),
        }
    a, b = KINDS
    out["paired"] = {
        "hit@5": _pair([(_le5(q["rank"][a]), _le5(q["rank"][b])) for q in qs]),
        "number_in_context_rules_wrong_or_missed": _pair(
            [(x["number_in_context"][a], x["number_in_context"][b]) for x in todo]
        ),
        "context_reports_better_worse": _reports(rows),
    }
    return out


def _le5(r):
    return r is not None and r <= 5


def _pair(pairs):
    return {
        "gained": sum(not x and y for x, y in pairs),
        "lost": sum(x and not y for x, y in pairs),
    }


def _reports(rows):
    diff = [
        sum(
            x["number_in_context"]["hnsw"] - x["number_in_context"]["lexical"]
            for x in r["labels"]
            if not x["rules_ok"]
        )
        for r in rows
    ]
    return {"better": sum(d > 0 for d in diff), "worse": sum(d < 0 for d in diff)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reports", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--only", nargs="*", help="report ids, for a quick check")
    a = ap.parse_args()
    os.environ.setdefault("OMP_NUM_THREADS", str(max(1, os.cpu_count() // a.workers)))
    os.environ.setdefault("NUMBA_NUM_THREADS", os.environ["OMP_NUM_THREADS"])
    jobs = [
        (str(p), a.reports) for p in sorted(GOLD.glob("*.json")) if not a.only or p.stem in a.only
    ]
    # biggest PDFs first keeps the workers evenly busy
    jobs.sort(key=lambda j: -(Path(a.reports) / f"{Path(j[0]).stem}.pdf").stat().st_size)
    rows = []
    with get_context("spawn").Pool(a.workers) as pool:
        for r in pool.imap_unordered(one_report, jobs):
            rows.append(r)
            print(f"[{len(rows)}/{len(jobs)}] {r['id']} {r['n_chunks']} chunks", flush=True)
    rows.sort(key=lambda r: r["id"])
    out = {"summary": summarize(rows), "per_report": rows}
    Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out["summary"], indent=2))


if __name__ == "__main__":
    main()
