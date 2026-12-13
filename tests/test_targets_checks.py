from greenradar.analyzer import analyze_document
from greenradar.extract.targets import extract_targets
from greenradar.models import TargetType
from greenradar.pdf import document_from_text


def test_targets_en(en_doc):
    ts = extract_targets(en_doc)
    red = [t for t in ts if t.type == TargetType.REDUCTION][0]
    assert (red.target_pct, red.base_year, red.target_year, red.scopes) == (
        50,
        2019,
        2030,
        ["scope1", "scope2"],
    )
    assert any(t.type == TargetType.CARBON_NEUTRAL and t.target_year == 2040 for t in ts)


def test_targets_tr(tr_doc):
    ts = extract_targets(tr_doc)
    red = [t for t in ts if t.type == TargetType.REDUCTION][0]
    assert (red.target_pct, red.base_year, red.target_year) == (42, 2021, 2030)
    assert any(t.type == TargetType.NET_ZERO and t.target_year == 2050 for t in ts)


def test_flags_en(en_doc):
    res = analyze_document(en_doc)
    codes = {f.code for f in res.flags}
    # S1+S2: 180k -> 170.3k = -5.4% after 4 of 11 years; linear path needs ~-18%
    assert "TARGET_OFF_TRACK" in codes
    assert "EMISSIONS_RISING" in codes
    assert "NET_ZERO_WITHOUT_SCOPE3" in codes
    assert "NEUTRALITY_VIA_OFFSETS" in codes
    assert 0 < res.risk_score <= 100


def test_clean_report_has_no_high_flags(tr_doc):
    res = analyze_document(tr_doc)
    assert not [f for f in res.flags if f.severity.value == "high"]


def test_vague_claims_flag():
    doc = document_from_text(
        " ".join(
            ["Our eco-friendly products build a greener future."] * 4
            + ["We are a green company with planet-friendly solutions."] * 3
        )
    )
    codes = {f.code for f in analyze_document(doc).flags}
    assert "VAGUE_GREEN_CLAIMS" in codes


def test_no_interim_target():
    doc = document_from_text(
        "We aim to reach net zero emissions by 2050.\nScope 1 (tCO2e) | 2022 | 2023\nScope 1 | 10 | 9"
    )
    codes = {f.code for f in analyze_document(doc).flags}
    assert "NO_INTERIM_TARGET" in codes


def test_re100_commitment_without_number_group():
    doc = document_from_text(
        "We have committed to RE100 and will source renewable electricity by 2030."
    )
    ts = extract_targets(doc)
    assert any(t.type == TargetType.RENEWABLE and t.target_pct == 100 for t in ts)
