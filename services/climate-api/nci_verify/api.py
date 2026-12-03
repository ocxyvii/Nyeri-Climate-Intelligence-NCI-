"""Verification API.

Public routes expose verification status and coverage without credentials.
Run execution, findings, notifications and improvement decisions require the
server-side administration key.
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

import psycopg
from fastapi import APIRouter, HTTPException, Query, Request
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from app.config import settings
from nci_admin.api import require_admin_key

from .runner import KINDS, run
from .store import Store

router = APIRouter(prefix="/verification", tags=["verification"])


def _dsn() -> str:
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="NCI_DATABASE_URL is not configured.")
    return settings.database_url


def _store() -> Store:
    return Store(_dsn())


@router.get("/summary")
def summary() -> Dict[str, Any]:
    """Public verification status. No secret, DSN, raw payload or personal data."""
    store = _store()
    latest = store.latest_run()
    if latest is None:
        return {
            "available": False,
            "note": "No verification run has been recorded yet. NCI does not claim verification without evidence.",
            "methodology_version": "1.0.0",
        }
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        coverage = conn.execute(
            "select summary, generated_at from public.coverage_reports order by generated_at desc limit 1"
        ).fetchone()
        open_notifications = conn.execute(
            "select count(*) as total from public.monitoring_notifications where acknowledged_at is null"
        ).fetchone()
        improvements = conn.execute(
            "select count(*) as total from public.improvement_actions where status in ('proposed','accepted','in_progress')"
        ).fetchone()
    return {
        "available": True,
        "run": {
            "id": str(latest["id"]),
            "kind": latest["run_kind"],
            "status": latest["status"],
            "engine_version": latest["engine_version"],
            "started_at": latest["started_at"],
            "finished_at": latest["finished_at"],
            "summary": latest["summary"],
            "error": latest["error"],
        },
        "coverage": coverage["summary"] if coverage else None,
        "coverage_generated_at": coverage["generated_at"] if coverage else None,
        "open_notifications": open_notifications["total"],
        "open_improvements": improvements["total"],
        "methodology_version": "1.0.0",
        "note": (
            "Verification status is evidence about checks performed. A missing check is not a pass, "
            "and software reference tests do not validate scientific accuracy against Nyeri observations."
        ),
    }


@router.get("/coverage")
def coverage() -> Dict[str, Any]:
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        row = conn.execute(
            """
            select summary, cells, generated_at
            from public.coverage_reports order by generated_at desc limit 1
            """
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="No coverage report has been generated.")
    return {
        "generated_at": row["generated_at"],
        "summary": row["summary"],
        "cells": row["cells"],
        "note": (
            "Coverage is measured from stored rows. It is not uniform across the county and "
            "does not describe ward-level or farm-level coverage."
        ),
    }


@router.get("/reports")
def reports(request: Request, run_id: Optional[str] = Query(default=None, max_length=64)) -> Dict[str, Any]:
    _ = require_admin_key(request)
    store = _store()
    latest = store.latest_run()
    if run_id is None:
        if latest is None:
            return {"run_id": None, "cross_validation": [], "coverage": None, "models": [], "analytical": []}
        run_id = str(latest["id"])
    return {"run_id": run_id, **store.reports(run_id)}


@router.get("/findings")
def findings(request: Request, run_id: Optional[str] = Query(default=None, max_length=64)) -> Dict[str, Any]:
    _ = require_admin_key(request)
    store = _store()
    latest = store.latest_run()
    if run_id is None:
        if latest is None:
            return {"items": [], "total": 0, "note": "No verification run is stored."}
        run_id = str(latest["id"])
    items = store.findings(run_id)
    return {"run_id": run_id, "items": items, "total": len(items)}


@router.post("/run")
def execute_run(request: Request, kind: str = Query(default="full", max_length=32)) -> Dict[str, Any]:
    actor = require_admin_key(request)
    if kind not in KINDS:
        raise HTTPException(status_code=400, detail=f"kind must be one of {sorted(KINDS)}")
    try:
        result = run(kind)
    except Exception as exc:  # noqa: BLE001 - the failed run is persisted
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        conn.execute(
            """
            insert into public.audit_logs
              (actor_role, action, entity_type, after, request_id)
            values ('system_admin', 'verification.run', 'verification_run', %s::jsonb, %s)
            """,
            (
                json.dumps({
                    "actor": actor,
                    "kind": kind,
                    "run_id": str(result["run"].get("id")),
                    "status": result["run"].get("status"),
                    "summary": result["summary"],
                }, default=str),
                request.headers.get("x-request-id"),
            ),
        )
    return result


@router.get("/notifications")
def notifications(request: Request, limit: int = Query(default=50, ge=1, le=200)) -> Dict[str, Any]:
    _ = require_admin_key(request)
    store = _store()
    items = store.notifications(limit)
    return {"items": items, "total": len(items), "open": sum(1 for item in items if not item["acknowledged_at"])}


class Acknowledge(BaseModel):
    note: Optional[str] = Field(default=None, max_length=500)


@router.post("/notifications/{notification_id}/acknowledge")
def acknowledge(
    notification_id: str,
    body: Acknowledge,
    request: Request,
) -> Dict[str, Any]:
    actor = require_admin_key(request)
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        row = conn.execute(
            """
            update public.monitoring_notifications
            set acknowledged_at = now(), acknowledged_by = %s
            where id::text = %s and acknowledged_at is null
            returning id, acknowledged_at, acknowledged_by
            """,
            (actor, notification_id),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="notification not found or already acknowledged")
    return {"notification": dict(row), "note": body.note}


@router.get("/improvements")
def improvements(request: Request) -> Dict[str, Any]:
    _ = require_admin_key(request)
    store = _store()
    items = store.improvements()
    return {"items": items, "total": len(items)}


class ImprovementCreate(BaseModel):
    title: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=10, max_length=4000)
    source: str = Field(default="operations", pattern="^(verification|operations|user_feedback|institutional|scientific)$")
    priority: str = Field(default="medium", pattern="^(low|medium|high|critical)$")
    evidence: Dict[str, Any] = Field(default_factory=dict)


@router.post("/improvements")
def create_improvement(body: ImprovementCreate, request: Request) -> Dict[str, Any]:
    actor = require_admin_key(request)
    store = _store()
    identifier = store.propose_improvement(
        title=body.title,
        description=body.description,
        source=body.source,
        priority=body.priority,
        evidence=body.evidence,
        created_by=actor,
    )
    if identifier is None:
        raise HTTPException(status_code=409, detail="An open improvement with this title already exists.")
    return {"id": identifier, "status": "proposed"}


class ImprovementUpdate(BaseModel):
    status: str = Field(pattern="^(proposed|accepted|in_progress|done|rejected)$")
    decision_note: str = Field(min_length=5, max_length=2000)
    owner: Optional[str] = Field(default=None, max_length=160)
    target_date: Optional[str] = Field(default=None, max_length=10)


@router.patch("/improvements/{improvement_id}")
def update_improvement(
    improvement_id: str,
    body: ImprovementUpdate,
    request: Request,
) -> Dict[str, Any]:
    actor = require_admin_key(request)
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        before = conn.execute(
            "select status, owner, decision_note from public.improvement_actions where id::text = %s",
            (improvement_id,),
        ).fetchone()
        if before is None:
            raise HTTPException(status_code=404, detail="improvement not found")
        row = conn.execute(
            """
            update public.improvement_actions
            set status = %s, decision_note = %s, owner = coalesce(%s, owner),
                target_date = coalesce(%s::date, target_date),
                completed_at = case when %s = 'done' then now() else completed_at end
            where id::text = %s
            returning *
            """,
            (
                body.status, body.decision_note, body.owner, body.target_date,
                body.status, improvement_id,
            ),
        ).fetchone()
        conn.execute(
            """
            insert into public.audit_logs
              (actor_role, action, entity_type, before, after, request_id)
            values ('system_admin', 'improvement.update', 'improvement_action',
                    %s::jsonb, %s::jsonb, %s)
            """,
            (
                json.dumps(dict(before), default=str),
                json.dumps({"actor": actor, "status": body.status, "note": body.decision_note}, default=str),
                request.headers.get("x-request-id"),
            ),
        )
    return {"improvement": dict(row)}
