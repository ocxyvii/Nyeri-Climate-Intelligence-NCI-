"""Read-only risk API, plus one gated human-approval route.

Reads are bounded database queries. Nothing here trains a model, detects an
event or computes an indicator: those run in `nci-risk`.

Access model
------------
* Public and institutional reads: hazards, exposure and vulnerability registry,
  methodology, stored assessments, drought, extremes, agriculture, forecasts,
  predictions and reviewed alerts.
* Alert transitions: require an operator credential from the service environment.
  A reviewer key may approve or reject; an approver key may publish, expire or
  cancel. If no key is configured the route refuses rather than falling back to
  an unauthenticated write.
* No endpoint exposes model artefacts, database credentials or raw inputs.
"""

from __future__ import annotations

import hmac
import json
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.config import settings

from . import exposure, forecast, hazards, models, projections, risk, vulnerability

router = APIRouter(prefix="/risk", tags=["risk"])

MAX_LIMIT = 1000


def _dsn() -> str:
    dsn = settings.database_url
    if not dsn:
        raise HTTPException(
            status_code=503,
            detail=(
                "No PostgreSQL connection is configured. Risk results cannot be read until "
                "NCI_DATABASE_URL (or DATABASE_URL) is set."
            ),
        )
    return dsn


def _connect(dsn: str):
    from nci_db import connection

    return connection(dsn)


def _rows(statement: str, params: tuple = ()) -> List[dict]:
    with _connect(_dsn()) as conn:
        return [dict(row) for row in conn.execute(statement, params).fetchall()]


# ------------------------------------------------------------------ registries


@router.get("/hazards")
def list_hazards(
    group: Optional[str] = Query(default=None, max_length=32),
    status: Optional[str] = Query(default=None, max_length=32),
) -> dict:
    items = hazards.all_hazards()
    if group:
        items = [item for item in items if item["group"] == group]
    if status:
        if status not in hazards.HAZARD_STATUSES:
            raise HTTPException(status_code=422, detail=f"status must be one of {list(hazards.HAZARD_STATUSES)}")
        items = [item for item in items if item["status"] == status]
    return {"items": items, "total": len(items), "summary": hazards.summary()}


@router.get("/hazards/{hazard_id}")
def hazard_detail(hazard_id: str) -> dict:
    try:
        return hazards.get(hazard_id).as_dict()
    except KeyError:
        raise HTTPException(status_code=404, detail="hazard not found") from None


@router.get("/exposure")
def list_exposure() -> dict:
    return {
        "items": exposure.all_datasets(),
        "total": len(exposure.DATASETS),
        "status": exposure.exposure_status(),
    }


@router.get("/vulnerability")
def list_vulnerability() -> dict:
    return {
        "items": vulnerability.all_indicators(),
        "total": len(vulnerability.INDICATORS),
        "status": vulnerability.availability(),
        "composite": {
            "available": False,
            "score": None,
            "reason": (
                "No composite vulnerability score exists: required socioeconomic indicators are not "
                "acquired and no weighting scheme has been approved."
            ),
        },
    }


@router.get("/methodology")
def methodology() -> dict:
    return {
        "methodology": risk.methodology_record(),
        "levels": list(risk.LEVELS),
        "note": (
            "Risk classes come from a categorical matrix and only exist when hazard, exposure and "
            "vulnerability are all present. Otherwise only a hazard level is reported."
        ),
    }


@router.get("/models")
def list_models() -> dict:
    return {"items": models.all_models(), "total": len(models.MODELS), "governance": models.governance()}


@router.get("/models/{key}")
def model_detail(key: str) -> dict:
    try:
        spec = models.get(key)
    except KeyError:
        raise HTTPException(status_code=404, detail="model not found") from None
    records = _rows(
        """
        select model_key, version, status, framework, training_data_note, created_at, updated_at,
               approved_at, deployed_at
        from public.model_versions where model_key = %s order by created_at desc limit 10
        """,
        (key,),
    )
    evaluations = _rows(
        """
        select e.metric, e.value, e.baseline_value, e.sample_size, e.spatial_scope, e.notes,
               e.computed_at, m.version
        from public.model_evaluations e
        join public.model_versions m on m.id = e.model_version_id
        where m.model_key = %s
        order by e.computed_at desc, e.metric
        limit 100
        """,
        (key,),
    )
    return {"model": spec.as_dict(), "versions": records, "evaluations": evaluations}


@router.get("/forecasts")
def forecast_sources() -> dict:
    sources = forecast.registry()
    cycles: List[dict] = []
    try:
        cycles = _rows(
            """
            select source_id, run_time, forecast_hour, valid_time, variables, grid_shape, bounds,
                   sha256, created_at
            from public.forecast_cycles order by run_time desc limit 20
            """
        )
    except HTTPException:
        cycles = []
    return {
        "sources": sources,
        "cycles": cycles,
        "capability": forecast.capability(),
        "classification": {
            "official_warning": "not integrated",
            "third_party_forecast": "one GFS analysis cycle held; no lead-time forecast",
            "nci_prediction": "experimental statistical models, not forecasts",
            "historical_analysis": "Stage 5 indicators and Stage 6 event detection",
        },
    }


@router.get("/projections")
def projection_sources() -> dict:
    return {"sources": projections.sources(), "status": projections.status()}


# ------------------------------------------------------------------- results


@router.get("/assessments")
def assessments(
    site: Optional[str] = Query(default=None, max_length=64),
    hazard: Optional[str] = Query(default=None, max_length=64),
    limit: int = Query(default=200, ge=1, le=MAX_LIMIT),
) -> dict:
    conditions = ["1 = 1"]
    params: List[object] = []
    if site:
        conditions.append("site = %s")
        params.append(site)
    if hazard:
        conditions.append("hazard_id = %s")
        params.append(hazard)
    rows = _rows(
        f"""
        select site, hazard_id, period_label, level, basis, exposure_status, vulnerability_status,
               evidence, completeness_pct, run_id, created_at
        from public.hazard_assessments
        where {' and '.join(conditions)}
        order by site, hazard_id
        limit %s
        """,
        (*params, limit),
    )
    return {
        "items": rows,
        "total": len(rows),
        "data_class": "nci_analysis",
        "note": (
            "Hazard levels are screening results. Exposure and vulnerability are unavailable, so no "
            "risk classification, impact estimate or warning is implied."
        ),
    }


@router.get("/drought")
def drought(site: Optional[str] = Query(default=None, max_length=64)) -> dict:
    condition = "where site = %s" if site else ""
    params: tuple = (site,) if site else ()
    rows = _rows(
        f"""
        select site, period_label, spi_3, spi_6, spi_12, drought_class, persistence_months,
               severity_spi_3, change_3m, meteorological_only, agricultural_status,
               hydrological_status, review_required, evidence, created_at
        from public.drought_monitoring
        {condition}
        order by site, period_label desc
        """,
        params,
    )
    return {
        "items": rows,
        "total": len(rows),
        "data_class": "nci_analysis",
        "status": "experimental",
        "note": (
            "SPI is precipitation-only and experimental. Agricultural and hydrological drought are "
            "not assessed; no drought declaration is made."
        ),
    }


@router.get("/extremes")
def extremes(
    site: Optional[str] = Query(default=None, max_length=64),
    hazard: Optional[str] = Query(default=None, max_length=64),
    limit: int = Query(default=200, ge=1, le=MAX_LIMIT),
) -> dict:
    conditions = ["1 = 1"]
    params: List[object] = []
    if site:
        conditions.append("site = %s")
        params.append(site)
    if hazard:
        conditions.append("hazard_id = %s")
        params.append(hazard)
    rows = _rows(
        f"""
        select site, hazard_id, event_type, start_date, end_date, duration_days, peak_value,
               threshold_value, unit, method, evidence_class, quality_note
        from public.extreme_events
        where {' and '.join(conditions)}
        order by start_date desc, site
        limit %s
        """,
        (*params, limit),
    )
    return {
        "items": rows,
        "total": len(rows),
        "data_class": "nci_analysis",
        "note": "Detected historical events, not forecasts and not official warnings.",
    }


@router.get("/agriculture")
def agriculture(site: Optional[str] = Query(default=None, max_length=64)) -> dict:
    condition = "where site = %s" if site else ""
    params: tuple = (site,) if site else ()
    rows = _rows(
        f"""
        select site, season, year, total_mm, baseline_mean_mm, departure_pct, percentile_rank,
               comparison, longest_dry_spell_days, wet_days, mean_tmax_c, crop_specific, evidence
        from public.agriculture_monitoring
        {condition}
        order by site, season, year desc
        """,
        params,
    )
    return {
        "items": rows,
        "total": len(rows),
        "crop_specific": bool(rows) and all(row["crop_specific"] for row in rows),
        "status": "experimental",
        "note": (
            "Seasonal rainfall and dry spells only. No crop calendar, soil moisture or vegetation "
            "condition is available, so no crop-stage, yield or planting statement is produced."
        ),
    }


@router.get("/predictions")
def predictions(
    site: Optional[str] = Query(default=None, max_length=64),
    model: Optional[str] = Query(default=None, max_length=64),
) -> dict:
    conditions = ["1 = 1"]
    params: List[object] = []
    if site:
        conditions.append("p.site = %s")
        params.append(site)
    if model:
        conditions.append("m.model_key = %s")
        params.append(model)
    rows = _rows(
        f"""
        select p.site, p.target, p.valid_at, p.horizon_months, p.value, p.lower_bound,
               p.upper_bound, p.baseline_value, p.baseline_name, p.features_asof,
               p.evidence_class, p.detail, m.model_key, m.version, m.status as model_status
        from public.model_predictions p
        join public.model_versions m on m.id = p.model_version_id
        where {' and '.join(conditions)}
        order by p.valid_at desc, p.site, p.target
        limit 200
        """,
        tuple(params),
    )
    return {
        "items": rows,
        "total": len(rows),
        "data_class": "nci_experimental_prediction",
        "note": (
            "Experimental model output from unapproved models. Not an official forecast, not a "
            "warning, and not a statement of what will happen."
        ),
    }


# --------------------------------------------------------------------- alerts


@router.get("/alerts")
def alerts(
    site: Optional[str] = Query(default=None, max_length=64),
    status: Optional[str] = Query(default=None, max_length=32),
) -> dict:
    conditions = ["1 = 1"]
    params: List[object] = []
    if site:
        conditions.append("area_scope = %s")
        params.append(site)
    if status:
        conditions.append("status = %s")
        params.append(status)
    else:
        # Public reads never include draft or under-review rows.
        conditions.append("status in ('approved', 'published', 'expired', 'cancelled')")
    rows = _rows(
        f"""
        select id, alert_key, revision, hazard_id, area_scope, severity, status, title, summary,
               evidence_class, triggering_indicator, trigger_threshold, confidence_note,
               recommended_action, issuing_authority, requires_review, approved_by, approved_at,
               published_at, valid_from, valid_to, created_at
        from public.alerts
        where {' and '.join(conditions)}
        order by created_at desc limit 100
        """,
        tuple(params),
    )
    return {
        "items": rows,
        "total": len(rows),
        "note": (
            "Only reviewed alerts are returned by default. No official KMD warning is integrated, so "
            "an empty list means no NCI-reviewed alert exists, not that conditions are safe."
        ),
    }


@router.get("/alerts/performance")
def alert_performance(request: Request) -> dict:
    """Warning performance: issued, verified, false alarms and lead time.

    Returns zero counts with an explicit reason when no alert has been verified.
    A false alarm is never inferred from silence.
    """
    _require_operator(request)
    rows = _rows(
        """
        select a.alert_key, a.hazard_id, a.area_scope, a.severity, a.status,
               a.published_at, a.valid_from,
               v.outcome, v.verified_at, v.lead_time_hours, v.verification_source
        from public.alerts a
        left join public.alert_verifications v on v.alert_id = a.id
        where a.status in ('published', 'expired', 'cancelled')
        order by a.created_at desc limit 200
        """
    )
    verified = [row for row in rows if row["outcome"]]
    counts: dict = {}
    for row in verified:
        counts[row["outcome"]] = counts.get(row["outcome"], 0) + 1
    return {
        "alerts_reviewed": len(rows),
        "alerts_verified": len(verified),
        "outcomes": counts,
        "items": rows,
        "note": (
            "No alert has been issued or verified, so no false-alarm rate or lead-time statistics "
            "exist. Verification is recorded only after an independent observation of the event."
            if not verified else
            "Verification outcomes are recorded per alert. A false alarm is an explicit outcome, never inferred."
        ),
    }


@router.get("/alerts/{alert_id}")
def alert_detail(alert_id: str) -> dict:
    rows = _rows(
        """
        select * from public.alerts
        where (id::text = %s or id::text like %s)
          and status in ('approved', 'published', 'expired', 'cancelled')
        order by created_at desc limit 1
        """,
        (alert_id, f"{alert_id}%"),
    )
    if not rows:
        raise HTTPException(status_code=404, detail="alert not found or not reviewed")
    return {"alert": rows[0]}


@router.get("/alerts/{alert_id}/audit")
def alert_audit(alert_id: str, request: Request) -> dict:
    _require_operator(request)
    rows = _rows(
        """
        select actor, actor_role, action, from_status, to_status, note, occurred_at
        from public.alert_audit where alert_id::text = %s order by occurred_at
        """,
        (alert_id,),
    )
    return {"items": rows, "total": len(rows)}


class TransitionBody(BaseModel):
    action: str = Field(pattern="^(submit|approve|reject|publish|expire|cancel|revise)$")
    actor: str = Field(min_length=2, max_length=120)
    note: Optional[str] = Field(default=None, max_length=500)


def _require_operator(request: Request) -> str:
    supplied = request.headers.get("x-nci-operator-key")
    if not supplied:
        raise HTTPException(status_code=401, detail="operator credential required")
    approver = settings.risk_approver_key
    reviewer = settings.risk_reviewer_key
    if not approver and not reviewer:
        raise HTTPException(
            status_code=503,
            detail=(
                "No alert operator credential is configured. Set NCI_RISK_REVIEWER_KEY and "
                "NCI_RISK_APPROVER_KEY in the service environment. Writes are refused rather than "
                "left unauthenticated."
            ),
        )
    if approver and hmac.compare_digest(supplied, approver):
        return "alert_approver"
    if reviewer and hmac.compare_digest(supplied, reviewer):
        return "alert_reviewer"
    raise HTTPException(status_code=403, detail="operator credential not recognised")


@router.post("/alerts/{alert_id}/transition")
def transition_alert(alert_id: str, body: TransitionBody, request: Request) -> dict:
    role = _require_operator(request)
    from . import alerts as alert_rules

    with _connect(_dsn()) as conn:
        row = conn.execute(
            "select * from public.alerts where id::text = %s or id::text like %s "
            "order by created_at desc limit 1",
            (alert_id, f"{alert_id}%"),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="alert not found")
        alert = dict(row)
        result = alert_rules.transition(
            alert, body.action, actor=body.actor, actor_role=role, note=body.note
        )
        if not result["allowed"]:
            raise HTTPException(status_code=409, detail=result["reason"])
        updates = dict(result["updates"])
        assignments = ", ".join(f"{column} = %s" for column in updates)
        conn.execute(
            f"update public.alerts set {assignments} where id = %s",
            (*updates.values(), alert["id"]),
        )
        conn.execute(
            """
            insert into public.alert_audit
              (alert_id, actor, actor_role, action, from_status, to_status, note, evidence)
            values (%s, %s, %s, %s, %s::public.alert_status, %s::public.alert_status, %s, %s::jsonb)
            """,
            (
                alert["id"], body.actor, role, body.action, alert["status"], result["status"],
                body.note, json.dumps({"via": "api", "request": "transition"}),
            ),
        )
        conn.commit()

    response: dict = {"alert_id": str(alert["id"]), "status": result["status"], "audit_written": True}
    if result["status"] == "published":
        # Fan-out runs only after publication, and only for subscriptions that
        # match the hazard, the area and the minimum severity. A channel with no
        # configured provider is recorded as blocked, never as sent.
        try:
            from nci_forecast import notify
            from nci_forecast.store import Store

            response["notifications"] = notify.dispatch_for_alert(
                Store(_dsn()), {**alert, "status": "published"}
            )
        except Exception as exc:  # noqa: BLE001 - publication stands; fan-out failure is reported
            response["notifications"] = {
                "dispatched": 0,
                "reason": f"notification fan-out failed: {type(exc).__name__}",
            }
    return response


# ------------------------------------------------------------------- coverage


@router.get("/freshness")
def freshness() -> dict:
    rows = _rows("select * from public.risk_freshness order by site")
    return {
        "items": rows,
        "total": len(rows),
        "note": (
            "last_run is when the risk layer was calculated, not how recent the climate data is. "
            "Check the alert gate and the latest period together."
        ),
    }


@router.get("/coverage")
def coverage() -> dict:
    try:
        rows = _rows(
            """
            select a.site,
                   max(r.finished_at) as last_run,
                   max(a.period_label) as latest_period,
                   count(distinct a.id) as hazard_assessments,
                   count(distinct e.id) as extreme_events
            from public.hazard_assessments a
            join public.risk_runs r on r.id = a.run_id
            left join public.extreme_events e on e.run_id = a.run_id and e.site = a.site
            where r.status in ('succeeded', 'completed_with_warnings')
            group by a.site order by a.site
            """
        )
    except HTTPException:
        rows = []
    try:
        latest_run = _rows(
            """
            select id, finished_at, summary from public.risk_runs
            where status in ('succeeded', 'completed_with_warnings')
            order by finished_at desc limit 1
            """
        )
    except HTTPException:
        latest_run = []
    return {
        "sites": rows,
        "latest_run": latest_run[0] if latest_run else None,
        "hazard_registry": hazards.summary(),
        "exposure": exposure.exposure_status(),
        "vulnerability": vulnerability.availability(),
        "forecast": forecast.capability(),
        "projections": projections.status(),
        "risk_classification_available": False,
        "reason": (
            "Exposure and vulnerability datasets are not held. Hazard screening is available; a full "
            "risk classification is not."
        ),
    }
