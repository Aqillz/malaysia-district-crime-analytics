# Malaysia District Crime Analytics

[Streamlit dashboard](https://malaysia-district-crime-analytics.streamlit.app/) · [GitHub Pages dashboard](https://aqillz.github.io/malaysia-district-crime-analytics/)

An open data pipeline for comparing annual Malaysian district crime counts with population estimates. It reconciles PDRM police districts with DOSM administrative districts, calculates rates per 10,000 residents, and publishes interactive maps.

![Pipeline architecture](assets/pipeline.svg)

## What is included

- Python ingestion with committed source snapshots and SHA-256 checksums.
- DuckDB SQL for demographic filtering, crosswalk joins, aggregation, and rate calculation.
- GeoPandas and Shapely for simplified district boundaries.
- A Streamlit dashboard in `src/app.py` and a static GitHub Pages dashboard in `docs/`.
- Pytest checks, GitHub Actions CI, and weekly Dependabot updates.

## Run locally

Use Python 3.11 or 3.12. The hosted app and CI use Python 3.12.

```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS or Linux
# source .venv/bin/activate
python -m pip install -r requirements.txt
python src/ingest.py
python src/transform.py
python src/build_pages.py
python -m pytest -q
streamlit run src/app.py
```

To preview the static dashboard, run `python -m http.server --directory docs` and open `http://localhost:8000`. The static site fetches its data from the same origin.

The snapshots in `data/raw/` make a normal rebuild independent of upstream availability. Run `python src/ingest.py --refresh` to download current sources, then rebuild and review the crosswalk, coverage and tests before committing. Source URLs can change their contents. The manifest records the hashes of the snapshots in use.

## Method

Crime data includes police districts, categories and crime types. The pipeline selects `type = all` once per district, category and year to avoid adding category totals to their component types. It excludes national and other aggregate rows.

Population data is in thousands. The query selects `sex = both`, `age = overall`, and `ethnicity = overall`, then multiplies by 1,000. Only years present in both datasets are used. The committed snapshots overlap from 2020 to 2023.

The rate is `crimes / population * 10000`. When several police districts map to one administrative group, their counts are summed and the group population is counted once. When an IPD maps to multiple administrative districts, their populations are summed once. The `Daro|Matu` group is an example.

### Geographic limitations

The crosswalk in `config/ipd_to_admin_mapping.csv` is a documented approximation. Police and administrative boundaries do not necessarily coincide, even when their names match. For example, the requested Padawan and Kuching assignment combines their counts against the Kuching population. Klang Utara and Klang Selatan are grouped under Klang. Johor Bahru and Iskandar Puteri assignments also use a provisional grouping. These choices need validation against authoritative boundary or police coverage data before policy use.

`basis = name_match` identifies a same-name match. `basis = provisional` identifies a manually assigned group. The pipeline rejects overlapping administrative groups and logs unmapped districts or missing populations in `data/processed/excluded_districts.csv`. `coverage.csv` reconciles included and excluded crime counts. Unmapped polygons appear gray. A group spanning multiple polygons displays the same combined estimate on each polygon.

OpenDOSM defines the crime count as actual crimes where a conviction was secured. Unreported crimes are absent. Population values are rounded estimates, and crosswalk uncertainty affects comparisons. The rates do not establish individual risk. Labuan is shown separately from Sabah because it is a federal territory.

## Sources and licenses

| Source | Attribution and terms |
| --- | --- |
| [Crimes by District and Crime Type](https://open.dosm.gov.my/data-catalogue/crime_district) | Royal Malaysia Police and Department of Statistics Malaysia, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [Population Table: Administrative Districts](https://open.dosm.gov.my/data-catalogue/population_district) | Department of Statistics Malaysia, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [DOSM administrative district boundaries](https://github.com/dosm-malaysia/data-open/blob/main/datasets/geodata/administrative_2_district.geojson) | Department of Statistics Malaysia, [Open Data License](https://github.com/dosm-malaysia/data-open/blob/main/LICENSE.md) |

The boundaries are simplified at 0.005 degrees and rounded to a 0.00001 degree grid. The source data and derived files retain their respective terms. Project code is [MIT licensed](LICENSE). This project has no official endorsement.

## Deployment and security

GitHub Pages serves the `docs/` directory from the `main` branch. After changing data, run the three pipeline commands above and commit the generated files. Pages requires no API key, external map service, or paid hosting.

For Streamlit Community Cloud, select this repository, branch `main`, and entrypoint `src/app.py`. The app reads the committed processed files and needs no secrets.

The repository excludes environment files and Streamlit secrets. Dependencies are pinned, CI has read-only repository permissions, and Dependabot checks Python packages and Actions weekly. GitHub provides secret scanning and push protection for public repositories. The static dashboard uses local data and scripts with a restrictive content security policy.
