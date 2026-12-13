"""End-to-end analysis: PDF -> KPIs + targets -> greenwashing flags."""

from __future__ import annotations

from pathlib import Path

from .checks import run_checks
from .extract.kpi_rules import extract_kpis
from .extract.targets import extract_targets
from .models import AnalysisResult, Document
from .pdf import load_pdf


def analyze_document(doc: Document, llm=None) -> AnalysisResult:
    kpis, cands, ry = extract_kpis(doc)
    targets = extract_targets(doc)
    if ry:
        # a "target" dated in or before the reporting year is a claim of past achievement
        targets = [t for t in targets if t.target_year is None or t.target_year > ry]
    provider = "rules"
    if llm is not None:
        from .llm.extractor import refine_with_llm

        kpis, targets = refine_with_llm(doc, kpis, targets, llm, reporting_year=ry)
        provider = f"rules+{llm.name}"
    flags, series, score = run_checks(doc, kpis, cands, targets, ry)
    return AnalysisResult(
        document=doc.name,
        language=doc.language,
        n_pages=len(doc.pages),
        reporting_year=ry,
        kpis=kpis,
        series=series,
        targets=targets,
        flags=flags,
        risk_score=score,
        provider=provider,
    )


def analyze_pdf(source: str | Path | bytes, name: str | None = None, llm=None) -> AnalysisResult:
    return analyze_document(load_pdf(source, name=name), llm=llm)
