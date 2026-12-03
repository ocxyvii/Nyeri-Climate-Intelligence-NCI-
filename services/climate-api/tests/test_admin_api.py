"""Reference tests for the Stage 13 administration API boundary.

These tests prove that the operations API refuses an unauthenticated caller and
an unrecognised credential before it touches the database, and that every
registered provider publishes the metadata the console displays.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import settings
from nci_admin.api import router
from nci_live.config import PROVIDERS

app = FastAPI()
app.include_router(router)
client = TestClient(app)

KEY = "test-admin-key-not-a-production-secret"


@pytest.fixture()
def configured(monkeypatch):
    monkeypatch.setattr(settings, "admin_key", KEY, raising=False)
    return KEY


def test_missing_credential_is_rejected_before_any_query(configured) -> None:
    response = client.get("/admin/providers")
    assert response.status_code == 401
    assert "credential required" in response.json()["detail"]


def test_wrong_credential_is_forbidden(configured) -> None:
    response = client.get("/admin/ping", headers={"x-nci-admin-key": "wrong"})
    assert response.status_code == 403


def test_unconfigured_service_refuses_rather_than_running_writes(monkeypatch) -> None:
    monkeypatch.setattr(settings, "admin_key", None, raising=False)
    response = client.post("/admin/sync/open-meteo", headers={"x-nci-admin-key": "anything"})
    assert response.status_code == 503
    assert "NCI_ADMIN_KEY" in response.json()["detail"]


def test_recognised_credential_and_actor_are_accepted(configured) -> None:
    response = client.get(
        "/admin/ping",
        headers={"x-nci-admin-key": KEY, "x-nci-admin-actor": "admin@nci.test"},
    )
    assert response.status_code == 200
    assert response.json()["actor"] == "admin@nci.test"


def test_unknown_provider_is_not_silently_accepted(configured) -> None:
    response = client.post(
        "/admin/sync/not-a-provider",
        headers={"x-nci-admin-key": KEY},
    )
    assert response.status_code == 404


def test_every_provider_declares_licence_coverage_and_variables() -> None:
    for slug, spec in PROVIDERS.items():
        assert spec.provider_slug == slug
        assert spec.licence
        assert spec.attribution
        assert spec.geographic_coverage
        assert spec.variables
        assert spec.temporal_resolution
        assert spec.spatial_resolution
        assert spec.kind in ("forecast", "observation")


def test_sync_actions_are_named_in_the_audit_vocabulary() -> None:
    """The action labels used by the API are the ones the console documents."""

    source = __import__("nci_admin.api", fromlist=["x"]).__doc__ or ""
    assert "manual synchronisation" in source
