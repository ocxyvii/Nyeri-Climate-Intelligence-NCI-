"""Automated quality checks over stored live observations.

These checks operate on the rows NCI actually stores. They do not replace the
ingest validator (`nci_ingest.validation`) or the per-variable processor
(`nci_process.quality`); they continuously re-examine delivered data and retain
findings for administrators.

A value outside its physical range is flagged, not deleted. A genuine extreme
inside the physical range is reported as suspect and retained.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Tuple

from .store import Store
from .types import Finding

# variable -> (canonical unit, physical minimum, physical maximum,
#              normal minimum, normal maximum)
SPECS: Dict[str, Tuple[str, float | None, float | None, float | None, float | None]] = {
    "temperature_2m": ("°C", -30, 50, -5, 40),
    "dew_point_2m": ("°C", -40, 40, -10, 30),
    "temperature_2m_max": ("°C", -30, 50, -5, 40),
    "temperature_2m_min": ("°C", -30, 50, -5, 40),
    "T2M": ("°C", -30, 50, -5, 40),
    "T2M_MAX": ("°C", -30, 50, -5, 40),
    "T2M_MIN": ("°C", -30, 50, -5, 40),
    "relative_humidity_2m": ("%", 0, 100, 5, 100),
    "RH2M": ("%", 0, 100, 5, 100),
    "precipitation": ("mm", 0, 500, None, 150),
    "precipitation_sum": ("mm", 0, 500, None, 150),
    "PRECTOTCORR": ("mm", 0, 500, None, 150),
    "precipitation_probability": ("%", 0, 100, None, None),
    "precipitation_probability_max": ("%", 0, 100, None, None),
    "cloud_cover": ("%", 0, 100, None, None),
    "wind_speed_10m": ("m/s", 0, 75, None, 35),
    "wind_gusts_10m": ("m/s", 0, 75, None, 40),
    "wind_speed_10m_max": ("m/s", 0, 75, None, 35),
    "wind_gusts_10m_max": ("m/s", 0, 75, None, 40),
    "WS2M": ("m/s", 0, 75, None, 35),
    "wind_direction_10m": ("°", 0, 360, None, None),
    "soil_moisture_0_to_10cm": ("m³/m³", 0, 1, 0.01, 0.65),
    "et0_fao_evapotranspiration": ("mm", 0, 50, None, 15),
    "et0_fao_evapotranspiration_sum": ("mm", 0, 50, None, 15),
    "weather_code": ("wmo code", 0, 99, None, None),
}

UNIT_ALIASES = {
    "c": "°C",
    "°c": "°C",
    "degc": "°C",
    "degrees celsius": "°C",
    "m3/m3": "m³/m³",
    "m³/m³": "m³/m³",
    "mm": "mm",
    "%": "%",
    "m/s": "m/s",
    "ms-1": "m/s",
    "km/h": "km/h",
    "kmh": "km/h",
    "°": "°",
    "degree": "°",
    "wmo code": "wmo code",
}

CONVERT_TO_CANONICAL = {
    ("km/h", "m/s"): lambda value: value / 3.6,
}

WIND_VARIABLES = {
    "wind_speed_10m", "wind_gusts_10m", "wind_speed_10m_max",
    "wind_gusts_10m_max", "WS2M",
}


def _canonical_unit(unit: str | None) -> str | None:
    if unit is None:
        return None
    return UNIT_ALIASES.get(unit.strip().lower(), unit.strip())


def _range_status(variable: str, value: float, actual_unit: str | None) -> str:
    spec = SPECS.get(variable)
    if spec is None:
        return "not_applicable"
    expected, low, high, normal_low, normal_high = spec
    converted = value
    if actual_unit and expected and actual_unit != expected:
        converter = CONVERT_TO_CANONICAL.get((actual_unit, expected))
        if converter:
            converted = converter(value)
        else:
            return "not_applicable"
    if low is not None and converted < low:
        return "invalid"
    if high is not None and converted > high:
        return "invalid"
    if normal_low is not None and converted < normal_low:
        return "suspect"
    if normal_high is not None and converted > normal_high:
        return "suspect"
    return "valid"


def _query_rows(store: Store) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    with store.connection() as conn:
        rows = conn.execute(
            """
            select provider_slug, product_slug, location_slug, latitude, longitude,
                   variable, unit, observed_at, value, value_kind, quality,
                   retrieved_at, job_id
            from public.data_observations
            order by provider_slug, product_slug, variable, observed_at
            """
        ).fetchall()
    grouped: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(row["provider_slug"], row["product_slug"])].append(dict(row))
    return grouped


def _duplicate_count(store: Store, provider: str, product: str) -> int:
    with store.connection() as conn:
        row = conn.execute(
            """
            select coalesce(sum(count - 1), 0) as duplicates
            from (
              select count(*) as count
              from public.data_observations
              where provider_slug = %s and product_slug = %s
              group by location_slug, variable, observed_at
              having count(*) > 1
            ) grouped
            """,
            (provider, product),
        ).fetchone()
    return int(row["duplicates"] or 0)


def _geometry_issues(store: Store) -> List[Dict[str, Any]]:
    with store.connection() as conn:
        rows = conn.execute(
            """
            select 'admin_areas' as table_name, id::text as id, name
            from public.admin_areas where not st_isvalid(geom)
            union all
            select 'counties', id::text, name
            from public.counties where not st_isvalid(geom)
            """
        ).fetchall()
    return [dict(row) for row in rows]


def _dataset_quality(store: Store) -> Dict[str, Any]:
    with store.connection() as conn:
        row = conn.execute(
            """
            select count(*) as total,
                   count(*) filter (where status = 'fail') as failed,
                   count(*) filter (where status = 'warning') as warned,
                   max(created_at) as latest
            from public.quality_reports
            """
        ).fetchone()
    return dict(row)


def _area_totals(store: Store) -> Tuple[int, List[str]]:
    with store.connection() as conn:
        row = conn.execute(
            "select count(*) as total from public.admin_areas where level in ('county', 'constituency')"
        ).fetchone()
        names = conn.execute(
            """
            select name from public.admin_areas
            where level in ('county', 'constituency')
            order by name
            """
        ).fetchall()
    return int(row["total"] or 0), [item["name"] for item in names]


def _slug(name: str) -> str:
    return name.lower().replace(" ", "-").replace("/", "-")


def run_quality(store: Store, run_id: str) -> Tuple[List[Finding], Dict[str, Any]]:
    """Execute quality checks for every stored provider product."""
    findings: List[Finding] = []
    grouped = _query_rows(store)
    area_total, area_names = _area_totals(store)
    expected_slugs = {_slug(name) for name in area_names}
    geometry = _geometry_issues(store)
    dataset_quality = _dataset_quality(store)

    if geometry:
        findings.append(
            Finding(
                "quality", "geometry.valid", "fail", "high",
                f"{len(geometry)} stored administrative geometry row(s) are invalid.",
                "admin_geometry", None,
                {"invalid": geometry[:20]},
            )
        )
    else:
        findings.append(
            Finding(
                "quality", "geometry.valid", "pass", "info",
                "Every stored administrative geometry is valid.",
                "admin_geometry", None,
            )
        )

    if dataset_quality["total"] == 0:
        findings.append(
            Finding(
                "quality", "dataset.quality_reports", "missing", "low",
                "No dataset-version quality report is stored. Live rows are checked, but file-level integrity has not been recorded.",
                "dataset_quality", None,
                dataset_quality,
            )
        )
    elif dataset_quality["failed"]:
        findings.append(
            Finding(
                "quality", "dataset.quality_reports", "fail", "high",
                f"{dataset_quality['failed']} dataset quality report(s) failed.",
                "dataset_quality", None,
                dataset_quality,
            )
        )
    else:
        findings.append(
            Finding(
                "quality", "dataset.quality_reports", "pass", "info",
                f"{dataset_quality['total']} dataset quality report(s) stored; none failed.",
                "dataset_quality", None,
                dataset_quality,
            )
        )

    if not grouped:
        findings.append(
            Finding(
                "quality", "observations.present", "missing", "medium",
                "No live observation is stored, so no automated row-level quality check could run.",
                "data_observations", None,
            )
        )
        return findings, {"products": 0, "rows": 0}

    for (provider, product), rows in sorted(grouped.items()):
        total = len(rows)
        nulls = sum(1 for row in rows if row["value"] is None)
        duplicate_keys = _duplicate_count(store, provider, product)
        now = datetime.now(timezone.utc)
        bad_timestamps = [
            row for row in rows
            if row["observed_at"] is None
            or row["observed_at"] < datetime(2000, 1, 1, tzinfo=timezone.utc)
            or row["observed_at"] > now.replace(microsecond=0) + timedelta(days=10)
        ]
        bad_coordinates = [
            row for row in rows
            if row["latitude"] is None or row["longitude"] is None
            or not (-90 <= row["latitude"] <= 90)
            or not (-180 <= row["longitude"] <= 180)
            or (abs(row["latitude"]) < 1e-9 and abs(row["longitude"]) < 1e-9)
        ]
        unit_counts: Counter[str] = Counter()
        invalid_ranges: Counter[str] = Counter()
        suspect_ranges: Counter[str] = Counter()
        for row in rows:
            spec = SPECS.get(row["variable"])
            actual = _canonical_unit(row["unit"])
            if spec:
                unit_counts[f"{row['variable']}:{actual}"] += 1
                verdict = _range_status(row["variable"], float(row["value"]), actual)
                if verdict == "invalid":
                    invalid_ranges[row["variable"]] += 1
                elif verdict == "suspect":
                    suspect_ranges[row["variable"]] += 1

        unit_mismatches = []
        for variable, spec in SPECS.items():
            expected = spec[0]
            present = [unit for key, unit in (item.split(":", 1) for item in unit_counts) if key == variable]
            for actual in present:
                if actual and actual != expected:
                    # km/h is convertible but not the canonical NCI unit; it is
                    # reported rather than silently rewritten in storage.
                    unit_mismatches.append(
                        {"variable": variable, "stored_unit": actual, "canonical_unit": expected}
                    )

        observed_slugs = {row["location_slug"] for row in rows}
        missing_areas = sorted(expected_slugs - observed_slugs)
        quality_flags = Counter(row["quality"] for row in rows)
        suspect_flags = sum(
            value for flag, value in quality_flags.items()
            if flag in {"flagged", "suspect", "preliminary"}
        )
        first = min(row["observed_at"] for row in rows)
        last = max(row["observed_at"] for row in rows)

        entity = f"{provider}/{product}"
        checks = [
            (
                "values.missing",
                "pass" if nulls == 0 else "warning",
                "low" if nulls else "info",
                f"{nulls} null value(s) of {total}.",
                {"nulls": nulls, "total": total},
            ),
            (
                "records.duplicate",
                "pass" if duplicate_keys == 0 else "fail",
                "high" if duplicate_keys else "info",
                f"{duplicate_keys} duplicate key(s). The database unique key makes this rare; a non-zero count is an integrity defect.",
                {"duplicates": duplicate_keys},
            ),
            (
                "timestamps.valid",
                "pass" if not bad_timestamps else "fail",
                "high" if bad_timestamps else "info",
                f"{len(bad_timestamps)} timestamp(s) outside the accepted range.",
                {"examples": [row["observed_at"].isoformat() for row in bad_timestamps[:5]]},
            ),
            (
                "coordinates.valid",
                "pass" if not bad_coordinates else "fail",
                "high" if bad_coordinates else "info",
                f"{len(bad_coordinates)} coordinate pair(s) outside EPSG:4326 or at null island.",
                {"examples": [
                    {"location": row["location_slug"], "lat": row["latitude"], "lon": row["longitude"]}
                    for row in bad_coordinates[:5]
                ]},
            ),
            (
                "units.canonical",
                "pass" if not unit_mismatches else "warning",
                "medium" if unit_mismatches else "info",
                (
                    "Every stored unit matches the canonical NCI unit."
                    if not unit_mismatches
                    else f"{len(unit_mismatches)} variable/unit pair(s) use a non-canonical unit. Values are retained and converted only where a documented conversion exists."
                ),
                {"mismatches": unit_mismatches},
            ),
            (
                "ranges.physical",
                "fail" if invalid_ranges else "pass",
                "high" if invalid_ranges else "info",
                (
                    "Every value is inside its physical range."
                    if not invalid_ranges
                    else f"Values outside the physical range were flagged, not deleted: {dict(invalid_ranges)}."
                ),
                {"invalid_by_variable": dict(invalid_ranges)},
            ),
            (
                "ranges.suspect",
                "warning" if suspect_ranges else "pass",
                "low" if suspect_ranges else "info",
                (
                    "No value is outside the normal range."
                    if not suspect_ranges
                    else f"Values outside the normal range were retained and reported: {dict(suspect_ranges)}. They are not treated as errors."
                ),
                {"suspect_by_variable": dict(suspect_ranges)},
            ),
            (
                "coverage.areas",
                "pass" if not missing_areas else "warning",
                "medium" if missing_areas else "info",
                (
                    f"All {area_total} configured area(s) have at least one record."
                    if not missing_areas
                    else f"{len(missing_areas)} configured area(s) have no record for this product."
                ),
                {"expected_areas": area_total, "observed_areas": len(observed_slugs), "missing": missing_areas},
            ),
            (
                "coverage.temporal",
                "pass" if (last - first).total_seconds() >= 0 else "fail",
                "info" if last >= first else "high",
                f"Stored period {first.isoformat()} to {last.isoformat()}.",
                {"first": first.isoformat(), "last": last.isoformat()},
            ),
            (
                "flags.source",
                "warning" if suspect_flags else "pass",
                "low" if suspect_flags else "info",
                (
                    "No source quality flag is suspect, preliminary or flagged."
                    if not suspect_flags
                    else f"{suspect_flags} row(s) carry a source quality flag; they remain stored and visible."
                ),
                {"quality_flags": dict(quality_flags)},
            ),
        ]

        for check, status, severity, message, details in checks:
            findings.append(
                Finding(
                    "quality", check, status, severity, message,
                    "provider_product", entity, details,
                )
            )

    summary = {
        "products": len(grouped),
        "rows": sum(len(rows) for rows in grouped.values()),
        "expected_areas": area_total,
    }
    return findings, summary
