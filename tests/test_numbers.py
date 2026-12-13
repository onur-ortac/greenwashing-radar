import pytest

from greenradar.extract.numbers import find_unit, parse_number


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("12,345", 12345),
        ("12.345", 12345),
        ("1.234.567,8", 1234567.8),
        ("1,234,567.8", 1234567.8),
        ("0,45", 0.45),
        ("3.5", 3.5),
        ("(1,200)", -1200),
        ("45%", 45),
        ("12 345", 12345),
    ],
)
def test_parse_number(raw, expected):
    assert parse_number(raw) == pytest.approx(expected)


@pytest.mark.parametrize(
    "text,unit,mult",
    [
        ("Scope 1 (tCO2e)", "tCO2e", 1),
        ("ton CO2e", "tCO2e", 1),
        ("million tonnes CO2e", "tCO2e", 1e6),
        ("ktCO2e", "tCO2e", 1e3),
        ("bin ton CO2e", "tCO2e", 1e3),
        ("GJ", "MWh", 0.27777778),
        ("GWh", "MWh", 1e3),
        ("megalitres", "m3", 1e3),
        ("bin m³", "m3", 1e3),
        ("tonnes", "t", 1),
    ],
)
def test_find_unit(text, unit, mult):
    u = find_unit(text)
    assert u[0] == unit and u[1] == pytest.approx(mult)


@pytest.mark.parametrize(
    "text,mult",
    [
        ("MtCO2e", 1e6),
        ("Mt", 1e6),
        ("mt CO2e", 1),
        ("MTCO2e", 1),
        ("metric tons CO2e", 1),
        ("kt", 1e3),
    ],
)
def test_megatonne_vs_metric_ton(text, mult):
    assert find_unit(text, "tCO2e")[1] == mult
