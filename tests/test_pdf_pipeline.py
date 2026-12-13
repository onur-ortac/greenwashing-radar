import pytest

from greenradar.analyzer import analyze_pdf
from greenradar.evaluation import synthetic_benchmark
from greenradar.pdf import load_pdf


def test_pdf_turkish_glyphs_and_rows(synthetic_pdf):
    rep, data = synthetic_pdf
    doc = load_pdf(data)
    assert doc.language == "tr"
    assert "Kapsam 1" in doc.pages[1].text
    assert any(" | " in ln for ln in doc.pages[1].lines)


def test_pdf_end_to_end(synthetic_pdf):
    rep, data = synthetic_pdf
    res = analyze_pdf(data)
    for metric, s in rep.kpis.items():
        for year, v in s.items():
            assert res.series[metric][year] == pytest.approx(v, rel=0.01, abs=1)
    assert rep.planted_flags <= {f.code for f in res.flags}


def test_synthetic_benchmark_small():
    out = synthetic_benchmark(n=12, seed0=50)
    assert out["kpi_accuracy"] >= 0.98
    assert out["flag_recall"] >= 0.9 and out["flag_precision"] >= 0.9
