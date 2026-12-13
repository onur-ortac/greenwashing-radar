import pytest

from greenradar.extract.kpi_rules import extract_kpis
from greenradar.models import Metric
from greenradar.pdf import document_from_text


def series(doc):
    kpis, _, ry = extract_kpis(doc)
    out = {}
    for k in kpis:
        out.setdefault(k.metric, {})[k.year] = k.value
    return out, ry


def test_english_table(en_doc):
    s, ry = series(en_doc)
    assert ry == 2023
    assert s[Metric.SCOPE1] == {2019: 100000, 2022: 104000, 2023: 112300}
    assert s[Metric.SCOPE2_MARKET][2023] == 58000
    assert s[Metric.SCOPE2_LOCATION][2023] == 85000
    assert s[Metric.ENERGY][2023] == pytest.approx(250000, rel=1e-4)  # 900,000 GJ -> MWh
    assert s[Metric.RENEWABLE_SHARE][2023] == 48


def test_intensity_rows_are_ignored(en_doc):
    s, _ = series(en_doc)
    assert all(v > 1000 for v in s[Metric.SCOPE1].values())


def test_turkish_table(tr_doc):
    s, ry = series(tr_doc)
    assert tr_doc.language == "tr"
    assert ry == 2023
    assert s[Metric.SCOPE1][2023] == pytest.approx(11234.5)
    assert s[Metric.SCOPE3][2021] == 150000
    assert s[Metric.WATER_WITHDRAWAL][2023] == 240000


def test_prose_values():
    doc = document_from_text(
        "In 2023, our Scope 3 emissions totalled 2.4 million tonnes CO2e.\n"
        "2022 yılında Kapsam 1 emisyonlarımız 11.234 ton CO2e olarak gerçekleşti."
    )
    s, _ = series(doc)
    assert s[Metric.SCOPE3][2023] == pytest.approx(2.4e6)
    assert s[Metric.SCOPE1][2022] == 11234


def test_wrapped_label_and_unit_on_next_line():
    doc = document_from_text(
        "Indicator | 2022 | 2023\nScope 2 emissions - | 1,500 | 1,200\nmarket-based (ktCO2e)"
    )
    s, _ = series(doc)
    assert s[Metric.SCOPE2_MARKET][2023] == 1_200_000


def test_combined_scope_rows_are_not_scope1():
    doc = document_from_text("Year | 2022 | 2023\nScope 1 + 2 emissions (tCO2e) | 5,000 | 4,000")
    s, _ = series(doc)
    assert Metric.SCOPE1 not in s


def test_dash_in_label_is_not_an_empty_cell():
    doc = document_from_text(
        "Çevre | 2022 | 2023\nToplam Su Çekimi (m3) - Şebeke Suyu | 364.508 | 206.595"
    )
    s, _ = series(doc)
    assert s[Metric.WATER_WITHDRAWAL] == {2022: 364508, 2023: 206595}


def test_multi_metric_sentence():
    doc = document_from_text(
        "In 2023, total emissions reached 604.57 tCO2e, distributed across scope 1 (0 tCO2e), "
        "scope 2 market-based (14.10 tCO2e), and scope 3 (590.47 tCO2e)."
    )
    s, _ = series(doc)
    assert s[Metric.SCOPE2_MARKET][2023] == 14.10
    assert s[Metric.SCOPE3][2023] == 590.47


def test_turkish_value_before_label_and_per_capita_rejected():
    doc = document_from_text(
        "2023 yılında 206.595 m3 toplam su tüketimi gerçekleşirken kişi başına su tüketimimiz ise 6,87 m3/kişi olarak kayda geçti."
    )
    s, _ = series(doc)
    assert s[Metric.WATER_CONSUMPTION] == {2023: 206595}


def test_unlabeled_multi_column_rows_are_skipped():
    doc = document_from_text("Scope 1 emissions (tCO2e) | 241 | 63")
    s, _ = series(doc)
    assert Metric.SCOPE1 not in s


def test_renewable_share_in_prose():
    doc = document_from_text(
        "In fiscal 2023, more than 79% of the electricity we used came from renewable sources."
    )
    s, _ = series(doc)
    assert s[Metric.RENEWABLE_SHARE] == {2023: 79}


def test_scale_phrase_is_not_a_value():
    doc = document_from_text(
        "Scope 3 emissions (in 1,000 metric tons of CO2 equivalents) are shown below."
    )
    s, _ = series(doc)
    assert Metric.SCOPE3 not in s
