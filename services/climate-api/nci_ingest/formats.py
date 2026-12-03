"""File format detection from content, not from the provider's filename.

A declared extension is a claim; the magic bytes are evidence. Checks that rely
on the declared format are only meaningful when the two agree.
"""

from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass
from pathlib import Path

MAGIC = {
    b"II*\x00": "tiff",
    b"MM\x00*": "tiff",
    b"CDF\x01": "netcdf3",
    b"CDF\x02": "netcdf3",
    b"\x89HDF\r\n\x1a\n": "hdf5",
    b"GRIB": "grib",
    b"PAR1": "parquet",
    b"PK\x03\x04": "zip",
    b"\x89PNG\r\n\x1a\n": "png",
}

# Maps detected content to the NCI `dataset_file_format` enum value.
FORMAT_TO_DB = {
    "geotiff": "geotiff",
    "tiff": "geotiff",
    "cog": "cog",
    "netcdf3": "netcdf",
    "netcdf4": "netcdf",
    "hdf5": "netcdf",
    "grib1": "grib",
    "grib2": "grib",
    "zip": "other",
    "parquet": "parquet",
    "json": "json",
    "geojson": "geojson",
    "csv": "csv",
    "xlsx": "xlsx",
    "other": "other",
}

EXTENSION_HINTS = {
    ".tif": "tiff",
    ".tiff": "tiff",
    ".nc": "netcdf",
    ".nc4": "netcdf",
    ".grib": "grib",
    ".grb": "grib",
    ".grib2": "grib",
    ".zip": "zip",
    ".parquet": "parquet",
    ".json": "json",
    ".geojson": "geojson",
    ".csv": "csv",
    ".xlsx": "xlsx",
}


@dataclass
class FormatInfo:
    detected: str
    declared_extension: str
    matches_extension: bool
    is_json: bool
    notes: str = ""

    @property
    def db_format(self) -> str:
        return FORMAT_TO_DB.get(self.detected, "other")


def _detect_tiff_variant(path: Path) -> str:
    """Distinguish COG from plain GeoTIFF only when GDAL says so.

    Without a raster dependency we cannot prove COG structure, so the honest
    answer is `geotiff`; the pipeline reports the COG check separately.
    """
    try:
        import rasterio  # noqa: PLC0415 - optional dependency
    except ImportError:
        return "tiff"
    try:
        with rasterio.open(path) as dataset:
            return "tiff" if dataset.driver == "GTiff" else dataset.driver.lower()
    except Exception:
        return "tiff"


def detect_format(path: Path) -> FormatInfo:
    with path.open("rb") as handle:
        head = handle.read(8)

    detected = "other"
    for magic, name in MAGIC.items():
        if head.startswith(magic):
            detected = name
            break

    if detected == "grib":
        # GRIB edition is a binary octet at offset 7 (0x02 for GRIB2), not ASCII.
        detected = "grib2" if len(head) > 7 and head[7:8] == b"\x02" else "grib1"
    if detected == "tiff":
        detected = _detect_tiff_variant(path)

    declared = path.suffix.lower()
    expected = EXTENSION_HINTS.get(declared)

    is_json = False
    if detected == "other" or declared in (".json", ".geojson"):
        try:
            with path.open("r", encoding="utf-8", errors="strict") as handle:
                snippet = handle.read(4096).lstrip()
            if snippet.startswith("{"):
                document = json.loads(path.read_text(encoding="utf-8"))
                is_json = True
                geo_types = {"FeatureCollection", "Feature", "Point", "Polygon", "MultiPolygon"}
                detected = "geojson" if document.get("type") in geo_types else "json"
        except (UnicodeDecodeError, json.JSONDecodeError, OSError):
            if detected == "other" and declared == ".csv":
                detected = "csv"

    if detected == "zip":
        try:
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
            if any(name.lower().endswith(".shp") for name in names):
                detected = "shapefile_zip"
        except zipfile.BadZipFile:
            detected = "other"

    matches = expected is None or (expected == detected) or (
        expected in ("json",) and detected in ("json", "geojson")
    ) or (expected == "grib" and detected.startswith("grib")) or (
        expected in ("tiff",) and detected in ("tiff", "geotiff")
    ) or (expected == "netcdf" and detected in ("netcdf3", "netcdf4", "hdf5"))

    notes = "" if matches else f"declared extension {declared!r} disagrees with detected {detected!r}"
    return FormatInfo(
        detected=detected,
        declared_extension=declared,
        matches_extension=matches,
        is_json=is_json,
        notes=notes,
    )
