"""Persistence for analytics runs and indicator results.

The writer uses the service role from the command line; the public API only
reads. Idempotency is by `(pipeline, config_hash)`: re-running the same product
with the same baseline and engine version reuses the run and replaces its rows,
so a monitoring loop cannot accumulate duplicate history.
"""

from __future__ import annotations

import hashlib
import json
from typing import Dict, Iterable, List, Optional

import psycopg
from psycopg.rows import dict_row

from . import baselines as baseline_registry
from . import registry

PIPELINE = "climate-analytics"


class AnalyticsStoreError(RuntimeError):
    pass


def config_hash(*, product_sha256: str, baseline_key: str, engine_version: str, scales: Iterable[int]) -> str:
    payload = {
        "product": product_sha256,
        "baseline": baseline_key,
        "engine": engine_version,
        "scales": sorted(int(scale) for scale in scales),
        "registry": registry.summary(),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


class AnalyticsStore:
    def __init__(self, dsn: str) -> None:
        if not dsn:
            raise AnalyticsStoreError(
                "a PostgreSQL connection string is required to persist analytics results"
            )
        self.dsn = dsn

    def _connect(self):
        from nci_db import connection

        return connection(self.dsn)

    # -- registry -----------------------------------------------------------
    def sync_registry(self) -> int:
        rows = [
            (
                item["id"], item["name"], item["category"], item["description"],
                item["definition"], item["formula"], item["unit"],
                item["spatial_resolution"], item["temporal_resolution"],
                item["baseline_required"], item["minimum_completeness_pct"],
                item["reference"], item["limitations"], item["version"], item["status"],
            )
            for item in registry.all_indicators()
        ]
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    insert into public.climate_indicators
                      (id, name, category, description, definition, formula, unit,
                       spatial_resolution, temporal_resolution, baseline_required,
                       minimum_completeness_pct, reference, limitations, version, status)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    on conflict (id) do update set
                      name = excluded.name,
                      category = excluded.category,
                      description = excluded.description,
                      definition = excluded.definition,
                      formula = excluded.formula,
                      unit = excluded.unit,
                      spatial_resolution = excluded.spatial_resolution,
                      temporal_resolution = excluded.temporal_resolution,
                      baseline_required = excluded.baseline_required,
                      minimum_completeness_pct = excluded.minimum_completeness_pct,
                      reference = excluded.reference,
                      limitations = excluded.limitations,
                      version = excluded.version,
                      status = excluded.status,
                      updated_at = now()
                    """,
                    rows,
                )
        return len(rows)

    def sync_baselines(self) -> int:
        rows = [
            (
                item.key, item.version, item.label, item.start_year, item.end_year,
                item.method, item.minimum_completeness_pct, item.note,
            )
            for item in baseline_registry.BASELINES.values()
        ]
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    insert into public.climate_baselines
                      (baseline_key, version, label, start_year, end_year, method,
                       minimum_completeness_pct, note)
                    values (%s, %s, %s, %s, %s, %s, %s, %s)
                    on conflict (baseline_key, version) do update set
                      label = excluded.label,
                      start_year = excluded.start_year,
                      end_year = excluded.end_year,
                      method = excluded.method,
                      minimum_completeness_pct = excluded.minimum_completeness_pct,
                      note = excluded.note
                    """,
                    rows,
                )
        return len(rows)

    # -- runs ---------------------------------------------------------------
    def save_analysis(self, analysis: dict, *, scales: Iterable[int]) -> Dict[str, object]:
        baseline = analysis["baseline"]
        digest = config_hash(
            product_sha256=analysis["source_product"]["sha256"],
            baseline_key=baseline["key"],
            engine_version=analysis["version"],
            scales=scales,
        )
        summary = {
            "site": analysis["site"],
            "indicators": len(analysis["indicators"]),
            "rows": len(analysis["rows"]),
            "first_period_start": (
                min(row["period_start"] for row in analysis["rows"] if row["period_start"])
                if any(row["period_start"] for row in analysis["rows"]) else None
            ),
            "latest_period_end": (
                max(row["period_end"] for row in analysis["rows"] if row["period_end"])
                if any(row["period_end"] for row in analysis["rows"]) else None
            ),
            "confidence": analysis["confidence"]["level"],
        }
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    insert into public.analytics_runs
                      (pipeline, engine_version, status, site, baseline_key, baseline_version,
                       input_product_sha256, config_hash, parameters, summary, confidence,
                       started_at, finished_at)
                    values (%s, %s, 'running', %s, %s, %s, %s, %s, %s, %s, %s, now(), null)
                    on conflict (pipeline, config_hash) do update set
                      status = 'running',
                      started_at = now(),
                      finished_at = null,
                      parameters = excluded.parameters,
                      summary = excluded.summary,
                      confidence = excluded.confidence
                    returning id
                    """,
                    (
                        PIPELINE, analysis["version"], analysis["site"],
                        baseline["key"], baseline["version"],
                        analysis["source_product"]["sha256"], digest,
                        json.dumps({"baseline": baseline["key"], "scales": sorted(scales),
                                    "engine": analysis["version"]}),
                        json.dumps(summary), json.dumps(analysis["confidence"]),
                    ),
                )
                run_id = cur.fetchone()["id"]
                cur.execute("delete from public.indicator_results where run_id = %s", (run_id,))
                cur.executemany(
                    """
                    insert into public.indicator_results
                      (run_id, indicator_id, site, period_label, period_start, period_end,
                       value, unit, quality_status, completeness_pct, detail)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    on conflict (run_id, indicator_id, period_label) do nothing
                    """,
                    [
                        (
                            run_id, row["indicator"], analysis["site"], row["period_label"],
                            row["period_start"], row["period_end"], row["value"], row["unit"],
                            row["quality_status"], row["completeness_pct"],
                            json.dumps(row["detail"]),
                        )
                        for row in analysis["rows"]
                    ],
                )
                cur.execute(
                    "update public.analytics_runs set status = 'succeeded', finished_at = now() "
                    "where id = %s",
                    (run_id,),
                )
        return {"run_id": str(run_id), "config_hash": digest, "rows": len(analysis["rows"]),
                "summary": summary}

    def latest_run_for_site(self, site: str) -> Optional[dict]:
        with self._connect() as conn:
            row = conn.execute(
                """
                select id, site, status, baseline_key, engine_version, input_product_sha256,
                       started_at, finished_at, summary
                from public.analytics_runs
                where site = %s and status in ('succeeded', 'completed_with_warnings')
                order by finished_at desc nulls last
                limit 1
                """,
                (site,),
            ).fetchone()
        return dict(row) if row else None

    def freshness(self) -> List[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "select * from public.analytics_freshness order by site"
            ).fetchall()
        return [dict(row) for row in rows]

    def coverage(self) -> List[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "select * from public.indicator_coverage order by indicator_id"
            ).fetchall()
        return [dict(row) for row in rows]
