import pytest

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


def _reductions(text):
    return [
        (t.target_pct, t.scopes, t.base_year, t.target_year)
        for t in extract_targets(document_from_text(text))
        if t.type == TargetType.REDUCTION
    ]


S12, S3 = ["scope1", "scope2"], ["scope3"]


def test_two_reduction_targets_in_one_sentence():
    doc = document_from_text(
        "GHG Emissions (tCO2e) | 2020 | 2023\n"
        "Scope 1 | 100,000 | 97,000\n"
        "Scope 2 | 50,000 | 48,000\n"
        "Scope 3 | 500,000 | 506,000\n"
        "We aim to reduce Scope 1 and 2 emissions by 50% and Scope 3 emissions by 25% "
        "by 2030 compared to 2020."
    )
    res = analyze_document(doc)
    got = [(t.target_pct, t.scopes, t.base_year, t.target_year) for t in res.targets]
    assert got == [(50, S12, 2020, 2030), (25, S3, 2020, 2030)]
    # Scope 1+2 fell and only Scope 3 rose, so the high-risk flag may name Scope 3 alone
    up = [f.title for f in res.flags if f.code == "EMISSIONS_UP_VS_BASELINE"]
    assert up == ["S3 emissions are above the 2020 baseline"]


@pytest.mark.parametrize(
    "text, expected",
    [
        (
            "2030 yılına kadar Kapsam 1 ve Kapsam 2 emisyonlarımızı 2020 baz yılına göre %50, "
            "Kapsam 3 emisyonlarımızı ise %25 oranında azaltmayı hedefliyoruz.",
            [(50, S12, 2020, 2030), (25, S3, 2020, 2030)],
        ),
        (  # scope after the percentage
            "We target a 50% reduction in Scope 1 and Scope 2 emissions and a 25% reduction in "
            "Scope 3 emissions by 2030 compared to 2020.",
            [(50, S12, 2020, 2030), (25, S3, 2020, 2030)],
        ),
        (  # same percentage, different scopes
            "We aim to reduce Scope 1 and 2 emissions by 50% and Scope 3 emissions by 50% by "
            "2030 compared to 2020.",
            [(50, S12, 2020, 2030), (50, S3, 2020, 2030)],
        ),
        (  # each target with its own year
            "We aim to reduce Scope 1 and 2 emissions by 42% by 2030 and Scope 3 emissions by 25% "
            "by 2035 from a 2021 base year.",
            [(42, S12, 2021, 2030), (25, S3, 2021, 2035)],
        ),
        (  # same scopes, two milestones
            "We aim to reduce Scope 1 and 2 emissions by 15% by 2025 and by 42% by 2030 "
            "compared to 2021.",
            [(15, S12, 2021, 2025), (42, S12, 2021, 2030)],
        ),
        (  # the second percentage is a coverage share
            "We aim to reduce Scope 1 and 2 emissions by 42% by 2030 compared to 2021 and to have "
            "67% of Scope 3 emissions covered by science-based targets.",
            [(42, S12, 2021, 2030)],
        ),
        (  # the second percentage is not about emissions cuts
            "We aim to reduce Scope 1 and 2 emissions by 42% by 2030 compared to 2021 and use "
            "100% green electricity by 2035.",
            [(42, S12, 2021, 2030)],
        ),
    ],
)
def test_percentages_pair_with_their_own_scope_and_year(text, expected):
    assert _reductions(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Türkiye 2053 yılında net sıfır emisyon hedefini açıkladı ve şirketler bu hedefe uyum "
        "sağlayacaktır.",
        "Bu yatırımın, şirketimizin dönüşümünün yanı sıra ülkemizin 2053 net sıfır hedefine de "
        "katkı yapacağına inanıyoruz.",
    ],
)
def test_country_target_is_not_a_company_target(text):
    res = analyze_document(document_from_text(text))
    assert res.targets == []
    assert "NO_INTERIM_TARGET" not in {f.code for f in res.flags}


@pytest.mark.parametrize("subject", ["Şirket", "Şirketimiz", "Şirketlerimiz"])
def test_company_target_that_mentions_the_country_is_kept(subject):
    ts = extract_targets(
        document_from_text(
            f"{subject}, Türkiye genelindeki faaliyetlerinde 2050 yılında net sıfır emisyon "
            "hedefine ulaşacaktır."
        )
    )
    assert [(t.type, t.target_year) for t in ts] == [(TargetType.NET_ZERO, 2050)]
