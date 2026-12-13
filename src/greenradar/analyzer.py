"""End-to-end analysis: PDF -> KPIs + targets -> greenwashing flags."""

from __future__ import annotations

from pathlib import Path

from .checks import run_checks
from .extract.kpi_rules import extract_kpis
from .extract.targets import extract_targets
from .models import AnalysisResult, Document
from .pdf import load_pdf


def analyze_document(doc: Document, llm=None, llm_mode: str | None = None) -> AnalysisResult:
    kpis, cands, ry = extract_kpis(doc)
    targets = extract_targets(doc)
    if ry:
        # a "target" dated in or before the reporting year is a claim of past achievement
        targets = [t for t in targets if t.target_year is None or t.target_year > ry]
    provider = "rules"
    llm_stats: dict = {}
    if llm is not None:
        import os

        from .llm.extractor import build_context, refine_with_llm, verify_kpis

        mode = (llm_mode or os.getenv("GREENRADAR_LLM_MODE") or "both").lower()
        # one shared, cached context: verification re-reads it from the prompt cache
        ctx = build_context(doc, kpi_pages=[k.page for k in kpis if k.page])
        if mode in ("verify", "both"):
            kpis, llm_stats = verify_kpis(doc, kpis, llm, context=ctx)
        if mode in ("extract", "both"):
            kpis, targets = refine_with_llm(doc, kpis, targets, llm, reporting_year=ry, context=ctx)
        provider = f"rules+{llm.name}:{mode}"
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


def analyze_pdf(
    source: str | Path | bytes, name: str | None = None, llm=None, llm_mode: str | None = None
) -> AnalysisResult:
    return analyze_document(load_pdf(source, name=name), llm=llm, llm_mode=llm_mode)
