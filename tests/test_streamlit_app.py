from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).parents[1] / "app" / "streamlit_app.py")


def test_app_renders_sample_report():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception
    at.selectbox[0].set_value("seed 2").run()
    assert not at.exception
    assert any("/100" in str(m.value) for m in at.metric)
