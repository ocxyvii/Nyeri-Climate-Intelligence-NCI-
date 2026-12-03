"""Read API for forecasting, warning signals, alerts and notifications.

Reads only. Ingestion, detection and verification are commands, so a request
cannot create a forecast run or an alert.
"""

from __future__ import annotations

import hmac
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import psycopg
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from psycopg.rows import dict_row

from . import compare, engine, notify
from .warnings import UNAVAILABLE_RULES
from .specs import KMD_STATUS, MODELS
from .store import Store


def _dsn() -> str:
    from nci_live.config import load_settings

    return load_settings().require_database()


def _rows(sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]


def _serialise(payload: Any) -> Any:
    if isinstance(payload, dict):
        return {key: _serialise(value) for key, value in payload.items()}
    if isinstance(payload, list):
        return [_serialise(value) for value in payload]
    if isinstance(payload, datetime):
        return payload.isoformat()
    return payload


forecast_router = APIRouter(prefix="/forecast", tags=["forecast"])
warning_router = APIRouter(prefix="/warnings", tags=["warnings"])
alert_router = APIRouter(prefix="/alerts", tags=["alerts"])
notification_router = APIRouter(prefix="/notifications", tags=["notifications"])
official_router = APIRouter(prefix="/official-warnings", tags=["warnings"])


# ---------------------------------------------------------------- forecasts


@forecast_router.get("/models")
def models() -> Dict[str, Any]:
    store = Store(_dsn())
    latest = {run["model_key"]: run for run in store.latest_runs()}
    registered = [
        {
            "model_key": spec.model_key,
            "product_slug": spec.product_slug,
            "product_name": spec.product_name,
            "model_name": spec.model_name,
            "model_version": spec.model_version,
            "provider": spec.provider_name,
            "resolution": spec.resolution,
            "temporal": spec.temporal,
            "licence": spec.licence,
            "run_cadence": spec.run_cadence,
            "notes": spec.notes,
            "latest_run": _serialise(latest.get(spec.model_key)),
        }
        for spec in MODELS
    ]
    counts = {
        row["product_slug"]: row
        for row in _rows(
            """
            select p.slug as product_slug, count(r.id) as runs, max(r.generated_at) as latest_generated
            from public.forecast_products p
            left join public.forecast_runs r on r.product_id = p.id
            where p.slug like 'open-meteo-%%'
            group by p.slug
            """
        )
    }
    for model in registered:
        model["run_count"] = counts.get(model["product_slug"], {}).get("runs", 0)
    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "models": registered,
        "kmd": KMD_STATUS,
        "note": (
            "All registered models are numerical weather prediction products retrieved through "
            "Open-Meteo. None is an official KMD product, and KMD is not integrated."
        ),
    }


@forecast_router.get("/summary")
def summary() -> Dict[str, Any]:
    built = compare.build(dsn=_dsn())
    return _serialise(built)


@forecast_router.get("/compare")
def comparison(hours: int = Query(default=72, ge=24, le=72)) -> Dict[str, Any]:
    data = compare.comparison(horizon_hours=hours)
    return _serialise(data)


# ----------------------------------------------------------------- warnings


@warning_router.get("/evaluation")
def evaluation() -> Dict[str, Any]:
    latest = engine.latest_evaluation(_dsn())
    return _serialise(
        {
            "latest": latest,
            "unavailable_rules": list(UNAVAILABLE_RULES),
            "note": (
                "A detection run drafts alerts; it never publishes them. Signals that did not "
                "meet a threshold are absent, and rules that cannot run are listed as unavailable."
            ),
        }
    )


@warning_router.get("/signals")
def signals(limit: int = Query(default=50, ge=1, le=200)) -> Dict[str, Any]:
    rows = _rows(
        """
        select rule_id, hazard_id, area_scope, severity, confidence, outcome, reason,
               alert_id, evidence, valid_from, valid_to, detected_at
        from public.hazard_signals order by detected_at desc limit %s
        """,
        (limit,),
    )
    return {"items": _serialise(rows), "total": len(rows)}


@warning_router.get("/verifications")
def verifications(limit: int = Query(default=100, ge=1, le=500)) -> Dict[str, Any]:
    store = Store(_dsn())
    rows = store.verifications(limit)
    computed = [row for row in rows if row["status"] == "computed"]
    return {
        "items": _serialise(rows),
        "total": len(rows),
        "computed": len(computed),
        "note": (
            "Metrics exist only where the matched sample reached the minimum size. A row with "
            "status insufficient_sample is the honest answer, not a zero error."
        ),
    }


# ------------------------------------------------------------------- alerts


@alert_router.get("")
def alert_centre(
    status: Optional[str] = Query(default=None, max_length=32),
    include_drafts: bool = Query(default=False),
) -> Dict[str, Any]:
    public = _rows(
        """
        select id, alert_key, revision, hazard_id, area_scope, severity, status, title, summary,
               evidence_class, triggering_indicator, trigger_threshold, confidence_note,
               issuing_authority, approved_by, published_at, valid_from, valid_to, created_at
        from public.alerts
        where status in ('approved', 'published', 'expired', 'cancelled')
        order by created_at desc limit 100
        """
    )
    drafts: List[Dict[str, Any]] = []
    if include_drafts:
        drafts = _rows(
            """
            select id, alert_key, hazard_id, area_scope, severity, status, title, summary,
                   evidence_class, trigger_threshold, created_at, valid_from, valid_to
            from public.alerts where status in ('draft', 'under_review', 'rejected')
            order by created_at desc limit 100
            """
        )
    grouped: Dict[str, List[Dict[str, Any]]] = {
        "official_warning": [], "nci_analysis": [], "nci_experimental_prediction": [], "third_party_forecast": []
    }
    for row in public:
        grouped.setdefault(row["evidence_class"], []).append(row)
    return _serialise(
        {
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "groups": grouped,
            "drafts": drafts,
            "counts": {key: len(value) for key, value in grouped.items()},
            "note": (
                "Category A (official) is empty unless an authorised warning has been ingested and "
                "verified. NCI alerts are never labelled official warnings."
            ),
        }
    )


@alert_router.get("/{alert_id}")
def alert_detail(alert_id: str) -> Dict[str, Any]:
    bundle = Store(_dsn()).alert_bundle(alert_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="alert not found")
    return _serialise(bundle)


# ------------------------------------------------------------ notifications


@notification_router.get("/summary")
def notification_summary() -> Dict[str, Any]:
    store = Store(_dsn())
    data = store.notification_summary()
    providers = notify.channel_providers()
    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "channels": [
            {
                "channel": channel,
                "provider_configured": bool(provider),
                "provider": provider,
                "status": "available" if provider else "not configured",
            }
            for channel, provider in providers.items()
        ],
        **data,
        "note": (
            "Only in-app delivery is available without a provider. Email, SMS and WhatsApp rows are "
            "recorded as blocked with the reason until a provider is configured; nothing is reported "
            "as sent when it was not."
        ),
    }


class PreferenceBody(BaseModel):
    subscriber_ref: str = Field(min_length=3, max_length=120)
    channel: str = Field(pattern="^(in_app|email|sms|whatsapp)$")
    area_slugs: List[str] = Field(default_factory=list, max_length=36)
    hazards: List[str] = Field(default_factory=list, max_length=36)
    min_severity: str = Field(default="advisory", pattern="^(information|advisory|watch|warning)$")
    destination_hint: Optional[str] = Field(default=None, max_length=120)


def _require_operator(request: Request) -> str:
    supplied = request.headers.get("x-nci-operator-key")
    approver = os.environ.get("NCI_RISK_APPROVER_KEY", "").strip()
    reviewer = os.environ.get("NCI_RISK_REVIEWER_KEY", "").strip()
    if not supplied:
        raise HTTPException(status_code=401, detail="operator credential required")
    if not approver and not reviewer:
        raise HTTPException(
            status_code=503,
            detail="No operator credential is configured; preference writes are refused.",
        )
    if approver and hmac.compare_digest(supplied, approver):
        return "alert_approver"
    if reviewer and hmac.compare_digest(supplied, reviewer):
        return "alert_reviewer"
    raise HTTPException(status_code=403, detail="operator credential not recognised")


@notification_router.post("/preferences")
def save_preference(body: PreferenceBody, request: Request) -> Dict[str, Any]:
    _require_operator(request)
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        row = conn.execute(
            """
            insert into public.notification_preferences
              (subscriber_ref, channel, destination_hint, area_slugs, hazards, min_severity)
            values (%s, %s, %s, %s, %s, %s)
            on conflict (subscriber_ref, channel) do update set
              destination_hint = excluded.destination_hint,
              area_slugs = excluded.area_slugs,
              hazards = excluded.hazards,
              min_severity = excluded.min_severity,
              updated_at = now()
            returning subscriber_ref, channel, area_slugs, hazards, min_severity, verified
            """,
            (
                body.subscriber_ref,
                body.channel,
                body.destination_hint,
                body.area_slugs,
                body.hazards,
                body.min_severity,
            ),
        ).fetchone()
    return {
        "saved": True,
        "preference": _serialise(dict(row)),
        "note": "A new preference is unverified; delivery stays blocked until verification.",
    }


# -------------------------------------------------------- official warnings


@official_router.get("")
def official_warnings() -> Dict[str, Any]:
    store = Store(_dsn())
    rows = store.official_warnings(verified_only=True)
    return {
        "items": _serialise(rows),
        "total": len(rows),
        "note": (
            "No official warning feed or agreement is held, so this register is empty by design. "
            "An NCI alert is never represented as an official warning."
        ),
    }
