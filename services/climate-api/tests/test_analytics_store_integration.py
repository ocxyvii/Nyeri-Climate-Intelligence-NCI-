"""Analytics persistence against a live PostgreSQL database.

Skipped unless NCI_TEST_DATABASE_URL is set, matching the Stage 4 convention.
"""

from __future__ import annotations

import os
from datetime import date

import pytest

from nci_analytics import registry
from nci_analytics.store import AnalyticsStore, AnalyticsStoreError, config_hash

DSN = os.environ.get("NCI_TEST_DATABASE_URL")

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def clean_test_runs():
    """These tests write to a real database: remove their own rows afterwards.

    The local verification cluster is also the database used for the demonstrated
    run, so a test must not leave fabricated analytical results behind.
    """
    yield
    if not DSN:
        return
    import psycopg

    with psycopg.connect(DSN) as conn:
        conn.execute("delete from public.analytics_runs where site = 'StoreTest'")
        conn.commit()


def _analysis(site: str, value: float | None = None) -> dict:
    row_value = 42.0 if value is None else value
    return {
        "analysis": "nci-climate-analytics",
        "version": "0.5.0",
        "site": site,
        "dataset_slug": "nasa-power-daily",
        "source_product": {"path": "/tmp/x.json", "sha256": "a" * 64, "quality_status": "passed"},
        "baseline": {
            "key": "wmo-1991-2020", "version": "1", "label": "WMO normal 1991-2020",
            "start_year": 1991, "end_year": 2020, "years": 30, "method": "mean",
            "minimum_completeness_pct": 90.0, "note": "test",
        },
        "indicators": ["rainfall_annual_total", "rainfall_anomaly"],
        "confidence": {"level": "limited", "reasons": ["test"], "rules_applied": []},
        "rows": [
            {"indicator": "rainfall_annual_total", "period_label": "1991",
             "period_start": "1991-01-01", "period_end": "1991-12-31", "value": row_value,
             "unit": "mm/year", "quality_status": "complete", "completeness_pct": 100.0,
             "detail": {}},
            {"indicator": "rainfall_anomaly", "period_label": "1991",
             "period_start": "1991-01-01", "period_end": "1991-12-31", "value": None,
             "unit": "mm", "quality_status": "incomplete", "completeness_pct": 40.0,
             "detail": {"reasons": ["observed value is missing"]}},
        ],
    }


@pytest.mark.skipif(not DSN, reason="NCI_TEST_DATABASE_URL is not set")
def test_store_requires_a_connection_string():
    with pytest.raises(AnalyticsStoreError):
        AnalyticsStore("")


@pytest.mark.skipif(not DSN, reason="NCI_TEST_DATABASE_URL is not set")
def test_registry_and_baselines_are_synchronised():
    store = AnalyticsStore(DSN)
    assert store.sync_baselines() == 3
    assert store.sync_registry() == len(registry.INDICATORS)
    # Idempotent: a second sync updates rather than duplicating.
    assert store.sync_registry() == len(registry.INDICATORS)


@pytest.mark.skipif(not DSN, reason="NCI_TEST_DATABASE_URL is not set")
def test_saving_the_same_analysis_twice_reuses_one_run():
    store = AnalyticsStore(DSN)
    store.sync_baselines()
    store.sync_registry()
    first = store.save_analysis(_analysis("StoreTest"), scales=(3,))
    second = store.save_analysis(_analysis("StoreTest"), scales=(3,))
    assert first["run_id"] == second["run_id"]
    assert first["config_hash"] == second["config_hash"]

    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(DSN, row_factory=dict_row) as conn:
        runs = conn.execute(
            "select count(*) as n from public.analytics_runs where site = 'StoreTest'"
        ).fetchone()["n"]
        rows = conn.execute(
            "select count(*) as n, count(*) filter (where value is null) as nulls "
            "from public.indicator_results where run_id = %s",
            (first["run_id"],),
        ).fetchone()
    assert runs == 1
    assert rows["n"] == 2
    assert rows["nulls"] == 1


@pytest.mark.skipif(not DSN, reason="NCI_TEST_DATABASE_URL is not set")
def test_config_hash_changes_with_the_inputs():
    base = dict(product_sha256="a" * 64, baseline_key="wmo-1991-2020",
                engine_version="0.5.0", scales=(3, 6, 12))
    assert config_hash(**base) == config_hash(**base)
    assert config_hash(**base) != config_hash(**{**base, "product_sha256": "b" * 64})
    assert config_hash(**base) != config_hash(**{**base, "baseline_key": "observed-full"})
    assert config_hash(**base) != config_hash(**{**base, "scales": (3,)})


@pytest.mark.skipif(not DSN, reason="NCI_TEST_DATABASE_URL is not set")
def test_coverage_and_freshness_views_return_the_saved_run():
    store = AnalyticsStore(DSN)
    store.sync_baselines()
    store.sync_registry()
    store.save_analysis(_analysis("StoreTest"), scales=(3,))
    freshness = {row["site"]: row for row in store.freshness()}
    assert "StoreTest" in freshness
    assert freshness["StoreTest"]["last_successful_run"] is not None
    coverage = {row["indicator_id"]: row for row in store.coverage()}
    assert coverage["rainfall_annual_total"]["result_count"] >= 1
    assert coverage["ndvi_anomaly"]["result_count"] == 0
    assert coverage["ndvi_anomaly"]["status"] == "unavailable"


@pytest.mark.skipif(not DSN, reason="NCI_TEST_DATABASE_URL is not set")
def test_api_serves_stored_results_when_a_database_is_configured(monkeypatch):
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.main import app

    store = AnalyticsStore(DSN)
    store.sync_baselines()
    store.sync_registry()
    store.save_analysis(_analysis("StoreTest"), scales=(3,))
    monkeypatch.setattr(settings, "database_url", DSN)
    client = TestClient(app)

    series = client.get("/analytics/series", params={"indicator": "rainfall_annual_total",
                                                     "site": "StoreTest"}).json()
    assert series["total"] >= 1
    item = series["items"][0]
    assert item["value"] == 42.0
    assert item["baseline_key"] == "wmo-1991-2020"

    summary = client.get("/analytics/summary", params={"site": "StoreTest"}).json()
    assert summary["total"] >= 1
    assert all(row["site"] == "StoreTest" for row in summary["items"])

    freshness = client.get("/analytics/freshness").json()
    assert any(row["site"] == "StoreTest" for row in freshness["items"])

    run = client.get(f"/analytics/runs/{item['run_id']}").json()
    assert run["results"]["results"] >= 1
