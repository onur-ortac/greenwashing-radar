"""Evaluation against hand-labelled gold files and the synthetic benchmark."""

from __future__ import annotations

import json
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .analyzer import analyze_pdf
from .models import AnalysisResult

SCOPE2_FAMILY = {"scope2", "scope2_market", "scope2_location"}


def _close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol * max(abs(b), 1e-9) + 0.5


def kpi_match(
    pred: AnalysisResult, metric: str, year: int, value: float, tol: float
) -> tuple[bool, bool]:
    """Return (attempted, correct) for one gold KPI.

    Scope 2 leniency: a gold scope2_market/location value may be matched by an unlabeled
    `scope2` prediction (and vice versa) because reports often omit the method in the row label.
    """
    s = pred.series
    cands = [s.get(metric, {}).get(year)]
    if metric in SCOPE2_FAMILY:
        cands += (
            [s.get(m, {}).get(year) for m in SCOPE2_FAMILY - {metric}]
            if metric == "scope2"
            else [s.get("scope2", {}).get(year)]
        )
    cands = [c for c in cands if c is not None]
    if not cands:
        return False, False
    return True, any(_close(c, value, tol) for c in cands)


@dataclass
class EvalReport:
    n_docs: int = 0
    gold_kpis: int = 0
    attempted: int = 0
    correct: int = 0
    ry_gold: int = 0
    ry_correct: int = 0
    by_metric: dict = field(
        default_factory=lambda: defaultdict(lambda: [0, 0, 0])
    )  # gold, attempted, correct
    by_lang: dict = field(default_factory=lambda: defaultdict(lambda: [0, 0, 0]))
    targets_gold: int = 0
    targets_pred: int = 0
    targets_correct: int = 0
    per_doc: list = field(default_factory=list)
    seconds: float = 0.0

    def summary(self) -> dict:
        def r(a, b):
            return round(a / b, 3) if b else None

        return {
            "documents": self.n_docs,
            "gold_kpis": self.gold_kpis,
            "kpi_recall": r(self.correct, self.gold_kpis),
            "kpi_precision": r(self.correct, self.attempted),
            "reporting_year_kpi_accuracy": r(self.ry_correct, self.ry_gold),
            "target_recall": r(self.targets_correct, self.targets_gold),
            "target_precision": r(self.targets_correct, self.targets_pred),
            "by_metric": {
                k: {"gold": v[0], "recall": r(v[2], v[0]), "precision": r(v[2], v[1])}
                for k, v in sorted(self.by_metric.items())
            },
            "by_language": {
                k: {"gold": v[0], "recall": r(v[2], v[0]), "precision": r(v[2], v[1])}
                for k, v in sorted(self.by_lang.items())
            },
            "seconds_per_doc": r(self.seconds, self.n_docs),
        }


def target_match(pred_targets, gold_targets) -> int:
    used = set()
    hits = 0
    for g in gold_targets:
        for i, p in enumerate(pred_targets):
            if i in used or p.type.value != g["type"] or p.target_year != g.get("target_year"):
                continue
            if g.get("target_pct") is not None and (
                p.target_pct is None or abs(p.target_pct - g["target_pct"]) > 0.5
            ):
                continue
            used.add(i)
            hits += 1
            break
    return hits


def split_of(doc_id: str, forced_dev: tuple[str, ...] = ("thy-2023-tr", "videndum-2023-en")) -> str:
    """Deterministic dev/test split (~40/60) by hashing the id.

    Extractor rules may only be tuned by looking at *dev* errors; the README reports *test*.
    Reports inspected during development before the split existed are forced into dev.
    """
    import hashlib

    if doc_id in forced_dev:
        return "dev"
    return "dev" if int(hashlib.sha1(doc_id.encode()).hexdigest(), 16) % 10 < 4 else "test"


def evaluate(
    gold_dir: Path,
    reports_dir: Path,
    tol: float = 0.01,
    llm=None,
    ids: list[str] | None = None,
    split: str | None = None,
) -> EvalReport:
    rep = EvalReport()
    for gp in sorted(Path(gold_dir).glob("*.json")):
        gold = json.loads(gp.read_text(encoding="utf-8"))
        if ids and gold["id"] not in ids:
            continue
        if split and split_of(gold["id"]) != split:
            continue
        if split and split_of(gold["id"]) != split:
            continue
        pdf = Path(reports_dir) / f"{gold['id']}.pdf"
        if not pdf.exists():
            continue
        t0 = time.time()
        try:
            pred = analyze_pdf(pdf, llm=llm)
        except Exception as e:  # one broken report must not kill the whole evaluation
            pred = AnalysisResult(document=pdf.name, language="?", n_pages=0)
            rep.per_doc.append({"id": gold["id"], "exception": repr(e)})
        rep.seconds += time.time() - t0
        rep.n_docs += 1
        doc_stats = {
            "id": gold["id"],
            "language": gold.get("language"),
            "gold": 0,
            "correct": 0,
            "errors": [],
        }
        for k in gold.get("kpis", []):
            att, ok = kpi_match(pred, k["metric"], k["year"], k["value"], tol)
            rep.gold_kpis += 1
            rep.attempted += att
            rep.correct += ok
            mstat = rep.by_metric[k["metric"]]
            lstat = rep.by_lang[gold.get("language", "?")]
            for st in (mstat, lstat):
                st[0] += 1
                st[1] += att
                st[2] += ok
            if k["year"] == gold.get("report_year"):
                rep.ry_gold += 1
                rep.ry_correct += ok
            doc_stats["gold"] += 1
            doc_stats["correct"] += ok
            if not ok:
                got = pred.series.get(k["metric"], {}).get(k["year"])
                doc_stats["errors"].append(
                    {"metric": k["metric"], "year": k["year"], "gold": k["value"], "pred": got}
                )
        gt = gold.get("targets", [])
        rep.targets_gold += len(gt)
        rep.targets_pred += len(pred.targets)
        rep.targets_correct += target_match(pred.targets, gt)
        doc_stats["flags"] = [f.code for f in pred.flags]
        doc_stats["risk_score"] = pred.risk_score
        rep.per_doc.append(doc_stats)
    return rep


def synthetic_benchmark(n: int = 200, seed0: int = 1000) -> dict:
    """Flag-detection precision/recall and KPI accuracy on generated reports with known truth."""
    from .synthetic import generate, to_pdf_bytes

    tp = defaultdict(int)
    fp = defaultdict(int)
    fn = defaultdict(int)
    kpi_total = kpi_ok = 0
    for i in range(n):
        r = generate(seed0 + i)
        res = analyze_pdf(to_pdf_bytes(r), name=r.id)
        got = {f.code for f in res.flags}
        for c in got | r.planted_flags:
            if c in got and c in r.planted_flags:
                tp[c] += 1
            elif c in got:
                fp[c] += 1
            else:
                fn[c] += 1
        for m, s in r.kpis.items():
            for y, v in s.items():
                kpi_total += 1
                kpi_ok += _close(res.series.get(m, {}).get(y, -1e18), v, 0.01)
    codes = sorted(set(tp) | set(fp) | set(fn))
    per = {
        c: {
            "tp": tp[c],
            "fp": fp[c],
            "fn": fn[c],
            "precision": round(tp[c] / (tp[c] + fp[c]), 3) if tp[c] + fp[c] else None,
            "recall": round(tp[c] / (tp[c] + fn[c]), 3) if tp[c] + fn[c] else None,
        }
        for c in codes
    }
    T, F, N = sum(tp.values()), sum(fp.values()), sum(fn.values())
    return {
        "reports": n,
        "kpi_accuracy": round(kpi_ok / kpi_total, 4),
        "flag_precision": round(T / (T + F), 3) if T + F else None,
        "flag_recall": round(T / (T + N), 3) if T + N else None,
        "per_flag": per,
    }
