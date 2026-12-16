"""Check that the static dashboard contains the published data."""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def test_static_data_matches_processed_files():
    rates = pd.read_parquet(ROOT / "data" / "processed" / "crime_rates.parquet")
    static_rates = json.loads((ROOT / "docs" / "rates.json").read_text(encoding="utf-8"))
    assert static_rates == rates.to_dict(orient="records")
    assert (ROOT / "docs" / "districts.geojson").read_bytes() == (
        ROOT / "data" / "processed" / "districts.geojson"
    ).read_bytes()
