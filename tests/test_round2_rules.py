"""Regression tests for the round-2 extraction rules (each from a real-report failure)."""

import pymupdf

from greenradar.extract.kpi_rules import (
    _header_years,
    extract_candidates,
    extract_prose,
    extract_transposed,
    extract_year_value_prose,
)
from greenradar.extract.numbers import find_unit
from greenradar.models import Metric
from greenradar.pdf import document_from_text, load_pdf


def _vals(cands, metric):
    return {(c.year, round(c.value)) for c in cands if c.metric == metric}


def test_year_tagged_values_in_turkish_prose():
    doc = document_from_text(
        "Şirket, 2022 yılında 15.050 ton CO2e ve 2023 yılında 14.905 ton CO2e olan toplam "
        "Kapsam 1 ve 2 emisyonlarını düşürmüştür."
    )
    got = _vals(extract_year_value_prose(doc), Metric.TOTAL_GHG)
    assert got == {(2022, 15050), (2023, 14905)}


def test_label_list_paired_with_value_list():
    doc = document_from_text(
        "Kapsam-1, Kapsam-2 ve Kapsam-3 Sera Gazı Emisyonları (tCO2e) 1.926.462 tCO2e "
        "135.094 tCO2e 1.162.228 tCO2e"
    )
    cands = extract_prose(doc)
    assert {round(c.value) for c in cands if c.metric == Metric.SCOPE1} == {1926462}
    assert {round(c.value) for c in cands if c.metric == Metric.SCOPE3} == {1162228}


def test_unit_scales():
    assert find_unit("Energy consumption total M GJ")[1] > 2e5  # million GJ -> MWh
    assert find_unit("GJ")[1] < 1
    assert find_unit("Water use, ’000 m3")[1] == 1000
    assert find_unit("milyon ton", "tCO2e") == ("tCO2e", 1e6, "milyon ton")


def test_header_years_variants():
    assert _header_years("Su | Birim | 202111 | 2022 | 2023 Dış Güvence") == [2021, 2022, 2023]
    assert _header_years("Metric | FY20 | FY21 | FY22 | FY20 | FY21 | FY22") is not None


def test_per_year_unit_is_not_an_intensity():
    doc = document_from_text(
        "Göstergeler | 2021 | 2022\nKapsam 1 Sera Gazı Emisyonları (ton CO2e/yıl) | 5.865.652 | 6.396.648"
    )
    assert (2022, 6396648) in _vals(extract_candidates(doc), Metric.SCOPE1)


def test_turkish_consumption_and_water_use_labels():
    doc = document_from_text(
        "Su | 2024 | 2025\nTüketilen toplam su | m3 | 1.768.131 | 1.539.611\n"
        "Water use, million m3 | 68 | 71"
    )
    cands = extract_candidates(doc)
    assert (2025, 1539611) in _vals(cands, Metric.WATER_CONSUMPTION)


def _pdf_with_rows(tmp_path, rows):
    pdf = pymupdf.open()
    page = pdf.new_page(width=600, height=400)
    for y, cells in rows:
        for x, text in cells:
            page.insert_text((x, y), text, fontsize=9)
    path = tmp_path / "t.pdf"
    pdf.save(path)
    return path


def test_transposed_year_rows(tmp_path):
    path = _pdf_with_rows(
        tmp_path,
        [
            (40, [(100, "KAPSAM 1"), (200, "KAPSAM 2"), (300, "TOPLAM")]),
            (52, [(100, "(TCO2E)"), (200, "(TCO2E)"), (300, "(KAPSAM 1 & 2)")]),
            (70, [(40, "2023"), (100, "18.073"), (200, "0"), (300, "18.073")]),
            (85, [(40, "2022"), (100, "18.981"), (200, "1.200"), (300, "20.181")]),
        ],
    )
    doc = load_pdf(str(path))
    cands = extract_transposed(doc.pages[0], "tr")
    assert (2022, 18981) in _vals(cands, Metric.SCOPE1)
    assert (2022, 1200) in _vals(cands, Metric.SCOPE2)
    assert (2023, 18073) in _vals(cands, Metric.TOTAL_GHG)


def test_right_hand_table_row(tmp_path):
    path = _pdf_with_rows(
        tmp_path,
        [
            (
                40,
                [
                    (30, "Emisyon"),
                    (180, "2022"),
                    (230, "2023"),
                    (300, "Su"),
                    (450, "2022"),
                    (500, "2023"),
                ],
            ),
            (
                60,
                [
                    (30, "Kapsam 1"),
                    (180, "218.128"),
                    (230, "217.090"),
                    (300, "Su Çekimi (m3)"),
                    (430, "12.538.719"),
                    (510, "13.354.100"),
                ],
            ),
        ],
    )
    doc = load_pdf(str(path))
    cands = extract_candidates(doc)
    assert (2023, 217090) in _vals(cands, Metric.SCOPE1)
    assert (2023, 13354100) in _vals(cands, Metric.WATER_WITHDRAWAL)
