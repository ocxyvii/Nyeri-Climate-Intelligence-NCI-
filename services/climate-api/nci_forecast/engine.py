"""Detection run: evaluate rules, draft alerts, record every outcome.

A detection run never publishes. It writes `draft` alerts that must pass the
Stage 06 review and approval workflow before they can appear in the public feed.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import psycopg
from psycopg.rows import dict_row

from . import compare, warnings
from .specs import DETECTION_MODELS
from .store import Store


def _load_spi(dsn: str) -> Dict[str, Dict[str, Any]]:
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        rows = conn.execute(
            """
            select distinct on (site)
                   site, period_label, period_end, value, detail->>'category' as category
            from public.indicator_results
            where indicator_id = 'spi_3'
            order by site, period_end desc nulls last, computed_at desc
            """
        ).fetchall()
    return {
        row["site"]: {
            "value": float(row["value"]) if row["value"] is not None else None,
            "category": row["category"],
            "period_label": row["period_label"],
            "period_end": row["period_end"],
            "admin_area_id": None,
        }
        for row in rows
    }


def _promote(store: Store, evaluation_id: str, detection: warnings.Detection) -> Dict[str, Any]:
    candidate = {
        "alert_key": detection.alert_key,
        "hazard_id": detection.hazard_id,
        "area_scope": detection.area_scope,
        "admin_area_id": detection.admin_area_id,
        "severity": detection.severity,
        "title": detection.title,
        "summary": detection.summary,
        "evidence_class": detection.evidence_class,
        "evidence": detection.evidence,
        "triggering_indicator": detection.rule_id,
        "trigger_threshold": detection.trigger_threshold,
        "confidence_note": detection.confidence_note,
        "recommended_action": detection.recommended_action,
        "issuing_authority": "NCI (Nyeri Climate Intelligence) — not an official warning",
        "created_by": "nci-forecast-detector",
        "valid_from": detection.valid_from,
        "valid_to": detection.valid_to,
        "rule_id": detection.rule_id,
        "evaluation_id": evaluation_id,
    }

    existing = store.active_alert(detection.alert_key)
    signal = detection.as_signal()
    if existing is None:
        alert_id = store.create_alert(candidate)
        signal.update({"alert_id": alert_id, "outcome": "alert_created"})
        store.record_signal(evaluation_id, signal)
        return {"outcome": "alert_created", "alert_id": alert_id}

    if existing["severity"] == detection.severity:
        signal.update(
            {
                "alert_id": str(existing["id"]),
                "outcome": "reaffirmed",
                "reason": f"same event and severity {detection.severity}; no duplicate alert",
            }
        )
        store.record_signal(evaluation_id, signal)
        return {"outcome": "reaffirmed", "alert_id": str(existing["id"])}

    if existing["status"] in {"draft", "under_review"}:
        # Replace an unreviewed draft: it is not public and its evidence is stale.
        alert_id = store.supersede_alert(str(existing["id"]), candidate)
        reason = f"superseded unreviewed {existing['status']} alert ({existing['severity']} -> {detection.severity})"
    else:
        # An approved or published alert is never silently expired. A new
        # revision is drafted and the previous one stands until an approver acts.
        alert_id = store.create_alert(candidate, supersedes_id=str(existing["id"]))
        reason = (
            f"new revision drafted ({existing['severity']} -> {detection.severity}); "
            f"the {existing['status']} alert remains until a reviewer expires or cancels it"
        )
    signal.update({"alert_id": alert_id, "outcome": "alert_created", "reason": reason})
    store.record_signal(evaluation_id, signal)
    return {"outcome": "alert_created", "alert_id": alert_id, "reason": reason, "escalation": True}


def _expire_finished(store: Store, now: datetime) -> int:
    with store.connection() as conn:
        rows = conn.execute(
            """
            update public.alerts
            set status = 'expired', expired_at = %s
            where status in ('draft', 'under_review', 'approved', 'published')
              and valid_to < %s
              and evidence_class <> 'official_warning'
            returning id
            """,
            (now, now),
        ).fetchall()
    return len(rows)


def evaluate(store: Optional[Store] = None, *, dsn: Optional[str] = None, now: Optional[datetime] = None) -> Dict[str, Any]:
    if store is None:
        if dsn is None:
            from nci_live.config import load_settings

            dsn = load_settings().require_database()
        store = Store(dsn)
    moment = now or datetime.now(timezone.utc)
    evaluation_id = store.start_evaluation()

    try:
        model_summaries = compare.build(store=store, now=moment)["models"]
        spi = _load_spi(store.dsn)
        detections = warnings.detect(
            model_summaries,
            spi,
            moment,
            detection_models=DETECTION_MODELS,
        )
        outcomes: List[Dict[str, Any]] = []
        for detection in detections:
            outcome = _promote(store, evaluation_id, detection)
            outcome.update({"rule_id": detection.rule_id, "area": detection.area_scope,
                            "severity": detection.severity})
            outcomes.append(outcome)

        expired = _expire_finished(store, moment)
        created = sum(1 for item in outcomes if item["outcome"] == "alert_created")
        reaffirmed = sum(1 for item in outcomes if item["outcome"] == "reaffirmed")
        suppressed = sum(1 for item in outcomes if item["outcome"] == "suppressed")

        model_status = [
            {
                "model_key": model["model_key"],
                "has_values": model["has_values"],
                "run_label": model["run_label"],
            }
            for model in model_summaries
        ]
        store.finish_evaluation(
            evaluation_id,
            status="succeeded",
            rules_evaluated=6,
            candidates=len(detections),
            alerts_created=created,
            alerts_reaffirmed=reaffirmed,
            signals_suppressed=suppressed,
            details={
                "models": model_status,
                "detections": outcomes,
                "alerts_expired": expired,
                "unavailable_rules": list(warnings.UNAVAILABLE_RULES),
                "thresholds": {
                    "heavy_rain_24h_mm": warnings.HEAVY_RAIN_24H_MM,
                    "very_heavy_rain_24h_mm": warnings.VERY_HEAVY_RAIN_24H_MM,
                    "flood_concern_72h_mm": warnings.FLOOD_CONCERN_72H_MM,
                    "gale_ms": warnings.GALE_MS,
                    "storm_ms": warnings.STORM_MS,
                    "dry_week_mm": warnings.DRY_WEEK_MM,
                    "spi_advisory": warnings.SPI_ADVISORY,
                },
            },
        )
        return {
            "evaluation_id": evaluation_id,
            "status": "succeeded",
            "rules_evaluated": 6,
            "detections": len(detections),
            "alerts_created": created,
            "alerts_reaffirmed": reaffirmed,
            "alerts_expired": expired,
            "outcomes": outcomes,
            "models": model_status,
            "checked_at": moment.isoformat(),
        }
    except Exception as exc:  # noqa: BLE001 - recorded, then re-raised to the caller
        try:
            store.finish_evaluation(evaluation_id, status="failed", error=f"{type(exc).__name__}: {exc}"[:2000])
        except Exception:  # pragma: no cover
            pass
        raise


def latest_evaluation(dsn: str) -> Optional[Dict[str, Any]]:
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        row = conn.execute(
            "select * from public.warning_evaluations order by started_at desc limit 1"
        ).fetchone()
        if row is None:
            return None
        signals = conn.execute(
            """
            select rule_id, hazard_id, area_scope, severity, confidence, outcome, reason, alert_id,
                   evidence, valid_from, valid_to, detected_at
            from public.hazard_signals where evaluation_id = %s order by detected_at
            """,
            (row["id"],),
        ).fetchall()
    return {"evaluation": dict(row), "signals": [dict(signal) for signal in signals]}
