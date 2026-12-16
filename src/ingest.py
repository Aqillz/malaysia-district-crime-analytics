"""Fetch or reuse the official source snapshots and record their checksums."""

import argparse
import hashlib
import json
import logging
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
SOURCES = {
    "crime_district.parquet": "https://storage.data.gov.my/publicsafety/crime_district.parquet",
    "population_district.parquet": "https://storage.dosm.gov.my/population/population_district.parquet",
    "administrative_2_district.geojson": (
        "https://raw.githubusercontent.com/dosm-malaysia/data-open/main/"
        "datasets/geodata/administrative_2_district.geojson"
    ),
}
MAX_SOURCE_BYTES = 50 * 1024 * 1024
LOG = logging.getLogger(__name__)


def download(url: str, destination: Path) -> None:
    """Download a bounded HTTPS response and replace the snapshot on success."""
    request = Request(url, headers={"User-Agent": "malaysia-district-crime-analytics/1.0"})
    temporary = destination.with_suffix(destination.suffix + ".part")
    try:
        with urlopen(request, timeout=120) as response, temporary.open("wb") as output:
            if not response.geturl().startswith("https://"):
                raise ValueError("Source redirected to a non-HTTPS address")
            size = 0
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_SOURCE_BYTES:
                    raise ValueError(f"Source exceeds size limit: {destination.name}")
                output.write(chunk)
            if size == 0:
                raise ValueError(f"Empty source: {destination.name}")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def ingest(refresh: bool = False) -> dict:
    """Reuse committed snapshots unless a refresh is explicitly requested."""
    RAW.mkdir(parents=True, exist_ok=True)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name, url in SOURCES.items():
        path = RAW / name
        if refresh or not path.exists():
            download(url, path)
        content = path.read_bytes()
        manifest[name] = {
            "url": url,
            "bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        LOG.info("Source %s: %s bytes", name, len(content))
    (PROCESSED / "source_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Download fresh source snapshots")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ingest(args.refresh)


if __name__ == "__main__":
    main()
