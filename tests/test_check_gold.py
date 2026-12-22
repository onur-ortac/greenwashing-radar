import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "check_gold", Path(__file__).resolve().parents[1] / "scripts" / "check_gold.py"
)
check_gold = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_gold)


@pytest.mark.parametrize(
    ("as_printed", "value", "expected"),
    [
        ("GHG Scope 3, Indirect emissions 35 213 600", 35213600.0, "35213600"),
        ("Indirect emissions of CO2e (scope 2) (1,000 t) 2", 2000.0, "2"),
        ("Toplam Tüketilen Enerji-Şebeke ve GES 295.963", 82212.6, "295.963"),
        ("Yenilenebilir Enerji Oranı % 0*", 0.0, "0"),
    ],
)
def test_printed_number_is_the_labelled_value(as_printed, value, expected):
    assert check_gold.printed_number(as_printed, value) == expected
