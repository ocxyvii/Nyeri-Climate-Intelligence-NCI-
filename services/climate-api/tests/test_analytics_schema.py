"""Contract test for the Stage 5 migration (0010).

Applied for real on the project-local PostGIS cluster; this guards the statements
that a later edit could silently drop.
"""

from __future__ import annotations

from pathlib import Path

import pytest

MIGRATION = (
    Path(__file__).resolve().parents[3]
    / "supabase/migrations/20261127001000_climate_analytics.sql"
)


@pytest.fixture(scope="module")
def sql() -> str:
    return MIGRATION.read_text(encoding="utf-8").lower()


def test_migration_exists():
    assert MIGRATION.exists()


def test_tables_are_created(sql):
    for table in ("climate_indicators", "climate_baselines", "analytics_runs", "indicator_results"):
        assert f"create table public.{table}" in sql


def test_stage_four_tables_are_extended_not_duplicated(sql):
    assert "create table public.climate_aggregates" not in sql
    assert "create table public.processing_runs" not in sql


def test_indicator_status_enum_covers_every_state(sql):
    for status in ("implemented", "implemented_with_limitations", "experimental",
                   "planned", "unavailable"):
        assert f"'{status}'" in sql


def test_results_carry_provenance_and_quality(sql):
    for column in ("run_id", "indicator_id", "period_label", "quality_status",
                   "completeness_pct", "detail"):
        assert f"  {column} " in sql or f"({column}," in sql or column in sql


def test_null_is_never_a_zero(sql):
    assert "constraint indicator_results_missing_has_no_value" in sql
    assert "value double precision" in sql


def test_read_models_exist(sql):
    assert "view public.indicator_coverage" in sql
    assert "view public.analytics_freshness" in sql


def test_public_read_and_staff_write(sql):
    assert "enable row level security" in sql
    for table in ("climate_indicators", "climate_baselines", "analytics_runs", "indicator_results"):
        assert f"alter table public.{table} enable row level security" in sql
    assert "for select to anon, authenticated" in sql
    # No write policy for API roles: only the service role may insert results.
    assert "for insert" not in sql


def test_indexes_cover_the_query_shapes(sql):
    assert "indicator_results_series_idx" in sql
    assert "indicator_results (site, indicator_id, period_start desc)" in sql
    assert "unique (run_id, indicator_id, period_label)" in sql


def test_baseline_identity_is_a_foreign_key(sql):
    assert "foreign key (baseline_key, baseline_version)" in sql
