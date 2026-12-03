"""End-to-end processing of the real acquired NASA POWER file.

The assertions recompute expected rainfall independently from the raw JSON, so
a regression in aggregation cannot pass by agreeing with itself.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from nci_process import provenance
from nci_process.products import (
    PowerSeries,
    build_power_products,
    read_power_file,
    site_name,
    validate_power_series,
)

ROOT = Path(__file__).resolve().parents[3]
POWER_FILE = (
    ROOT
    / "data/objects/nci-datasets/datasets/nasa-power-daily/1991-01-01-2025-12-31"
    / "raw/nasa-power-daily-kieni.json"
)

pytestmark = pytest.mark.skipif(
    not POWER_FILE.exists(),
    reason="the acquired NASA POWER file is not present in this checkout",
)


@pytest.fixture(scope="module")
def series() -> PowerSeries:
    return read_power_file(POWER_FILE)


@pytest.fixture(scope="module")
def products() -> dict:
    return build_power_products(POWER_FILE)


def _raw_daily(path: Path, parameter: str) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload["properties"]["parameter"][parameter]


def test_site_label_comes_from_the_acquired_filename():
    assert site_name(POWER_FILE) == "Kieni"


def test_reader_uses_declared_metadata(series):
    assert series.fill_value == -999.0
    assert series.time_standard  # declared by the provider, not assumed
    assert series.declared_start == date(1991, 1, 1)
    assert series.declared_end == date(2025, 12, 31)
    assert set(series.parameters) == {
        "PRECTOTCORR", "T2M", "T2M_MIN", "T2M_MAX", "RH2M", "WS2M", "ALLSKY_SFC_SW_DWN",
    }
    assert series.parameter_units["PRECTOTCORR"] == "mm/day"
    assert series.parameter_units["T2M"] == "C"


def test_series_length_matches_the_declared_period(series):
    days = (series.declared_end - series.declared_start).days + 1
    assert len(series.observations["T2M"]) == days


def test_every_parameter_is_mapped_to_a_canonical_variable(series):
    _, reports, conversions, unmapped = validate_power_series(series)
    assert unmapped == []
    assert len(reports) == 7
    assert {conversion["variable"] for conversion in conversions} == {
        "rainfall_depth", "air_temperature_mean", "air_temperature_min",
        "air_temperature_max", "relative_humidity", "wind_speed", "solar_radiation",
    }


def test_quality_is_passed_and_complete(products):
    assert products["quality"]["status"] == "passed"
    for item in products["availability"]:
        assert item["completeness_pct"] == 100.0
        assert item["status"] == "passed"


def test_monthly_rainfall_equals_the_independent_daily_sum(products):
    raw = _raw_daily(POWER_FILE, "PRECTOTCORR")
    expected = sum(value for day, value in raw.items() if day.startswith("199101") and value != -999.0)
    row = next(
        item for item in products["aggregates"]
        if item["variable"] == "rainfall_depth"
        and item["frequency"] == "month" and item["label"] == "1991-01"
    )
    assert row["value"] == pytest.approx(expected, rel=1e-9)
    assert row["status"] == "complete"
    assert row["unit"] == "mm"


def test_annual_rainfall_equals_the_sum_of_every_daily_value(products):
    raw = _raw_daily(POWER_FILE, "PRECTOTCORR")
    expected = sum(value for day, value in raw.items() if day.startswith("1991") and value != -999.0)
    row = next(
        item for item in products["aggregates"]
        if item["variable"] == "rainfall_depth"
        and item["frequency"] == "year" and item["label"] == "1991"
    )
    assert row["value"] == pytest.approx(expected, rel=1e-9)


def test_seasonal_rainfall_covers_only_the_season_months(products):
    raw = _raw_daily(POWER_FILE, "PRECTOTCORR")
    expected = sum(
        value for day, value in raw.items()
        if day.startswith("1991") and 3 <= int(day[4:6]) <= 5 and value != -999.0
    )
    row = next(
        item for item in products["aggregates"]
        if item["variable"] == "rainfall_depth"
        and item["frequency"] == "season" and item["label"] == "1991-MAM"
    )
    assert row["value"] == pytest.approx(expected, rel=1e-9)
    assert row["status"] == "complete"
    assert row["expected"] == 92


def test_monthly_mean_temperature_is_between_daily_minimum_and_maximum(products):
    january = {
        item["variable"]: item["value"]
        for item in products["aggregates"]
        if item["frequency"] == "month" and item["label"] == "1991-01"
    }
    assert january["air_temperature_min"] <= january["air_temperature_mean"] <= january["air_temperature_max"]


def test_daily_records_keep_their_suspect_flags(products):
    rainfall = products["daily"]["rainfall_depth"]
    assert all(item["flag"] in {"valid", "suspect", "missing", "invalid"} for item in rainfall)
    assert any(item["value"] is None for item in rainfall) is False  # POWER fills 0.0, not -999, here


def test_limitations_state_that_power_is_not_a_ward_measurement(products):
    joined = " ".join(products["limitations"])
    assert "not a ward measurement" in joined
    assert "reanalysis" in joined


def test_spatial_representation_is_declared(products):
    assert products["location"]["crs"] == "EPSG:4326"
    assert "grid cell" in products["location"]["spatial_representation"]


def test_run_manifest_is_reproducible(tmp_path):
    first = provenance.ProcessingRun(pipeline="test", parameters={"a": 1})
    first.add_input(POWER_FILE, role="raw", dataset_slug="nasa-power-daily")
    second = provenance.ProcessingRun(pipeline="test", parameters={"a": 1})
    second.add_input(POWER_FILE, role="raw", dataset_slug="nasa-power-daily")
    assert first.config_hash == second.config_hash
    assert len(first.config_hash) == 64

    changed = provenance.ProcessingRun(pipeline="test", parameters={"a": 2})
    changed.add_input(POWER_FILE, role="raw", dataset_slug="nasa-power-daily")
    assert changed.config_hash != first.config_hash


def test_manifest_records_output_hashes(tmp_path):
    run = provenance.ProcessingRun(pipeline="test", parameters={})
    output = tmp_path / "product.json"
    output.write_text('{"value": 1}', encoding="utf-8")
    run.add_output(output, kind="analysis_ready")
    manifest = run.write(tmp_path / "manifest.json")
    assert manifest["outputs"][0]["sha256"]
    assert manifest["outputs"][0]["bytes"] == 12
    assert (tmp_path / "manifest.json").exists()
