"""Early-warning rules and the alert lifecycle.

Two hard rules are enforced in code, not documentation:

* An NCI-generated alert can never be `published` without a recorded human
  approval, and the approver cannot be the actor that created it.
* `emergency` cannot be produced by this engine at all; it is reserved for an
  authorised institution and the database refuses it for non-official evidence.

`decide()` implements event grouping and de-duplication: a continuing drought
keeps one alert key and is escalated or de-escalated rather than duplicated.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Optional

ALERT_LEVELS = ("information", "advisory", "watch", "warning", "emergency")
LEVEL_RANK = {level: index for index, level in enumerate(ALERT_LEVELS)}
NCI_MAX_LEVEL = "warning"

STATUSES = ("draft", "under_review", "approved", "published", "expired", "cancelled", "rejected")

ROLE_PERMISSIONS: Dict[str, set] = {
    "alert_reviewer": {"submit", "approve", "reject", "revise"},
    "alert_approver": {"publish", "expire", "cancel", "approve", "reject"},
    "system_admin": {"submit", "approve", "reject", "publish", "expire", "cancel", "revise"},
}

TRANSITIONS: Dict[str, Dict[str, str]] = {
    "draft": {"submit": "under_review", "cancel": "cancelled"},
    "under_review": {"approve": "approved", "reject": "rejected", "cancel": "cancelled"},
    "approved": {"publish": "published", "revise": "under_review", "cancel": "cancelled"},
    "published": {"expire": "expired", "cancel": "cancelled", "revise": "under_review"},
    "expired": {},
    "cancelled": {},
    "rejected": {},
}


def _now(now: Optional[datetime]) -> datetime:
    return now or datetime.now(timezone.utc)


def drought_candidate(
    assessment: dict,
    *,
    area_scope: str,
    valid_from: datetime,
    valid_to: datetime,
) -> Optional[dict]:
    """Turn a drought-monitoring status into an alert candidate, if warranted."""
    if not assessment.get("available") or assessment.get("status") not in {"watch", "warning"}:
        return None
    severity = "warning" if assessment["status"] == "warning" else "watch"
    spi3 = assessment["spi"].get(3)
    persistence = assessment["persistence"]["months"]
    return {
        "alert_key": f"prolonged_rainfall_deficit:{area_scope}",
        "hazard_id": "prolonged_rainfall_deficit",
        "area_scope": area_scope,
        "severity": severity,
        "title": f"{severity.capitalize()}: rainfall deficit persists near {area_scope}",
        "summary": (
            f"SPI-3 is {spi3:.2f} for {assessment['period']} ({assessment['drought_class']}), "
            f"with a deficit persisting for {persistence} month(s). This is a meteorological "
            "indicator at a coarse grid cell, not a drought declaration or an impact assessment."
        ),
        "evidence_class": "nci_analysis",
        "evidence": {
            "spi": assessment.get("spi"),
            "classes": assessment.get("classes"),
            "persistence": assessment.get("persistence"),
            "reasons": assessment.get("reasons"),
            "period": assessment.get("period"),
        },
        "triggering_indicator": "spi_3",
        "trigger_threshold": "SPI-3 <= -1.00 (watch); <= -1.50 or 3+ months (warning)",
        "confidence_note": assessment.get("confidence_reason", "limited"),
        "recommended_action": None,
        "issuing_authority": "NCI (Nyeri Climate Intelligence)",
        "requires_review": True,
        "created_by": "nci-risk-engine",
        "valid_from": valid_from,
        "valid_to": valid_to,
    }


def event_candidate(
    event: dict,
    *,
    area_scope: str,
    valid_from: datetime,
    valid_to: datetime,
) -> dict:
    """Turn a detected extreme event into an alert candidate.

    Extreme rainfall is an advisory at most: it is not a flood observation, so
    it is never raised to warning by this rule.
    """
    severity = "advisory" if event["hazard_id"] == "extreme_daily_rainfall" else "information"
    return {
        "alert_key": f"{event['hazard_id']}:{area_scope}:{event['start_date']}",
        "hazard_id": event["hazard_id"],
        "area_scope": area_scope,
        "severity": severity,
        "title": f"Detected {event['event_type'].replace('_', ' ')} near {area_scope}",
        "summary": (
            f"{event['event_type'].replace('_', ' ')} from {event['start_date']} to "
            f"{event['end_date']} ({event['duration_days']} day(s)), peak "
            f"{event['peak_value']} {event['unit']}. Detected from historical reanalysis, "
            "not an official warning and not a flood forecast."
        ),
        "evidence_class": "nci_analysis",
        "evidence": event.get("evidence", {}),
        "triggering_indicator": event["hazard_id"],
        "trigger_threshold": f"{event['threshold_value']} {event['unit']}",
        "confidence_note": event.get("quality_note", "coarse reanalysis; not validated against observations"),
        "recommended_action": None,
        "issuing_authority": "NCI (Nyeri Climate Intelligence)",
        "requires_review": True,
        "created_by": "nci-risk-engine",
        "valid_from": valid_from,
        "valid_to": valid_to,
    }


def decide(existing: Optional[dict], candidate: dict) -> dict:
    """De-duplicate a continuing event and choose create/escalate/de-escalate."""
    if existing is None:
        return {"action": "create", "reason": "no alert exists for this event key"}
    if existing.get("status") in {"expired", "cancelled", "rejected"}:
        return {"action": "reopen", "reason": f"previous alert was {existing['status']}"}

    current = existing.get("severity", "information")
    if current not in LEVEL_RANK or candidate["severity"] not in LEVEL_RANK:
        raise ValueError("unknown alert severity")
    if LEVEL_RANK[candidate["severity"]] > LEVEL_RANK[current]:
        return {"action": "escalate", "reason": f"{current} -> {candidate['severity']}"}
    if LEVEL_RANK[candidate["severity"]] < LEVEL_RANK[current]:
        return {"action": "de-escalate", "reason": f"{current} -> {candidate['severity']}"}
    return {"action": "reaffirm", "reason": "same event and severity; no duplicate alert is created"}


def transition(
    alert: dict,
    action: str,
    *,
    actor: str,
    actor_role: str,
    note: Optional[str] = None,
    now: Optional[datetime] = None,
) -> dict:
    """Validate a lifecycle action and return the resulting state and audit entry."""
    moment = _now(now)
    status = alert.get("status")
    if status not in TRANSITIONS:
        raise ValueError(f"unknown alert status {status!r}")
    allowed_actions = TRANSITIONS[status]
    if action not in allowed_actions:
        return {
            "allowed": False,
            "reason": f"action {action!r} is not permitted from status {status!r}",
            "status": status,
        }
    permissions = ROLE_PERMISSIONS.get(actor_role, set())
    if action not in permissions:
        return {
            "allowed": False,
            "reason": f"role {actor_role!r} may not perform {action!r}",
            "status": status,
        }
    if action in {"approve", "publish"} and alert.get("requires_review") and actor == alert.get("created_by"):
        return {
            "allowed": False,
            "reason": "separation of duties: the actor that created an NCI alert cannot approve or publish it",
            "status": status,
        }
    if action == "publish" and alert.get("evidence_class") != "official_warning" and not alert.get("approved_by"):
        return {
            "allowed": False,
            "reason": "an NCI alert cannot be published without a recorded approval",
            "status": status,
        }
    if action == "publish" and alert.get("severity") == "emergency":
        return {
            "allowed": False,
            "reason": "emergency severity is reserved for an authorised institution",
            "status": status,
        }

    next_status = allowed_actions[action]
    updates: Dict[str, object] = {"status": next_status}
    if action == "approve":
        updates.update({"approved_by": actor, "approved_at": moment})
    elif action == "publish":
        updates.update({"published_at": moment, "issued_at": moment})
    elif action == "expire":
        updates.update({"expired_at": moment})
    elif action == "cancel":
        updates.update({"cancelled_at": moment})

    return {
        "allowed": True,
        "status": next_status,
        "updates": updates,
        "audit": {
            "occurred_at": moment.isoformat(),
            "actor": actor,
            "actor_role": actor_role,
            "action": action,
            "from_status": status,
            "to_status": next_status,
            "note": note,
        },
    }
