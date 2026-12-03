import json
import zipfile
from pathlib import Path

from nci_ingest.formats import detect_format


def test_detects_geojson_from_content_not_extension(tmp_path: Path) -> None:
    path = tmp_path / "boundaries.csv"
    path.write_text(
        json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8"
    )

    info = detect_format(path)

    assert info.detected == "geojson"
    assert info.db_format == "geojson"
    assert info.is_json is True
    assert info.matches_extension is False  # .csv is not a GeoJSON extension


def test_detects_plain_json(tmp_path: Path) -> None:
    path = tmp_path / "payload.json"
    path.write_text(json.dumps({"status": "ok"}), encoding="utf-8")

    info = detect_format(path)

    assert info.detected == "json"
    assert info.matches_extension is True


def test_detects_geotiff_from_magic_bytes(sample_tiff: Path) -> None:
    info = detect_format(sample_tiff)

    assert info.detected in ("tiff", "geotiff")
    assert info.db_format == "geotiff"


def test_detects_grib2_edition(tmp_path: Path) -> None:
    path = tmp_path / "subset.grib2"
    path.write_bytes(b"GRIB" + b"\x00\x00" + b"\x00\x02" + b"\x00" * 40)

    info = detect_format(path)

    assert info.detected == "grib2"
    assert info.db_format == "grib"


def test_detects_shapefile_zip(tmp_path: Path) -> None:
    path = tmp_path / "wards.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("wards.shp", b"fake")
        archive.writestr("wards.dbf", b"fake")

    info = detect_format(path)

    assert info.detected == "shapefile_zip"


def test_unknown_binary_is_reported_as_other(tmp_path: Path) -> None:
    path = tmp_path / "blob.bin"
    path.write_bytes(b"\x00\x01\x02not-a-known-format")

    info = detect_format(path)

    assert info.detected == "other"
    assert info.db_format == "other"
