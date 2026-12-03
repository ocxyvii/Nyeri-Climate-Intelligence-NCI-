"""Quality assessment: flags, report counts and status rules."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from nci_process.quality import assess_series, assess_value, summarise_reports
from nci_process.variables import variable


def series(values, start=date(2024, 1, 1)):
    return [
        (start + timedelta(days=index), value)
        for index, value in enumerate(values)
    ]


def test_fill_value_is_missing_not_zero():
    flag, reasons = assess_value(variable("rainfall_depth"), -999.0, fill_value=-999.0)
    assert flag == "missing"
    assert "fill value" in reasons[0]


def test_none_is_missing():
    flag, _ = assess_value(variable("rainfall_depth"), None, fill_value=-999.0)
    assert flag == "missing"


def test_negative_rainfall_is_invalid():
    flag, reasons = assess_value(variable("rainfall_depth"), -1.2, fill_value=-999.0)
    assert flag == "invalid"
    assert "physical range" in reasons[0]


def test_extreme_rainfall_is_suspect_and_retained():
    flag, reasons = assess_value(variable("rainfall_depth"), 220.0, fill_value=-999.0)
    assert flag == "suspect"
    assert "normal range" in reasons[0]


def test_rainfall_thresholds_are_not_applied_to_temperature():
    flag, _ = assess_value(variable("air_temperature_mean"), 22.0, fill_value=-999.0)
    assert flag == "valid"
    frozen, _ = assess_value(variable("air_temperature_mean"), -18.0, fill_value=-999.0)
    assert frozen == "suspect"


def test_humidity_above_100_percent_is_invalid():
    flag, _ = assess_value(variable("relative_humidity"), 118.0, fill_value=-999.0)
    assert flag == "invalid"


def test_nan_is_invalid():
    flag, _ = assess_value(variable("air_temperature_mean"), float("nan"), fill_value=-999.0)
    assert flag == "invalid"


def test_passing_series_reports_full_completeness():
    observations, report = assess_series(
        variable("rainfall_depth"), series([0.0, 1.0, 2.0]), fill_value=-999.0
    )
    assert report.status == "passed"
    assert report.completeness_pct == 100.0
    assert len(observations) == 3
    assert all(item.flag == "valid" for item in observations)


def test_a_gap_in_the_calendar_is_reported():
    pairs = [(date(2024, 1, 1), 1.0), (date(2024, 1, 3), 2.0)]
    _, report = assess_series(
        variable("rainfall_depth"), pairs, fill_value=-999.0,
        expected_start=date(2024, 1, 1), expected_end=date(2024, 1, 3),
    )
    assert report.expected_days == 3
    assert report.status == "passed_with_warnings"
    assert any("no record at all" in warning for warning in report.warnings)


def test_duplicate_timestamp_is_flagged_and_only_one_value_counts():
    pairs = [(date(2024, 1, 1), 1.0), (date(2024, 1, 1), 9.0)]
    observations, report = assess_series(variable("rainfall_depth"), pairs, fill_value=-999.0)
    assert report.duplicates == 1
    assert observations[1].flag == "invalid"
    assert "duplicate" in observations[1].reasons[0]


def test_invalid_values_do_not_make_the_series_fail_on_their_own():
    pairs = [(date(2024, 1, 1), -5.0), (date(2024, 1, 2), 3.0)]
    _, report = assess_series(variable("rainfall_depth"), pairs, fill_value=-999.0)
    assert report.invalid == 1
    assert report.status == "passed_with_warnings"


def test_a_series_with_no_usable_value_fails():
    pairs = [(date(2024, 1, 1), None), (date(2024, 1, 2), -999.0)]
    _, report = assess_series(variable("rainfall_depth"), pairs, fill_value=-999.0)
    assert report.status == "failed"


def test_more_than_a_quarter_unusable_fails():
    pairs = [(date(2024, 1, 1), 1.0)] + [
        (date(2024, 1, 1) + timedelta(days=offset), -999.0) for offset in range(1, 10)
    ]
    _, report = assess_series(variable("rainfall_depth"), pairs, fill_value=-999.0)
    assert report.status == "failed"
    assert any("25%" in warning for warning in report.warnings)


def test_summary_takes_the_worst_status():
    _, good = assess_series(variable("rainfall_depth"), series([1.0, 1.0]), fill_value=-999.0)
    _, bad = assess_series(variable("air_temperature_mean"), [(date(2024, 1, 1), None)], fill_value=-999.0)
    summary = summarise_reports([good, bad])
    assert summary["status"] == "failed"
    assert summary["failed"] == ["air_temperature_mean"]
