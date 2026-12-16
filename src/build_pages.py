"""Export the processed data for the static GitHub Pages dashboard."""

import json
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
SITE = ROOT / "docs"


def build_pages() -> None:
    """Write browser-readable data alongside the static application."""
    SITE.mkdir(parents=True, exist_ok=True)
    rates = pd.read_parquet(PROCESSED / "crime_rates.parquet")
    (SITE / "rates.json").write_text(
        json.dumps(rates.to_dict(orient="records"), ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n",
        encoding="utf-8",
    )
    shutil.copyfile(PROCESSED / "districts.geojson", SITE / "districts.geojson")


if __name__ == "__main__":
    build_pages()
