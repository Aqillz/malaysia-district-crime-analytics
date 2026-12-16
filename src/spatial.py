"""Prepare lightweight DOSM district polygons for the dashboard."""

import json
from pathlib import Path

import geopandas as gpd
import shapely

ROOT = Path(__file__).resolve().parents[1]
BOUNDARIES = ROOT / "data" / "raw" / "administrative_2_district.geojson"
OUTPUT = ROOT / "data" / "processed" / "districts.geojson"
SIMPLIFY_TOLERANCE = 0.005


def prepare_boundaries(source: Path = BOUNDARIES, output: Path = OUTPUT) -> None:
    """Simplify WGS84 district geometries and retain stable join identifiers."""
    data = json.loads(source.read_text(encoding="utf-8"))
    districts = gpd.GeoDataFrame.from_features(data["features"], crs="EPSG:4326")
    districts = districts[["state", "district", "geometry"]].copy()
    if districts[["state", "district"]].isna().any().any():
        raise ValueError("Boundary names must be present")
    districts["location_id"] = districts["state"] + "|" + districts["district"]
    if districts["location_id"].duplicated().any():
        raise ValueError("Duplicate district boundary identifiers")
    districts.geometry = districts.geometry.make_valid().simplify(
        SIMPLIFY_TOLERANCE, preserve_topology=True
    )
    districts.geometry = shapely.set_precision(districts.geometry.array, grid_size=0.00001)
    if districts.geometry.is_empty.any() or not districts.geometry.is_valid.all():
        raise ValueError("Invalid or empty simplified boundary")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(districts.to_json(drop_id=True, separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    prepare_boundaries()
