"""Command line interface: `greenradar analyze report.pdf`, `greenradar eval`, `greenradar ask`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .rag import RETRIEVERS


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="greenradar", description="Greenwashing Radar")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyze", help="analyze a sustainability report PDF")
    a.add_argument("pdf")
    a.add_argument("--llm", default=None, help="anthropic | mock | none (default: env)")
    a.add_argument("--json", action="store_true", help="print full JSON")
    q = sub.add_parser("ask", help="ask a question about a report (RAG)")
    q.add_argument("pdf")
    q.add_argument("question")
    q.add_argument("--llm", default=None)
    q.add_argument(
        "--retriever",
        choices=RETRIEVERS,
        default=None,
        help="lexical (default) | hnsw (adds dense search, needs the hnsw extra)",
    )
    e = sub.add_parser("eval", help="evaluate on gold labels")
    e.add_argument("--gold", default="data/eval/gold")
    e.add_argument("--reports", default="data/reports")
    e.add_argument("--llm", default="none")
    e.add_argument("--out", default=None)
    e.add_argument("--split", choices=["dev", "test"], default=None)
    e.add_argument("--llm-mode", default=None, help="verify | extract | both (default: both)")
    c = sub.add_parser("cost", help="estimate the Claude cost of running the eval set")
    c.add_argument("--gold", default="data/eval/gold")
    c.add_argument("--reports", default="data/reports")
    s = sub.add_parser("bench", help="synthetic benchmark")
    s.add_argument("-n", type=int, default=200)
    args = ap.parse_args(argv)

    from .llm import get_provider

    if args.cmd == "analyze":
        from .analyzer import analyze_pdf

        res = analyze_pdf(args.pdf, llm=get_provider(args.llm))
        if args.json:
            print(res.model_dump_json(indent=2))
            return 0
        print(
            f"{res.document} | lang={res.language} | pages={res.n_pages} | reporting year={res.reporting_year} | provider={res.provider}"
        )
        print(f"Greenwashing risk score: {res.risk_score}/100\n")
        print("KPIs (reporting year):")
        for k in res.kpis:
            if k.year == res.reporting_year:
                print(
                    f"  {k.metric.value:18s} {k.value:>16,.1f} {k.unit:6s} p.{k.page}  conf={k.confidence}"
                )
        print("\nTargets:")
        for t in res.targets:
            print(
                f"  {t.type.value:15s} {','.join(t.scopes) or '-':20s} {t.target_pct or '':>5} by {t.target_year} (base {t.base_year}) p.{t.page}"
            )
        print("\nFlags:")
        for f in res.flags:
            print(f"  [{f.severity.value.upper():6s}] {f.code}: {f.title}")
        return 0
    if args.cmd == "ask":
        from .llm.extractor import answer_question
        from .pdf import load_pdf

        out = answer_question(
            load_pdf(args.pdf),
            args.question,
            llm=get_provider(args.llm),
            retriever=args.retriever,
        )
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "eval":
        from .evaluation import evaluate

        llm = get_provider(args.llm)
        rep = evaluate(
            Path(args.gold), Path(args.reports), llm=llm, split=args.split, llm_mode=args.llm_mode
        )
        out = {"summary": rep.summary(), "per_doc": rep.per_doc}
        if llm is not None and getattr(llm, "usage", None):
            from .llm.cost import actual_cost

            out["summary"]["llm_usage"] = dict(llm.usage, usd=actual_cost(llm.usage))
        txt = json.dumps(out, ensure_ascii=False, indent=2)
        if args.out:
            Path(args.out).write_text(txt, encoding="utf-8")
        print(json.dumps(out["summary"], indent=2))
        return 0
    if args.cmd == "cost":
        from .extract.kpi_rules import extract_kpis
        from .llm.cost import estimate_document
        from .llm.extractor import build_context
        from .pdf import load_pdf

        total, rows = 0.0, []
        for gp in sorted(Path(args.gold).glob("*.json")):
            pdf = Path(args.reports) / f"{gp.stem}.pdf"
            if not pdf.exists():
                continue
            doc = load_pdf(pdf)
            kpis, _, _ = extract_kpis(doc)
            ctx = build_context(doc, kpi_pages=[k.page for k in kpis if k.page])
            est = estimate_document(doc, len(kpis), ctx)
            rows.append({"id": gp.stem, **est})
            total += est["usd"]
        print(
            json.dumps(
                {"reports": len(rows), "estimated_usd": round(total, 2), "per_doc": rows}, indent=2
            )
        )
        return 0
    if args.cmd == "bench":
        from .evaluation import synthetic_benchmark

        print(json.dumps(synthetic_benchmark(args.n), indent=2))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
