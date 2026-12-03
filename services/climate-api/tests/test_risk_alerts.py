"""Alert rules: de-duplication, escalation and the approval lifecycle."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from nci_risk import alerts


NOW = datetime(2026, 11, 28, tzinfo=timezone.utc)


def candidate(severity: str = "watch", key: str = "prolonged_rainfall_deficit:Kieni") -> dict:
    return {
        "alert_key": key,
        "hazard_id": "prolonged_rainfall_deficit",
        "area_scope": "Kieni",
        "severity": severity,
        "title": "title",
        "summary": "summary",
        "evidence_class": "nci_analysis",
        "evidence": {"spi": -1.4},
        "triggering_indicator": "spi_3",
        "trigger_threshold": "SPI-3 <= -1.00",
        "confidence_note": "limited",
        "recommended_action": None,
        "issuing_authority": "NCI",
        "requires_review": True,
        "created_by": "nci-risk-engine",
        "valid_from": NOW,
        "valid_to": NOW + timedelta(days=30),
    }


def alert(status: str = "draft", severity: str = "watch", **overrides) -> dict:
    base = {
        "status": status,
        "severity": severity,
        "created_by": "nci-risk-engine",
        "requires_review": True,
        "evidence_class": "nci_analysis",
        "approved_by": None,
    }
    base.update(overrides)
    return base


def test_decide_creates_then_escalates_and_de_escalates_without_duplicates():
    assert alerts.decide(None, candidate())["action"] == "create"
    assert alerts.decide(alert("published", "watch"), candidate("watch"))["action"] == "reaffirm"
    assert alerts.decide(alert("published", "watch"), candidate("warning"))["action"] == "escalate"
    assert alerts.decide(alert("published", "warning"), candidate("advisory"))["action"] == "de-escalate"


def test_decide_reopens_a_terminal_alert():
    for status in ("expired", "cancelled", "rejected"):
        assert alerts.decide(alert(status), candidate())["action"] == "reopen"


def test_draft_cannot_be_published_directly():
    result = alerts.transition(alert("draft"), "publish", actor="a@x", actor_role="alert_approver", now=NOW)
    assert result["allowed"] is False
    assert "not permitted" in result["reason"]


def test_creator_cannot_approve_their_own_nci_alert():
    result = alerts.transition(
        alert("under_review"), "approve", actor="nci-risk-engine", actor_role="alert_reviewer", now=NOW
    )
    assert result["allowed"] is False
    assert "separation of duties" in result["reason"]


def test_reviewer_approves_then_approver_publishes_and_audit_is_recorded():
    submitted = alerts.transition(alert("draft"), "submit", actor="reviewer@nci", actor_role="alert_reviewer", now=NOW)
    assert submitted["allowed"] and submitted["status"] == "under_review"

    approved = alerts.transition(alert("under_review"), "approve", actor="reviewer@nci", actor_role="alert_reviewer", now=NOW)
    assert approved["allowed"] and approved["status"] == "approved"
    assert approved["updates"]["approved_by"] == "reviewer@nci"
    assert approved["audit"]["from_status"] == "under_review"
    assert approved["audit"]["to_status"] == "approved"

    published = alerts.transition(
        alert("approved", approved_by="reviewer@nci"), "publish",
        actor="approver@nci", actor_role="alert_approver", now=NOW,
    )
    assert published["allowed"] and published["status"] == "published"
    assert published["updates"]["published_at"] == NOW


def test_publish_requires_a_recorded_approval():
    result = alerts.transition(alert("approved"), "publish", actor="approver@nci", actor_role="alert_approver", now=NOW)
    assert result["allowed"] is False
    assert "without a recorded approval" in result["reason"]


def test_role_permissions_are_enforced():
    approver_submit = alerts.transition(alert("draft"), "submit", actor="x", actor_role="alert_approver", now=NOW)
    assert approver_submit["allowed"] is False
    assert approver_submit["reason"] == "role 'alert_approver' may not perform 'submit'"
    reviewer_submit = alerts.transition(alert("draft"), "submit", actor="x", actor_role="alert_reviewer", now=NOW)
    assert reviewer_submit["allowed"] is True
    denied = alerts.transition(alert("approved", approved_by="r"), "publish", actor="x", actor_role="alert_reviewer", now=NOW)
    assert denied["allowed"] is False
    assert "may not perform" in denied["reason"]


def test_emergency_cannot_be_published_by_the_engine():
    result = alerts.transition(
        alert("approved", "emergency", approved_by="r"), "publish",
        actor="approver@nci", actor_role="alert_approver", now=NOW,
    )
    assert result["allowed"] is False
    assert "reserved" in result["reason"]


def test_expiry_and_cancellation_are_terminal():
    expired = alerts.transition(alert("published", approved_by="r"), "expire", actor="a", actor_role="alert_approver", now=NOW)
    assert expired["allowed"] and expired["status"] == "expired"
    assert expired["updates"]["expired_at"] == NOW
    assert alerts.transition(alert("expired"), "publish", actor="a", actor_role="alert_approver")["allowed"] is False

    cancelled = alerts.transition(alert("published"), "cancel", actor="a", actor_role="alert_approver", now=NOW)
    assert cancelled["allowed"] and cancelled["status"] == "cancelled"


def test_drought_candidate_only_exists_for_a_watch_or_warning():
    base = {
        "available": True,
        "status": "normal",
        "spi": {3: -0.2, 6: 1.0, 12: 0.4},
        "persistence": {"months": 0},
        "period": "2025-12",
        "drought_class": "near normal",
        "confidence_reason": "limited",
    }
    assert alerts.drought_candidate(base, area_scope="Kieni", valid_from=NOW, valid_to=NOW) is None

    watch = dict(base, status="watch", spi={3: -1.2, 6: 1.0, 12: 0.4}, persistence={"months": 1})
    result = alerts.drought_candidate(watch, area_scope="Kieni", valid_from=NOW, valid_to=NOW + timedelta(days=30))
    assert result is not None
    assert result["severity"] == "watch"
    assert result["triggering_indicator"] == "spi_3"
    assert result["requires_review"] is True
    assert result["evidence_class"] == "nci_analysis"


def test_extreme_rainfall_candidate_is_only_an_advisory():
    event = {
        "hazard_id": "extreme_daily_rainfall",
        "event_type": "heavy_rainfall_day",
        "start_date": "2025-04-01",
        "end_date": "2025-04-01",
        "duration_days": 1,
        "peak_value": 60.0,
        "threshold_value": 40.0,
        "unit": "mm/day",
        "quality_note": "coarse grid",
    }
    result = alerts.event_candidate(event, area_scope="Kieni", valid_from=NOW, valid_to=NOW)
    assert result["severity"] == "advisory"
    assert result["alert_key"] == "extreme_daily_rainfall:Kieni:2025-04-01"
