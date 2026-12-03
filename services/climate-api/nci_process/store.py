"""PostgreSQL/PostGIS persistence for processing runs and products.

The worker writes with the service role. Nothing here is reachable from the
public API: reads go through bounded queries in `nci_process/api.py`.

Idempotency: a run is keyed by (pipeline, config_hash). Re-running the same
inputs and configuration updates that run and replaces its products instead of
accumulating duplicates.
"""

from __future__ import annotations

from datetime import date
from typing import Dict, Iterable, List, Optional

import psycopg
from psycopg.rows import dict_row

from . import variables as variable_registry

METHOD_MAP = {"sum": "sum", "mean": "mean", "min": "minimum", "max": "maximum", "count": "count"}
PERIOD_MAP = {"daily": "daily", "dekad": "dekadal", "month": "monthly",
              "season": "seasonal", "year": "annual"}


class ProcessingStoreError(RuntimeError):
    pass


class ProcessingStore:
    def __init__(self, dsn: str) -> None:
        if not dsn:
            raise ProcessingStoreError(
                "a PostgreSQL/PostGIS connection string is required to persist processing results"
            )
        self.dsn = dsn

    def _connect(self):
        from nci_db import connection

        return connection(self.dsn)

    # -- dictionary ---------------------------------------------------------
    def upsert_variables(self) -> int:
        rows = []
        for item in variable_registry.dictionary():
            rows.append(
                (
                    item["name"], item["label"], item["definition"], item["canonical_unit"],
                    item["kind"], item["aggregation"],
                    item["valid_range"][0], item["valid_range"][1],
                    item["suspect_range"][0], item["suspect_range"][1],
                    item["documentation"], item["notes"],
                )
            )
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    insert into public.climate_variables
                      (name, label, definition, canonical_unit, variable_kind, aggregation,
                       valid_min, valid_max, suspect_min, suspect_max, documentation, notes)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    on conflict (name) do update set
                      label = excluded.label,
                      definition = excluded.definition,
                      canonical_unit = excluded.canonical_unit,
                      variable_kind = excluded.variable_kind,
                      aggregation = excluded.aggregation,
                      valid_min = excluded.valid_min,
                      valid_max = excluded.valid_max,
                      suspect_min = excluded.suspect_min,
                      suspect_max = excluded.suspect_max,
                      documentation = excluded.documentation,
                      notes = excluded.notes,
                      updated_at = now()
                    """,
                    rows,
                )
        return len(rows)

    # -- runs ---------------------------------------------------------------
    def upsert_run(self, manifest: dict) -> str:
        """Insert or update the run identified by (pipeline, config_hash)."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    insert into public.processing_runs
                      (pipeline, status, code_version, config_hash, parameters,
                       quality_summary, started_at, finished_at)
                    values (%s, %s::public.processing_run_status, %s, %s, %s::jsonb, %s::jsonb, %s, %s)
                    on conflict (pipeline, config_hash) do update set
                      status = excluded.status,
                      quality_summary = excluded.quality_summary,
                      finished_at = excluded.finished_at
                    returning id
                    """,
                    (
                        manifest["pipeline"],
                        _run_status(manifest["status"]),
                        manifest["code_version"],
                        manifest["config_hash"],
                        _json(manifest.get("parameters", {})),
                        _json(manifest.get("quality_summary", {})),
                        manifest["started_at"],
                        manifest.get("finished_at"),
                    ),
                )
                return str(cur.fetchone()["id"])

    def replace_steps(self, run_id: str, steps: Iterable[dict]) -> int:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("delete from public.processing_steps where run_id = %s", (run_id,))
                rows = [
                    (run_id, index, step["name"], _step_status(step.get("status")),
                     _json(step.get("detail", {})), step.get("at"))
                    for index, step in enumerate(steps)
                ]
                if rows:
                    cur.executemany(
                        """
                        insert into public.processing_steps
                          (run_id, sequence, name, status, detail, logged_at)
                        values (%s, %s, %s, %s, %s::jsonb, coalesce(%s::timestamptz, now()))
                        """,
                        rows,
                    )
        return len(rows)

    # -- products -----------------------------------------------------------
    def replace_products(self, run_id: str, payload: dict) -> int:
        """Write every period product for a run, replacing earlier rows."""
        location = payload.get("location") or {}
        latitude = location.get("latitude")
        longitude = location.get("longitude")
        rows = []
        for row in payload.get("aggregates", []):
            method = METHOD_MAP.get(row["method"])
            period = PERIOD_MAP.get(row["frequency"])
            if method is None or period is None:
                raise ProcessingStoreError(f"unmapped aggregation {row['method']}/{row['frequency']}")
            rows.append(
                (
                    run_id,
                    row["variable"],
                    row["unit"],
                    period,
                    row["label"],
                    row["start"],
                    row["end"],
                    method,
                    row["value"],
                    row.get("contributing"),
                    row["contributing"],
                    row["expected"],
                    row["completeness_pct"],
                    row.get("quality_status", "complete"),
                    latitude,
                    longitude,
                    f"{payload['product']} via nci-process; method {row['method']} over "
                    f"{row['contributing']}/{row['expected']} expected observations",
                )
            )

        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("delete from public.climate_aggregates where processing_run_id = %s", (run_id,))
                if rows:
                    cur.executemany(
                        """
                        insert into public.climate_aggregates
                          (processing_run_id, variable, unit, period, period_label,
                           period_start, period_end, method, value, sample_count,
                           contributing_count, expected_count, completeness_pct,
                           quality_status, latitude, longitude, method_notes)
                        values (%s, %s, %s, %s::public.aggregation_period, %s, %s, %s,
                                %s::public.aggregation_method, %s, %s, %s, %s, %s,
                                %s::public.product_quality_status, %s, %s, %s)
                        """,
                        rows,
                    )
        return len(rows)

    # -- lineage ------------------------------------------------------------
    def record_dependency(
        self,
        upstream_version_id: str,
        downstream_version_id: str,
        *,
        run_id: Optional[str] = None,
        relationship: str = "derived_from",
        notes: Optional[str] = None,
    ) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    insert into public.dataset_dependencies
                      (upstream_dataset_version_id, downstream_dataset_version_id,
                       relationship, processing_run_id, notes)
                    values (%s, %s, %s, %s, %s)
                    on conflict (upstream_dataset_version_id, downstream_dataset_version_id, relationship)
                    do update set processing_run_id = excluded.processing_run_id,
                                  notes = excluded.notes
                    """,
                    (upstream_version_id, downstream_version_id, relationship, run_id, notes),
                )

    # -- reads --------------------------------------------------------------
    def availability(self) -> List[dict]:
        with self._connect() as conn:
            return [
                dict(row)
                for row in conn.execute(
                    "select * from public.data_availability order by variable"
                ).fetchall()
            ]

    def run_summary(self, run_id: str) -> Optional[dict]:
        with self._connect() as conn:
            row = conn.execute(
                """
                select r.*, count(a.id) as product_count
                from public.processing_runs r
                left join public.climate_aggregates a on a.processing_run_id = r.id
                where r.id = %s
                group by r.id
                """,
                (run_id,),
            ).fetchone()
            return dict(row) if row else None


def _json(payload) -> str:
    import json

    return json.dumps(payload, sort_keys=True, default=str)


def _run_status(status: str) -> str:
    allowed = {"running", "succeeded", "completed_with_warnings", "failed", "cancelled"}
    if status in allowed:
        return status
    if status == "succeeded":
        return "succeeded"
    return "failed"


def _step_status(status: str) -> str:
    return {"ok": "ok", "warning": "warning", "error": "error", "skipped": "skipped"}.get(status, "ok")


def today_or_none(value) -> Optional[date]:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def as_dependencies(manifest: Dict[str, object]) -> Dict[str, object]:
    """Describe a run's inputs as dependency candidates for the registry."""
    return {
        "pipeline": manifest.get("pipeline"),
        "inputs": [
            {"role": item["role"], "dataset": item.get("dataset"), "sha256": item["sha256"]}
            for item in manifest.get("inputs", [])
        ],
    }
