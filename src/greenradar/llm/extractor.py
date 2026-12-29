"""LLM-assisted extraction with grounding checks.

Division of labour:
  * the retriever picks the few pages that matter (a 200-page report never goes to the model);
  * Claude reads them and returns KPIs *as printed* (value string, unit string, page);
  * deterministic code converts units and verifies that the printed value really occurs on
    the cited page. Ungrounded LLM values are dropped, so hallucinated numbers cannot enter
    the result.
"""

from __future__ import annotations

import re
from enum import Enum

from pydantic import BaseModel, Field

from ..extract.numbers import find_unit, parse_number
from ..models import CANONICAL_UNIT, KPI, Document, Metric, Target, TargetType
from ..rag import HybridRetriever

SYSTEM = (
    "You are an ESG data analyst. You extract reported sustainability KPIs and climate targets "
    "from excerpts of corporate sustainability reports written in English or Turkish. "
    "Only report numbers that are literally printed in the excerpts. Copy the value exactly as "
    "printed (keep thousands separators), give the unit exactly as printed, and the page number "
    "shown in the excerpt header. Never compute, convert or estimate values."
)

QUERIES = {
    "ghg": "Scope 1 Scope 2 Scope 3 GHG emissions tCO2e Kapsam 1 Kapsam 2 Kapsam 3 sera gazı emisyonları ton CO2e market-based location-based total",
    "energy": "total energy consumption MWh GJ renewable electricity share toplam enerji tüketimi yenilenebilir",
    "water_waste": "water withdrawal water consumption m3 megalitres total waste generated tonnes su çekimi su tüketimi toplam atık",
    "targets": "target reduce emissions by 2030 net zero 2050 baseline carbon neutral hedef azaltım net sıfır karbon nötr baz yılı",
}


class LLMKPI(BaseModel):
    metric: Metric
    year: int
    value_as_printed: str
    unit_as_printed: str
    page: int


class LLMTarget(BaseModel):
    type: TargetType
    scopes: list[str] = Field(description="subset of scope1, scope2, scope3")
    target_pct: float | None
    base_year: int | None
    target_year: int | None
    intensity: bool
    quote: str
    page: int


class LLMExtraction(BaseModel):
    kpis: list[LLMKPI] = Field(default_factory=list)
    targets: list[LLMTarget] = Field(default_factory=list)


def build_context(
    doc: Document,
    k_per_query: int = 4,
    max_chars: int = 40000,
    kpi_pages: list[int] | None = None,
) -> str:
    """Report excerpts for the model: the pages the rule extractor took values from (as
    visual lines, so table rows stay intact) plus the best retrieved passages."""
    parts: list[str] = []
    total = 0
    by_num = {p.number: p for p in doc.pages}
    for n in sorted(set(kpi_pages or []))[:12]:
        page = by_num.get(n)
        if page is None:
            continue
        body = "\n".join(page.lines) if page.lines else page.text
        block = f"[page {n} | table rows, cells separated by ' | ']\n{body[:6000]}"
        if total + len(block) > max_chars:
            break
        parts.append(block)
        total += len(block)
    retr = HybridRetriever.from_document(doc)
    seen: set[int] = set()
    for q in QUERIES.values():
        for chunk, _ in retr.search(q, k=k_per_query):
            if chunk.id in seen or chunk.page in (kpi_pages or []):
                continue
            seen.add(chunk.id)
            block = f"[page {chunk.page}]\n{chunk.text}"
            if total + len(block) > max_chars:
                break
            parts.append(block)
            total += len(block)
    return "EXCERPTS:\n" + "\n\n---\n\n".join(parts)


def _grounded(value_str: str, page_text: str) -> bool:
    v = re.sub(r"\s", "", value_str)
    return bool(v) and v in re.sub(r"\s", "", page_text)


def llm_kpis_to_model(ext: LLMExtraction, doc: Document) -> list[KPI]:
    pages = {p.number: p.text for p in doc.pages}
    out = []
    for k in ext.kpis:
        page_text = pages.get(k.page, "")
        if not _grounded(k.value_as_printed, page_text):
            continue  # hallucination guard
        v = parse_number(k.value_as_printed, doc.language)
        canon = CANONICAL_UNIT[k.metric]
        u = ("%", 1.0, "%") if canon == "%" else find_unit(k.unit_as_printed, canon)
        if v is None or u is None:
            continue
        out.append(
            KPI(
                metric=k.metric,
                value=v * u[1],
                unit=canon,
                year=k.year,
                page=k.page,
                evidence=f"LLM: {k.value_as_printed} {k.unit_as_printed}",
                raw_value=k.value_as_printed,
                raw_unit=k.unit_as_printed,
                confidence=0.85,
                method="llm",
            )
        )
    return out


def merge_kpis(rule: list[KPI], llm: list[KPI]) -> list[KPI]:
    merged = {(k.metric, k.year): k for k in rule}
    for k in llm:
        key = (k.metric, k.year)
        r = merged.get(key)
        if r is None:
            merged[key] = k
        elif abs(r.value - k.value) <= 0.01 * max(abs(r.value), 1):
            merged[key] = r.model_copy(update={"confidence": 0.99, "method": "rule+llm"})
        elif r.confidence < 0.8:
            merged[key] = k
    return sorted(merged.values(), key=lambda k: (k.metric.value, k.year or 0))


def refine_with_llm(
    doc: Document,
    kpis: list[KPI],
    targets: list[Target],
    llm,
    reporting_year: int | None = None,
    context: str | None = None,
):
    ctx = (
        context
        if context is not None
        else build_context(doc, kpi_pages=[k.page for k in kpis if k.page])
    )
    prompt = (
        f"Report: {doc.name} (language: {doc.language}, reporting year: {reporting_year or 'unknown'}).\n"
        "Extract every absolute value (not intensities, not targets) for these metrics, for every year shown: "
        + ", ".join(m.value for m in Metric)
        + ". Use scope2 only when the report does not say market- or location-based. "
        "Also extract the company's own climate targets (reduction %, base year, target year, net zero, "
        "carbon neutral, renewable share). Skip national, EU, sector or subsidiary targets."
    )
    ext = llm.structured(SYSTEM, prompt, LLMExtraction, cached_prefix=ctx)
    new_kpis = merge_kpis(kpis, llm_kpis_to_model(ext, doc))
    new_targets = list(targets)
    keys = {(t.type, t.target_year, t.target_pct) for t in targets}
    for t in ext.targets:
        if (t.type, t.target_year, t.target_pct) in keys:
            continue
        new_targets.append(
            Target(
                type=t.type,
                scopes=sorted(set(t.scopes)),
                target_pct=t.target_pct,
                base_year=t.base_year,
                target_year=t.target_year,
                intensity=t.intensity,
                text=t.quote[:400],
                page=t.page,
                method="llm",
            )
        )
    return new_kpis, new_targets


class Verdict(str, Enum):
    CONFIRMED = "confirmed"
    CORRECTED = "corrected"
    REJECTED = "rejected"
    NOT_IN_EXCERPTS = "not_in_excerpts"


class LLMCheck(BaseModel):
    id: int
    verdict: Verdict
    corrected_value_as_printed: str | None = Field(
        description="only for 'corrected': the right value exactly as printed"
    )
    corrected_unit_as_printed: str | None
    reason: str = Field(description="at most 15 words")


class LLMVerification(BaseModel):
    checks: list[LLMCheck] = Field(default_factory=list)


VERIFY_TASK = (
    "Below are values that a rule-based parser extracted from this report. For each one, look at "
    "the cited page and decide:\n"
    "- confirmed: the page prints exactly this value for this metric and year, as an absolute "
    "company-level figure (not an intensity, a target, a percentage change, a subsidiary or a "
    "single site), in the unit given;\n"
    "- corrected: the page prints a different value for this metric and year (wrong column, wrong "
    "row or wrong scale); give that value and its unit exactly as printed;\n"
    "- rejected: the page has no such figure for this metric and year, or the value is an "
    "intensity, target, change, subsidiary or site value;\n"
    "- not_in_excerpts: the cited page is not in the excerpts.\n"
    "Metric meanings: scope1, scope2 (method not stated), scope2_market, scope2_location, scope3 "
    "and total_ghg in tonnes CO2e; energy = total energy consumption; renewable_share in %; "
    "water_withdrawal, water_consumption in m3; waste = total waste generated in tonnes.\n\n"
)


def verify_kpis(
    doc: Document, kpis: list[KPI], llm, context: str | None = None
) -> tuple[list[KPI], dict]:
    """Ask the model to confirm, correct or reject each rule value against its page.

    Corrections are only accepted when the corrected value literally appears on the cited page
    (same grounding guard as extraction). Values the model cannot see are kept unchanged.
    Returns the new KPI list and counts per verdict.
    """
    rule = [k for k in kpis if k.method == "rule" and k.page]
    stats = {v.value: 0 for v in Verdict} | {"ungrounded_correction": 0}
    if not rule:
        return kpis, stats
    ctx = context if context is not None else build_context(doc, kpi_pages=[k.page for k in rule])
    lines = [
        f"{i}. {k.metric.value} | year {k.year} | value {k.raw_value or k.value} "
        f"{k.raw_unit or k.unit} | page {k.page} | row: {k.evidence[:160]}"
        for i, k in enumerate(rule)
    ]
    res = llm.structured(
        SYSTEM, VERIFY_TASK + "VALUES:\n" + "\n".join(lines), LLMVerification, cached_prefix=ctx
    )
    pages = {p.number: p.text for p in doc.pages}
    by_id = {c.id: c for c in res.checks}
    out: list[KPI] = [k for k in kpis if not (k.method == "rule" and k.page)]
    for i, k in enumerate(rule):
        c = by_id.get(i)
        if c is None or c.verdict == Verdict.NOT_IN_EXCERPTS:
            stats[Verdict.NOT_IN_EXCERPTS.value] += 1
            out.append(k)
            continue
        stats[c.verdict.value] += 1
        if c.verdict == Verdict.CONFIRMED:
            out.append(k.model_copy(update={"confidence": 0.99, "method": "rule+llm"}))
        elif c.verdict == Verdict.CORRECTED and c.corrected_value_as_printed:
            if not _grounded(c.corrected_value_as_printed, pages.get(k.page or 0, "")):
                stats["ungrounded_correction"] += 1
                out.append(k)
                continue
            v = parse_number(c.corrected_value_as_printed, doc.language)
            canon = CANONICAL_UNIT[k.metric]
            u = (
                ("%", 1.0, "%")
                if canon == "%"
                else find_unit(c.corrected_unit_as_printed or "", canon)
            )
            if v is None or u is None:
                out.append(k)
                continue
            out.append(
                k.model_copy(
                    update={
                        "value": v * u[1],
                        "raw_value": c.corrected_value_as_printed,
                        "raw_unit": c.corrected_unit_as_printed,
                        "confidence": 0.9,
                        "method": "llm-corrected",
                        "evidence": f"LLM corrected: {c.reason}"[:300],
                    }
                )
            )
        # rejected: dropped
    out.sort(key=lambda k: (k.metric.value, k.year or 0))
    return out, stats


NO_TEXT = "No readable text found in this PDF. It may be a scan; run OCR on it and try again."


def answer_question(doc: Document, question: str, llm=None, k: int = 5) -> dict:
    """RAG Q&A with page citations. Without an LLM, returns the best passages (extractive)."""
    retr = HybridRetriever.from_document(doc)
    if not retr.chunks:
        return {"answer": NO_TEXT, "sources": [], "mode": "no_text"}
    hits = retr.search(question, k=k)
    sources = [{"page": c.page, "text": c.text[:800], "score": round(s, 4)} for c, s in hits]
    if llm is None:
        return {"answer": None, "sources": sources, "mode": "extractive"}
    ctx = "\n\n---\n\n".join(f"[page {c.page}]\n{c.text}" for c, _ in hits)
    ans = llm.text(
        "Answer questions about a sustainability report using only the excerpts. Cite pages like (p. 12). "
        "If the excerpts do not contain the answer, say so. Answer in the language of the question.",
        f"QUESTION: {question}\n\nEXCERPTS:\n{ctx}",
    )
    return {"answer": ans, "sources": sources, "mode": llm.name}
