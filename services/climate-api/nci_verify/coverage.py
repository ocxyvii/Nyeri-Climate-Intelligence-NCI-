"""Observed data coverage reporting.

Coverage is measured from stored rows, not provider claims. Every cell names the
product, variable and area it describes; a county-level statement is never
inferred from one complete grid cell.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List

from .store import Store
from .types import Finding


def _slug(name: str) -> str:
    return name.lower().replace(" ", "-").replace("/", "-")


def run_coverage(store: Store, run_id: str) -> tuple[List[Finding], Dict[str, Any]]:
    with store.connection() as conn:
        areas = conn.execute(
            """
            select name, level::text as level from public.admin_areas
            where level in ('county', 'constituency') order by name
            """
        ).fetchall()
        rows = conn.execute(
            """
            select provider_slug, product_slug, location_slug, variable, unit,
                   count(*) as records,
                   min(observed_at) as first_at,
                   max(observed_at) as last_at,
                   count(distinct observed_at::date) as days
            from public.data_observations
            group by provider_slug, product_slug, location_slug, variable, unit
            order by provider_slug, product_slug, location_slug, variable
            """
        ).fetchall()
        forecast = conn.execute(
            """
            select p.slug as product_slug, count(distinct r.id) as runs,
                   min(r.valid_from) as first_at, max(r.valid_to) as last_at,
                   count(distinct a.name) as areas
            from public.forecast_runs r
            join public.forecast_products p on p.id = r.product_id
            left join public.forecast_values f on f.run_id = r.id
            left join public.admin_areas a on a.id = f.admin_area_id
            group by p.slug order by p.slug
            """
        ).fetchall()

    if not rows:
        findings = [
            Finding(
                "coverage", "observations.present", "missing", "high",
                "No stored observation exists, so no coverage claim can be made.",
                "coverage", None,
            )
        ]
        store.add_coverage(run_id, summary={"sources": 0, "cells": 0, "note": "no stored observations"}, cells=[])
        return findings, {"sources": 0, "cells": 0, "areas_observed": 0}

    observed_slugs = {row["location_slug"] for row in rows}
    expected_slugs = {_slug(row["name"]) for row in areas}
    cells: List[Dict[str, Any]] = []
    limited_areas: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"variables": 0, "limited": 0, "records": 0})
    variables: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"records": 0, "cells": 0, "areas": set()})

    for row in rows:
        span_days = max(1, (row["last_at"].date() - row["first_at"].date()).days + 1)
        # Live observations in this deployment are hourly; daily products are
        # stored with one value per calendar day.
        hourly = row["product_slug"] != "nasa-power-daily"
        expected = span_days * (24 if hourly else 1)
        completeness = min(100.0, 100.0 * row["records"] / expected) if expected else None
        status = (
            "good" if completeness is not None and completeness >= 95
            else "limited" if completeness is not None and completeness >= 60
            else "poor"
        )
        cell = {
            "provider": row["provider_slug"],
            "product": row["product_slug"],
            "area": row["location_slug"],
            "variable": row["variable"],
            "unit": row["unit"],
            "records": row["records"],
            "days": row["days"],
            "first_at": row["first_at"],
            "last_at": row["last_at"],
            "expected_records": expected,
            "completeness_pct": round(completeness, 1) if completeness is not None else None,
            "status": status,
        }
        cells.append(cell)
        area_entry = limited_areas[row["location_slug"]]
        area_entry["variables"] += 1
        area_entry["records"] += row["records"]
        if status != "good":
            area_entry["limited"] += 1
        variable_entry = variables[row["variable"]]
        variable_entry["records"] += row["records"]
        variable_entry["cells"] += 1
        variable_entry["areas"].add(row["location_slug"])

    missing_areas = sorted(expected_slugs - observed_slugs)
    limited = sorted(name for name, entry in limited_areas.items() if entry["limited"])
    poor = sorted({cell["area"] for cell in cells if cell["status"] == "poor"})
    summary = {
        "areas_total": len(areas),
        "areas_observed": len(observed_slugs),
        "areas_missing": missing_areas,
        "areas_limited": limited,
        "areas_poor": poor,
        "variables": {
            key: {
                "records": value["records"],
                "cells": value["cells"],
                "areas": len(value["areas"]),
            }
            for key, value in sorted(variables.items())
        },
        "forecast_products": [dict(row) for row in forecast],
        "cells": len(cells),
        "sources": sorted({row["provider_slug"] for row in rows}),
        "note": (
            "Coverage is measured from stored rows at constituency centroids. It is not uniform "
            "across Nyeri County and does not describe ward-level or farm-level coverage."
        ),
    }
    store.add_coverage(run_id, summary=summary, cells=cells)

    findings: List[Finding] = [
        Finding(
            "coverage", "areas.observed", "pass" if not missing_areas else "warning",
            "medium" if missing_areas else "info",
            (
                f"All {len(areas)} configured areas have data."
                if not missing_areas
                else f"{len(missing_areas)} of {len(areas)} configured areas have no stored record."
            ),
            "coverage", None,
            {"missing": missing_areas, "observed": sorted(observed_slugs)},
        )
    ]
    if limited:
        findings.append(
            Finding(
                "coverage", "cells.completeness", "warning", "medium",
                f"{len(limited)} area(s) contain at least one limited or poor coverage cell.",
                "coverage", None,
                {"areas": limited, "poor": poor},
            )
        )
    else:
        findings.append(
            Finding(
                "coverage", "cells.completeness", "pass", "info",
                "Every stored observation cell reaches at least 95% of its observed-span expectation.",
                "coverage", None,
            )
        )
    if missing_areas:
        findings.append(
            Finding(
                "coverage", "areas.uniformity", "warning", "medium",
                "Coverage is not uniform across the county. Reports must name the areas and variables that are covered.",
                "coverage", None,
                {"missing": missing_areas},
            )
        )
    return findings, {
        "sources": len(summary["sources"]),
        "cells": len(cells),
        "areas_observed": len(observed_slugs),
        "areas_total": len(areas),
        "limited_areas": limited,
    }
