"""Risk persistence and alert audit against a live PostgreSQL database.

Skipped unless NCI_TEST_DATABASE_URL is set, matching the Stage 4/5 convention.
The test writes only rows whose alert key starts with `test:` and removes them.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest

from nci_risk import hazards
from nci_risk.store import RiskStore

DSN = os.environ.get("NCI_TEST_DATABASE_URL")

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def clean_test_alerts():
    yield
    if not DSN:
        return
    import psycopg

    with psycopg.connect(DSN) as conn:
        # Audit rows are append-only and the alert foreign key restricts deletion,
        # so removing a test alert requires an explicit, privileged maintenance step.
        conn.execute("alter table public.alert_audit disable trigger alert_audit_no_change")
        try:
            conn.execute(
                "delete from public.alert_audit where alert_id in "
                "(select id from public.alerts where alert_key like 'test:%')"
            )
            conn.execute("delete from public.alerts where alert_key like 'test:%'")
        finally:
            conn.execute("alter table public.alert_audit enable trigger alert_audit_no_change")
        conn.execute("delete from public.risk_runs where pipeline = 'climate-risk-test'")
        conn.commit()


@pytest.mark.skipif(not DSN, reason="NCI_TEST_DATABASE_URL is not set")
def test_registries_are_synchronised_idempotently():
    store = RiskStore(DSN)
    first = store.sync_registries()
    second = store.sync_registries()
    assert first == second
    assert first["hazards"] == len(hazards.HAZARDS)
    assert first["exposure_datasets"] == 9
    assert first["forecast_sources"] >= 3

    import psycopg

    with psycopg.connect(DSN) as conn:
        count = conn.execute("select count(*) from public.climate_hazards").fetchone()[0]
        planned = conn.execute(
            "select count(*) from public.climate_hazards where status = 'planned'"
        ).fetchone()[0]
    assert count == len(hazards.HAZARDS)
    assert planned == 2


@pytest.mark.skipif(not DSN, reason="NCI_TEST_DATABASE_URL is not set")
def test_alert_lifecycle_writes_append_only_audit():
    store = RiskStore(DSN)
    store.sync_registries()
    now = datetime.now(timezone.utc)

    import psycopg

    with psycopg.connect(DSN) as conn:
        alert_id = conn.execute(
            """
            insert into public.alerts
              (alert_key, hazard_id, area_scope, severity, status, title, summary, evidence_class,
               evidence, triggering_indicator, trigger_threshold, confidence_note,
               issuing_authority, requires_review, created_by, valid_from, valid_to)
            values ('test:drought:Kieni', 'prolonged_rainfall_deficit', 'Kieni', 'watch', 'draft',
                    'Test watch', 'Synthetic test alert; not a real warning.', 'nci_analysis',
                    '{}'::jsonb, 'spi_3', 'SPI-3 <= -1.00', 'test', 'NCI test', true,
                    'nci-risk-engine', %s, %s)
            returning id
            """,
            (now, now + timedelta(days=30)),
        ).fetchone()[0]
        conn.commit()

    submitted = store.transition_alert(
        str(alert_id), "submit", actor="reviewer@test", actor_role="alert_reviewer"
    )
    assert submitted["allowed"] is True and submitted["status"] == "under_review"

    self_approval = store.transition_alert(
        str(alert_id), "approve", actor="nci-risk-engine", actor_role="alert_reviewer"
    )
    assert self_approval["allowed"] is False

    approved = store.transition_alert(
        str(alert_id), "approve", actor="reviewer@test", actor_role="alert_reviewer"
    )
    assert approved["allowed"] is True and approved["status"] == "approved"

    published = store.transition_alert(
        str(alert_id), "publish", actor="approver@test", actor_role="alert_approver"
    )
    assert published["allowed"] is True and published["status"] == "published"

    with psycopg.connect(DSN) as conn:
        audit = conn.execute(
            "select action, from_status, to_status, actor from public.alert_audit "
            "where alert_id = %s order by occurred_at",
            (alert_id,),
        ).fetchall()
    assert [row[0] for row in audit] == ["submit", "approve", "publish"]
    assert audit[-1][2] == "published"

    with psycopg.connect(DSN) as conn:
        with pytest.raises(psycopg.errors.RaiseException):
            conn.execute("update public.alert_audit set actor = 'tampered' where alert_id = %s", (alert_id,))
        conn.rollback()


@pytest.mark.skipif(not DSN, reason="NCI_TEST_DATABASE_URL is not set")
def test_duplicate_events_do_not_create_a_second_alert():
    store = RiskStore(DSN)
    store.sync_registries()
    now = datetime.now(timezone.utc)
    candidate = {
        "alert_key": "test:dry:Kieni",
        "hazard_id": "agricultural_dry_spell",
        "area_scope": "Kieni",
        "severity": "advisory",
        "title": "Test advisory",
        "summary": "Synthetic test alert; not a real warning.",
        "evidence_class": "nci_analysis",
        "evidence": {"days": 14},
        "triggering_indicator": "agricultural_dry_spell",
        "trigger_threshold": "14 days",
        "confidence_note": "test",
        "recommended_action": None,
        "issuing_authority": "NCI test",
        "requires_review": True,
        "created_by": "nci-risk-engine",
        "valid_from": now,
        "valid_to": now + timedelta(days=7),
    }
    site = {"alert_gate": {"open": True}, "alert_candidates": [candidate], "run_id": None}
    first = store.sync_alerts([site])
    second = store.sync_alerts([site])
    assert first["created"] == 1
    assert second["reaffirmed"] == 1
    assert second["created"] == 0

    import psycopg

    with psycopg.connect(DSN) as conn:
        revisions = conn.execute(
            "select count(*) from public.alerts where alert_key = 'test:dry:Kieni'"
        ).fetchone()[0]
    assert revisions == 1


@pytest.mark.skipif(not DSN, reason="NCI_TEST_DATABASE_URL is not set")
def test_closed_alert_gate_creates_nothing():
    store = RiskStore(DSN)
    site = {
        "alert_gate": {"open": False, "reason": "stale data"},
        "alert_candidates": [{
            "alert_key": "test:never:Kieni", "hazard_id": "extreme_daily_rainfall",
            "area_scope": "Kieni", "severity": "advisory", "title": "x", "summary": "x",
            "evidence_class": "nci_analysis", "evidence": {}, "triggering_indicator": "x",
            "trigger_threshold": "x", "confidence_note": "x", "recommended_action": None,
            "issuing_authority": "x", "requires_review": True, "created_by": "engine",
            "valid_from": datetime.now(timezone.utc), "valid_to": datetime.now(timezone.utc),
        }],
        "run_id": None,
    }
    result = store.sync_alerts([site])
    assert result["gated"] == 1
    assert result["created"] == 0
