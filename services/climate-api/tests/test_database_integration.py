"""Database integration checks.

These tests need a disposable PostgreSQL/PostGIS database and are skipped when
``NCI_TEST_DATABASE_URL`` is unset. They never write to an existing table: the
insert test creates a temporary table inside a transaction and rolls it back.
"""

from __future__ import annotations

import os

import pytest

from nci_db import (
    DatabaseConfig,
    DatabaseConfigError,
    close_all,
    connection,
    health,
    open_pool,
)

DSN = os.environ.get("NCI_TEST_DATABASE_URL", "").strip()
requires_database = pytest.mark.skipif(
    not DSN, reason="set NCI_TEST_DATABASE_URL to run database integration tests"
)


def test_missing_credentials_report_the_variable_name() -> None:
    with pytest.raises(DatabaseConfigError) as error:
        DatabaseConfig.from_env({})

    message = str(error.value)
    assert "NCI_DATABASE_URL" in message
    assert "postgresql://" not in message


def test_project_url_is_rejected_as_a_database_url() -> None:
    with pytest.raises(DatabaseConfigError) as error:
        DatabaseConfig.from_dsn("https://example.supabase.co", env={})

    assert "not a PostgreSQL connection string" in str(error.value)


def test_redaction_removes_userinfo_from_errors() -> None:
    config = DatabaseConfig.from_dsn(
        "postgresql://user:super-secret@db.example.com:5432/postgres", env={}
    )
    assert "super-secret" not in config.redact(
        "connection to postgresql://user:super-secret@db.example.com failed"
    )


def test_health_without_configuration_is_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NCI_DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    result = health()

    assert result["status"] == "not_configured"
    assert result["configured"] is False
    assert "NCI_DATABASE_URL" in result["error"]


@requires_database
def test_python_service_connects_and_selects() -> None:
    with connection(DSN) as conn:
        row = conn.execute("select 1 as value, %s::text as parameter", ("nci",)).fetchone()

    assert row["value"] == 1
    assert row["parameter"] == "nci"


@requires_database
def test_pooled_health_reports_postgis() -> None:
    open_pool(DSN)
    try:
        result = health(DSN)
    finally:
        close_all()

    assert result["configured"] is True
    assert result["connected"] is True
    assert result["status"] == "ok", result.get("error")
    assert result["postgis"]["installed"] is True
    assert result["postgis"]["version"]
    assert "password" not in result["target"]
    assert result["pool"]["available"] is True


@requires_database
def test_insert_rolls_back_without_leaving_a_record() -> None:
    with connection(DSN) as conn:
        conn.execute(
            "create temporary table nci_connection_probe "
            "(id integer primary key, note text not null) on commit drop"
        )
        conn.execute(
            "insert into nci_connection_probe (id, note) values (%s, %s)", (1, "probe")
        )
        assert conn.execute("select count(*) as total from nci_connection_probe").fetchone()[
            "total"
        ] == 1
        conn.rollback()

    with connection(DSN) as conn:
        exists = conn.execute(
            "select to_regclass('pg_temp.nci_connection_probe') is not null as exists"
        ).fetchone()
    assert exists["exists"] is False


@requires_database
def test_postgis_spatial_query() -> None:
    with connection(DSN) as conn:
        row = conn.execute(
            "select ST_AsText(ST_SetSRID(ST_Point(%s, %s), 4326)) as point, "
            "ST_Area(ST_Buffer(ST_SetSRID(ST_Point(36.95, -0.42), 4326)::geography, 1000)) as area",
            (36.95, -0.42),
        ).fetchone()

    assert row["point"].startswith("POINT(")
    # One kilometre buffered around a point is about pi square kilometres;
    # geography buffering uses a 32-segment approximation.
    assert 3.0 < row["area"] / 1_000_000 < 3.3


@requires_database
def test_anonymous_role_is_limited_by_grants_and_rls() -> None:
    with connection(DSN) as conn:
        privileges = conn.execute(
            """
            select
              has_table_privilege('anon', 'public.climate_hazards', 'SELECT') as public_hazards,
              has_table_privilege('anon', 'public.dataset_assets', 'SELECT') as dataset_assets,
              has_table_privilege('anon', 'public.ingestion_jobs', 'SELECT') as ingestion_jobs,
              has_table_privilege('anon', 'public.audit_logs', 'SELECT') as audit_logs,
              has_table_privilege('anon', 'public.profiles', 'SELECT') as profiles,
              has_table_privilege('service_role', 'public.audit_logs', 'SELECT') as service_audit
            """
        ).fetchone()

    assert privileges["public_hazards"] is True
    assert privileges["dataset_assets"] is False
    assert privileges["ingestion_jobs"] is False
    assert privileges["audit_logs"] is False
    assert privileges["profiles"] is False
    assert privileges["service_audit"] is True

    # Even where anon holds SELECT, RLS must still hide unpublished alerts.
    with connection(DSN) as conn:
        conn.execute("set local role anon")
        visible = conn.execute("select count(*) as total from public.alerts").fetchone()["total"]
    assert visible == 0


@requires_database
def test_storage_buckets_are_private() -> None:
    with connection(DSN) as conn:
        storage_exists = conn.execute(
            "select to_regclass('storage.buckets') is not null as present"
        ).fetchone()["present"]
        if not storage_exists:
            pytest.skip("storage schema is not present in this database")
        rows = conn.execute("select id, public from storage.buckets").fetchall()

    buckets = {row["id"]: row["public"] for row in rows}
    assert buckets.get("nci-datasets") is False
    assert buckets.get("nci-reports") is False
