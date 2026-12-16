"""Smoke-test the dashboard against the committed data."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def test_dashboard_loads_and_filters():
    app = AppTest.from_file(str(ROOT / "src" / "app.py"), default_timeout=30).run()
    assert not app.exception
    assert len(app.metric) == 4
    app.selectbox[1].select("Sarawak").run()
    assert not app.exception
    assert "Sarawak" in set(app.dataframe[0].value["state"])
    assert set(app.dataframe[0].value["state"]) == {"Sarawak"}
