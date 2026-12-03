"""GFS cycle metadata/point extraction and coordinate validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from nci_risk import forecast, location, projections

ROOT = Path(__file__).resolve().parents[3]
GRIB = ROOT / "data/objects/nci-datasets/datasets/noaa-gfs-subset/gfs-20261127-00z/raw/gfs-0p25-20261127-00z-f000.grib2"


def test_forecast_registry_never_claims_an_integrated_official_warning():
    capability = forecast.capability()
    assert capability["forecast_horizon_available"] is False
    assert capability["official_warnings_integrated"] is False
    assert capability["sources_held"] == ["noaa-gfs-0p25"]

    kmd = next(item for item in forecast.SOURCES if item["id"] == "kmd-official")
    assert kmd["status"] == "not_requested"
    assert any("No KMD feed" in limitation for limitation in kmd["limitations"])


def test_projection_framework_reports_no_data_and_no_downscaling_claim():
    status = projections.status()
    assert status["available"] is False
    assert status["sources_held"] == []
    assert "no coarse model has been resampled" in status["reason"].lower()
    assert status["distinction"]["climate_projection"] == "not available"


def test_location_swap_is_detected_and_corrected():
    stored = {"latitude": 37.13, "longitude": -0.221}
    result = location.validate(stored, site="Kieni")
    assert result["valid"] is True
    assert result["swapped"] is True
    assert result["latitude"] == pytest.approx(-0.221)
    assert result["longitude"] == pytest.approx(37.13)
    assert result["in_kenya_bounds"] is True
    assert "reversed" in result["warning"]


def test_location_accepts_a_valid_pair_unchanged():
    result = location.validate({"latitude": -0.42, "longitude": 36.95})
    assert result["valid"] is True
    assert result["swapped"] is False
    assert result["warning"] is None


def test_location_rejects_non_numeric_metadata():
    result = location.validate({"latitude": None, "longitude": 37.0})
    assert result["valid"] is False
    assert result["latitude"] is None


@pytest.mark.skipif(not GRIB.exists(), reason="held GFS cycle is not present")
def test_gfs_cycle_is_read_as_an_analysis_not_a_forecast():
    cycle = forecast.read_cycle(GRIB)
    assert cycle["source_id"] == "noaa-gfs-0p25"
    assert cycle["forecast_hour"] == 0
    assert cycle["is_forecast"] is False
    assert cycle["valid_time"] == cycle["run_time"]
    assert cycle["grid_shape"] == "3 x 4"
    assert len(cycle["bands"]) == 4
    names = set(cycle["variables"])
    assert {"surface_pressure", "temperature_2m", "relative_humidity_2m"} <= names
    assert "not a prediction and carries no lead time" in cycle["capability_note"]
    assert len(cycle["sha256"]) == 64


@pytest.mark.skipif(not GRIB.exists(), reason="held GFS cycle is not present")
def test_point_extraction_lands_inside_the_nyeri_grid_with_plausible_values():
    cycle = forecast.read_cycle(GRIB)
    extracted = forecast.extract_points(cycle, [
        {"site": "Kieni", "latitude": -0.221, "longitude": 37.13},
        {"site": "Outside", "latitude": 10.0, "longitude": 10.0},
    ])
    kieni = extracted[0]
    assert kieni["inside_grid"] is True
    values = {item["variable"]: item["value"] for item in kieni["values"]}
    assert -10.0 < values["temperature_2m"] < 35.0
    assert 0.0 <= values["relative_humidity_2m"] <= 100.0
    assert 50000.0 < values["surface_pressure"] < 90000.0

    outside = extracted[1]
    assert outside["inside_grid"] is False
    assert all(item["value"] is None for item in outside["values"])
