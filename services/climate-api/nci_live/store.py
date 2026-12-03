"""PostgreSQL writes for the live layer.

Idempotency rules:
  * a job is unique on (provider, product, idempotency key);
  * an observation is unique on (provider, product, location, variable, time);
  * a forecast run is unique on (product, run label), and its values are
    replaced for that run only.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

import psycopg
from psycopg.rows import dict_row


class Store:
    def __init__(self, dsn: str) -> None:
        if not dsn:
            raise RuntimeError("Store requires a PostgreSQL connection string")
        self.dsn = dsn

    @contextmanager
    def connection(self) -> Iterator[psycopg.Connection]:
        with psycopg.connect(self.dsn, row_factory=dict_row) as connection:
            yield connection

    # -- geography -----------------------------------------------------------

    def locations(self, county_code: str) -> List[Dict[str, Any]]:
        """Constituency centroids from the verified boundaries.

        In this schema the county geometry is held in `counties`, not as a row
        of `admin_areas`, so the live layer uses the six constituency centroids.
        Wards are deliberately excluded: a ward centroid is a point inside a
        polygon, and attributing one grid-cell forecast to a whole ward would
        overstate spatial precision. Constituencies are the finest unit used.
        """

        with self.connection() as conn:
            rows = conn.execute(
                """
                select a.id, a.name, a.level::text as level,
                       st_y(st_centroid(a.geom)) as latitude,
                       st_x(st_centroid(a.geom)) as longitude
                from public.admin_areas a
                join public.counties c on c.id = a.county_id
                where c.code = %s and a.level in ('county', 'constituency')
                order by a.level, a.name
                """,
                (county_code,),
            ).fetchall()
        locations = []
        for row in rows:
            slug = row["name"].lower().replace(" ", "-").replace("/", "-")
            locations.append(
                {
                    "slug": slug,
                    "name": row["name"],
                    "level": row["level"],
                    "admin_area_id": str(row["id"]),
                    "latitude": float(row["latitude"]),
                    "longitude": float(row["longitude"]),
                }
            )
        return locations

    # -- catalogue -----------------------------------------------------------

    def ensure_provider(self, spec) -> str:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.data_providers (slug, name, organisation_type, website_url, access_notes)
                values (%s, %s, 'government_or_research', %s, %s)
                on conflict (slug) do update set
                  name = excluded.name,
                  website_url = coalesce(excluded.website_url, public.data_providers.website_url),
                  access_notes = coalesce(excluded.access_notes, public.data_providers.access_notes)
                returning id
                """,
                (spec.provider_slug, spec.provider_name, spec.provider_website, spec.licence),
            ).fetchone()
        return str(row["id"])

    def ensure_product(self, spec, provider_id: str) -> str:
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
                    spec.attribution,
                    spec.temporal_resolution,
                    spec.spatial_resolution,
                ),
            ).fetchone()
        return str(row["id"])

    def schedule(self, product_slug: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            return conn.execute(
                "select * from public.live_sync_schedule where product_slug = %s",
                (product_slug,),
            ).fetchone()

    def health(self, product_slug: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            return conn.execute(
                "select * from public.source_health where product_slug = %s",
                (product_slug,),
            ).fetchone()

    def due_products(self, now: datetime) -> List[Tuple[str, str]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                select s.provider_slug, s.product_slug
                from public.live_sync_schedule s
                left join public.source_health h
                  on h.provider_slug = s.provider_slug and h.product_slug = s.product_slug
                where s.enabled
                  and coalesce(h.enabled, true)
                  and (
                    h.last_attempt_at is null
                    or h.last_attempt_at + (s.interval_minutes || ' minutes')::interval <= %s
                  )
                order by s.provider_slug
                """,
                (now,),
            ).fetchall()
        return [(row["provider_slug"], row["product_slug"]) for row in rows]

    # -- jobs ----------------------------------------------------------------

    def start_job(
        self,
        provider_slug: str,
        product_slug: str,
        idempotency_key: str,
        *,
        request_url: str | None,
        scheduled_for: datetime | None,
        trigger_source: str = "scheduled",
        requested_by: str | None = None,
    ) -> Tuple[str, bool]:
        if trigger_source not in ("scheduled", "manual", "retry"):
            raise ValueError(f"unknown trigger source: {trigger_source}")
        with self.connection() as conn:
            inserted = conn.execute(
                """
                insert into public.data_sync_jobs
                  (provider_slug, product_slug, idempotency_key, status, attempts,
                   scheduled_for, started_at, request_url, trigger_source, requested_by)
                values (%s, %s, %s, 'running', 1, %s, now(), %s, %s, %s)
                on conflict (provider_slug, product_slug, idempotency_key)
                do update set attempts = public.data_sync_jobs.attempts + 1,
                              status = 'running',
                              started_at = now(),
                              finished_at = null,
                              error = null,
                              trigger_source = excluded.trigger_source,
                              requested_by = excluded.requested_by
                returning id, (xmax = 0) as inserted
                """,
                (
                    provider_slug,
                    product_slug,
                    idempotency_key,
                    scheduled_for,
                    request_url,
                    trigger_source,
                    requested_by,
                ),
            ).fetchone()
        return str(inserted["id"]), bool(inserted["inserted"])

    def log(self, job_id: str, level: str, message: str, detail: Dict[str, Any] | None = None) -> None:
        with self.connection() as conn:
            conn.execute(
                "insert into public.data_sync_logs (job_id, level, message, detail) "
                "values (%s, %s, %s, %s::jsonb)",
                (job_id, level, message[:2000], json.dumps(detail or {}, default=str)),
            )

    def finish_job(self, job_id: str, status: str, **fields: Any) -> None:
        allowed = {
            "payload_checksum",
            "records_received",
            "records_written",
            "observations_written",
            "forecast_values_written",
            "stats",
            "error",
        }
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(f"unknown job fields: {sorted(unknown)}")
        assignments = ["status = %s", "finished_at = now()"]
        values: List[Any] = [status]
        for column, value in fields.items():
            if column in ("stats",):
                assignments.append(f"{column} = %s::jsonb")
                values.append(json.dumps(value or {}, default=str))
            else:
                assignments.append(f"{column} = %s")
                values.append(value)
        with self.connection() as conn:
            conn.execute(
                f"update public.data_sync_jobs set {', '.join(assignments)} where id = %s",
                (*values, job_id),
            )

    # -- observations --------------------------------------------------------

    def upsert_observations(
        self,
        rows: Sequence[Dict[str, Any]],
        *,
        provider_slug: str,
        product_slug: str,
        value_kind: str,
        quality: str,
        job_id: str,
        retrieved_at: datetime,
        source_url: str,
    ) -> int:
        if not rows:
            return 0
        payload = [
            (
                provider_slug,
                product_slug,
                row["location_slug"],
                row.get("admin_area_id"),
                row["latitude"],
                row["longitude"],
                row["variable"],
                row["unit"],
                row["observed_at"],
                float(row["value"]),
                value_kind,
                quality,
                source_url,
                retrieved_at,
                job_id,
            )
            for row in rows
        ]
        statement = """
            insert into public.data_observations
              (provider_slug, product_slug, location_slug, admin_area_id, latitude,
               longitude, variable, unit, observed_at, value, value_kind, quality,
               source_url, retrieved_at, job_id)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (provider_slug, product_slug, location_slug, variable, observed_at)
            do update set value = excluded.value,
                          unit = excluded.unit,
                          quality = excluded.quality,
                          retrieved_at = excluded.retrieved_at,
                          job_id = excluded.job_id,
                          source_url = excluded.source_url
        """
        with self.connection() as conn:
            with conn.cursor() as cursor:
                cursor.executemany(statement, payload)
        return len(payload)

    def latest_observation_at(self, provider_slug: str, product_slug: str) -> Optional[datetime]:
        with self.connection() as conn:
            row = conn.execute(
                """
                select max(observed_at) as latest
                from public.data_observations
                where provider_slug = %s and product_slug = %s
                """,
                (provider_slug, product_slug),
            ).fetchone()
        return row["latest"] if row else None

    # -- forecast runs -------------------------------------------------------

    def upsert_forecast_run(
        self,
        product_id: str,
        *,
        run_label: str,
        generated_at: datetime,
        valid_from: datetime,
        valid_to: datetime,
        horizon_hours: int,
        metadata: Dict[str, Any],
    ) -> str:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.forecast_runs
                  (product_id, run_label, generated_at, valid_from, valid_to,
                   horizon_hours, status, metadata)
                values (%s, %s, %s, %s, %s, %s, 'automated', %s::jsonb)
                on conflict (product_id, run_label) do update set
                  generated_at = excluded.generated_at,
                  valid_from = excluded.valid_from,
                  valid_to = excluded.valid_to,
                  horizon_hours = excluded.horizon_hours,
                  metadata = excluded.metadata
                returning id
                """,
                (
                    product_id,
                    run_label,
                    generated_at,
                    valid_from,
                    max(valid_to, valid_from + timedelta(hours=1)),
                    horizon_hours,
                    json.dumps(metadata, default=str),
                ),
            ).fetchone()
        return str(row["id"])

    def replace_forecast_values(self, run_id: str, rows: Sequence[Dict[str, Any]]) -> int:
        with self.connection() as conn:
            conn.execute("delete from public.forecast_values where run_id = %s", (run_id,))
            if not rows:
                return 0
            payload = [
                (
                    run_id,
                    row.get("admin_area_id"),
                    row["variable"],
                    row["unit"],
                    row["valid_at"],
                    float(row["value"]),
                )
                for row in rows
            ]
            with conn.cursor() as cursor:
                cursor.executemany(
                    """
                    insert into public.forecast_values
                      (run_id, admin_area_id, variable, unit, valid_at, value)
                    values (%s, %s, %s, %s, %s, %s)
                    """,
                    payload,
                )
        return len(payload)

    # -- health --------------------------------------------------------------

    def record_health(
        self,
        spec,
        *,
        enabled: bool,
        health: str,
        attempted_at: datetime,
        succeeded: bool,
        latest_data_at: datetime | None,
        next_sync_at: datetime | None,
        error: str | None,
    ) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                insert into public.source_health
                  (provider_slug, product_slug, display_name, enabled, health,
                   last_attempt_at, last_success_at, latest_data_at, next_sync_at,
                   failure_count, last_error, licence, attribution, access_class)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (provider_slug, product_slug) do update set
                  display_name = excluded.display_name,
                  enabled = excluded.enabled,
                  health = excluded.health,
                  last_attempt_at = excluded.last_attempt_at,
                  last_success_at = coalesce(excluded.last_success_at, public.source_health.last_success_at),
                  latest_data_at = coalesce(excluded.latest_data_at, public.source_health.latest_data_at),
                  next_sync_at = excluded.next_sync_at,
                  failure_count = case
                    when excluded.health = 'healthy' then 0
                    else public.source_health.failure_count + 1
                  end,
                  last_error = excluded.last_error,
                  licence = excluded.licence,
                  attribution = excluded.attribution,
                  access_class = excluded.access_class
                """,
                (
                    spec.provider_slug,
                    spec.product_slug,
                    spec.product_name,
                    enabled,
                    health,
                    attempted_at,
                    attempted_at if succeeded else None,
                    latest_data_at,
                    next_sync_at,
                    0,
                    error[:2000] if error else None,
                    spec.licence,
                    spec.attribution,
                    spec.access_class,
                ),
            )
