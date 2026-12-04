"""Read-only API for live provider data.

Every response names the provider, product, retrieval time and freshness
state. A freshness state is derived from the schedule and the last successful
attempt, never hard-coded.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import psycopg
from fastapi import APIRouter, HTTPException, Query
from psycopg.rows import dict_row

from .config import PROVIDERS, load_settings

router = APIRouter(prefix="/live", tags=["live"])

STATE_LABELS = {
    "fresh": "Fresh",
    "recently_updated": "Recently updated",
    "delayed": "Delayed",
    "stale": "Stale",
    "failed": "Failed",
    "processing": "Processing",
    "not_configured": "Not configured",
    "restricted": "Restricted access",
}


def _connection() -> psycopg.Connection:
    settings = load_settings()
    dsn = settings.require_database()
    return psycopg.connect(dsn, row_factory=dict_row)


def _state(age_minutes: Optional[float], spec, health: Optional[Dict[str, Any]]) -> str:
    if not spec:
        return "not_configured"
    if health and health.get("health") == "failing":
        return "failed"
    if age_minutes is None:
        return "not_configured"
    thresholds = spec.freshness_minutes
    if age_minutes <= thresholds["recent"]:
        return "fresh"
    if age_minutes <= thresholds["delayed"]:
        return "recently_updated"
    if age_minutes <= thresholds["stale"]:
        return "delayed"
    return "stale"


@router.get("/providers")
def providers() -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    with _connection() as conn:
        rows = conn.execute(
            """
            select s.provider_slug, s.product_slug, s.interval_minutes, s.enabled,
                   h.display_name, h.health, h.last_attempt_at, h.last_success_at,
                   h.latest_data_at, h.next_sync_at, h.failure_count, h.last_error,
                   h.licence, h.attribution, h.access_class,
                   (select p.website_url from public.data_providers p
                     where p.slug = s.provider_slug) as website_url,
                   (select count(*) from public.data_observations o
                     where o.provider_slug = s.provider_slug and o.product_slug = s.product_slug) as observation_count,
                   (select max(j.started_at) from public.data_sync_jobs j
                     where j.provider_slug = s.provider_slug and j.product_slug = s.product_slug
                       and j.status = 'running') as running_since
            from public.live_sync_schedule s
            left join public.source_health h
              on h.provider_slug = s.provider_slug and h.product_slug = s.product_slug
            order by s.provider_slug
            """
        ).fetchall()

    items = []
    for row in rows:
        spec = PROVIDERS.get(row["provider_slug"])
        latest = row["latest_data_at"]
        age_minutes = (now - latest).total_seconds() / 60 if latest else None
        state = _state(age_minutes, spec, row)
        items.append(
            {
                "provider": row["provider_slug"],
                "product": row["product_slug"],
                "name": row["display_name"] or (spec.product_name if spec else row["product_slug"]),
                "website": row["website_url"],
                "interval_minutes": row["interval_minutes"],
                "enabled": row["enabled"],
                "health": row["health"] or "never_run",
                "running": row["running_since"] is not None,
                "last_attempt_at": row["last_attempt_at"],
                "last_success_at": row["last_success_at"],
                "latest_data_at": latest,
                "next_sync_at": row["next_sync_at"],
                "failure_count": row["failure_count"] or 0,
                "last_error": row["last_error"],
                "licence": row["licence"],
                "attribution": row["attribution"],
                "access_class": row["access_class"],
                "observation_count": row["observation_count"],
                "age_minutes": round(age_minutes, 1) if age_minutes is not None else None,
                "freshness": state,
                "freshness_label": STATE_LABELS.get(state, state),
            }
        )
    return {"checked_at": now.isoformat(), "providers": items}


@router.get("/locations")
def locations(county: str = Query("019", pattern=r"^[0-9]{3}$")) -> Dict[str, Any]:
    with _connection() as conn:
        rows = conn.execute(
            """
            select a.id, a.name, coalesce(a.display_name, a.name) as display_name,
                   a.level::text as level, a.area_km2,
                   st_y(st_centroid(a.geom)) as latitude,
                   st_x(st_centroid(a.geom)) as longitude
            from public.admin_areas a
            join public.counties c on c.id = a.county_id
            where c.code = %s and a.level in ('county', 'constituency')
            order by a.level, a.name
            """,
            (county,),
        ).fetchall()
    return {
        "county": county,
        "note": (
            "Coordinates are centroids of verified administrative polygons. A value at a "
            "centroid describes the provider grid cell, not every point in the unit."
        ),
        "items": [
            {
                "slug": row["name"].lower().replace(" ", "-"),
                "name": row["name"],
                "display_name": row["display_name"],
                "level": row["level"],
                "admin_area_id": str(row["id"]),
                "latitude": float(row["latitude"]),
                "longitude": float(row["longitude"]),
                "area_km2": float(row["area_km2"]) if row["area_km2"] is not None else None,
            }
            for row in rows
        ],
    }


@router.get("/forecast")
def forecast(
    location: str = Query("nyeri-town", min_length=2, max_length=64),
    product: str = Query("open-meteo-forecast", max_length=64),
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    with _connection() as conn:
        run = conn.execute(
            """
            select r.id, r.run_label, r.generated_at, r.valid_from, r.valid_to,
                   r.horizon_hours, r.status::text as status, r.metadata,
                   p.slug as product_slug, p.name as product_name, p.model_name,
                   p.spatial_resolution, p.temporal_resolution,
                   d.name as provider_name, d.website_url
            from public.forecast_runs r
            join public.forecast_products p on p.id = r.product_id
            left join public.data_providers d on d.id = p.provider_id
            where p.slug = %s and r.status in ('automated', 'published', 'superseded')
            order by r.generated_at desc
            limit 1
            """,
            (product,),
        ).fetchone()
        if run is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"No forecast run is stored for {product}. Run the live worker "
                    "(`nci-live sync --provider open-meteo`) and retry."
                ),
            )

        hourly_rows = conn.execute(
            """
            select variable, unit, observed_at, value
            from public.data_observations
            where product_slug = %s and location_slug = %s and value_kind = 'forecast'
              and observed_at >= %s
            order by observed_at
            """,
            (product, location, run["valid_from"]),
        ).fetchall()

        daily_rows = conn.execute(
            """
            select a.name as area_name, f.variable, f.unit, f.valid_at, f.value
            from public.forecast_values f
            join public.admin_areas a on a.id = f.admin_area_id
            where f.run_id = %s and lower(replace(a.name, ' ', '-')) = %s
            order by f.valid_at, f.variable
            """,
            (run["id"], location),
        ).fetchall()

        area = conn.execute(
            """
            select a.id, a.name, a.level::text as level,
                   st_y(st_centroid(a.geom)) as latitude,
                   st_x(st_centroid(a.geom)) as longitude
            from public.admin_areas a
            where lower(replace(a.name, ' ', '-')) = %s
            order by a.level
            limit 1
            """,
            (location,),
        ).fetchone()

        health = conn.execute(
            "select * from public.source_health where product_slug = %s", (product,)
        ).fetchone()

    times: List[str] = []
    variables: Dict[str, Dict[str, Any]] = {}
    index: Dict[str, int] = {}
    for row in hourly_rows:
        stamp = row["observed_at"].isoformat()
        if stamp not in index:
            index[stamp] = len(times)
            times.append(stamp)
        entry = variables.setdefault(row["variable"], {"unit": row["unit"], "values": [None] * len(times)})
        while len(entry["values"]) < len(times):
            entry["values"].append(None)
        entry["values"][index[stamp]] = row["value"]

    days: Dict[str, Dict[str, Any]] = {}
    units: Dict[str, str] = {}
    for row in daily_rows:
        day = row["valid_at"].date().isoformat()
        day_entry = days.setdefault(day, {})
        day_entry[row["variable"]] = row["value"]
        units[row["variable"]] = row["unit"]

    spec = PROVIDERS.get(run["product_slug"].split("-")[0]) or PROVIDERS.get("open-meteo")
    latest = health["latest_data_at"] if health else None
    age = (now - latest).total_seconds() / 60 if latest else None
    state = _state(age, spec, health)

    return {
        "product": run["product_slug"],
        "product_name": run["product_name"],
        "provider": run["provider_name"],
        "provider_site": run["website_url"],
        "model": run["model_name"],
        "spatial_resolution": run["spatial_resolution"],
        "temporal_resolution": run["temporal_resolution"],
        "status": run["status"],
        "run": {
            "label": run["run_label"],
            "generated_at": run["generated_at"],
            "valid_from": run["valid_from"],
            "valid_to": run["valid_to"],
            "horizon_hours": run["horizon_hours"],
            "metadata": run["metadata"],
        },
        "location": (
            {
                "slug": location,
                "name": area["name"],
                "level": area["level"],
                "latitude": float(area["latitude"]) if area["latitude"] is not None else None,
                "longitude": float(area["longitude"]) if area["longitude"] is not None else None,
            }
            if area
            else {"slug": location, "name": location, "level": None, "latitude": None, "longitude": None}
        ),
        "hourly": {"times": times, "variables": variables},
        "daily": {
            "days": [{"date": day, **values} for day, values in sorted(days.items())],
            "units": units,
        },
        "freshness": {
            "state": state,
            "label": STATE_LABELS.get(state, state),
            "latest_data_at": latest,
            "age_minutes": round(age, 1) if age is not None else None,
            "checked_at": now.isoformat(),
        },
        "attribution": health["attribution"] if health else None,
        "licence": health["licence"] if health else None,
    }


@router.get("/observations")
def observations(
    provider: str = Query("nasa-power", max_length=64),
    variable: str = Query("PRECTOTCORR", max_length=64),
    location: Optional[str] = Query(None, max_length=64),
    limit: int = Query(30, ge=1, le=400),
) -> Dict[str, Any]:
    clauses = ["provider_slug = %s", "variable = %s"]
    values: List[Any] = [provider, variable]
    if location:
        clauses.append("location_slug = %s")
        values.append(location)
    values.append(limit)

    with _connection() as conn:
        rows = conn.execute(
            f"""
            select location_slug, unit, observed_at, value, value_kind, quality, retrieved_at
            from public.data_observations
            where {' and '.join(clauses)}
            order by observed_at desc
            limit %s
            """,
            tuple(values),
        ).fetchall()

    items = [
        {
            "location": row["location_slug"],
            "unit": row["unit"],
            "observed_at": row["observed_at"],
            "value": row["value"],
            "value_kind": row["value_kind"],
            "quality": row["quality"],
            "retrieved_at": row["retrieved_at"],
        }
        for row in rows
    ]
    if not items:
        raise HTTPException(
            status_code=404,
            detail=(
                f"No stored observation for {provider} / {variable}. The provider may not "
                "have published this period yet; run the live worker to check."
            ),
        )
    return {
        "provider": provider,
        "variable": variable,
        "unit": items[0]["unit"],
        "count": len(items),
        "items": items,
    }
