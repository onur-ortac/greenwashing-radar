import pytest

from greenradar.pdf import document_from_text
from greenradar.synthetic import generate, to_pdf_bytes


@pytest.fixture
def en_doc():
    return document_from_text(
        """GHG Emissions (tCO2e) | 2019 | 2022 | 2023
Scope 1 | 100,000 | 104,000 | 112,300
Scope 2 (market-based) | 80,000 | 60,000 | 58,000
Scope 2 (location-based) | 90,000 | 88,000 | 85,000
Emission intensity (tCO2e/revenue) | 12 | 11 | 10
Total energy consumption (GJ) | 1,000,000 | 950,000 | 900,000
Renewable electricity share | 20% | 35% | 48%
We aim to reduce Scope 1 and 2 emissions by 50% by 2030 compared to 2019.
We are committed to becoming carbon neutral by 2040 through offsets and carbon credits.""",
        name="en.txt",
    )


@pytest.fixture
def tr_doc():
    return document_from_text(
        """Sera Gazı Emisyonları (ton CO2e) | 2021 | 2022 | 2023
Kapsam 1 | 12.345 | 11.900 | 11.234,5
Kapsam 2 | 5.000 | 4.800 | 4.500
Kapsam 3 | 150.000 | 140.000 | 139.000
Toplam su çekimi (m³) | 260.000 | 250.000 | 240.000
Kapsam 1 ve 2 emisyonlarımızı 2030 yılına kadar 2021 yılına göre %42 azaltmayı hedefliyoruz.
2050 yılına kadar net sıfır emisyona ulaşmayı taahhüt ediyoruz.""",
        name="tr.txt",
    )


@pytest.fixture(scope="session")
def scanned_pdf():
    """A PDF whose only page is an image, like a scan without OCR."""
    import pymupdf

    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 50, 50))
    pix.clear_with(200)
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_image(page.rect, pixmap=pix)
        return doc.tobytes()


@pytest.fixture(scope="session")
def synthetic_pdf():
    rep = generate(7, language="tr")
    return rep, to_pdf_bytes(rep)
