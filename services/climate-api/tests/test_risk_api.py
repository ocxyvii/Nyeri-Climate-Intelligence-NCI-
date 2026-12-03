"""Risk API surface, data classification and approval authorisation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def test_health_lists_the_risk_capabilities(client):
    body = client.get("/health").json()
    assert body["version"] == "0.6.0"
    assert "risk:hazard_registry" in body["capabilities"]
    assert "risk:alert_review_workflow" in body["capabilities"]


def test_hazard_registry_is_public_and_complete(client):
    body = client.get("/risk/hazards").json()
    assert body["total"] == 14
    assert body["summary"]["operational"] == 0
    ids = {item["id"] for item in body["items"]}
    assert {"extreme_daily_rainfall", "prolonged_rainfall_deficit", "riverine_flood"} <= ids

    detail = client.get("/risk/hazards/prolonged_rainfall_deficit").json()
    assert detail["status"] == "experimental"
    assert detail["thresholds"][0]["source"].startswith("McKee")

    assert client.get("/risk/hazards/unknown").status_code == 404
    assert client.get("/risk/hazards", params={"group": "nonsense"}).status_code == 200


def test_exposure_and_vulnerability_report_unavailability(client):
    exposure = client.get("/risk/exposure").json()
    assert exposure["status"]["available"] is False
    assert exposure["total"] == 9

    vulnerability = client.get("/risk/vulnerability").json()
    assert vulnerability["status"]["available"] is False
    assert vulnerability["composite"]["available"] is False
    assert vulnerability["composite"]["score"] is None


def test_methodology_and_models_are_served_without_a_database(client):
    methodology = client.get("/risk/methodology").json()
    assert methodology["methodology"]["id"] == "ipcc-ar6-hazard-exposure-vulnerability"
    assert methodology["methodology"]["weighting"].startswith("None")

    models = client.get("/risk/models").json()
    assert models["total"] == 3
    assert all(item["status"] == "evaluated" for item in models["items"])
    assert models["governance"]["deployment_status"] == "not_deployed"


def test_projection_and_forecast_endpoints_state_their_limits(client):
    projections = client.get("/risk/projections").json()
    assert projections["status"]["available"] is False

    forecasts = client.get("/risk/forecasts").json()
    assert forecasts["capability"]["forecast_horizon_available"] is False
    assert forecasts["classification"]["official_warning"] == "not integrated"


def test_stored_reads_return_503_without_a_database(client, monkeypatch):
    monkeypatch.setattr(settings, "database_url", None)
    response = client.get("/risk/assessments")
    assert response.status_code == 503
    assert "NCI_DATABASE_URL" in response.json()["detail"]


def test_alert_transition_requires_a_credential(client, monkeypatch):
    monkeypatch.setattr(settings, "database_url", "postgresql://example/db")
    monkeypatch.setattr(settings, "risk_reviewer_key", None)
    monkeypatch.setattr(settings, "risk_approver_key", None)

    response = client.post("/risk/alerts/abc/transition", json={"action": "approve", "actor": "reviewer"})
    assert response.status_code == 401

    response = client.post(
        "/risk/alerts/abc/transition",
        json={"action": "approve", "actor": "reviewer"},
        headers={"x-nci-operator-key": "anything"},
    )
    assert response.status_code == 503
    assert "NCI_RISK_REVIEWER_KEY" in response.json()["detail"]


def test_alert_transition_rejects_an_unknown_credential(client, monkeypatch):
    monkeypatch.setattr(settings, "database_url", "postgresql://example/db")
    monkeypatch.setattr(settings, "risk_reviewer_key", "reviewer-secret")
    monkeypatch.setattr(settings, "risk_approver_key", "approver-secret")

    response = client.post(
        "/risk/alerts/abc/transition",
        json={"action": "approve", "actor": "reviewer"},
        headers={"x-nci-operator-key": "wrong"},
    )
    assert response.status_code == 403


def test_alert_transition_validates_the_action_name(client, monkeypatch):
    monkeypatch.setattr(settings, "database_url", "postgresql://example/db")
    monkeypatch.setattr(settings, "risk_reviewer_key", "reviewer-secret")
    response = client.post(
        "/risk/alerts/abc/transition",
        json={"action": "delete", "actor": "reviewer"},
        headers={"x-nci-operator-key": "reviewer-secret"},
    )
    assert response.status_code == 422
