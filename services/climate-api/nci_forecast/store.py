"""PostgreSQL access for forecasting, detection, alerts and notifications."""

from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence

import psycopg
from psycopg.rows import dict_row

from .specs import ModelSpec


class Store:
    def __init__(self, dsn: str) -> None:
        if not dsn:
            raise RuntimeError("Store requires a PostgreSQL connection string")
        self.dsn = dsn

    @contextmanager
    def connection(self) -> Iterator[psycopg.Connection]:
        with psycopg.connect(self.dsn, row_factory=dict_row) as conn:
            yield conn

    # -- model catalogue -----------------------------------------------------

    def ensure_provider(self, spec: ModelSpec) -> str:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.data_providers (slug, name, organisation_type, website_url, access_notes)
                values (%s, %s, 'government_or_research', %s, %s)
                on conflict (slug) do update set name = excluded.name
                returning id
                """,
                (spec.provider_slug, spec.provider_name, spec.provider_website, spec.licence),
            ).fetchone()
        return str(row["id"])

    def ensure_product(self, spec: ModelSpec, provider_id: str) -> str:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.forecast_products
                  (slug, name, provider_id, model_name, description, temporal_resolution,
                   spatial_resolution, is_experimental)
                values (%s, %s, %s, %s, %s, %s, %s, true)
                on conflict (slug) do update set
                  name = excluded.name,
                  provider_id = excluded.provider_id,
                  model_name = excluded.model_name,
                  description = excluded.description,
                  temporal_resolution = excluded.temporal_resolution,
                  spatial_resolution = excluded.spatial_resolution
                returning id
                """,
                (
                    spec.product_slug,
                    spec.product_name,
                    provider_id,
                    spec.model_name,
                    spec.notes or spec.attribution,
                    spec.temporal,
                    spec.resolution,
                ),
            ).fetchone()
        return str(row["id"])

    def save_run(
        self,
        product_id: str,
        *,
        run_label: str,
        generated_at: datetime,
        valid_from: datetime,
        valid_to: datetime,
        horizon_hours: int,
        model_key: str,
        model_version: str,
        run_issue_at: Optional[datetime],
        retrieval_at: datetime,
        metadata: Dict[str, Any],
    ) -> tuple[str, bool]:
        """Insert one run. An existing (product, run_label) is updated, never duplicated.

        Runs are keyed by the retrieval window, so every hourly cycle is retained
        as its own row: a later run never overwrites an earlier one.
        """

        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.forecast_runs
                  (product_id, run_label, generated_at, valid_from, valid_to, horizon_hours,
                   status, model_key, model_version, run_issue_at, retrieval_at, metadata)
                values (%s, %s, %s, %s, %s, %s, 'automated', %s, %s, %s, %s, %s::jsonb)
                on conflict (product_id, run_label) do update set
                  generated_at = excluded.generated_at,
                  valid_from = excluded.valid_from,
                  valid_to = excluded.valid_to,
                  horizon_hours = excluded.horizon_hours,
                  model_version = excluded.model_version,
                  run_issue_at = excluded.run_issue_at,
                  retrieval_at = excluded.retrieval_at,
                  metadata = excluded.metadata
                returning id, (xmax = 0) as inserted
                """,
                (
                    product_id,
                    run_label,
                    generated_at,
                    valid_from,
                    valid_to,
                    horizon_hours,
                    model_key,
                    model_version,
                    run_issue_at,
                    retrieval_at,
                    json.dumps(metadata, default=str),
                ),
            ).fetchone()
        return str(row["id"]), bool(row["inserted"])

    def replace_values(self, run_id: str, rows: Sequence[Dict[str, Any]]) -> int:
        payload = [
            (
                run_id,
                row.get("admin_area_id"),
                row["variable"],
                row["unit"],
                row["valid_at"],
                float(row["value"]),
                row.get("probability"),
                row.get("lead_hours"),
            )
            for row in rows
        ]
        with self.connection() as conn:
            conn.execute("delete from public.forecast_values where run_id = %s", (run_id,))
            if not payload:
                return 0
            with conn.cursor() as cursor:
                cursor.executemany(
                    """
                    insert into public.forecast_values
                      (run_id, admin_area_id, variable, unit, valid_at, value, probability, lead_hours)
                    values (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    payload,
                )
        return len(payload)

    # -- reads used by comparison, horizons and detection --------------------

    def latest_runs(self) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                select distinct on (p.slug)
                       p.slug as product_slug, p.name as product_name, p.model_name,
                       r.id as run_id, r.run_label, r.generated_at, r.valid_from, r.valid_to,
                       r.horizon_hours, r.model_key, r.model_version, r.run_issue_at,
                       r.retrieval_at, r.status, r.metadata
                from public.forecast_runs r
                join public.forecast_products p on p.id = r.product_id
                where p.slug like 'open-meteo%%'
                  and r.status in ('automated', 'published', 'superseded')
                order by p.slug, r.generated_at desc
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def values(self, run_id: str, variables: Sequence[str]) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                select v.admin_area_id, a.name as area_name, v.variable, v.unit,
                       v.valid_at, v.value, v.probability, v.lead_hours
                from public.forecast_values v
                left join public.admin_areas a on a.id = v.admin_area_id
                where v.run_id = %s and v.variable = any(%s)
                order by v.valid_at
                """,
                (run_id, list(variables)),
            ).fetchall()
        return [dict(row) for row in rows]

    def observations(self, product_slug: str, variables: Sequence[str]) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                select location_slug, variable, unit, observed_at, value
                from public.data_observations
                where product_slug = %s and variable = any(%s)
                order by observed_at
                """,
                (product_slug, list(variables)),
            ).fetchall()
        return [dict(row) for row in rows]

    # -- evaluation ledger ---------------------------------------------------

    def start_evaluation(self) -> str:
        with self.connection() as conn:
            row = conn.execute(
                "insert into public.warning_evaluations default values returning id"
            ).fetchone()
        return str(row["id"])

    def finish_evaluation(self, evaluation_id: str, **fields: Any) -> None:
        allowed = {
            "status", "rules_evaluated", "candidates", "alerts_created",
            "alerts_reaffirmed", "signals_suppressed", "details", "error",
        }
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(f"unknown evaluation fields: {sorted(unknown)}")
        assignments = ["finished_at = now()"]
        values: List[Any] = []
        for column, value in fields.items():
            if column == "details":
                assignments.append(f"{column} = %s::jsonb")
                values.append(json.dumps(value or {}, default=str))
            else:
                assignments.append(f"{column} = %s")
                values.append(value)
        with self.connection() as conn:
            conn.execute(
                f"update public.warning_evaluations set {', '.join(assignments)} where id = %s",
                (*values, evaluation_id),
            )

    def record_signal(self, evaluation_id: str, signal: Dict[str, Any]) -> str:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.hazard_signals
                  (evaluation_id, rule_id, hazard_id, location_slug, area_scope, severity,
                   confidence, evidence, valid_from, valid_to, alert_id, outcome, reason)
                values (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s)
                returning id
                """,
                (
                    evaluation_id,
                    signal["rule_id"],
                    signal["hazard_id"],
                    signal.get("location_slug"),
                    signal["area_scope"],
                    signal["severity"],
                    signal["confidence"],
                    json.dumps(signal.get("evidence") or {}, default=str),
                    signal["valid_from"],
                    signal["valid_to"],
                    signal.get("alert_id"),
                    signal["outcome"],
                    signal.get("reason"),
                ),
            ).fetchone()
        return str(row["id"])

    # -- alerts --------------------------------------------------------------

    def active_alert(self, alert_key: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute(
                """
                select * from public.alerts
                where alert_key = %s and status not in ('expired', 'cancelled', 'rejected')
                order by revision desc limit 1
                """,
                (alert_key,),
            ).fetchone()
        return dict(row) if row else None

    def latest_alert(self, alert_key: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute(
                "select * from public.alerts where alert_key = %s order by revision desc limit 1",
                (alert_key,),
            ).fetchone()
        return dict(row) if row else None

    def create_alert(self, candidate: Dict[str, Any], *, supersedes_id: Optional[str] = None) -> str:
        with self.connection() as conn:
            revision_row = conn.execute(
                "select coalesce(max(revision), 0) + 1 as revision from public.alerts where alert_key = %s",
                (candidate["alert_key"],),
            ).fetchone()
            revision = int(revision_row["revision"])
            row = conn.execute(
                """
                insert into public.alerts
                  (alert_key, revision, hazard_id, area_scope, admin_area_id, severity, status,
                   title, summary, evidence_class, evidence, triggering_indicator, trigger_threshold,
                   confidence_note, recommended_action, issuing_authority, requires_review, created_by,
                   valid_from, valid_to, supersedes_id)
                values (%s, %s, %s, %s, %s, %s, 'draft', %s, %s, %s, %s::jsonb, %s, %s,
                        %s, %s, %s, true, %s, %s, %s, %s)
                returning id
                """,
                (
                    candidate["alert_key"],
                    revision,
                    candidate["hazard_id"],
                    candidate["area_scope"],
                    candidate.get("admin_area_id"),
                    candidate["severity"],
                    candidate["title"],
                    candidate["summary"],
                    candidate["evidence_class"],
                    json.dumps(candidate.get("evidence") or {}, default=str),
                    candidate["triggering_indicator"],
                    candidate["trigger_threshold"],
                    candidate["confidence_note"],
                    candidate.get("recommended_action"),
                    candidate["issuing_authority"],
                    candidate["created_by"],
                    candidate["valid_from"],
                    candidate["valid_to"],
                    supersedes_id,
                ),
            ).fetchone()
            conn.execute(
                """
                insert into public.alert_audit
                  (alert_id, actor, actor_role, action, from_status, to_status, note, evidence)
                values (%s, %s, 'system', 'detect', null, 'draft', %s, %s::jsonb)
                """,
                (
                    row["id"],
                    candidate["created_by"],
                    "generated by the deterministic detection engine; review required before publication",
                    json.dumps({"rule_id": candidate.get("rule_id"), "evaluation_id": candidate.get("evaluation_id")}),
                ),
            )
        return str(row["id"])

    def supersede_alert(self, previous_id: str, candidate: Dict[str, Any]) -> str:
        with self.connection() as conn:
            conn.execute(
                "update public.alerts set status = 'expired', expired_at = now() where id = %s",
                (previous_id,),
            )
        return self.create_alert(candidate, supersedes_id=previous_id)

    def public_alerts(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                select id, alert_key, revision, hazard_id, area_scope, severity, status, title,
                       summary, evidence_class, triggering_indicator, trigger_threshold,
                       confidence_note, issuing_authority, approved_by, published_at,
                       valid_from, valid_to, created_at
                from public.alerts
                where status in ('approved', 'published', 'expired', 'cancelled')
                order by created_at desc limit %s
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def alert_bundle(self, alert_id: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute(
                "select * from public.alerts where id::text = %s", (alert_id,)
            ).fetchone()
            if row is None:
                return None
            audit = conn.execute(
                """
                select actor, actor_role, action, from_status, to_status, note, occurred_at
                from public.alert_audit where alert_id = %s order by occurred_at
                """,
                (row["id"],),
            ).fetchall()
            verifications = conn.execute(
                "select * from public.alert_verifications where alert_id = %s order by verified_at desc",
                (row["id"],),
            ).fetchall()
            deliveries = conn.execute(
                """
                select channel, status, reason, attempted_at from public.notification_deliveries
                where alert_id = %s order by attempted_at desc
                """,
                (row["id"],),
            ).fetchall()
        return {"alert": dict(row), "audit": [dict(r) for r in audit],
                "verifications": [dict(r) for r in verifications],
                "deliveries": [dict(r) for r in deliveries]}

    # -- official warnings ---------------------------------------------------

    def official_warnings(self, verified_only: bool = True) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                select id, issuer, title, summary, source_url, source_reference, issued_at,
                       valid_from, valid_to, severity, areas, verified, verified_at
                from public.official_warnings
                where (%s = false or verified)
                order by issued_at desc limit 50
                """,
                (verified_only,),
            ).fetchall()
        return [dict(row) for row in rows]

    # -- notifications -------------------------------------------------------

    def matching_subscriptions(self, hazard: str, area: str, severity_rank: int) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                select subscriber_ref, channel, area_slugs, hazards, min_severity, verified
                from public.notification_preferences
                where active and verified
                  and (cardinality(hazards) = 0 or %s = any(hazards))
                  and (cardinality(area_slugs) = 0 or %s = any(area_slugs))
                """,
                (hazard, area),
            ).fetchall()
        ranks = {"information": 0, "advisory": 1, "watch": 2, "warning": 3, "emergency": 4}
        return [dict(row) for row in rows if ranks.get(row["min_severity"], 0) <= severity_rank]

    def recent_delivery_count(self, subscriber_ref: str, since: datetime) -> int:
        with self.connection() as conn:
            row = conn.execute(
                """
                select count(*) as total from public.notification_deliveries
                where subscriber_ref = %s and attempted_at >= %s
                """,
                (subscriber_ref, since),
            ).fetchone()
        return int(row["total"])

    def record_delivery(
        self,
        *,
        alert_id: str,
        subscriber_ref: str,
        channel: str,
        dedupe_key: str,
        status: str,
        reason: Optional[str],
        provider: Optional[str],
    ) -> bool:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.notification_deliveries
                  (alert_id, subscriber_ref, channel, dedupe_key, status, reason, provider)
                values (%s, %s, %s, %s, %s, %s, %s)
                on conflict (dedupe_key) do nothing
                returning id
                """,
                (alert_id, subscriber_ref, channel, dedupe_key, status, reason, provider),
            ).fetchone()
        return row is not None

    def notification_summary(self) -> Dict[str, Any]:
        with self.connection() as conn:
            deliveries = conn.execute(
                "select channel, status, count(*) as total from public.notification_deliveries group by 1,2"
            ).fetchall()
            preferences = conn.execute(
                """
                select channel, count(*) as total, count(*) filter (where verified) as verified
                from public.notification_preferences where active group by 1
                """
            ).fetchall()
        return {
            "deliveries": [dict(row) for row in deliveries],
            "preferences": [dict(row) for row in preferences],
        }

    # -- verification --------------------------------------------------------

    def store_verification(self, row: Dict[str, Any]) -> str:
        with self.connection() as conn:
            inserted = conn.execute(
                """
                insert into public.forecast_verifications
                  (run_id, product_slug, model_key, location_slug, variable, verification_source,
                   lead_hours, pairs, status, mae, rmse, bias, event_threshold, hits, misses,
                   false_alarms, correct_negatives, probability_pairs, brier, notes)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                returning id
                """,
                (
                    row.get("run_id"), row["product_slug"], row.get("model_key"), row["location_slug"],
                    row["variable"], row["verification_source"], row.get("lead_hours"), row["pairs"],
                    row["status"], row.get("mae"), row.get("rmse"), row.get("bias"),
                    row.get("event_threshold"), row.get("hits"), row.get("misses"),
                    row.get("false_alarms"), row.get("correct_negatives"),
                    row.get("probability_pairs"), row.get("brier"), row.get("notes"),
                ),
            ).fetchone()
        return str(inserted["id"])

    def verifications(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                select model_key, product_slug, location_slug, variable, verification_source,
                       lead_hours, pairs, status, mae, rmse, bias, event_threshold, hits, misses,
                       false_alarms, correct_negatives, probability_pairs, brier, notes, computed_at
                from public.forecast_verifications order by computed_at desc limit %s
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]
