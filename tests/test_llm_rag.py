from greenradar.analyzer import analyze_document
from greenradar.llm import MockProvider, get_provider
from greenradar.llm.anthropic_provider import _strict
from greenradar.llm.extractor import LLMExtraction, answer_question
from greenradar.models import Metric
from greenradar.pdf import load_pdf
from greenradar.rag import HybridRetriever


def test_retriever_handles_turkish_morphology(tr_doc):
    hits = HybridRetriever.from_document(tr_doc).search("net sıfır emisyon hedefi", k=1)
    assert hits and "net sıfır" in hits[0][0].text


def test_llm_refinement_grounding(en_doc):
    payload = {
        "kpis": [
            # grounded: "112,300" is printed on page 1
            {
                "metric": "scope1",
                "year": 2023,
                "value_as_printed": "112,300",
                "unit_as_printed": "tCO2e",
                "page": 1,
            },
            # hallucinated: not printed anywhere -> must be dropped
            {
                "metric": "scope3",
                "year": 2023,
                "value_as_printed": "9,999,999",
                "unit_as_printed": "tCO2e",
                "page": 1,
            },
        ],
        "targets": [
            {
                "type": "net_zero",
                "scopes": ["scope1", "scope2", "scope3"],
                "target_pct": None,
                "base_year": None,
                "target_year": 2050,
                "intensity": False,
                "quote": "net zero by 2050",
                "page": 1,
            }
        ],
    }
    llm = MockProvider(responses={"LLMExtraction": payload})
    res = analyze_document(en_doc, llm=llm, llm_mode="extract")
    assert res.provider == "rules+mock:extract"
    assert res.kpi(Metric.SCOPE1, 2023).method == "rule+llm"
    assert res.kpi(Metric.SCOPE3) is None
    assert any(t.method == "llm" and t.target_year == 2050 for t in res.targets)
    assert len(llm.calls) == 1 and "EXCERPTS" in llm.calls[0][1]


def test_answer_question_extractive_and_llm(en_doc):
    out = answer_question(en_doc, "What is the carbon neutrality target?")
    assert out["mode"] == "extractive" and out["sources"]
    out = answer_question(
        en_doc, "carbon neutral?", llm=MockProvider(responses={"text": "2040 (p. 1)"})
    )
    assert out["answer"] == "2040 (p. 1)"


def test_scanned_pdf_without_text(scanned_pdf):
    doc = load_pdf(scanned_pdf)
    assert HybridRetriever.from_document(doc).search("net zero") == []
    llm = MockProvider(responses={"text": "made up"})
    for provider in (None, llm):
        out = answer_question(doc, "What is the net zero target?", llm=provider)
        assert out["mode"] == "no_text" and out["answer"] and out["sources"] == []
    assert not llm.calls  # nothing to ground an answer on, so the model is not asked
    assert analyze_document(doc, llm=MockProvider()).kpis == []


def test_get_provider_defaults(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GREENRADAR_LLM", raising=False)
    assert get_provider() is None
    assert get_provider("mock").name == "mock"


def test_strict_schema_closes_objects():
    s = _strict(LLMExtraction.model_json_schema())
    assert s["additionalProperties"] is False
    for d in s["$defs"].values():
        if d.get("type") == "object":
            assert d["additionalProperties"] is False and set(d["required"]) == set(d["properties"])
