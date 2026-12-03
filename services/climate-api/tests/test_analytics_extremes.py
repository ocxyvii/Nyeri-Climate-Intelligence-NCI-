"""Daily precipitation and temperature extreme indices."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from nci_analytics.extremes import (
    DailyPoint,
    annual_rainfall_extremes,
    max_consecutive,
    max_rolling_sum,
    points_from_pairs,
    temperature_extremes,
    very_wet_day_indices,
    wet_days,
    dry_days,
)


def series(values, start=date(2024, 1, 1)):
    return [
        DailyPoint(start + timedelta(days=index), value if value is None else float(value))
        for index, value in enumerate(values)
    ]


def full_year(values_by_day):
    start = date(2024, 1, 1)
    return [
        DailyPoint(start + timedelta(days=index), float(values_by_day(index)))
        for index in range(366)
    ]


def test_wet_and_dry_day_counts_use_the_documented_threshold():
    points = points_from_pairs(
        [(date(2024, 1, 1) + timedelta(days=index), value) for index, value in
         enumerate([0, 2, 0.9, 5, 0, 0, 1.0, 3, 1, 4])]
    )
    # 2, 5, 1.0, 3, 1, 4 are wet (the 1.0 mm day counts); 0, 0.9, 0, 0 are dry.
    assert wet_days(points) == 6
    assert dry_days(points) == 4
    assert wet_days(points) + dry_days(points) == len(points)


def test_threshold_is_configurable_and_applied():
    points = series([0.5, 1.5, 2.5])
    assert wet_days(points, threshold_mm=1.0) == 2
    assert wet_days(points, threshold_mm=2.0) == 1


def test_a_missing_day_breaks_a_run():
    points = series([1, 0, 0, None, 0, 0, 0])
    assert max_consecutive(points, predicate=lambda value: value < 1.0) == 3


def test_rolling_sum_requires_consecutive_days():
    points = series([10, 10, 10, 10, 10])
    assert max_rolling_sum(points, window=5) == pytest.approx(50.0)
    # Remove a day in the middle: the window can no longer be satisfied.
    gapped = [point for index, point in enumerate(points) if index != 2]
    gapped[2] = DailyPoint(gapped[2].day + timedelta(days=2), 10.0)
    assert max_rolling_sum(gapped, window=5) is None


def test_annual_extremes_on_a_complete_year():
    points = full_year(lambda index: 6.0 if index % 3 == 0 else 0.0)
    result = annual_rainfall_extremes(points, year=2024)
    assert result["computable"] is True
    assert result["days_available"] == 366
    assert result["wet_days"] == 122
    assert result["dry_days"] == 244
    assert result["annual_total_mm"] == pytest.approx(732.0)
    assert result["max_1day_mm"] == pytest.approx(6.0)
    assert result["max_5day_mm"] == pytest.approx(12.0)  # days 0 and 3 only
    assert result["consecutive_dry_days"] == 2
    assert result["simple_daily_intensity_mm"] == pytest.approx(732.0 / 122, abs=1e-3)


def test_a_partial_year_is_not_given_an_extreme_statistic():
    points = series([5.0] * 100)
    result = annual_rainfall_extremes(points, year=2024)
    assert result["computable"] is False
    assert "required" in result["reason"]
    assert "max_1day_mm" not in result


def test_very_wet_threshold_comes_from_the_baseline_not_the_assessed_year():
    baseline = [
        DailyPoint(date(2000, 1, 1) + timedelta(days=index), 1.0 + index % 20)
        for index in range(400)
    ]
    assessed = [
        DailyPoint(date(2024, 1, 1) + timedelta(days=index), 50.0 if index < 5 else 1.0)
        for index in range(366)
    ]
    result = very_wet_day_indices(baseline + assessed, baseline_years=[2000])
    assert result["available"]
    assert result["threshold_mm"] < 20
    assert result["by_year"][2024]["very_wet_day_count"] == 5


def test_very_wet_index_needs_enough_baseline_wet_days():
    points = series([2.0] * 10)
    result = very_wet_day_indices(points, baseline_years=[2024])
    assert result["available"] is False
    assert "at least 100" in result["reason"]


def test_warm_days_and_cold_nights_use_monthly_percentiles():
    baseline_years = range(1991, 2021)
    baseline_max = [
        DailyPoint(date(year, 1, 1) + timedelta(days=index), 20.0 + index * 0.01)
        for year in baseline_years
        for index in range(365)
    ]
    assessed = [DailyPoint(date(2024, 1, 1) + timedelta(days=index), 40.0) for index in range(366)]
    result = temperature_extremes(
        baseline_max + assessed,
        [],
        baseline_years=list(baseline_years),
        year=2024,
    )
    assert result["computable"]
    assert result["warm_days"] == 366
    assert result["cold_nights"] is None


def test_a_heat_event_needs_three_consecutive_days_above_the_threshold():
    baseline_years = list(range(1991, 2021))
    baseline = [
        DailyPoint(date(year, 1, 1) + timedelta(days=index), 20.0 + index * 0.001)
        for year in baseline_years
        for index in range(365)
    ]
    two_days = [DailyPoint(date(2024, 1, 10 + index), 45.0) for index in range(2)]
    three_days = [DailyPoint(date(2024, 2, 10 + index), 45.0) for index in range(3)]
    normal = [
        DailyPoint(date(2024, 1, 1) + timedelta(days=index), 19.0)
        for index in range(366)
        if (date(2024, 1, 1) + timedelta(days=index)).month != 2
    ]
    result = temperature_extremes(
        baseline + two_days + three_days + normal,
        [],
        baseline_years=baseline_years,
        year=2024,
    )
    assert result["computable"]
    assert result["heat_events"] == 1
    assert result["longest_heat_event_days"] == 3
    assert "3 consecutive days" in result["heat_event_definition"]
