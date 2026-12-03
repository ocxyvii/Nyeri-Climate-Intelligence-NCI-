"""Processing API contract: bounded reads, honest 503 when unconfigured."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

client = TestClient(app)


def test_variable_dictionary_is_served_without_a_database():
    response = client.get("/processing/variables")
    assert response.status_code == 200
    body = response.json()
    names = {item["name"] for item in body["items"]}
    assert {"rainfall_depth", "air_temperature_mean", "ndvi"} <= names
    assert body["total"] == len(body["items"])


def test_source_mappings_are_readable():
    response = client.get("/processing/mappings", params={"dataset": "nasa-power-daily"})
    assert response.status_code == 200
    parameters = {item["source_parameter"] for item in response.json()["items"]}
    assert "PRECTOTCORR" in parameters


def test_products_reject_an_unknown_period():
    response = client.get("/processing/products", params={"period": "weekly"})
    assert response.status_code == 422


def test_products_reject_a_malformed_date():
    response = client.get("/processing/products", params={"start": "01/01/2024"})
    assert response.status_code == 422


def test_reads_report_503_when_no_database_is_configured(monkeypatch):
    monkeypatch.setattr(settings, "database_url", None, raising=False)
    for path in ("/processing/availability", "/processing/runs", "/processing/products"):
        response = client.get(path)
        assert response.status_code == 503
        assert "connection" in response.json()["detail"].lower()


def test_health_reports_processing_capabilities():
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["version"] == "0.6.0"
    assert "processing:products_read" in body["capabilities"]
    assert "processing:variable_dictionary" in body["capabilities"]


def test_no_job_start_endpoint_is_exposed():
    routes = {route.path for route in app.routes}
    assert not any("start" in route or "run-now" in route for route in routes)
    assert "/processing/products" in routes
