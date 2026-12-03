"""Contract test for the Stage 6 migration (0012).

The migration was applied for real to the project-local PostGIS cluster; this
guards the constraints that make the risk layer honest, and that a later edit
could silently remove.
"""

from __future__ import annotations

from pathlib import Path

import pytest

MIGRATION = (
    Path(__file__).resolve().parents[3]
    / "supabase/migrations/20261127001200_climate_risk.sql"
)


@pytest.fixture(scope="module")
def sql() -> str:
    return MIGRATION.read_text(encoding="utf-8").lower()


def test_migration_exists():
    assert MIGRATION.exists()


def test_every_stage_six_table_is_created(sql):
    for table in (
        "risk_runs", "climate_hazards", "exposure_datasets", "vulnerability_indicators",
        "risk_methodologies", "hazard_assessments", "drought_monitoring",
        "agriculture_monitoring", "extreme_events", "forecast_sources", "forecast_cycles",
        "climate_projection_sources", "model_predictions", "alerts", "alert_audit",
    ):
        assert f"create table public.{table}" in sql


def test_registry_status_can_never_be_operational(sql):
    assert "create type public.hazard_status as enum" in sql
    assert "no hazard is marked operational" in sql
    assert "'operational'" not in sql.split("create table public.climate_hazards")[0]


def test_alerts_cannot_be_published_without_approval(sql):
    assert "constraint alerts_publication_complete" in sql
    assert "approved_by is not null and approved_at is not null" in sql


def test_emergency_is_reserved_for_official_warnings(sql):
    assert "constraint alerts_emergency_reserved" in sql
    assert "severity <> 'emergency' or evidence_class = 'official_warning'" in sql


def test_predictions_cannot_look_ahead(sql):
    assert "constraint model_predictions_no_lookahead" in sql
    assert "features_asof < valid_at" in sql


def test_audit_is_append_only(sql):
    assert "prevent_alert_audit_mutation" in sql
    assert "raise exception 'alert_audit is append-only'" in sql
    assert "before update or delete on public.alert_audit" in sql


def test_risk_evidence_is_required_and_typed(sql):
    assert "evidence jsonb not null" in sql
    assert "create type public.evidence_class as enum" in sql
    for value in ("official_warning", "nci_analysis", "nci_experimental_prediction",
                  "third_party_forecast", "climate_projection"):
        assert f"'{value}'" in sql


def test_public_alert_view_excludes_draft_and_review(sql):
    view = sql.split("create or replace view public.public_alert_feed")[1].split("comment on view")[0]
    assert "under_review" not in view
    assert "status in ('approved', 'published', 'expired', 'cancelled')" in view


def test_api_roles_have_no_write_policy(sql):
    after_policies = sql.split("create policy climate_hazards_public_read")[1]
    assert "for insert" not in after_policies
    assert "for update" not in after_policies
    assert "for delete" not in after_policies


def test_risk_tables_have_row_level_security(sql):
    for table in ("climate_hazards", "hazard_assessments", "drought_monitoring",
                  "agriculture_monitoring", "extreme_events", "model_predictions",
                  "alerts", "alert_audit"):
        assert f"alter table public.{table} enable row level security" in sql


def test_assessments_and_predictions_carry_provenance(sql):
    assert "run_id uuid not null references public.risk_runs" in sql
    assert "model_version_id uuid not null references public.model_versions" in sql
    assert "foreign key (methodology_id, methodology_version)" in sql
