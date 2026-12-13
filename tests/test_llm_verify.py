"""Verifier: the model confirms, corrects or rejects rule values; corrections must be grounded."""

from greenradar.analyzer import analyze_document
from greenradar.llm import MockProvider
from greenradar.llm.extractor import LLMVerification, verify_kpis
from greenradar.models import Metric
from greenradar.pdf import document_from_text

TEXT = (
    "GHG emissions (tCO2e) | 2022 | 2023\n"
    "Scope 1 emissions | 1,200 | 1,100\n"
    "Scope 2 emissions (market-based) | 800 | 700\n"
    "Scope 3 emissions | 9,000 | 8,500\n"
)


def _ids(doc, kpis):
    rule = [k for k in kpis if k.method == "rule" and k.page]
    return {(k.metric, k.year): i for i, k in enumerate(rule)}


def test_verify_confirm_correct_reject_and_grounding():
    doc = document_from_text(TEXT)
    base = analyze_document(doc)
    ids = _ids(doc, base.kpis)

    def fn(system, prompt, schema):
        assert schema is LLMVerification
        assert "EXCERPTS" in prompt and "VALUES" in prompt
        return {
            "checks": [
                {
                    "id": ids[(Metric.SCOPE1, 2023)],
                    "verdict": "confirmed",
                    "corrected_value_as_printed": None,
                    "corrected_unit_as_printed": None,
                    "reason": "ok",
                },
                # grounded correction: 8,500 is printed on the page
                {
                    "id": ids[(Metric.SCOPE1, 2022)],
                    "verdict": "corrected",
                    "corrected_value_as_printed": "8,500",
                    "corrected_unit_as_printed": "tCO2e",
                    "reason": "wrong row",
                },
                # ungrounded correction: 4,321 is not on the page -> value kept
                {
                    "id": ids[(Metric.SCOPE3, 2023)],
                    "verdict": "corrected",
                    "corrected_value_as_printed": "4,321",
                    "corrected_unit_as_printed": "tCO2e",
                    "reason": "?",
                },
                {
                    "id": ids[(Metric.SCOPE3, 2022)],
                    "verdict": "rejected",
                    "corrected_value_as_printed": None,
                    "corrected_unit_as_printed": None,
                    "reason": "not absolute",
                },
            ]
        }

    kpis, stats = verify_kpis(doc, base.kpis, MockProvider(fn=fn))
    got = {(k.metric, k.year): k for k in kpis}
    assert got[(Metric.SCOPE1, 2023)].method == "rule+llm"
    assert (
        got[(Metric.SCOPE1, 2022)].value == 8500
        and got[(Metric.SCOPE1, 2022)].method == "llm-corrected"
    )
    assert got[(Metric.SCOPE3, 2023)].value == 8500  # unchanged
    assert (Metric.SCOPE3, 2022) not in got
    assert (
        stats["confirmed"] == 1 and stats["rejected"] == 1 and stats["ungrounded_correction"] == 1
    )
    # values the model did not mention are kept
    assert (Metric.SCOPE2_MARKET, 2023) in got


def test_both_mode_shares_one_cached_context():
    doc = document_from_text(TEXT)
    llm = MockProvider()
    res = analyze_document(doc, llm=llm)
    assert res.provider == "rules+mock:both"
    assert len(llm.calls) == 2
    ctx1 = llm.calls[0][1].split("\n\nThe")[0][:200]
    assert llm.calls[1][1].startswith(ctx1[:100])  # same excerpts prefix -> prompt-cache hit
