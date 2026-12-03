"""Contract test for the Stage 4 migration.

The migration is applied for real on a project-local PostGIS cluster; this test
guards the statements that would silently disappear from a future edit.
"""

from __future__ import annotations

from pathlib import Path

import pytest

MIGRATION = (
    Path(__file__).resolve().parents[3]
    / "supabase/migrations/20261127000900_climate_processing.sql"
)


@pytest.fixture(scope="module")
def sql() -> str:
    return MIGRATION.read_text(encoding="utf-8").lower()


def test_migration_exists():
    assert MIGRATION.exists()


def test_new_tables_are_created(sql):
    for table in (
        "climate_variables",
        "processing_runs",
        "processing_steps",
        "dataset_dependencies",
    ):
        assert f"create table public.{table}" in sql


def test_climate_aggregates_is_extended_not_duplicated(sql):
    assert "alter table public.climate_aggregates" in sql
    assert "create table public.climate_products" not in sql
    assert "add column processing_run_id" in sql


def test_nulls_are_allowed_only_with_a_replacement_constraint(sql):
    assert "alter column admin_area_id drop not null" in sql
    assert "alter column dataset_version_id drop not null" in sql
    assert "climate_aggregates_placement" in sql
    assert "climate_aggregates_source" in sql


def test_idempotent_run_key_exists(sql):
    assert "unique (pipeline, config_hash)" in sql


def test_lineage_edges_cannot_be_self_referential(sql):
    assert "dataset_dependencies_acyclic" in sql


def test_availability_view_is_security_invoker(sql):
    assert "create or replace view public.data_availability" in sql
    assert "security_invoker = true" in sql


def test_rls_is_enabled_on_every_new_table(sql):
    for table in (
        "climate_variables",
        "processing_runs",
        "processing_steps",
        "dataset_dependencies",
    ):
        assert f"alter table public.{table} enable row level security" in sql


def test_no_write_policy_is_granted_to_api_roles(sql):
    assert "for insert" not in sql
    assert "for update" not in sql
    assert "for delete" not in sql
    assert "grant insert" not in sql
    assert "grant update" not in sql


def test_public_reads_are_limited_to_reference_tables(sql):
    assert "grant select on public.climate_variables to anon, authenticated" in sql
    assert "grant select on public.processing_runs, public.processing_steps" in sql
    assert "to authenticated" in sql
