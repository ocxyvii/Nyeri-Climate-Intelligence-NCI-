"""Guarded administration API.

Access
------
Every route requires the ``x-nci-admin-key`` header, compared in constant time
with ``NCI_ADMIN_KEY``. When no key is configured the API refuses every request
with 503 rather than running unauthenticated writes. The Next.js administration
console holds the key on the server and never ships it to the browser.

Actions
-------
* enable or disable a provider product;
* start a manual synchronisation, retrying a provider immediately;
* retry or cancel a synchronisation job;
* read provider, job, log and operational health state.

Concurrency
-----------
A manual synchronisation takes a PostgreSQL advisory lock per provider and
refuses when an earlier attempt is still marked running. The provider worker is
also idempotent per run window, so an accidental double click cannot create a
second set of observations or a duplicate forecast run.
"""

from __future__ import annotations

import hmac
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import psycopg
from fastapi import APIRouter, Header, HTTPException, Query, Request
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from app.config import settings
from nci_live.config import PROVIDERS
from nci_live.store import Store
from nci_live.sync import run_provider

router = APIRouter(prefix="/admin", tags=["administration"])

RUNNING_WINDOW_MINUTES = 20
JOB_LIMIT = 200


# --------------------------------------------------------------------- access


def require_admin_key(request: Request) -> str:
    """Return the administrator label, or raise a precise refusal.

    The key proves the caller is the trusted web server. The label is the
    signed-in administrator's email, forwarded by that server so the audit row
    names a person rather than the machine.
    """

    supplied = request.headers.get("x-nci-admin-key")
    configured = settings.admin_key
    if not configured:
        raise HTTPException(
            status_code=503,
            detail=(
                "No administration credential is configured. Set NCI_ADMIN_KEY in the "
                "service environment and NCI_CLIMATE_ADMIN_KEY in the web environment. "
                "Operations are refused rather than left unauthenticated."
            ),
        )
    if not supplied:
        raise HTTPException(status_code=401, detail="administration credential required")
    if not hmac.compare_digest(supplied, configured):
        raise HTTPException(status_code=403, detail="administration credential not recognised")
    actor = (request.headers.get("x-nci-admin-actor") or "nci-admin-api").strip()
    return actor[:200]


# ---------------------------------------------------------------------- helpers


def _dsn() -> str:
    if not settings.database_url:
        raise HTTPException(
            status_code=503,
            detail="NCI_DATABASE_URL is not configured; administration data cannot be read.",
        )
    return settings.database_url


def _connect():
    return psycopg.connect(_dsn(), row_factory=dict_row)


def _provider_or_404(provider_slug: str):
    spec = PROVIDERS.get(provider_slug)
    if spec is None:
        raise HTTPException(
            status_code=404,
            detail=f"provider {provider_slug!r} is not registered in this service",
        )
    return spec


def _audit(
    actor: str,
    action: str,
    entity_type: str,
    before: Optional[Dict[str, Any]],
    after: Dict[str, Any],
    request_id: Optional[str],
) -> None:
    """Append to the immutable audit log. A failed audit aborts the action."""

    with _connect() as conn:
        conn.execute(
            """
            insert into public.audit_logs
              (actor_role, action, entity_type, before, after, request_id)
            values ('system_admin', %s, %s, %s::jsonb, %s::jsonb, %s)
            """,
            (
                action,
                entity_type,
                json.dumps(before, default=str) if before is not None else None,
                json.dumps(after, default=str),
                request_id,
            ),
        )


def _request_id(request: Request) -> Optional[str]:
    supplied = request.headers.get("x-request-id")
    if supplied and 8 <= len(supplied) <= 80:
        return supplied
    return None


def _running_job(provider_slug: str, product_slug: str) -> Optional[Dict[str, Any]]:
    with _connect() as conn:
        return conn.execute(
            """
            select id, started_at from public.data_sync_jobs
            where provider_slug = %s and product_slug = %s and status = 'running'
              and started_at > now() - (%s || ' minutes')::interval
            order by started_at desc limit 1
            """,
            (provider_slug, product_slug, RUNNING_WINDOW_MINUTES),
        ).fetchone()


def _run_manual(provider_slug: str, actor: str, request_id: Optional[str], retry: bool) -> Dict[str, Any]:
    spec = _provider_or_404(provider_slug)
    running = _running_job(spec.provider_slug, spec.product_slug)
    if running:
        raise HTTPException(
            status_code=409,
            detail=(
                "A synchronisation for this provider is already running "
                f"(job {running['id']}, started {running['started_at'].isoformat()})."
            ),
        )

    # Session-level advisory lock: two web requests arriving together cannot
    # both start the same provider.
    with _connect() as lock_conn:
        key = f"nci-sync:{spec.provider_slug}"
        acquired = lock_conn.execute(
            "select pg_try_advisory_lock(hashtext(%s)) as locked", (key,)
        ).fetchone()["locked"]
        if not acquired:
            raise HTTPException(
                status_code=409,
                detail="Another synchronisation for this provider holds the operation lock.",
            )
        try:
            outcome = run_provider(
                spec.provider_slug,
                force=True,
                trigger_source="retry" if retry else "manual",
                requested_by=actor,
            )
        finally:
            lock_conn.execute("select pg_advisory_unlock(hashtext(%s))", (key,))
            lock_conn.commit()

    _audit(
        actor,
        "provider.sync.retry" if retry else "provider.sync.manual",
        "data_provider",
        None,
        {
            "provider": spec.provider_slug,
            "product": spec.product_slug,
            "status": outcome.get("status"),
            "job_id": outcome.get("job_id"),
            "observations_written": outcome.get("observations_written"),
            "forecast_values_written": outcome.get("forecast_values_written"),
            "error": outcome.get("error"),
        },
        request_id,
    )
    return outcome


# ----------------------------------------------------------------------- routes


@router.get("/ping")
def ping(request: Request) -> Dict[str, Any]:
    """Credential check used by tests and by the console's connectivity probe."""

    actor = require_admin_key(request)
    return {"status": "ok", "service": "nci-admin", "actor": actor}


@router.get("/providers")
def providers(request: Request) -> Dict[str, Any]:
    _ = require_admin_key(request)
    with _connect() as conn:
        rows = conn.execute(
            """
            select s.provider_slug, s.product_slug, s.interval_minutes, s.enabled,
                   s.description as schedule_description, s.updated_at as schedule_updated_at,
                   h.display_name, h.health, h.last_attempt_at, h.last_success_at,
                   h.latest_data_at, h.next_sync_at, h.failure_count, h.last_error,
                   h.licence, h.attribution, h.access_class,
                   (select p.website_url from public.data_providers p
                     where p.slug = s.provider_slug) as website_url,
                   (select count(*) from public.data_observations o
                     where o.provider_slug = s.provider_slug
                       and o.product_slug = s.product_slug) as observation_count,
                   (select count(*) from public.forecast_runs r
                     join public.forecast_products fp on fp.id = r.product_id
                     where fp.slug = s.product_slug) as forecast_run_count
            from public.live_sync_schedule s
            left join public.source_health h
              on h.provider_slug = s.provider_slug and h.product_slug = s.product_slug
            order by s.provider_slug
            """
        ).fetchall()

    items = []
    for row in rows:
        spec = PROVIDERS.get(row["provider_slug"])
        items.append(
            {
                **{key: row[key] for key in row},
                # A product that has never run has no source_health row. Its
                # identity comes from the service register, not from a guess.
                "display_name": row["display_name"] or (spec.product_name if spec else row["product_slug"]),
                "website_url": row["website_url"] or (spec.provider_website if spec else None),
                "licence": row["licence"] or (spec.licence if spec else None),
                "attribution": row["attribution"] or (spec.attribution if spec else None),
                "access_class": row["access_class"] or (spec.access_class if spec else None),
                "variables": list(spec.variables) if spec else [],
                "temporal_resolution": spec.temporal_resolution if spec else None,
                "spatial_resolution": spec.spatial_resolution if spec else None,
                "geographic_coverage": spec.geographic_coverage if spec else None,
                "provider_name": spec.provider_name if spec else row["display_name"],
                "configured": spec is not None,
            }
        )
    return {"items": items, "total": len(items)}


class ProviderToggle(BaseModel):
    enabled: bool
    note: Optional[str] = Field(default=None, max_length=500)


@router.patch("/providers/{provider_slug}")
def set_provider_enabled(
    provider_slug: str,
    body: ProviderToggle,
    request: Request,
) -> Dict[str, Any]:
    actor = require_admin_key(request)
    spec = _provider_or_404(provider_slug)

    with _connect() as conn:
        before = conn.execute(
            "select enabled, interval_minutes from public.live_sync_schedule "
            "where provider_slug = %s and product_slug = %s",
            (spec.provider_slug, spec.product_slug),
        ).fetchone()
        if before is None:
            raise HTTPException(
                status_code=404,
                detail=f"No synchronisation schedule is stored for {spec.product_slug}.",
            )
        updated = conn.execute(
            """
            update public.live_sync_schedule
            set enabled = %s, updated_by = %s, updated_at = now()
            where provider_slug = %s and product_slug = %s
            returning enabled, interval_minutes, updated_at
            """,
            (body.enabled, actor, spec.provider_slug, spec.product_slug),
        ).fetchone()
        # source_health.enabled is the flag the live API reports and the worker
        # reads. Move it with the schedule so the two cannot disagree.
        conn.execute(
            "update public.source_health set enabled = %s "
            "where provider_slug = %s and product_slug = %s",
            (body.enabled, spec.provider_slug, spec.product_slug),
        )

    _audit(
        actor,
        "provider.enabled" if body.enabled else "provider.disabled",
        "data_provider",
        dict(before),
        {**dict(updated), "provider": spec.provider_slug, "product": spec.product_slug, "note": body.note},
        _request_id(request),
    )
    return {
        "provider": spec.provider_slug,
        "product": spec.product_slug,
        "enabled": updated["enabled"],
        "effect": (
            "New acquisitions are allowed on the stored schedule."
            if body.enabled
            else "New acquisitions are stopped. Stored observations, forecast runs and health history are retained."
        ),
    }


@router.get("/sync/jobs")
def sync_jobs(
    request: Request,
    status: Optional[str] = Query(default=None, max_length=20),
    provider: Optional[str] = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=JOB_LIMIT),
) -> Dict[str, Any]:
    _ = require_admin_key(request)
    clauses = ["1 = 1"]
    params: List[Any] = []
    if status:
        clauses.append("status = %s")
        params.append(status)
    if provider:
        clauses.append("provider_slug = %s")
        params.append(provider)
    params.append(limit)

    with _connect() as conn:
        rows = conn.execute(
            f"""
            select id, provider_slug, product_slug, status, trigger_source, requested_by,
                   attempts, scheduled_for, started_at, finished_at, request_url,
                   records_received, observations_written, forecast_values_written,
                   error, created_at
            from public.data_sync_jobs
            where {' and '.join(clauses)}
            order by started_at desc limit %s
            """,
            tuple(params),
        ).fetchall()
        counts = conn.execute(
            "select status, count(*) as total from public.data_sync_jobs group by status"
        ).fetchall()

    return {
        "items": rows,
        "total": len(rows),
        "by_status": {row["status"]: row["total"] for row in counts},
    }


@router.get("/sync/jobs/{job_id}")
def sync_job_detail(job_id: str, request: Request) -> Dict[str, Any]:
    _ = require_admin_key(request)
    with _connect() as conn:
        job = conn.execute(
            "select * from public.data_sync_jobs where id::text = %s", (job_id,)
        ).fetchone()
        if job is None:
            raise HTTPException(status_code=404, detail="synchronisation job not found")
        logs = conn.execute(
            "select level, message, detail, created_at from public.data_sync_logs "
            "where job_id = %s order by created_at",
            (job["id"],),
        ).fetchall()
    return {"job": job, "logs": logs, "log_count": len(logs)}


@router.post("/sync/jobs/{job_id}/retry")
def retry_job(job_id: str, request: Request) -> Dict[str, Any]:
    actor = require_admin_key(request)
    with _connect() as conn:
        job = conn.execute(
            "select provider_slug, status from public.data_sync_jobs where id::text = %s",
            (job_id,),
        ).fetchone()
    if job is None:
        raise HTTPException(status_code=404, detail="synchronisation job not found")
    if job["status"] == "running":
        raise HTTPException(status_code=409, detail="This job is still running; wait for it to finish.")
    outcome = _run_manual(job["provider_slug"], actor, _request_id(request), retry=True)
    return {"retried_from": job_id, **outcome}


@router.post("/sync/jobs/{job_id}/cancel")
def cancel_job(job_id: str, request: Request) -> Dict[str, Any]:
    actor = require_admin_key(request)
    with _connect() as conn:
        job = conn.execute(
            "select id, status, provider_slug, product_slug from public.data_sync_jobs "
            "where id::text = %s",
            (job_id,),
        ).fetchone()
        if job is None:
            raise HTTPException(status_code=404, detail="synchronisation job not found")
        if job["status"] != "queued":
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Only a queued job can be cancelled; this job is {job['status']}. "
                    "A running provider request is allowed to finish so a partial download is not left unrecorded."
                ),
            )
        updated = conn.execute(
            """
            update public.data_sync_jobs
            set status = 'cancelled', finished_at = now(), error = 'cancelled by administrator'
            where id = %s
            returning id, status, finished_at
            """,
            (job["id"],),
        ).fetchone()
    _audit(
        actor,
        "provider.sync.cancelled",
        "data_sync_job",
        {"status": job["status"]},
        {"status": "cancelled", "provider": job["provider_slug"], "product": job["product_slug"]},
        _request_id(request),
    )
    return {"job": updated}


@router.post("/sync/{provider_slug}")
def sync_now(provider_slug: str, request: Request) -> Dict[str, Any]:
    actor = require_admin_key(request)
    outcome = _run_manual(provider_slug, actor, _request_id(request), retry=False)
    return outcome


@router.get("/health")
def admin_health(request: Request) -> Dict[str, Any]:
    """Operational health of this service, the database and the provider layer."""

    _ = require_admin_key(request)
    started = datetime.now(timezone.utc)
    with _connect() as conn:
        conn.execute("select 1").fetchone()
        latency_ms = (datetime.now(timezone.utc) - started).total_seconds() * 1000
        providers = conn.execute(
            "select health, count(*) as total from public.source_health group by health"
        ).fetchall()
        jobs = conn.execute(
            """
            select
              count(*) filter (where status = 'running') as running,
              count(*) filter (where status = 'failed' and started_at > now() - interval '24 hours') as failed_24h,
              count(*) filter (where status = 'succeeded' and started_at > now() - interval '24 hours') as succeeded_24h,
              max(finished_at) filter (where status = 'succeeded') as last_success
            from public.data_sync_jobs
            """
        ).fetchone()
        last_success = conn.execute(
            "select provider_slug, product_slug, finished_at from public.data_sync_jobs "
            "where status = 'succeeded' order by finished_at desc limit 1"
        ).fetchone()
        failures = conn.execute(
            "select provider_slug, product_slug, error, started_at from public.data_sync_jobs "
            "where status = 'failed' order by started_at desc limit 5"
        ).fetchall()

    return {
        "status": "ok",
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "database": {"reachable": True, "latency_ms": round(latency_ms, 1)},
        "providers": {row["health"]: row["total"] for row in providers},
        "jobs": dict(jobs),
        "last_success": last_success,
        "recent_failures": failures,
        "worker_window_minutes": RUNNING_WINDOW_MINUTES,
    }


@router.get("/overview")
def overview(request: Request) -> Dict[str, Any]:
    """Counts the console shows, read in one transaction.

    These are stored rows, not estimates. A zero means no row exists.
    """

    _ = require_admin_key(request)
    with _connect() as conn:
        users = conn.execute(
            "select count(*) as total, count(*) filter (where is_active) as active "
            "from public.profiles"
        ).fetchone()
        datasets = conn.execute(
            "select count(*) as total, "
            "count(*) filter (where status = 'published') as published "
            "from public.datasets"
        ).fetchone()
        awaiting = conn.execute(
            "select count(*) as total from public.dataset_submissions "
            "where status in ('submitted', 'under_review')"
        ).fetchone()
        alerts = conn.execute(
            "select count(*) filter (where status in ('draft', 'under_review')) as pending_review, "
            "count(*) filter (where status = 'published') as published from public.alerts"
        ).fetchone()
        insights = conn.execute(
            "select count(*) filter (where status = 'active' and review_status = 'approved') as active, "
            "count(*) filter (where review_status in ('draft', 'rejected', 'obsolete')) as not_public "
            "from public.climate_insights"
        ).fetchone()
        forecasts = conn.execute(
            "select count(*) as runs, max(generated_at) as latest from public.forecast_runs"
        ).fetchone()
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "users": users,
        "datasets": datasets,
        "submissions_awaiting_review": awaiting["total"],
        "alerts": alerts,
        "insights": insights,
        "forecast_runs": forecasts,
    }
