"""Check normalization, crosswalk integrity and published snapshots."""

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from src.transform import build_rates, read_crosswalk

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"


@pytest.fixture
def inputs(tmp_path):
    crime = pd.DataFrame([
        ["2023-01-01", "Sarawak", "Kuching", "assault", "all", 10],
        ["2023-01-01", "Sarawak", "Padawan", "assault", "all", 5],
        ["2023-01-01", "Sarawak", "Kuching", "assault", "murder", 4],
        ["2023-01-01", "Sarawak", "Unknown", "assault", "all", 2],
        ["2023-01-01", "Malaysia", "All", "assault", "all", 17],
        ["2022-01-01", "Sarawak", "Kuching", "assault", "all", 9],
    ], columns=["date", "state", "district", "category", "type", "crimes"])
    population = pd.DataFrame([
        ["2023-01-01", "Sarawak", "Kuching", "both", "overall", "overall", 50.0],
        ["2023-01-01", "Sarawak", "Kuching", "male", "overall", "overall", 25.0],
        ["2023-01-01", "Sarawak", "Kuching", "both", "0-4", "overall", 5.0],
        ["2023-01-01", "Sarawak", "Kuching", "both", "overall", "chinese", 10.0],
        ["2022-01-01", "Sarawak", "Kuching", "both", "overall", "overall", 48.0],
    ], columns=["date", "state", "district", "sex", "age", "ethnicity", "population"])
    mapping = pd.DataFrame([
        ["Sarawak", "Kuching", "Sarawak", "Kuching", "name_match"],
        ["Sarawak", "Padawan", "Sarawak", "Kuching", "provisional"],
    ], columns=["police_state", "police_district", "admin_state", "admin_districts", "basis"])
    paths = [tmp_path / "crime.parquet", tmp_path / "population.parquet", tmp_path / "mapping.csv"]
    crime.to_parquet(paths[0], index=False)
    population.to_parquet(paths[1], index=False)
    mapping.to_csv(paths[2], index=False)
    return paths


def test_demographics_and_police_totals_are_not_double_counted(inputs):
    rates, excluded, coverage = build_rates(*inputs)
    row = rates[rates.year == 2023].iloc[0]
    assert row.population == 50_000
    assert row.crimes == 15
    assert row.crimes_per_10k == pytest.approx(3.0)
    assert row.police_districts == "Kuching | Padawan"
    assert row.has_provisional_mapping
    assert excluded.iloc[0].police_district == "Unknown"
    assert coverage[coverage.year == 2023].iloc[0].excluded_crimes == 2


def test_group_population_is_summed_once(inputs):
    population = pd.read_parquet(inputs[1])
    extra = population.iloc[[0]].copy()
    extra["district"], extra["population"] = "Bau", 10.0
    pd.concat([population, extra]).to_parquet(inputs[1], index=False)
    mapping = pd.read_csv(inputs[2])
    mapping["admin_districts"] = "Bau|Kuching"
    mapping.to_csv(inputs[2], index=False)
    rates, _, _ = build_rates(*inputs)
    assert rates[rates.year == 2023].iloc[0].population == 60_000
    assert 2022 not in set(rates.year)


def test_overlapping_groups_are_rejected(inputs):
    mapping = pd.read_csv(inputs[2])
    mapping.loc[1, "admin_districts"] = "Bau|Kuching"
    mapping.to_csv(inputs[2], index=False)
    with pytest.raises(ValueError, match="overlap"):
        read_crosswalk(inputs[2])


def test_duplicate_population_is_rejected(inputs):
    population = pd.read_parquet(inputs[1])
    pd.concat([population, population.iloc[[0]]]).to_parquet(inputs[1], index=False)
    with pytest.raises(ValueError, match="Duplicate population"):
        build_rates(*inputs)


def test_published_rates_are_valid():
    rates = pd.read_parquet(PROCESSED / "crime_rates.parquet")
    assert rates.population.min() > 0
    assert rates.crimes.min() >= 0
    assert rates.crimes_per_10k.isna().sum() == 0
    assert rates.crimes_per_10k.between(0, 10_000).all()
    assert (rates.crimes_per_10k - rates.crimes / rates.population * 10_000).abs().max() < 1e-8
    assert not rates.duplicated(["year", "state", "district", "category"]).any()
    kuching = rates[(rates.state == "Sarawak") & (rates.district == "Kuching")]
    assert not kuching.empty and kuching.population.max() < 1_000_000


def test_map_covers_every_published_group():
    rates = pd.read_parquet(PROCESSED / "crime_rates.parquet")
    boundaries = json.loads((PROCESSED / "districts.geojson").read_text(encoding="utf-8"))
    keys = {(f["properties"]["state"], f["properties"]["district"]) for f in boundaries["features"]}
    for row in rates[["state", "admin_districts"]].drop_duplicates().itertuples(index=False):
        assert all((row.state, district) in keys for district in row.admin_districts.split("|"))
    assert len(keys) == len(boundaries["features"])


def test_snapshot_hashes_and_coverage():
    manifest = json.loads((PROCESSED / "source_manifest.json").read_text(encoding="utf-8"))
    for name, metadata in manifest.items():
        content = (ROOT / "data" / "raw" / name).read_bytes()
        assert hashlib.sha256(content).hexdigest() == metadata["sha256"]
    coverage = pd.read_csv(PROCESSED / "coverage.csv")
    assert (coverage.source_crimes == coverage.mapped_crimes + coverage.excluded_crimes).all()
    assert sum(path.stat().st_size for path in PROCESSED.iterdir() if path.is_file()) < 5_000_000
