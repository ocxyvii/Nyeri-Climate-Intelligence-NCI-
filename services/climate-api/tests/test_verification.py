"""Reference tests for the Stage 14 verification framework.

These tests exercise deterministic rules and the API boundary. They do not
touch the remote database and they do not claim that NCI is scientifically
validated; they prove arithmetic, unit handling and refusal behaviour.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import settings
from nci_live.providers.open_meteo import build_url
from nci_verify.alert_verification import _threshold_mm
from nci_verify.api import router
from nci_verify.crosscheck import _stats
from nci_verify.quality import _canonical_unit, _range_status

app = FastAPI()
app.include_router(router)
client = TestClient(app)


def test_canonical_units_are_normalised_not_guessed() -> None:
    assert _canonical_unit("km/h") == "km/h"
    assert _canonical_unit("DEGC") == "°C"
    assert _canonical_unit(None) is None


def test_wind_in_kmh_is_converted_before_a_range_decision() -> None:
    # 36.4 km/h is 10.1 m/s: unusual for Nyeri but inside the physical range.
    assert _range_status("wind_speed_10m", 36.4, "km/h") == "valid"
    # 300 km/h is 83.3 m/s and outside the physical maximum.
    assert _range_status("wind_speed_10m", 300, "km/h") == "invalid"


def test_extreme_inside_physical_range_is_flagged_but_not_invalid() -> None:
    # 220 mm/day is extreme but physically possible; it is retained and marked suspect.
    assert _range_status("precipitation", 220, "mm") == "suspect"
    # 600 mm/day is beyond the documented physical bound.
    assert _range_status("precipitation", 600, "mm") == "invalid"


def test_unknown_variable_is_not_silently_passed_or_failed() -> None:
    assert _range_status("not_a_variable", 1.0, "mm") == "not_applicable"


def test_cross_source_statistics_use_paired_differences() -> None:
    stats = _stats([(10.0, 8.0), (12.0, 10.0), (14.0, 12.0)])
    assert stats["pairs"] == 3
    assert stats["bias"] == 2.0
    assert stats["mae"] == 2.0
    assert stats["correlation"] == 1.0


def test_empty_pairs_produce_no_invented_statistic() -> None:
    stats = _stats([])
    assert stats == {"pairs": 0, "mae": None, "rmse": None, "bias": None, "correlation": None}


def test_alert_threshold_is_parsed_only_when_present() -> None:
    assert _threshold_mm("Daily rainfall above 50 mm") == 50.0
    assert _threshold_mm("Strong wind") is None


def test_open_meteo_requests_canonical_wind_units() -> None:
    url = build_url([{"latitude": -0.4, "longitude": 36.9}], "best_match")
    assert "wind_speed_unit=ms" in url
    assert "precipitation_unit=mm" in url


def test_verification_writes_require_an_admin_key(monkeypatch) -> None:
    monkeypatch.setattr(settings, "admin_key", "test-key", raising=False)
    for path in ("/verification/findings", "/verification/reports", "/verification/improvements", "/verification/notifications"):
        response = client.get(path)
        assert response.status_code == 401, path
    assert client.post("/verification/run").status_code == 401


def test_verification_rejects_a_wrong_admin_key(monkeypatch) -> None:
    monkeypatch.setattr(settings, "admin_key", "test-key", raising=False)
    response = client.get("/verification/findings", headers={"x-nci-admin-key": "wrong"})
    assert response.status_code == 403


def test_unconfigured_admin_key_refuses_before_writing(monkeypatch) -> None:
    monkeypatch.setattr(settings, "admin_key", None, raising=False)
    response = client.post("/verification/run", headers={"x-nci-admin-key": "anything"})
    assert response.status_code == 503
    assert "NCI_ADMIN_KEY" in response.json()["detail"]
