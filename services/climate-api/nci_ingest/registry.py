"""PostgreSQL/Supabase registry writes.

Every method is idempotent on the natural key of the entity, so re-running an
ingestion job updates the existing records rather than duplicating them.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import date, datetime
from typing import Any, Dict, Iterator, List, Optional

import psycopg
from psycopg.rows import dict_row

from .types import Check, DatasetSpec, ProviderSpec

JOB_COLUMNS = {
    "status",
    "dataset_version_id",
    "bytes_transferred",
    "warnings",
    "error_summary",
    "started_at",
    "finished_at",
    "attempts",
    "log",
}


def _json(value: Any) -> str:
    return json.dumps(value, default=str)


class Registry:
    def __init__(self, dsn: str) -> None:
        if not dsn:
            raise RuntimeError("Registry requires a PostgreSQL connection string")
        self.dsn = dsn

    @contextmanager
    def connection(self) -> Iterator[psycopg.Connection]:
        with psycopg.connect(self.dsn, row_factory=dict_row) as connection:
            yield connection

    # -- registry entities ---------------------------------------------------

    def ensure_provider(self, provider: ProviderSpec) -> str:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.data_providers
                  (slug, name, organisation_type, website_url, licence_url, access_notes)
                values (%s, %s, %s, %s, %s, %s)
                on conflict (slug) do update set
                  name = excluded.name,
                  organisation_type = excluded.organisation_type,
                  website_url = coalesce(excluded.website_url, public.data_providers.website_url),
                  licence_url = coalesce(excluded.licence_url, public.data_providers.licence_url),
                  access_notes = coalesce(excluded.access_notes, public.data_providers.access_notes)
                returning id
                """,
                (
                    provider.slug,
                    provider.name,
                    provider.organisation_type,
                    provider.website_url,
                    provider.licence_url,
                    provider.access_notes,
                ),
            ).fetchone()
            return str(row["id"])

    def ensure_dataset(self, dataset: DatasetSpec, provider_id: str) -> str:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.datasets
                  (slug, name, summary, provider_id, product_type, status,
                   temporal_resolution, spatial_resolution, crs, licence,
                   access_url, provenance_notes)
                values (%s, %s, %s, %s, %s::public.data_product_type, 'draft',
                        %s, %s, %s, %s, %s, %s)
                on conflict (slug) do update set
                  name = excluded.name,
                  summary = excluded.summary,
                  provider_id = excluded.provider_id,
                  product_type = excluded.product_type,
                  temporal_resolution = excluded.temporal_resolution,
                  spatial_resolution = excluded.spatial_resolution,
                  crs = excluded.crs,
                  licence = excluded.licence,
                  access_url = excluded.access_url,
                  provenance_notes = excluded.provenance_notes
                returning id
                """,
                (
                    dataset.slug,
                    dataset.name,
                    dataset.summary,
                    provider_id,
                    dataset.product_type,
                    dataset.temporal_resolution,
                    dataset.spatial_resolution,
                    dataset.crs,
                    dataset.licence,
                    dataset.access_url,
                    dataset.provenance_notes,
                ),
            ).fetchone()
            return str(row["id"])

    def replace_variables(self, dataset_id: str, variables: List[Dict[str, Any]]) -> None:
        with self.connection() as conn:
            conn.execute("delete from public.dataset_variables where dataset_id = %s", (dataset_id,))
            for variable in variables:
                conn.execute(
                    """
                    insert into public.dataset_variables (dataset_id, name, unit, description)
                    values (%s, %s, %s, %s)
                    on conflict (dataset_id, name) do update set
                      unit = excluded.unit,
                      description = excluded.description
                    """,
                    (
                        dataset_id,
                        variable["name"],
                        variable.get("unit"),
                        variable.get("description"),
                    ),
                )

    def upsert_version(
        self,
        dataset_id: str,
        version_label: str,
        *,
        status: str,
        coverage: Dict[str, Any],
        provenance: Dict[str, Any],
        processing: Dict[str, Any],
        validation_summary: Dict[str, Any],
        temporal_start: Optional[date],
        temporal_end: Optional[date],
        record_count: Optional[int] = None,
    ) -> str:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.dataset_versions
                  (dataset_id, version_label, status, temporal_start, temporal_end,
                   record_count, coverage, provenance, processing, validation_summary)
                values (%s, %s, %s::public.dataset_version_status, %s, %s, %s, %s, %s, %s, %s)
                on conflict (dataset_id, version_label) do update set
                  status = excluded.status,
                  temporal_start = excluded.temporal_start,
                  temporal_end = excluded.temporal_end,
                  record_count = excluded.record_count,
                  coverage = excluded.coverage,
                  provenance = excluded.provenance,
                  processing = excluded.processing,
                  validation_summary = excluded.validation_summary
                returning id
                """,
                (
                    dataset_id,
                    version_label,
                    status,
                    temporal_start,
                    temporal_end,
                    record_count,
                    _json(coverage),
                    _json(provenance),
                    _json(processing),
                    _json(validation_summary),
                ),
            ).fetchone()
            return str(row["id"])

    def upsert_asset(
        self,
        version_id: str,
        *,
        layer: str,
        bucket: str,
        key: str,
        file_format: str,
        byte_size: int,
        checksum_sha256: str,
        original_filename: str,
        metadata: Dict[str, Any],
        source_url: Optional[str],
        content_type: Optional[str],
        retrieved_at: datetime,
        source_etag: Optional[str] = None,
        source_last_modified: Optional[str] = None,
    ) -> str:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.dataset_assets
                  (dataset_version_id, layer, storage_bucket, storage_path, file_format,
                   byte_size, checksum_sha256, original_filename, metadata, source_url,
                   retrieved_at, content_type, source_etag, source_last_modified)
                values (%s, %s::public.dataset_asset_layer, %s, %s,
                        %s::public.dataset_file_format, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (storage_bucket, storage_path) do update set
                  dataset_version_id = excluded.dataset_version_id,
                  layer = excluded.layer,
                  file_format = excluded.file_format,
                  byte_size = excluded.byte_size,
                  checksum_sha256 = excluded.checksum_sha256,
                  original_filename = excluded.original_filename,
                  metadata = excluded.metadata,
                  source_url = excluded.source_url,
                  retrieved_at = excluded.retrieved_at,
                  content_type = excluded.content_type,
                  source_etag = excluded.source_etag,
                  source_last_modified = excluded.source_last_modified
                returning id
                """,
                (
                    version_id,
                    layer,
                    bucket,
                    key,
                    file_format,
                    byte_size,
                    checksum_sha256,
                    original_filename,
                    _json(metadata),
                    source_url,
                    retrieved_at,
                    content_type,
                    source_etag,
                    source_last_modified,
                ),
            ).fetchone()
            return str(row["id"])

    # -- jobs ----------------------------------------------------------------

    def create_job(self, parameters: Dict[str, Any], *, version_id: Optional[str] = None) -> str:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.ingestion_jobs
                  (dataset_version_id, job_type, status, parameters, started_at)
                values (%s, 'download', 'queued', %s, now())
                returning id
                """,
                (version_id, _json(parameters)),
            ).fetchone()
            return str(row["id"])

    def update_job(self, job_id: str, **fields: Any) -> None:
        unknown = set(fields) - JOB_COLUMNS
        if unknown:
            raise ValueError(f"unknown job fields: {sorted(unknown)}")
        if not fields:
            return

        assignments = []
        values: List[Any] = []
        for column, value in fields.items():
            if column == "status":
                assignments.append("status = %s::public.ingestion_job_status")
                values.append(value)
            elif column in ("warnings", "log"):
                assignments.append(f"{column} = %s::jsonb")
                values.append(_json(value))
            else:
                assignments.append(f"{column} = %s")
                values.append(value)

        with self.connection() as conn:
            conn.execute(
                f"update public.ingestion_jobs set {', '.join(assignments)}, "
                f"updated_at = now() where id = %s",
                (*values, job_id),
            )

    def replace_quality_reports(
        self, version_id: str, job_id: Optional[str], checks: List[Check]
    ) -> None:
        with self.connection() as conn:
            conn.execute(
                "delete from public.quality_reports where dataset_version_id = %s", (version_id,)
            )
            for check in checks:
                conn.execute(
                    """
                    insert into public.quality_reports
                      (dataset_version_id, ingestion_job_id, check_name, status, message, details)
                    values (%s, %s, %s, %s::public.quality_check_status, %s, %s)
                    """,
                    (version_id, job_id, check.name, check.status, check.message, _json(check.details)),
                )

    def write_audit(self, action: str, entity_type: str, entity_id: Optional[str], after: Dict[str, Any]) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                insert into public.audit_logs
                  (action, entity_type, entity_id, after)
                values (%s, %s, %s, %s)
                """,
                (action, entity_type, entity_id, _json(after)),
            )

    def fail_stale_jobs(self, older_than_minutes: int) -> int:
        """Mark jobs abandoned by a dead worker as failed.

        A worker that is killed mid-run leaves a job in a running state. Without
        this, the job list would show work in progress that will never finish.
        """
        with self.connection() as conn:
            rows = conn.execute(
                """
                update public.ingestion_jobs
                set status = 'failed',
                    error_summary = coalesce(
                      error_summary,
                      'worker terminated before completion; marked failed by recovery'
                    ),
                    finished_at = now(),
                    updated_at = now()
                where status in ('queued', 'running', 'downloading', 'validating', 'processing')
                  and created_at < now() - (%s || ' minutes')::interval
                returning id
                """,
                (str(older_than_minutes),),
            ).fetchall()
            return len(rows)

    # -- reporting -----------------------------------------------------------

    def summary(self) -> Dict[str, Any]:
        with self.connection() as conn:
            providers = conn.execute("select count(*) as n from public.data_providers").fetchone()["n"]
            datasets = conn.execute("select count(*) as n from public.datasets").fetchone()["n"]
            versions = conn.execute("select count(*) as n from public.dataset_versions").fetchone()["n"]
            assets = conn.execute(
                "select count(*) as n, coalesce(sum(byte_size),0) as bytes from public.dataset_assets"
            ).fetchone()
            jobs = conn.execute(
                "select status::text as status, count(*) as n from public.ingestion_jobs group by 1 order by 1"
            ).fetchall()
            reports = conn.execute(
                "select status::text as status, count(*) as n from public.quality_reports group by 1 order by 1"
            ).fetchall()
            rows = conn.execute(
                """
                select d.slug as dataset, v.version_label as version,
                       v.status::text as status, v.temporal_start, v.temporal_end,
                       count(a.id) as files, coalesce(sum(a.byte_size),0) as bytes
                from public.dataset_versions v
                join public.datasets d on d.id = v.dataset_id
                left join public.dataset_assets a on a.dataset_version_id = v.id
                group by d.slug, v.version_label, v.status, v.temporal_start, v.temporal_end
                order by d.slug
                """
            ).fetchall()
        return {
            "providers": providers,
            "datasets": datasets,
            "versions": versions,
            "assets": assets["n"],
            "asset_bytes": int(assets["bytes"]),
            "jobs": {row["status"]: row["n"] for row in jobs},
            "quality_reports": {row["status"]: row["n"] for row in reports},
            "catalogue": [
                {
                    "dataset": row["dataset"],
                    "version": row["version"],
                    "status": row["status"],
                    "temporal_start": str(row["temporal_start"]) if row["temporal_start"] else None,
                    "temporal_end": str(row["temporal_end"]) if row["temporal_end"] else None,
                    "files": row["files"],
                    "bytes": int(row["bytes"]),
                }
                for row in rows
            ],
        }
