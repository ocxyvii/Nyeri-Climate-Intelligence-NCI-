"""Database access for verification runs and reports.

Writes use the server-side PostgreSQL connection. The API never exposes a DSN
or a table name to the browser.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import date, datetime
from typing import Any, Dict, Iterable, List, Optional

import psycopg
from psycopg.rows import dict_row

from .types import Finding


class Store:
    def __init__(self, dsn: str) -> None:
        if not dsn:
            raise RuntimeError("verification requires a PostgreSQL connection")
        self.dsn = dsn

    @contextmanager
    def connection(self):
        with psycopg.connect(self.dsn, row_factory=dict_row) as conn:
            yield conn

    # -- runs ---------------------------------------------------------------

    def start_run(self, kind: str, engine_version: str) -> str:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.verification_runs (run_kind, engine_version)
                values (%s, %s) returning id
                """,
                (kind, engine_version),
            ).fetchone()
        return str(row["id"])

    def finish_run(
        self,
        run_id: str,
        *,
        status: str,
        summary: Dict[str, Any],
        error: Optional[str] = None,
    ) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                update public.verification_runs
                set status = %s, finished_at = now(), summary = %s::jsonb, error = %s
                where id = %s
                """,
                (status, json.dumps(summary, default=str), (error or "")[:4000] or None, run_id),
            )

    def add_findings(self, run_id: str, findings: Iterable[Finding]) -> int:
        rows = [
            (
                run_id,
                item.domain,
                item.check_name,
                item.status,
                item.severity,
                item.entity_type,
                item.entity_id,
                item.message[:4000],
                json.dumps(item.details, default=str),
            )
            for item in findings
        ]
        if not rows:
            return 0
        with self.connection() as conn:
            with conn.cursor() as cursor:
                cursor.executemany(
                    """
                    insert into public.verification_findings
                      (run_id, domain, check_name, status, severity, entity_type,
                       entity_id, message, details)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    """,
                    rows,
                )
        return len(rows)

    # -- reports ------------------------------------------------------------

    def add_cross_validation(
        self,
        run_id: str,
        *,
        variable: str,
        source_a: str,
        source_b: str,
        overlap_start: Optional[date],
        overlap_end: Optional[date],
        pairs: int,
        status: str,
        statistics: Dict[str, Any],
        explanation: str,
    ) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                insert into public.cross_validation_reports
                  (run_id, variable, source_a, source_b, overlap_start, overlap_end,
                   pairs, status, statistics, explanation)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                """,
                (
                    run_id, variable, source_a, source_b, overlap_start, overlap_end,
                    pairs, status, json.dumps(statistics, default=str), explanation,
                ),
            )

    def add_coverage(self, run_id: str, *, summary: Dict[str, Any], cells: List[Dict[str, Any]]) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                insert into public.coverage_reports (run_id, scope, summary, cells)
                values (%s, 'nyeri-county', %s::jsonb, %s::jsonb)
                """,
                (run_id, json.dumps(summary, default=str), json.dumps(cells, default=str)),
            )

    def add_analytical(
        self,
        run_id: str,
        *,
        test_key: str,
        description: str,
        reference: str,
        status: str,
        expected: Dict[str, Any],
        observed: Dict[str, Any],
        details: Dict[str, Any],
        engine_version: str,
    ) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                insert into public.analytical_validation_results
                  (run_id, test_key, description, reference, status, expected,
                   observed, details, engine_version)
                values (%s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s)
                """,
                (
                    run_id, test_key, description, reference, status,
                    json.dumps(expected, default=str), json.dumps(observed, default=str),
                    json.dumps(details, default=str), engine_version,
                ),
            )

    def add_model_report(
        self,
        run_id: str,
        *,
        model_version_id: Optional[str],
        model_key: Optional[str],
        version: Optional[str],
        status: str,
        review_required: bool,
        checks: List[Dict[str, Any]],
        metrics: Dict[str, Any],
    ) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                insert into public.model_monitoring_reports
                  (run_id, model_version_id, model_key, version, status,
                   review_required, checks, metrics)
                values (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb)
                """,
                (
                    run_id, model_version_id, model_key, version, status,
                    review_required, json.dumps(checks, default=str),
                    json.dumps(metrics, default=str),
                ),
            )

    # -- notifications ------------------------------------------------------

    def notify(
        self,
        *,
        severity: str,
        domain: str,
        title: str,
        body: str,
        entity_type: Optional[str],
        entity_id: Optional[str],
        dedupe_key: str,
    ) -> bool:
        """Create at most one unacknowledged notice per dedupe key per 24 hours."""
        with self.connection() as conn:
            existing = conn.execute(
                """
                select 1 from public.monitoring_notifications
                where dedupe_key = %s
                  and acknowledged_at is null
                  and created_at > now() - interval '24 hours'
                limit 1
                """,
                (dedupe_key,),
            ).fetchone()
            if existing:
                return False
            conn.execute(
                """
                insert into public.monitoring_notifications
                  (severity, domain, title, body, entity_type, entity_id, dedupe_key)
                values (%s, %s, %s, %s, %s, %s, %s)
                """,
                (severity, domain, title[:300], body[:4000], entity_type, entity_id, dedupe_key),
            )
        return True

    # -- improvement register ----------------------------------------------

    def propose_improvement(
        self,
        *,
        title: str,
        description: str,
        source: str,
        priority: str,
        evidence: Dict[str, Any],
        created_by: str,
    ) -> Optional[str]:
        with self.connection() as conn:
            existing = conn.execute(
                """
                select id from public.improvement_actions
                where title = %s and status in ('proposed', 'accepted', 'in_progress')
                limit 1
                """,
                (title,),
            ).fetchone()
            if existing:
                return None
            row = conn.execute(
                """
                insert into public.improvement_actions
                  (title, description, source, priority, evidence, created_by)
                values (%s, %s, %s, %s, %s::jsonb, %s)
                returning id
                """,
                (
                    title[:200], description[:4000], source, priority,
                    json.dumps(evidence, default=str), created_by,
                ),
            ).fetchone()
        return str(row["id"])

    # -- reads --------------------------------------------------------------

    def latest_run(self) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute(
                """
                select * from public.verification_runs
                order by started_at desc limit 1
                """
            ).fetchone()
        return dict(row) if row else None

    def findings(self, run_id: str) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                select domain, check_name, status, severity, entity_type, entity_id,
                       message, details, created_at
                from public.verification_findings
                where run_id = %s
                order by
                  case severity when 'critical' then 0 when 'high' then 1
                    when 'medium' then 2 when 'low' then 3 else 4 end,
                  domain, check_name
                """,
                (run_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def reports(self, run_id: str) -> Dict[str, Any]:
        with self.connection() as conn:
            cross = conn.execute(
                "select * from public.cross_validation_reports where run_id = %s order by variable",
                (run_id,),
            ).fetchall()
            coverage = conn.execute(
                "select * from public.coverage_reports where run_id = %s order by generated_at desc limit 1",
                (run_id,),
            ).fetchone()
            models = conn.execute(
                "select * from public.model_monitoring_reports where run_id = %s order by model_key",
                (run_id,),
            ).fetchall()
            analytical = conn.execute(
                "select * from public.analytical_validation_results where run_id = %s order by test_key",
                (run_id,),
            ).fetchall()
        return {
            "cross_validation": [dict(row) for row in cross],
            "coverage": dict(coverage) if coverage else None,
            "models": [dict(row) for row in models],
            "analytical": [dict(row) for row in analytical],
        }

    def notifications(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                select * from public.monitoring_notifications
                order by acknowledged_at nulls first, created_at desc
                limit %s
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def improvements(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                select * from public.improvement_actions
                order by
                  case status when 'in_progress' then 0 when 'accepted' then 1
                    when 'proposed' then 2 else 3 end,
                  case priority when 'critical' then 0 when 'high' then 1
                    when 'medium' then 2 else 3 end,
                  created_at desc
                limit %s
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]
