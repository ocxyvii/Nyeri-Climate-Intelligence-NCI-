"""Verify published alerts against later evidence.

An alert is never marked correct because it was published. Verification requires
an independent observation of the same hazard, in the same area and validity
period. When that evidence is absent the result is `insufficient_evidence`, not
a false alarm and not a success.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from .store import Store
from .types import Finding

MIN_VERIFIED_ALERTS = 10

HAZARD_VARIABLES = {
    "extreme_daily_rainfall": ("PRECTOTCORR", "max"),
    "heavy_5day_rainfall": ("PRECTOTCORR", "sum"),
    "strong_wind": (None, "gust"),  # WS2M is mean wind, not a gust; cannot verify
    "extreme_heat_event": ("T2M_MAX", "max"),
    "cold_extreme": ("T2M_MIN", "min"),
}


def _slug(area: str) -> str:
    return area.lower().replace(" ", "-").replace("/", "-")


def _threshold_mm(text: str) -> Optional[float]:
    match = re.search(r"(\d+(?:\.\d+)?)\s*mm", text or "")
    return float(match.group(1)) if match else None


def _has_observation(store: Store, variable: str) -> bool:
    with store.connection() as conn:
        row = conn.execute(
            """
            select 1 from public.data_observations
            where variable = %s and value_kind in ('reanalysis', 'observation')
            limit 1
            """,
            (variable,),
        ).fetchone()
    return row is not None


def _observed_extreme(
    store: Store, variable: str, area: str, start: datetime, end: datetime, aggregate: str
) -> Optional[float]:
    fn = {"max": "max", "min": "min", "sum": "sum"}.get(aggregate)
    if not fn:
        return None
    with store.connection() as conn:
        row = conn.execute(
            f"""
            select {fn}(value) as value from public.data_observations
            where variable = %s and location_slug = %s
              and value_kind in ('reanalysis', 'observation')
              and observed_at >= %s and observed_at <= %s
            """,
            (variable, area, start, end),
        ).fetchone()
    return float(row["value"]) if row and row["value"] is not None else None


def _classification(
    store: Store, alert: Dict[str, Any]
) -> Tuple[str, Optional[bool], str, str, Dict[str, Any]]:
    hazard = alert["hazard_id"]
    variable, aggregate = HAZARD_VARIABLES.get(hazard, (None, None))
    area = _slug(alert["area_scope"])
    if variable is None:
        return (
            "insufficient_evidence", None,
            "unknown", "unknown",
            {
                "reason": (
                    "No independent observation of this hazard is stored. "
                    + ("NASA POWER WS2M is a daily mean wind, not a gust, so it cannot verify a gust threshold."
                       if hazard == "strong_wind" else "The required evidence type is not held.")
                )
            },
        )
    if not _has_observation(store, variable):
        return (
            "insufficient_evidence", None, "unknown", "unknown",
            {"reason": f"No independent {variable} observation is stored for the alert period."},
        )

    observed = _observed_extreme(
        store, variable, area, alert["valid_from"], alert["valid_to"], aggregate or "max"
    )
    if observed is None:
        return (
            "insufficient_evidence", None, "unknown", "unknown",
            {"reason": f"No {variable} record matches area {area} and the alert validity period."},
        )

    threshold = _threshold_mm(alert.get("trigger_threshold") or "")
    if threshold is None:
        return (
            "insufficient_evidence", None, "unknown", "unknown",
            {"observed": observed, "reason": "The trigger threshold could not be parsed into a comparable unit."},
        )

    occurred = observed >= threshold
    return (
        "correct_detection" if occurred else "false_alarm",
        occurred,
        "appropriate",
        "appropriate",
        {
            "observed": observed,
            "threshold": threshold,
            "aggregation": aggregate,
            "variable": variable,
            "area": area,
            "note": (
                "The observation is an independent reanalysis value at the same coarse area; "
                "it does not establish ward-level or impact-level occurrence."
            ),
        },
    )


def run_alert_verification(store: Store, run_id: str) -> Tuple[List[Finding], Dict[str, Any]]:
    with store.connection() as conn:
        alerts = conn.execute(
            """
            select id, alert_key, hazard_id, area_scope, severity, status, title,
                   trigger_threshold, valid_from, valid_to, published_at, expired_at
            from public.alerts
            where status in ('published', 'expired', 'cancelled')
            order by published_at desc nulls last
            """
        ).fetchall()

    if not alerts:
        findings = [
            Finding(
                "alert", "alerts.published", "missing", "medium",
                "No published, expired or cancelled alert is stored, so alert verification has no sample.",
                "alert", None,
            )
        ]
        return findings, {"alerts": 0, "verified": 0, "classification": {}, "metrics_withheld": True}

    counts: Dict[str, int] = {}
    records = []
    for alert in alerts:
        classification, occurred, geography, timing, evidence = _classification(store, alert)
        counts[classification] = counts.get(classification, 0) + 1
        records.append(
            {
                "alert_id": str(alert["id"]),
                "alert_key": alert["alert_key"],
                "hazard": alert["hazard_id"],
                "classification": classification,
            }
        )
        with store.connection() as conn:
            conn.execute(
                """
                insert into public.alert_verifications
                  (alert_id, verification_run_id, verification_source, outcome,
                   lead_time_hours, verified_by, notes, evidence, classification,
                   geographic_assessment, timing_assessment)
                values (%s, %s, %s, %s, %s, 'nci-verify', %s, %s::jsonb, %s, %s, %s)
                """,
                (
                    alert["id"],
                    run_id,
                    "NCI verification framework (independent stored evidence)",
                    "observed" if occurred else "not_observed" if occurred is False else "unknown",
                    None,
                    evidence.get("reason") or evidence.get("note"),
                    __import__("json").dumps(evidence, default=str),
                    classification,
                    geography,
                    timing,
                ),
            )

    verified = sum(
        count for key, count in counts.items()
        if key in {"correct_detection", "false_alarm", "missed_event"}
    )
    metrics = {
        "alerts_seen": len(alerts),
        "verified": verified,
        "insufficient_evidence": counts.get("insufficient_evidence", 0),
        "correct_detection": counts.get("correct_detection", 0),
        "false_alarm": counts.get("false_alarm", 0),
        "missed_event": counts.get("missed_event", 0),
        "probability_of_detection": None,
        "false_alarm_ratio": None,
    }
    if verified >= MIN_VERIFIED_ALERTS:
        metrics["probability_of_detection"] = round(
            counts.get("correct_detection", 0) / verified, 3
        )
        metrics["false_alarm_ratio"] = round(
            counts.get("false_alarm", 0) / max(1, counts.get("correct_detection", 0)
                                               + counts.get("false_alarm", 0)), 3
        )

    findings = [
        Finding(
            "alert", "alerts.sample", "warning" if verified < MIN_VERIFIED_ALERTS else "pass",
            "medium" if verified < MIN_VERIFIED_ALERTS else "info",
            (
                f"{len(alerts)} alert(s) reviewed; {verified} have independent verification. "
                f"At least {MIN_VERIFIED_ALERTS} verified alerts are required before warning metrics are published."
                if verified < MIN_VERIFIED_ALERTS
                else f"{verified} alerts have independent verification; metrics are computed."
            ),
            "alert", None,
            metrics,
        ),
        Finding(
            "alert", "alerts.insufficient_evidence", "warning" if metrics["insufficient_evidence"] else "pass",
            "low" if metrics["insufficient_evidence"] else "info",
            (
                f"{metrics['insufficient_evidence']} alert(s) cannot be verified with stored evidence. "
                "They are not counted as correct or incorrect."
                if metrics["insufficient_evidence"]
                else "Every reviewed alert has sufficient evidence for a classification."
            ),
            "alert", None,
            {"records": records},
        ),
        Finding(
            "alert", "alerts.missed_events", "missing", "low",
            "Missed events are not yet assessed because no independent event catalogue is stored. "
            "This is a gap, not a zero count.",
            "alert", None,
            {"reason": "No independent event catalogue; a silence-based false-alarm rate would be invalid."},
        ),
    ]
    return findings, {
        "alerts": len(alerts),
        "verified": verified,
        "classification": counts,
        "metrics_withheld": verified < MIN_VERIFIED_ALERTS,
    }
