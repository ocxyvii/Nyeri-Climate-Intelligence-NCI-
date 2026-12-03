"""Read-only processing API.

Bounded reads of the variable dictionary, run history, products and
availability. No endpoint starts a processing job, accepts a file or executes
caller-supplied SQL: processing runs from the command line, against the service
role, exactly like boundary loading does.

Every response that depends on a private table is served through RLS with the
caller's identity when the request carries one; `data_availability` and
`climate_variables` are public read models and contain no observation-level
data.
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query

from app.config import settings

from . import variables as registry

router = APIRouter(prefix="/processing", tags=["processing"])

MAX_LIMIT = 500


def _dsn() -> str:
    dsn = settings.database_url
    if not dsn:
        raise HTTPException(
            status_code=503,
            detail=(
                "No PostgreSQL connection is configured. Processing history and products "
                "cannot be read until NCI_DATABASE_URL (or DATABASE_URL) is set."
            ),
        )
    return dsn


def _connect(dsn: str):
    from nci_db import connection

    return connection(dsn)


@router.get("/variables")
def list_variables() -> dict:
    """The canonical variable dictionary, served from code."""
    return {"items": registry.dictionary(), "total": len(registry.CANONICAL_VARIABLES)}


@router.get("/mappings")
def list_mappings(dataset: str = Query(default="nasa-power-daily", max_length=63)) -> dict:
    items = registry.mappings_for(dataset)
    return {"dataset": dataset, "items": items, "total": len(items)}


@router.get("/availability")
def availability() -> dict:
    dsn = _dsn()
    with _connect(dsn) as conn:
        rows = [dict(row) for row in conn.execute(
            "select * from public.data_availability order by variable"
        ).fetchall()]
    return {"items": rows, "total": len(rows)}


@router.get("/runs")
def list_runs(limit: int = Query(default=25, ge=1, le=MAX_LIMIT)) -> dict:
    dsn = _dsn()
    with _connect(dsn) as conn:
        rows = [
            dict(row)
            for row in conn.execute(
                """
                select id, pipeline, status, code_version, config_hash,
                       started_at, finished_at, parameters, quality_summary
                from public.processing_runs
                order by started_at desc
                limit %s
                """,
                (limit,),
            ).fetchall()
        ]
    return {"items": rows, "total": len(rows), "limit": limit}


@router.get("/runs/{run_id}")
def run_detail(run_id: str) -> dict:
    dsn = _dsn()
    with _connect(dsn) as conn:
        run = conn.execute(
            "select * from public.processing_runs where id = %s", (run_id,)
        ).fetchone()
        if run is None:
            raise HTTPException(status_code=404, detail="processing run not found")
        steps = [
            dict(row)
            for row in conn.execute(
                "select sequence, name, status, detail, logged_at from public.processing_steps "
                "where run_id = %s order by sequence",
                (run_id,),
            ).fetchall()
        ]
        counts = conn.execute(
            """
            select count(*) as total,
                   count(*) filter (where quality_status = 'complete') as complete,
                   count(*) filter (where quality_status = 'incomplete') as incomplete,
                   count(*) filter (where quality_status = 'missing') as missing
            from public.climate_aggregates where processing_run_id = %s
            """,
            (run_id,),
        ).fetchone()
    return {"run": dict(run), "steps": steps, "products": dict(counts)}


@router.get("/products")
def list_products(
    variable: Optional[str] = Query(default=None, max_length=64),
    period: Optional[str] = Query(default=None, pattern="^(daily|dekadal|monthly|seasonal|annual)$"),
    start: Optional[str] = Query(default=None, pattern="^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
    end: Optional[str] = Query(default=None, pattern="^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
    limit: int = Query(default=100, ge=1, le=MAX_LIMIT),
) -> dict:
    """Period products, newest first, with their completeness and quality status."""
    dsn = _dsn()
    conditions: List[str] = []
    params: List[object] = []
    if variable:
        conditions.append("variable = %s")
        params.append(variable)
    if period:
        conditions.append("period = %s::public.aggregation_period")
        params.append(period)
    if start:
        conditions.append("period_start >= %s")
        params.append(start)
    if end:
        conditions.append("period_end <= %s")
        params.append(end)
    where = (" where " + " and ".join(conditions)) if conditions else ""
    sql = f"""
        select id, processing_run_id, dataset_version_id, admin_area_id, variable, unit,
               period::text as period, period_label, period_start, period_end,
               method::text as method, value, contributing_count, expected_count,
               completeness_pct, quality_status::text as quality_status,
               latitude, longitude, computed_at
        from public.climate_aggregates
        {where}
        order by period_start desc, variable
        limit %s
    """
    with _connect(dsn) as conn:
        rows = [dict(row) for row in conn.execute(sql, (*params, limit)).fetchall()]
    return {"items": rows, "total": len(rows), "limit": limit}


@router.get("/quality/{run_id}")
def run_quality(run_id: str) -> dict:
    """The stored quality summary for a run, plus the per-step log."""
    dsn = _dsn()
    with _connect(dsn) as conn:
        run = conn.execute(
            "select quality_summary, status, pipeline, config_hash, finished_at "
            "from public.processing_runs where id = %s",
            (run_id,),
        ).fetchone()
        if run is None:
            raise HTTPException(status_code=404, detail="processing run not found")
        steps = [
            dict(row)
            for row in conn.execute(
                "select sequence, name, status, detail from public.processing_steps "
                "where run_id = %s order by sequence",
                (run_id,),
            ).fetchall()
        ]
    return {"run_id": run_id, "summary": run["quality_summary"], "status": run["status"], "steps": steps}
