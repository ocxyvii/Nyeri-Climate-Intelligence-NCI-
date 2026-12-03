"""Analytics API contract: registry readable without a database, honest 503."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

client = TestClient(app)


@pytest.fixture()
def no_database(monkeypatch):
    monkeypatch.setattr(settings, "database_url", None)


def test_indicators_are_served_without_a_database():
    response = client.get("/analytics/indicators")
    assert response.status_code == 200
    body = response.json()
    ids = {item["id"] for item in body["items"]}
    assert {"rainfall_annual_total", "spi_3", "ndvi_anomaly"} <= ids
    assert body["total"] == len(body["items"])
    assert body["summary"]["by_status"]["unavailable"] >= 5


def test_indicators_can_be_filtered_by_status_and_category():
    planned = client.get("/analytics/indicators", params={"status": "planned"}).json()
    assert {item["id"] for item in planned["items"]} == {"dry_spell_duration", "flood_indicator"}

    rainfall = client.get("/analytics/indicators", params={"category": "rainfall"}).json()
    assert all(item["category"] == "rainfall" for item in rainfall["items"])
    assert rainfall["total"] >= 8


def test_unknown_status_is_rejected():
    assert client.get("/analytics/indicators", params={"status": "operational"}).status_code == 422


def test_indicator_detail_reports_status_and_limits():
    response = client.get("/analytics/indicators/ndvi_anomaly")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["limitations"]
    assert body["spatial_resolution"]


def test_unknown_indicator_is_404():
    assert client.get("/analytics/indicators/rainfall_vibes").status_code == 404


def test_baselines_are_listed_with_their_periods():
    body = client.get("/analytics/baselines").json()
    keys = {item["key"]: item for item in body["items"]}
    assert keys["wmo-1991-2020"]["years"] == 30
    assert keys["wmo-1981-2010"]["start_year"] == 1981


def test_series_rejects_an_unknown_indicator_before_touching_the_database(no_database):
    response = client.get("/analytics/series", params={"indicator": "rainfall_vibes"})
    assert response.status_code == 404


def test_series_rejects_a_malformed_period(no_database):
    response = client.get(
        "/analytics/series", params={"indicator": "rainfall_annual_total", "start": "01/2020"}
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "path",
    ["/analytics/series?indicator=rainfall_annual_total", "/analytics/summary",
     "/analytics/sites", "/analytics/trends", "/analytics/completeness",
     "/analytics/freshness", "/analytics/anomalies"],
)
def test_reads_report_503_when_no_database_is_configured(no_database, path):
    response = client.get(path)
    assert response.status_code == 503
    assert "NCI_DATABASE_URL" in response.json()["detail"]


def test_spi_scale_must_be_registered(no_database):
    assert client.get("/analytics/spi", params={"scale": 5}).status_code == 404
    assert client.get("/analytics/spi", params={"scale": 3}).status_code == 503


def test_health_advertises_the_analytics_capabilities():
    body = client.get("/health").json()
    capabilities = set(body["capabilities"])
    assert {"analytics:indicator_registry", "analytics:series_read",
            "analytics:freshness_read"} <= capabilities
