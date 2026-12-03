"""Unit tests for the live data layer.

These tests use small synthetic payloads shaped exactly like the provider
responses. They prove parsing, unit handling, fill-value rejection and the
freshness state machine — not that a provider is reachable today. Live reachability
is recorded separately in docs/NCI_LIVE_DATA_TEST_RESULTS.md.
"""

from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import pytest

from nci_live.api import _state
from nci_live.config import PROVIDERS
from nci_live.providers import nasa_power, open_meteo

RETRIEVED = datetime(2026, 12, 1, 0, 30, tzinfo=timezone.utc)

OPEN_METEO_PAYLOAD = [
    {
        "latitude": -0.3866,
        "longitude": 36.9429,
        "generationtime_ms": 0.32,
        "timezone": "GMT",
        "elevation": 1761.0,
        "hourly_units": {
            "time": "iso8601",
            "temperature_2m": "°C",
            "precipitation": "mm",
        },
        "hourly": {
            "time": ["2026-12-01T00:00", "2026-12-01T01:00"],
            "temperature_2m": [15.1, 14.3],
            "precipitation": [0.0, 1.2],
            "weather_code": [3, 61],
        },
        "daily_units": {"temperature_2m_max": "°C", "precipitation_sum": "mm"},
        "daily": {
            "time": ["2026-12-01"],
            "temperature_2m_max": [23.9],
            "precipitation_sum": [2.2],
            "weather_code": [61],
        },
    },
    {
        "latitude": -0.2364,
        "longitude": 36.9420,
        "generationtime_ms": 0.31,
        "timezone": "GMT",
        "elevation": 1800.0,
        "hourly_units": {"temperature_2m": "°C", "precipitation": "mm"},
        "hourly": {
            "time": ["2026-12-01T00:00"],
            "temperature_2m": [None],
            "precipitation": [0.4],
            "weather_code": [2],
        },
        "daily_units": {"temperature_2m_max": "°C"},
        "daily": {"time": [], "temperature_2m_max": []},
    },
]

LOCATIONS = [
    {"slug": "nyeri-town", "name": "Nyeri Town", "admin_area_id": "a", "latitude": -0.4167, "longitude": 36.95},
    {"slug": "kieni", "name": "Kieni", "admin_area_id": "b", "latitude": -0.2364, "longitude": 36.942},
]


def test_open_meteo_url_carries_every_location_and_variable() -> None:
    query = parse_qs(urlparse(open_meteo.build_url(LOCATIONS, "best_match")).query)
    assert query["latitude"] == ["-0.41670,-0.23640"]
    assert query["longitude"] == ["36.95000,36.94200"]
    assert "et0_fao_evapotranspiration" in query["hourly"][0]
    assert "precipitation_sum" in query["daily"][0]
    assert query["timezone"] == ["UTC"]
    assert query["models"] == ["best_match"]


def test_open_meteo_parse_keeps_units_and_skips_nulls() -> None:
    parsed = open_meteo.parse(
        OPEN_METEO_PAYLOAD,
        spec=PROVIDERS["open-meteo"],
        locations=LOCATIONS,
        retrieved_at=RETRIEVED,
        source_url="https://example.test/forecast",
    )

    temperatures = [row for row in parsed["hourly"] if row["variable"] == "temperature_2m"]
    # The second point returned a null temperature, so it contributes no row.
    assert len(temperatures) == 2, "a null temperature must be dropped, not stored as zero"
    assert all(row["unit"] == "°C" for row in temperatures)
    assert all(row["location_slug"] == "nyeri-town" for row in temperatures)
    assert temperatures[0]["observed_at"] == datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)

    rain = [row for row in parsed["hourly"] if row["variable"] == "precipitation"]
    assert [row["value"] for row in rain] == [0.0, 1.2, 0.4]
    assert all(row["unit"] == "mm" for row in rain)

    daily = [row for row in parsed["daily"] if row["variable"] == "precipitation_sum"]
    assert len(daily) == 1 and daily[0]["value"] == 2.2
    assert parsed["valid_from"] == datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    assert parsed["meta"]["note"].startswith("Model forecast output")


def test_open_meteo_rejects_mismatched_point_count() -> None:
    with pytest.raises(ValueError):
        open_meteo.parse(
            [OPEN_METEO_PAYLOAD[0]],
            spec=PROVIDERS["open-meteo"],
            locations=LOCATIONS,
            retrieved_at=RETRIEVED,
            source_url="https://example.test",
        )


POWER_PAYLOAD = {
    "type": "Feature",
    "geometry": {"type": "Point", "coordinates": [36.95, -0.417, 2115.76]},
    "properties": {
        "parameter": {
            "T2M": {"20261125": 16.17, "20261126": -999.0},
            "PRECTOTCORR": {"20261125": 1.24, "20261126": -999.0},
        }
    },
    "parameters": {
        "T2M": {"units": "C", "longname": "Temperature at 2 Meters"},
        "PRECTOTCORR": {"units": "mm/day", "longname": "Precipitation"},
    },
    "header": {"title": "NASA/POWER Source Native Resolution Daily Data"},
}


def test_nasa_power_drops_fill_values_and_keeps_units() -> None:
    parsed = nasa_power.parse(
        POWER_PAYLOAD,
        spec=PROVIDERS["nasa-power"],
        location={"slug": "nyeri-town", "latitude": -0.417, "longitude": 36.95, "admin_area_id": "a"},
        retrieved_at=RETRIEVED,
        source_url="https://example.test/power",
    )

    assert parsed["meta"]["fill_values_dropped"] == 2
    assert parsed["meta"]["values_received"] == 4
    assert len(parsed["observations"]) == 2
    units = {row["variable"]: row["unit"] for row in parsed["observations"]}
    assert units == {"T2M": "C", "PRECTOTCORR": "mm/day"}
    assert all(row["observed_at"].tzinfo is timezone.utc for row in parsed["observations"])
    assert parsed["warnings"] == [], "normal publication latency is not a warning"


def test_nasa_power_window_ends_today() -> None:
    start, end = nasa_power.window(RETRIEVED, days=10)
    assert end == RETRIEVED.date()
    assert (end - start).days == 10


def test_freshness_states_follow_the_provider_thresholds() -> None:
    spec = PROVIDERS["open-meteo"]
    now = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)

    def state_for(minutes: float, health: str = "healthy") -> str:
        return _state(minutes, spec, {"health": health})

    assert state_for(10) == "fresh"
    assert state_for(120) == "recently_updated"
    assert state_for(400) == "delayed"
    assert state_for(2000) == "stale"
    assert state_for(5, health="failing") == "failed"
    assert _state(None, spec, None) == "not_configured"


def test_power_has_a_longer_freshness_window_than_the_forecast() -> None:
    assert (
        PROVIDERS["nasa-power"].freshness_minutes["recent"]
        > PROVIDERS["open-meteo"].freshness_minutes["recent"]
    )
    assert PROVIDERS["nasa-power"].kind == "observation"
    assert PROVIDERS["open-meteo"].kind == "forecast"
