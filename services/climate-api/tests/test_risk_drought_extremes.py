"""Drought persistence and extreme-event detection on synthetic daily series."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from nci_risk import agriculture, drought, extremes


def monthly(values, start_year=2020, start_month=1):
    rows = []
    year, month = start_year, start_month
    for value in values:
        rows.append({"period": f"{year}-{month:02d}", "value": value})
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return rows


def test_spi_categories_match_mckee_bands():
    assert drought.classify_spi(None) == "not available"
    assert drought.classify_spi(-0.5) == "near normal"
    assert drought.classify_spi(-1.2) == "moderately dry"
    assert drought.classify_spi(-1.6) == "severely dry"
    assert drought.classify_spi(-2.4) == "extremely dry"
    assert drought.classify_spi(2.4) == "extremely wet"


def test_persistence_counts_only_contiguous_months_below_threshold():
    series = monthly([0.2, -1.1, -1.4, -1.8, -0.5])
    result = drought.persistence(series)
    assert result["months"] == 0
    assert result["severity"] is None

    series = monthly([0.2, -1.1, -1.4, -1.8])
    result = drought.persistence(series)
    assert result["months"] == 3
    assert result["start"] == "2020-02"
    assert result["severity"] == -1.8


def test_persistence_stops_at_a_gap():
    series = [
        {"period": "2020-10", "value": -1.2},
        {"period": "2020-12", "value": -1.4},
        {"period": "2021-01", "value": -1.6},
    ]
    result = drought.persistence(series)
    assert result["months"] == 2
    assert result["start"] == "2020-12"


def test_drought_assessment_escalates_on_severity_and_persistence():
    series = {
        3: monthly([0.4, -0.2, -1.1]),
        6: monthly([0.3, -0.4, -1.2]),
        12: monthly([0.5, 0.2, -1.1]),
    }
    watch = drought.assess("Kieni", series)
    assert watch["status"] == "watch"
    assert watch["spi"][3] == -1.1
    assert watch["agricultural_status"] == "not_assessed"
    assert watch["hydrological_status"] == "not_assessed"
    assert watch["review_required"] is True

    series[3] = monthly([-1.1, -1.6, -1.9])
    warning = drought.assess("Kieni", series)
    assert warning["status"] == "warning"
    assert warning["persistence"]["months"] == 3
    assert any("persisted" in reason for reason in warning["reasons"])


def test_drought_assessment_refuses_without_spi():
    result = drought.assess("Kieni", {})
    assert result["available"] is False
    assert "no drought status" in result["reason"]


def test_long_term_drought_escalates_status():
    series = {
        3: monthly([0.1, 0.2, 0.3]),
        6: monthly([0.1, 0.2, 0.3]),
        12: monthly([0.1, 0.2, -2.1]),
    }
    result = drought.assess("Kieni", series)
    assert result["status"] == "warning"
    assert any("SPI-12" in reason for reason in result["reasons"])


def daily(start: date, values):
    return [
        {"date": (start + timedelta(days=index)).isoformat(), "value": value, "flag": "valid" if value is not None else "missing"}
        for index, value in enumerate(values)
    ]


def test_percentile_linear_interpolation_and_empty():
    assert extremes.percentile([], 95) is None
    assert extremes.percentile([5], 95) == 5.0
    assert extremes.percentile([0, 10], 50) == 5.0
    assert extremes.percentile([1, 2, 3, 4], 100) == 4.0


def test_heavy_rain_days_use_strict_threshold():
    rows = daily(date(2024, 1, 1), [0.0, 10.0, 20.0, 30.0])
    events = extremes.detect_heavy_rain_days(rows, 20.0)
    assert len(events) == 1
    assert events[0]["peak_value"] == 30.0
    assert events[0]["start_date"] == "2024-01-04"
    assert events[0]["hazard_id"] == "extreme_daily_rainfall"


def test_runs_break_on_missing_day_and_respect_minimum_length():
    rows = daily(date(2024, 1, 1), [35.0, 35.0, None, 35.0, 35.0, 35.0])
    thresholds = {month: 30.0 for month in range(1, 13)}
    events = extremes.detect_heat_runs(rows, thresholds, min_days=3)
    assert len(events) == 1
    assert events[0]["duration_days"] == 3
    assert events[0]["start_date"] == "2024-01-04"


def test_dry_spell_detection_is_windowed():
    values = [0.0] * 20
    for index in range(10, 20):
        values[index] = 5.0
    rows = daily(date(2024, 3, 1), values)
    events = extremes.detect_dry_spells(rows, min_days=10, start=date(2024, 3, 1), end=date(2024, 3, 20))
    assert len(events) == 1
    assert events[0]["duration_days"] == 10
    assert events[0]["hazard_id"] == "agricultural_dry_spell"

    outside = extremes.detect_dry_spells(rows, min_days=10, start=date(2024, 3, 11), end=date(2024, 3, 20))
    assert outside == []


def test_five_day_windows_skip_incomplete_windows():
    values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    rows = daily(date(2024, 1, 1), values)
    events = extremes.five_day_windows(rows, 14.0)
    assert len(events) == 2
    assert events[0]["peak_value"] == 15.0
    assert events[1]["peak_value"] == 20.0

    broken = daily(date(2024, 1, 1), [1.0, 2.0, 3.0, None, 5.0, 6.0])
    assert extremes.five_day_windows(broken, 1.0) == []


def test_seasonal_summary_reports_percentile_without_crop_claims():
    start = date(1991, 1, 1)
    rainfall = []
    day = start
    while day <= date(2021, 12, 31):
        rainfall.append({
            "date": day.isoformat(),
            "value": 3.0 if day.month in {3, 4, 5} else 1.0,
            "flag": "valid",
        })
        day += timedelta(days=1)
    result = agriculture.seasonal_summary(rainfall, [])
    assert result["available"] is True
    mam = next(item for item in result["seasons"] if item["season"] == "MAM")
    assert mam["latest_year"] == 2021
    assert mam["baseline_years"] == 30
    assert mam["percentile_rank"] is not None
    assert result["crop_specific"] is False
    assert "No verified Nyeri crop calendar" in result["reason_crop_specific"]
