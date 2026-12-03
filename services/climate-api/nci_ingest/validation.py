"""Validation checks shared by connectors and the pipeline.

Every check returns a `Check` with an explicit status. `missing` is distinct
from `pass`: a check that could not run must never be reported as success.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .formats import detect_format
from .types import Check

ALLOWED_STATUSES = {"pass", "warning", "fail", "missing"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_checksum(path: Path, expected: Optional[str], label: str) -> Check:
    actual = sha256_file(path)
    if not expected:
        return Check(
            f"integrity.checksum:{label}",
            "missing",
            "no reference checksum available; computed checksum recorded",
            {"computed_sha256": actual},
        )
    if actual.lower() != expected.lower():
        return Check(
            f"integrity.checksum:{label}",
            "fail",
            "checksum mismatch against the download record",
            {"expected": expected, "actual": actual},
        )
    return Check(f"integrity.checksum:{label}", "pass", "checksum verified", {"sha256": actual})


def check_file_present(path: Path, label: str) -> Check:
    if not path.exists() or path.stat().st_size == 0:
        return Check(f"integrity.file:{label}", "fail", "file is missing or empty", {"path": str(path)})
    return Check(
        f"integrity.file:{label}",
        "pass",
        "file present and non-empty",
        {"byte_size": path.stat().st_size},
    )


def check_format(path: Path, expected_db_format: Optional[str], label: str) -> Check:
    info = detect_format(path)
    if not info.matches_extension:
        return Check(
            f"integrity.format:{label}",
            "warning",
            info.notes,
            {"detected": info.detected, "declared_extension": info.declared_extension},
        )
    if expected_db_format and info.db_format != expected_db_format:
        return Check(
            f"integrity.format:{label}",
            "warning",
            f"detected format {info.db_format!r} differs from expected {expected_db_format!r}",
            {"detected": info.detected},
        )
    return Check(
        f"integrity.format:{label}",
        "pass",
        f"detected {info.detected}",
        {"detected": info.detected, "db_format": info.db_format},
    )


def check_temporal(
    start: Optional[date], end: Optional[date], resolution: Optional[str], label: str = "temporal"
) -> Check:
    if start is None or end is None:
        return Check(f"coverage.{label}", "missing", "temporal extent could not be determined")
    if end < start:
        return Check(
            f"coverage.{label}",
            "fail",
            "temporal end precedes start",
            {"start": str(start), "end": str(end)},
        )
    today = datetime.now(timezone.utc).date()
    if start > today:
        return Check(
            f"coverage.{label}",
            "warning",
            "coverage starts in the future",
            {"start": str(start)},
        )
    return Check(
        f"coverage.{label}",
        "pass",
        "temporal extent recorded",
        {"start": str(start), "end": str(end), "resolution": resolution},
    )


def check_spatial(bbox: Optional[Iterable[float]], crs: Optional[str], label: str = "spatial") -> Check:
    if not bbox:
        return Check(f"coverage.{label}", "missing", "spatial extent could not be determined")
    west, south, east, north = list(bbox)[:4]
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        return Check(
            f"coverage.{label}",
            "fail",
            "bounding box is not valid in EPSG:4326",
            {"bbox": [west, south, east, north]},
        )
    if not crs:
        return Check(
            f"coverage.{label}",
            "warning",
            "spatial extent recorded but source CRS is unknown",
            {"bbox": [west, south, east, north]},
        )
    return Check(
        f"coverage.{label}",
        "pass",
        "spatial extent recorded",
        {"bbox": [west, south, east, north], "crs": crs},
    )


def summarise(checks: List[Check]) -> Dict[str, Any]:
    counts = {"pass": 0, "warning": 0, "fail": 0, "missing": 0}
    for check in checks:
        if check.status not in ALLOWED_STATUSES:
            raise ValueError(f"invalid check status {check.status!r} for {check.name}")
        counts[check.status] += 1
    if counts["fail"]:
        verdict = "failed"
    elif counts["warning"] or counts["missing"]:
        verdict = "validated_with_warnings"
    else:
        verdict = "validated"
    return {"verdict": verdict, "counts": counts, "total": len(checks)}
