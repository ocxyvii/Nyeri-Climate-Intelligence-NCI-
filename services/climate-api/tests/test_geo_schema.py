"""Static checks on the geospatial migration.

These do not replace executing the migration against PostGIS (see
``scripts/verify-geo-schema.sh``); they prevent a silent regression where a
table, index, policy or function is dropped from the file.
"""

from __future__ import annotations

from pathlib import Path

import pytest

MIGRATION = (
    Path(__file__).resolve().parents[3]
    / "supabase/migrations/20261127000700_geospatial_foundation.sql"
)

REQUIRED_TABLES = [
    "crs_definitions",
    "boundary_versions",
    "boundary_geometry_repairs",
    "geographic_layers",
    "raster_products",
    "zonal_statistics",
    "map_layers",
]

REQUIRED_FUNCTIONS = [
    "geo_metric_area_km2",
    "geo_validate_lonlat",
    "geo_admin_area_at_point",
    "geo_admin_area_containing_point",
    "geo_admin_children",
    "geo_admin_descendants",
    "geo_county_admin_areas",
    "geo_admin_areas_intersecting",
]

REQUIRED_VIEWS = ["map_counties", "map_admin_areas"]


@pytest.fixture(scope="module")
def sql() -> str:
    if not MIGRATION.exists():
        pytest.skip("geospatial migration not present")
    return MIGRATION.read_text(encoding="utf-8")


def test_required_tables_are_created(sql: str) -> None:
    for table in REQUIRED_TABLES:
        assert f"create table public.{table}" in sql, table


def test_required_functions_are_created(sql: str) -> None:
    for function in REQUIRED_FUNCTIONS:
        assert f"function public.{function}" in sql, function


def test_views_are_security_invoker(sql: str) -> None:
    for view in REQUIRED_VIEWS:
        assert f"create view public.{view}\nwith (security_invoker = true)" in sql, view


def test_spatial_indexes_exist(sql: str) -> None:
    assert "using gist (geom_display)" in sql
    assert "using gist (bbox)" in sql
    assert "using gist (footprint)" in sql


def test_administrative_hierarchy_indexes_exist(sql: str) -> None:
    assert "admin_areas_county_level_idx" in sql
    assert "admin_areas_boundary_version_idx" in sql
    assert "boundary_versions_current_key" in sql


def test_only_the_audit_trigger_is_security_definer(sql: str) -> None:
    # Count declarations only: comments mentioning SECURITY DEFINER must not
    # satisfy this check.
    declarations = [
        line for line in sql.lower().splitlines() if line.strip() == "security definer"
    ]
    assert len(declarations) == 1, "unexpected SECURITY DEFINER function added"
    assert "revoke all on function public.log_boundary_change()" in sql


def test_new_tables_enable_row_level_security(sql: str) -> None:
    for table in REQUIRED_TABLES:
        assert f"alter table public.{table} enable row level security;" in sql, table


def test_raster_storage_paths_are_not_granted_to_anon(sql: str) -> None:
    # raster_products holds storage paths and must never be readable by anon.
    grant_block = sql.split("grant select on")[-2]
    assert "raster_products" not in grant_block


def test_constituency_level_is_added_without_relabelling_sub_counties(sql: str) -> None:
    assert "add value if not exists 'constituency'" in sql
    assert "ADM2 units are the six constituencies" not in sql
