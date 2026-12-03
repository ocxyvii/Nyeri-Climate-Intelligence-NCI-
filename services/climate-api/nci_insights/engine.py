"""Insight engine: load stored evidence, evaluate rules, persist results.

The engine never fetches a provider and never computes an indicator. It reads
what the analytics and live layers already stored, so an insight can always be
traced back to a row in `indicator_results` or `data_observations`.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import psycopg
from psycopg.rows import dict_row

from .models import InsightDraft
from .rules import UNAVAILABLE_RULES, Evidence, ForecastSummary, ResultRow, evaluate_rules

INPUT_INDICATORS = ("rainfall_anomaly", "spi_3", "temperature_anomaly")


def _connect(dsn: str) -> psycopg.Connection:
    return psycopg.connect(dsn, row_factory=dict_row)


def load_evidence(dsn: str, now: datetime) -> Evidence:
    with _connect(dsn) as conn:
        rows = conn.execute(
            """
            select distinct on (site, indicator_id)
                   site, indicator_id, period_label, period_start, period_end,
                   value, unit, completeness_pct, detail, computed_at
            from public.indicator_results
            where indicator_id = any(%s)
            order by site, indicator_id, period_end desc nulls last, computed_at desc
            """,
            (list(INPUT_INDICATORS),),
        ).fetchall()

        forecast = _load_forecast(conn, now)

    results: Dict[Tuple[str, str], ResultRow] = {}
    for row in rows:
        results[(row["site"], row["indicator_id"])] = ResultRow(
            indicator_id=row["indicator_id"],
            site=row["site"],
            period_label=row["period_label"],
            period_start=row["period_start"],
            period_end=row["period_end"],
            value=row["value"],
            unit=row["unit"],
            completeness_pct=float(row["completeness_pct"]) if row["completeness_pct"] is not None else None,
            detail=row["detail"] or {},
            computed_at=row["computed_at"],
        )
    return Evidence(results=results, forecast=forecast)


def _load_forecast(conn: psycopg.Connection, now: datetime) -> Optional[ForecastSummary]:
    run = conn.execute(
        """
        select r.id, r.run_label, r.generated_at, r.valid_to, p.slug as product_slug,
               d.name as provider_name
        from public.forecast_runs r
        join public.forecast_products p on p.id = r.product_id
        left join public.data_providers d on d.id = p.provider_id
        where p.slug = 'open-meteo-forecast'
          and r.status in ('automated', 'published', 'superseded')
        order by r.generated_at desc
        limit 1
        """
    ).fetchone()
    if run is None:
        return None

    rows = conn.execute(
        """
        select location_slug, variable, unit, observed_at, value
        from public.data_observations
        where product_slug = 'open-meteo-forecast'
          and variable in ('precipitation', 'temperature_2m')
          and observed_at >= %s
          and observed_at < %s
        order by observed_at
        """,
        (now, now + timedelta(hours=72)),
    ).fetchall()
    if not rows:
        return None

    rain: Dict[str, float] = {}
    temp: Dict[str, Optional[float]] = {}
    units: Dict[str, str] = {}
    for row in rows:
        units[row["variable"]] = row["unit"]
        if row["variable"] == "precipitation":
            rain[row["location_slug"]] = rain.get(row["location_slug"], 0.0) + float(row["value"])
        elif row["value"] is not None:
            current = temp.get(row["location_slug"])
            temp[row["location_slug"]] = float(row["value"]) if current is None else max(current, float(row["value"]))

    valid_to = run["valid_to"]
    if valid_to.tzinfo is None:
        valid_to = valid_to.replace(tzinfo=timezone.utc)
    return ForecastSummary(
        product=run["product_slug"],
        provider=run["provider_name"] or "Open-Meteo",
        run_label=run["run_label"],
        generated_at=run["generated_at"],
        valid_to=valid_to,
        precipitation_72h=rain,
        temperature_max_72h=temp,
        units=units,
    )


def persist(dsn: str, drafts: List[InsightDraft], skipped: List[Tuple[str, str]], started: datetime) -> Dict[str, Any]:
    with _connect(dsn) as conn:
        run_id = conn.execute(
            "insert into public.insight_runs (started_at, status) values (%s, 'running') returning id",
            (started,),
        ).fetchone()["id"]

        written = 0
        for draft in drafts:
            conn.execute(
                """
                insert into public.climate_insights
                  (insight_key, run_id, rule_id, category, hazard, title, summary, explanation,
                   geographic_scope, area_names, site, period_start, period_end, severity,
                   confidence, confidence_note, evidence, sources, methodology, method_ref,
                   status, generated_at, valid_until)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s::jsonb, %s, %s, %s, 'active', %s, %s)
                on conflict (insight_key) do update set
                  run_id = excluded.run_id,
                  title = excluded.title,
                  summary = excluded.summary,
                  explanation = excluded.explanation,
                  severity = excluded.severity,
                  confidence = excluded.confidence,
                  confidence_note = excluded.confidence_note,
                  evidence = excluded.evidence,
                  sources = excluded.sources,
                  methodology = excluded.methodology,
                  method_ref = excluded.method_ref,
                  status = 'active',
                  generated_at = excluded.generated_at,
                  valid_until = excluded.valid_until,
                  updated_at = now()
                """,
                (
                    draft.key,
                    run_id,
                    draft.rule_id,
                    draft.category,
                    draft.hazard,
                    draft.title,
                    draft.summary,
                    draft.explanation,
                    draft.geographic_scope,
                    draft.area_names,
                    draft.site,
                    draft.period_start,
                    draft.period_end,
                    draft.severity,
                    draft.confidence,
                    draft.confidence_note,
                    json.dumps(draft.evidence, default=str),
                    draft.sources,
                    draft.methodology,
                    draft.method_ref,
                    started,
                    draft.valid_until,
                ),
            )
            written += 1

        # Two expiry paths: an insight whose validity has passed, and an insight
        # this run did not regenerate (its condition no longer holds, or the
        # evidence changed). Leaving the second kind active would keep a
        # statement the current evidence does not support.
        expired = conn.execute(
            """
            update public.climate_insights
            set status = 'expired'
            where status = 'active'
              and (
                (valid_until is not null and valid_until < %s)
                or generated_at < %s
              )
            returning id
            """,
            (started, started),
        ).fetchall()

        conn.execute(
            """
            update public.insight_runs
            set finished_at = now(), status = 'succeeded', rules_evaluated = %s,
                insights_written = %s, rules_skipped = %s, notes = %s::jsonb
            where id = %s
            """,
            (
                len(drafts) + len(skipped),
                written,
                len(skipped),
                json.dumps({"skipped": [{"rule": r, "reason": reason} for r, reason in skipped]}),
                run_id,
            ),
        )

    return {
        "run_id": str(run_id),
        "insights_written": written,
        "expired": len(expired),
        "skipped": [{"rule": r, "reason": reason} for r, reason in skipped],
        "unavailable_rules": list(UNAVAILABLE_RULES),
    }


def generate(dsn: str, now: Optional[datetime] = None) -> Dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    started = datetime.now(timezone.utc)
    evidence = load_evidence(dsn, now)
    drafts, skipped = evaluate_rules(evidence, now)
    result = persist(dsn, drafts, skipped, started)
    result["evidence_rows"] = len(evidence.results)
    result["forecast_run"] = evidence.forecast.run_label if evidence.forecast else None
    result["checked_at"] = started.isoformat()
    return result
