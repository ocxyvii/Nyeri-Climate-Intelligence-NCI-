from datetime import date
from pathlib import Path

from nci_ingest.validation import (
    check_checksum,
    check_format,
    check_spatial,
    check_temporal,
    sha256_file,
    summarise,
)
from nci_ingest.types import Check


def test_checksum_pass_and_mismatch(tmp_path: Path) -> None:
    path = tmp_path / "file.json"
    path.write_text('{"ok": true}', encoding="utf-8")
    digest = sha256_file(path)

    assert check_checksum(path, digest, "file").status == "pass"
    assert check_checksum(path, "0" * 64, "file").status == "fail"


def test_checksum_without_reference_is_missing_not_pass(tmp_path: Path) -> None:
    path = tmp_path / "file.json"
    path.write_text("{}", encoding="utf-8")

    check = check_checksum(path, None, "file")

    assert check.status == "missing"
    assert check.details["computed_sha256"] == sha256_file(path)


def test_temporal_rejects_inverted_range() -> None:
    check = check_temporal(date(2025, 1, 2), date(2025, 1, 1), "daily")

    assert check.status == "fail"


def test_temporal_missing_when_extent_unknown() -> None:
    assert check_temporal(None, None, "daily").status == "missing"


def test_spatial_rejects_out_of_range_bbox() -> None:
    check = check_spatial([36.0, -0.5, 300.0, 0.0], "EPSG:4326")

    assert check.status == "fail"


def test_spatial_warns_when_crs_unknown() -> None:
    assert check_spatial([36.0, -0.5, 37.4, 0.1], None).status == "warning"


def test_format_check_flags_extension_mismatch(tmp_path: Path) -> None:
    path = tmp_path / "data.csv"
    path.write_text('{"type": "FeatureCollection", "features": []}', encoding="utf-8")

    check = check_format(path, None, "data.csv")

    assert check.status == "warning"


def test_summary_treats_missing_checks_as_warnings_not_success() -> None:
    summary = summarise(
        [
            Check("a", "pass", "ok"),
            Check("b", "missing", "could not run"),
        ]
    )

    assert summary["verdict"] == "validated_with_warnings"
    assert summary["counts"] == {"pass": 1, "warning": 0, "fail": 0, "missing": 1}


def test_summary_fails_on_any_failure() -> None:
    summary = summarise([Check("a", "pass", "ok"), Check("b", "fail", "bad")])

    assert summary["verdict"] == "failed"


def test_summary_rejects_unknown_status() -> None:
    import pytest

    with pytest.raises(ValueError):
        summarise([Check("a", "probably-fine", "not a real state")])
