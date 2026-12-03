"""Read-only insight API.

Insights are stored, filtered and served. No endpoint evaluates a rule or
touches a provider: generation happens in `nci-insights generate`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import psycopg
from fastapi import APIRouter, HTTPException, Query
from psycopg.rows import dict_row

from nci_live.config import load_settings

from .rules import RULES, UNAVAILABLE_RULES

router = APIRouter(prefix="/insights", tags=["insights"])

SEVERITY_ORDER = {"severe": 0, "high": 1, "moderate": 2, "low": 3, "info": 4, "none": 5}


def _connection() -> psycopg.Connection:
    return psycopg.connect(load_settings().require_database(), row_factory=dict_row)


def _serialise(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        key: (value.isoformat() if isinstance(value, datetime) else value)
        for key, value in row.items()
    }


@router.get("/summary")
def summary() -> Dict[str, Any]:
    """Counts by category and severity, plus the latest run."""
    with _connection() as conn:
        categories = conn.execute(
            """
            select category, count(*) as total,
                   count(*) filter (where severity in ('high', 'severe')) as high_or_severe
            from public.climate_insights
            where status = 'active'
            group by category order by category
            """
        ).fetchall()
        severities = conn.execute(
            """
            select severity, count(*) as total
            from public.climate_insights
            where status = 'active' group by severity
            """
        ).fetchall()
        run = conn.execute(
            """
            select id, started_at, finished_at, status, rules_evaluated,
                   insights_written, rules_skipped, notes
            from public.insight_runs order by started_at desc limit 1
            """
        ).fetchone()
        latest = conn.execute(
            "select max(period_end) as latest_period from public.climate_insights where status = 'active'"
        ).fetchone()

    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "by_category": [dict(row) for row in categories],
        "by_severity": [
            dict(row) for row in sorted(severities, key=lambda item: SEVERITY_ORDER.get(item["severity"], 9))
        ],
        "latest_period": latest["latest_period"] if latest else None,
        "last_run": _serialise(run) if run else None,
    }


@router.get("/coverage")
def coverage() -> Dict[str, Any]:
    """What the engine evaluated, what it skipped and why."""
    with _connection() as conn:
        run = conn.execute(
            """
            select id, started_at, finished_at, status, rules_evaluated,
                   insights_written, rules_skipped, notes, error
            from public.insight_runs order by started_at desc limit 1
            """
        ).fetchone()
        counts = conn.execute(
            """
            select rule_id, count(*) as active
            from public.climate_insights where status = 'active'
            group by rule_id
            """
        ).fetchall()
    active = {row["rule_id"]: row["active"] for row in counts}
    return {
        "rules": [
            {
                "rule_id": rule.rule_id,
                "name": rule.name,
                "category": rule.category,
                "inputs": list(rule.inputs),
                "description": rule.description,
                "method_ref": rule.method_ref,
                "active_insights": active.get(rule.rule_id, 0),
            }
            for rule in RULES
        ],
        "unavailable_rules": list(UNAVAILABLE_RULES),
        "last_run": _serialise(run) if run else None,
    }


@router.get("")
def list_insights(
    category: Optional[str] = Query(default=None, max_length=32),
    severity: Optional[str] = Query(default=None, max_length=16),
    area: Optional[str] = Query(default=None, max_length=64),
    source: Optional[str] = Query(default=None, max_length=80),
    confidence: Optional[str] = Query(default=None, max_length=16),
    status: str = Query(default="active", pattern=r"^(active|expired|all)$"),
    since: Optional[str] = Query(default=None, max_length=10),
    limit: int = Query(default=50, ge=1, le=200),
) -> Dict[str, Any]:
    """The insight feed. Filters are applied in SQL, not in the browser."""
    clauses: List[str] = []
    values: List[Any] = []
    if status != "all":
        clauses.append("status = %s")
        values.append(status)
    if category:
        clauses.append("category = %s")
        values.append(category)
    if severity:
        clauses.append("severity = %s")
        values.append(severity)
    if confidence:
        clauses.append("confidence = %s")
        values.append(confidence)
    if area:
        clauses.append("(site = %s or %s = any(area_names))")
        values.extend([area, area])
    if source:
        clauses.append("exists (select 1 from unnest(sources) s where s ilike %s)")
        values.append(f"%{source}%")
    if since:
        try:
            since_date = datetime.strptime(since, "%Y-%m-%d").date()
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="since must be YYYY-MM-DD") from exc
        clauses.append("(period_end is null or period_end >= %s)")
        values.append(since_date)

    where = " and ".join(clauses) if clauses else "true"
    values.append(limit)
    with _connection() as conn:
        rows = conn.execute(
            f"""
            select id, insight_key, rule_id, category, hazard, title, summary, explanation,
                   geographic_scope, area_names, site, period_start, period_end, severity,
                   confidence, confidence_note, evidence, sources, methodology, method_ref,
                   status, generated_at, valid_until
            from public.climate_insights
            where {where}
            order by
              case severity
                when 'severe' then 1 when 'high' then 2 when 'moderate' then 3
                when 'low' then 4 when 'info' then 5 else 6 end,
              period_end desc nulls last, generated_at desc
            limit %s
            """,
            tuple(values),
        ).fetchall()

    items = [_serialise(row) for row in rows]
    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "count": len(items),
        "filters": {
            "category": category,
            "severity": severity,
            "area": area,
            "source": source,
            "confidence": confidence,
            "status": status,
            "since": since,
        },
        "items": items,
    }


@router.get("/{insight_id}")
def insight_detail(insight_id: str) -> Dict[str, Any]:
    with _connection() as conn:
        row = conn.execute(
            "select * from public.climate_insights where id::text = %s",
            (insight_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="No insight with that id.")
    return _serialise(row)
