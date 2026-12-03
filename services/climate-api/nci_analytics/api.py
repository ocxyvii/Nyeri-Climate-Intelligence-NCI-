"""Read-only analytics API.

Every endpoint is a bounded read of stored results. Nothing here computes a
trend, fits a distribution or runs a job: those happen in `nci-analytics` so an
ordinary request cannot trigger expensive work.

Indicator definitions and baselines are served from code, so the registry is
available even when no database is configured; results require one.
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query

from app.config import settings

from . import baselines as baseline_registry
from . import registry

router = APIRouter(prefix="/analytics", tags=["analytics"])

MAX_LIMIT = 2000
PERIOD_PATTERN = r"^[0-9]{4}(-[0-9]{2}(-[0-9]{2})?)?$"

# Analytical results are versioned: a re-run over changed inputs or a changed
# registry creates a new run and leaves the previous one intact. Reads therefore
# target the most recent successful run per site, so history is preserved without
# being counted twice.
LATEST_RUNS = """
with latest as (
  select distinct on (site) site, id
  from public.analytics_runs
  where status in ('succeeded', 'completed_with_warnings')
  order by site, finished_at desc nulls last
)
"""


def _dsn() -> str:
    dsn = settings.database_url
    if not dsn:
        raise HTTPException(
            status_code=503,
            detail=(
                "No PostgreSQL connection is configured. Analytical results cannot be read "
                "until NCI_DATABASE_URL (or DATABASE_URL) is set."
            ),
        )
    return dsn


def _connect(dsn: str):
    from nci_db import connection

    return connection(dsn)


@router.get("/indicators")
def list_indicators(
    category: Optional[str] = Query(default=None, max_length=32),
    status: Optional[str] = Query(default=None, max_length=40),
) -> dict:
    """The indicator registry, including what is planned or unavailable."""
    items = registry.all_indicators()
    if category:
        items = [item for item in items if item["category"] == category]
    if status:
        if status not in registry.STATUSES:
            raise HTTPException(status_code=422, detail=f"status must be one of {list(registry.STATUSES)}")
        items = [item for item in items if item["status"] == status]
    return {"items": items, "total": len(items), "summary": registry.summary()}


@router.get("/indicators/{indicator_id}")
def indicator_detail(indicator_id: str) -> dict:
    try:
        return registry.get(indicator_id).as_dict()
    except KeyError:
        raise HTTPException(status_code=404, detail="indicator not found") from None


@router.get("/baselines")
def list_baselines() -> dict:
    items = [baseline.as_dict() for baseline in baseline_registry.BASELINES.values()]
    return {"items": items, "total": len(items)}


@router.get("/sites")
def list_sites() -> dict:
    """Sites with at least one successful analytics run, and their freshness."""
    dsn = _dsn()
    with _connect(dsn) as conn:
        rows = [
            dict(row)
            for row in conn.execute(
                """
                select site,
                       count(*) as runs,
                       max(finished_at) as last_successful_run,
                       max(summary ->> 'latest_period_end') as latest_period_end,
                       (array_agg(summary ->> 'confidence' order by finished_at desc))[1] as confidence,
                       (array_agg(baseline_key order by finished_at desc))[1] as baseline
                from public.analytics_runs
                where status in ('succeeded', 'completed_with_warnings')
                group by site
                order by site
                """
            ).fetchall()
        ]
    return {"items": rows, "total": len(rows)}


@router.get("/series")
def series(
    indicator: str = Query(min_length=2, max_length=64),
    site: Optional[str] = Query(default=None, max_length=64),
    start: Optional[str] = Query(default=None, pattern=PERIOD_PATTERN),
    end: Optional[str] = Query(default=None, pattern=PERIOD_PATTERN),
    limit: int = Query(default=600, ge=1, le=MAX_LIMIT),
) -> dict:
    """A stored indicator time series, newest first, with its provenance."""
    try:
        definition = registry.get(indicator).as_dict()
    except KeyError:
        raise HTTPException(status_code=404, detail="indicator not found") from None

    dsn = _dsn()
    conditions = ["r.indicator_id = %s"]
    params: List[object] = [indicator]
    if site:
        conditions.append("r.site = %s")
        params.append(site)
    if start:
        conditions.append("r.period_start >= %s")
        params.append(start)
    if end:
        conditions.append("r.period_start <= %s")
        params.append(end)
    where = " and ".join(conditions)
    with _connect(dsn) as conn:
        rows = [
            dict(row)
            for row in conn.execute(
                f"""
                {LATEST_RUNS}
                select r.site, r.period_label, r.period_start, r.period_end, r.value, r.unit,
                       r.quality_status::text as quality_status, r.completeness_pct, r.detail,
                       a.id as run_id, a.baseline_key, a.baseline_version, a.engine_version,
                       a.finished_at as computed_at
                from public.indicator_results r
                join latest l on l.id = r.run_id
                join public.analytics_runs a on a.id = r.run_id
                where {where}
                order by r.period_start desc nulls last, r.site
                limit %s
                """,
                (*params, limit),
            ).fetchall()
        ]
    return {
        "indicator": {key: definition[key] for key in (
            "id", "name", "unit", "status", "spatial_resolution", "temporal_resolution",
            "minimum_completeness_pct", "limitations", "reference",
        )},
        "items": rows,
        "total": len(rows),
        "limit": limit,
        "order": "newest first",
    }


@router.get("/summary")
def summary(site: Optional[str] = Query(default=None, max_length=64)) -> dict:
    """Latest value of every stored indicator for a site, with baseline identity."""
    dsn = _dsn()
    params: List[object] = []
    site_filter = ""
    if site:
        site_filter = "and r.site = %s"
        params.append(site)
    with _connect(dsn) as conn:
        rows = [
            dict(row)
            for row in conn.execute(
                f"""
                {LATEST_RUNS}
                select distinct on (r.site, r.indicator_id)
                       r.site, r.indicator_id, i.name, i.status, i.category,
                       r.period_label, r.period_start, r.value, r.unit,
                       r.quality_status::text as quality_status, r.completeness_pct, r.detail,
                       a.baseline_key, a.finished_at as computed_at
                from public.indicator_results r
                join latest l on l.id = r.run_id
                join public.climate_indicators i on i.id = r.indicator_id
                join public.analytics_runs a on a.id = r.run_id
                where r.value is not null {site_filter}
                order by r.site, r.indicator_id, r.period_start desc
                """,
                params,
            ).fetchall()
        ]
    return {"items": rows, "total": len(rows), "site": site}


@router.get("/anomalies")
def anomalies(
    variable: str = Query(default="rainfall", pattern="^(rainfall|temperature)$"),
    site: Optional[str] = Query(default=None, max_length=64),
    limit: int = Query(default=24, ge=1, le=200),
) -> dict:
    """Most recent anomalies, with the baseline mean and the suppression reasons."""
    indicator = "rainfall_anomaly" if variable == "rainfall" else "temperature_anomaly"
    dsn = _dsn()
    params: List[object] = [indicator]
    site_filter = ""
    if site:
        site_filter = "and r.site = %s"
        params.append(site)
    with _connect(dsn) as conn:
        rows = [
            dict(row)
            for row in conn.execute(
                f"""
                {LATEST_RUNS}
                select r.site, r.period_label, r.value, r.unit, r.detail,
                       a.baseline_key, a.baseline_version, r.computed_at
                from public.indicator_results r
                join latest l on l.id = r.run_id
                join public.analytics_runs a on a.id = r.run_id
                where r.indicator_id = %s and r.value is not null {site_filter}
                order by r.period_start desc, r.site
                limit %s
                """,
                (*params, limit),
            ).fetchall()
        ]
    return {"indicator": indicator, "items": rows, "total": len(rows), "limit": limit}


@router.get("/trends")
def trends(site: Optional[str] = Query(default=None, max_length=64)) -> dict:
    """Stored trend results, including the non-significant ones."""
    dsn = _dsn()
    params: List[object] = []
    site_filter = ""
    if site:
        site_filter = "and r.site = %s"
        params.append(site)
    with _connect(dsn) as conn:
        rows = [
            dict(row)
            for row in conn.execute(
                f"""
                {LATEST_RUNS}
                select r.site, r.indicator_id, r.period_label, r.value, r.unit, r.detail,
                       r.completeness_pct, a.baseline_key
                from public.indicator_results r
                join latest l on l.id = r.run_id
                join public.analytics_runs a on a.id = r.run_id
                where r.indicator_id in ('rainfall_trend', 'temperature_trend') {site_filter}
                order by r.indicator_id, r.site
                """,
                params,
            ).fetchall()
        ]
    return {
        "items": rows,
        "total": len(rows),
        "note": (
            "A null slope means the record was too short for a trend statement; the reason is "
            "stored with the run. Significance is not practical importance, and no trend is "
            "attributed to a cause."
        ),
    }


@router.get("/spi")
def spi(
    scale: int = Query(default=3, ge=1, le=24),
    site: Optional[str] = Query(default=None, max_length=64),
    limit: int = Query(default=24, ge=1, le=200),
) -> dict:
    indicator = f"spi_{scale}"
    try:
        registry.get(indicator)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"no SPI indicator registered for scale {scale}") from None
    dsn = _dsn()
    params: List[object] = [indicator]
    site_filter = ""
    if site:
        site_filter = "and r.site = %s"
        params.append(site)
    with _connect(dsn) as conn:
        rows = [
            dict(row)
            for row in conn.execute(
                f"""
                {LATEST_RUNS}
                select r.site, r.period_label, r.value as spi, r.detail ->> 'category' as category,
                       r.detail ->> 'total_mm' as accumulated_mm, a.baseline_key
                from public.indicator_results r
                join latest l on l.id = r.run_id
                join public.analytics_runs a on a.id = r.run_id
                where r.indicator_id = %s and r.value is not null {site_filter}
                order by r.period_start desc, r.site
                limit %s
                """,
                (*params, limit),
            ).fetchall()
        ]
    return {
        "scale": scale,
        "indicator": indicator,
        "status": registry.get(indicator).status,
        "items": rows,
        "total": len(rows),
        "limit": limit,
        "note": (
            "SPI here is a precipitation-only meteorological index computed from a coarse grid "
            "cell. It is experimental, is not an official product, and is not a drought "
            "declaration for any ward."
        ),
    }


@router.get("/completeness")
def completeness() -> dict:
    """Per-indicator coverage, including indicators with no results at all."""
    dsn = _dsn()
    with _connect(dsn) as conn:
        rows = [dict(row) for row in conn.execute("select * from public.indicator_coverage order by indicator_id").fetchall()]
    return {"items": rows, "total": len(rows)}


@router.get("/freshness")
def freshness() -> dict:
    """Last successful analytics run per site, and data freshness separately."""
    dsn = _dsn()
    with _connect(dsn) as conn:
        rows = [dict(row) for row in conn.execute("select * from public.analytics_freshness order by site").fetchall()]
    return {
        "items": rows,
        "total": len(rows),
        "note": (
            "last_successful_run is when the analysis was calculated; latest_period_end is how "
            "recent the underlying data is. They are different facts."
        ),
    }


@router.get("/runs/{run_id}")
def run_provenance(run_id: str) -> dict:
    """Provenance for one analytics run: inputs, baseline, engine and counts."""
    dsn = _dsn()
    with _connect(dsn) as conn:
        run = conn.execute(
            "select * from public.analytics_runs where id = %s", (run_id,)
        ).fetchone()
        if run is None:
            raise HTTPException(status_code=404, detail="analytics run not found")
        counts = conn.execute(
            """
            select count(*) as results,
                   count(*) filter (where value is null) as null_results,
                   count(distinct indicator_id) as indicators
            from public.indicator_results where run_id = %s
            """,
            (run_id,),
        ).fetchone()
    return {"run": dict(run), "results": dict(counts), "notes": [
        "config_hash covers the input product digest, baseline, engine version and registry, "
        "so identical inputs reuse the run instead of duplicating it.",
        "input_product_sha256 identifies the exact Stage 4 product analysed.",
    ]}
