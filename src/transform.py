"""Normalize police counts against administrative population using DuckDB."""

import logging
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
MAPPING = ROOT / "config" / "ipd_to_admin_mapping.csv"
LOG = logging.getLogger(__name__)


def read_crosswalk(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Validate police keys and ensure administrative groups do not overlap."""
    mapping = pd.read_csv(path, dtype=str, keep_default_na=False)
    columns = ["police_state", "police_district", "admin_state", "admin_districts", "basis"]
    if list(mapping.columns) != columns or (mapping[columns] == "").any().any():
        raise ValueError("Crosswalk has missing or unexpected fields")
    if mapping.duplicated(["police_state", "police_district"]).any():
        raise ValueError("A police district occurs more than once in the crosswalk")
    if not mapping["basis"].isin(["name_match", "provisional"]).all():
        raise ValueError("Unknown crosswalk basis")
    members = mapping[["admin_state", "admin_districts"]].drop_duplicates().copy()
    members["admin_district"] = members["admin_districts"].str.split("|")
    members = members.explode("admin_district", ignore_index=True)
    if (members["admin_district"] == "").any() or members.duplicated(
        ["admin_state", "admin_district"]
    ).any():
        raise ValueError("Administrative groups overlap or contain an empty district")
    return mapping, members


def build_rates(
    crime_path: Path = RAW / "crime_district.parquet",
    population_path: Path = RAW / "population_district.parquet",
    mapping_path: Path = MAPPING,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return matched rates, excluded police districts and source coverage by year."""
    mapping, members = read_crosswalk(mapping_path)
    with duckdb.connect(":memory:") as db:
        db.register("mapping", mapping)
        db.register("members", members)
        db.execute("""
            CREATE TEMP TABLE population AS
            SELECT year(CAST(date AS DATE)) AS year, state, district,
                   CAST(round(population * 1000) AS BIGINT) AS people
            FROM read_parquet(?)
            WHERE sex = 'both' AND age = 'overall' AND ethnicity = 'overall'
        """, [str(population_path)])
        if db.execute("""
            SELECT count(*) FROM (
                SELECT year, state, district FROM population
                GROUP BY ALL HAVING count(*) <> 1
            )
        """).fetchone()[0]:
            raise ValueError("Duplicate population rows after demographic filtering")
        if db.execute("SELECT count(*) FROM population WHERE people IS NULL OR people <= 0").fetchone()[0]:
            raise ValueError("Population must be positive")
        db.execute("""
            CREATE TEMP TABLE crime AS
            SELECT year(CAST(date AS DATE)) AS year, state, district, category, crimes
            FROM read_parquet(?)
            WHERE type = 'all' AND state <> 'Malaysia' AND district <> 'All'
              AND year(CAST(date AS DATE)) IN (SELECT DISTINCT year FROM population)
        """, [str(crime_path)])
        if db.execute("""
            SELECT count(*) FROM (
                SELECT year, state, district, category FROM crime
                GROUP BY ALL HAVING count(*) <> 1
            )
        """).fetchone()[0]:
            raise ValueError("Duplicate police district totals")
        if db.execute("""
            SELECT count(*) FROM crime
            WHERE crimes IS NULL OR crimes < 0 OR category NOT IN ('assault', 'property')
               OR category IS NULL
        """).fetchone()[0]:
            raise ValueError("Invalid crime count or category")
        db.execute("""
            CREATE TEMP TABLE population_groups AS
            SELECT p.year, m.admin_state, m.admin_districts,
                   CAST(sum(p.people) AS BIGINT) AS population
            FROM members m JOIN population p
              ON p.state = m.admin_state AND p.district = m.admin_district
            GROUP BY p.year, m.admin_state, m.admin_districts
            HAVING count(*) = array_length(string_split(m.admin_districts, '|'))
        """)
        db.execute("""
            CREATE TEMP TABLE classified AS
            SELECT c.*, m.admin_state, m.admin_districts, m.basis, p.population,
                   CASE WHEN m.police_district IS NULL THEN 'unmapped police district'
                        WHEN p.population IS NULL THEN 'missing population group'
                   END AS exclusion_reason
            FROM crime c
            LEFT JOIN mapping m
              ON c.state = m.police_state AND c.district = m.police_district
            LEFT JOIN population_groups p
              ON c.year = p.year AND m.admin_state = p.admin_state
             AND m.admin_districts = p.admin_districts
        """)
        rates = db.execute("""
            SELECT year, admin_state AS state, replace(admin_districts, '|', ' + ') AS district,
                   admin_districts,
                   CASE WHEN admin_state = 'Sarawak' THEN 'Sarawak'
                        WHEN admin_state = 'Sabah' THEN 'Sabah'
                        WHEN admin_state = 'W.P. Labuan' THEN 'Labuan'
                        ELSE 'Peninsular Malaysia' END AS region,
                   category, CAST(sum(crimes) AS BIGINT) AS crimes, population,
                   sum(crimes) * 10000.0 / population AS crimes_per_10k,
                   string_agg(DISTINCT district, ' | ' ORDER BY district) AS police_districts,
                   bool_or(basis = 'provisional') AS has_provisional_mapping
            FROM classified
            WHERE exclusion_reason IS NULL
            GROUP BY year, admin_state, admin_districts, category, population
            ORDER BY year, state, district, category
        """).df()
        excluded = db.execute("""
            SELECT DISTINCT year, state AS police_state, district AS police_district, exclusion_reason
            FROM classified WHERE exclusion_reason IS NOT NULL
            ORDER BY year, police_state, police_district
        """).df()
        coverage = db.execute("""
            SELECT year, category, CAST(sum(crimes) AS BIGINT) AS source_crimes,
                   CAST(sum(CASE WHEN exclusion_reason IS NULL THEN crimes ELSE 0 END) AS BIGINT)
                       AS mapped_crimes,
                   CAST(sum(CASE WHEN exclusion_reason IS NOT NULL THEN crimes ELSE 0 END) AS BIGINT)
                       AS excluded_crimes
            FROM classified GROUP BY year, category ORDER BY year, category
        """).df()
    if rates.empty or rates["crimes_per_10k"].isna().any():
        raise ValueError("No valid rates or a missing rate")
    return rates, excluded, coverage


def main() -> None:
    if __package__:
        from .spatial import prepare_boundaries
    else:
        from spatial import prepare_boundaries

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    rates, excluded, coverage = build_rates()
    PROCESSED.mkdir(parents=True, exist_ok=True)
    rates.to_parquet(PROCESSED / "crime_rates.parquet", index=False)
    excluded.to_csv(PROCESSED / "excluded_districts.csv", index=False)
    coverage.to_csv(PROCESSED / "coverage.csv", index=False)
    prepare_boundaries()
    LOG.info("Wrote %s rate rows and %s excluded district years", len(rates), len(excluded))
    if not excluded.empty:
        LOG.warning("Review %s", PROCESSED / "excluded_districts.csv")


if __name__ == "__main__":
    main()
