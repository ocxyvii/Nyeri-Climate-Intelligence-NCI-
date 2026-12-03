"""Temporal harmonisation: periods, leap years, completeness, aggregation."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from nci_process import temporal
from nci_process.types import Observation


def obs(day: str, value, flag: str = "valid") -> Observation:
    return Observation(date.fromisoformat(day), value, flag)


def test_parse_date_accepts_the_two_supported_formats():
    assert temporal.parse_date("20240131") == date(2024, 1, 31)
    assert temporal.parse_date("2024-01-31") == date(2024, 1, 31)


def test_parse_date_refuses_an_ambiguous_format():
    with pytest.raises(ValueError):
        temporal.parse_date("31/01/2024")


def test_nairobi_is_utc_plus_three_with_no_daylight_saving():
    winter = temporal.to_nairobi(datetime(2024, 1, 15, 9, 0, tzinfo=temporal.UTC))
    summer = temporal.to_nairobi(datetime(2024, 7, 15, 9, 0, tzinfo=temporal.UTC))
    assert winter.utcoffset() == summer.utcoffset()
    assert winter.hour == 12


def test_naive_instant_is_interpreted_as_nairobi():
    utc = temporal.to_utc(datetime(2024, 3, 1, 12, 0))
    assert utc.hour == 9


def test_dekad_boundaries():
    assert temporal.dekad_of(date(2024, 1, 10)) == 1
    assert temporal.dekad_of(date(2024, 1, 11)) == 2
    assert temporal.dekad_of(date(2024, 1, 20)) == 2
    assert temporal.dekad_of(date(2024, 1, 21)) == 3


def test_third_dekad_ends_on_the_real_month_end():
    february_leap = temporal.period_for("dekad", date(2024, 2, 25))
    february_normal = temporal.period_for("dekad", date(2023, 2, 25))
    assert february_leap.end == date(2024, 2, 29)
    assert february_normal.end == date(2023, 2, 28)


def test_a_dekad_is_not_a_third_of_a_month():
    january_third = temporal.period_for("dekad", date(2024, 1, 25))
    assert january_third.expected_days == 11  # 21..31, not 31/3


def test_leap_year_month_length():
    assert temporal.period_for("month", date(2024, 2, 1)).expected_days == 29
    assert temporal.period_for("month", date(2023, 2, 1)).expected_days == 28


def test_season_membership_excludes_other_months():
    assert temporal.season_of(date(2024, 1, 15)) is None
    assert temporal.season_of(date(2024, 4, 1)) == "MAM"
    assert temporal.season_of(date(2024, 11, 1)) == "OND"


def test_periods_cover_the_range_once_per_label():
    months = temporal.periods("month", date(2024, 1, 15), date(2024, 3, 15))
    assert [period.label for period in months] == ["2024-01", "2024-02", "2024-03"]
    assert months[0].start == date(2024, 1, 15)


def test_seasonal_periods_advance_by_year_and_do_not_loop():
    seasons = temporal.periods("season", date(2020, 1, 1), date(2022, 12, 31), season="MAM")
    assert [period.label for period in seasons] == ["2020-MAM", "2021-MAM", "2022-MAM"]


def test_monthly_rainfall_sums_daily_depths():
    observations = [obs(f"2024-01-{day:02d}", 1.5) for day in range(1, 32)]
    rows = temporal.aggregate(
        observations, variable="rainfall_depth", method="sum",
        frequency="month", start=date(2024, 1, 1), end=date(2024, 1, 31),
    )
    assert rows[0].value == pytest.approx(46.5)
    assert rows[0].status == "complete"


def test_temperature_mean_is_not_summed():
    observations = [obs(f"2024-01-{day:02d}", 20.0) for day in range(1, 32)]
    rows = temporal.aggregate(
        observations, variable="air_temperature_mean", method="mean",
        frequency="month", start=date(2024, 1, 1), end=date(2024, 1, 31),
    )
    assert rows[0].value == pytest.approx(20.0)


def test_summing_temperature_is_refused():
    with pytest.raises(ValueError):
        temporal.validate_aggregation("temperature", "sum")


def test_minimum_of_a_month_uses_daily_minima():
    observations = [obs(f"2024-04-{day:02d}", 10.0 + day) for day in range(1, 31)]
    rows = temporal.aggregate(
        observations, variable="air_temperature_min", method="min",
        frequency="month", start=date(2024, 4, 1), end=date(2024, 4, 30),
    )
    assert rows[0].value == pytest.approx(11.0)


def test_partial_month_is_reported_as_partial_and_not_scaled_up():
    observations = [obs(f"2024-01-{day:02d}", 2.0) for day in range(1, 11)]
    rows = temporal.aggregate(
        observations, variable="rainfall_depth", method="sum",
        frequency="month", start=date(2024, 1, 1), end=date(2024, 1, 31),
    )
    assert rows[0].value == pytest.approx(20.0)
    assert rows[0].status == "partial"
    assert rows[0].completeness_pct == pytest.approx(32.26, abs=0.01)


def test_missing_values_are_excluded_and_never_treated_as_zero():
    observations = [obs("2024-01-01", 3.0), obs("2024-01-02", None, "missing"), obs("2024-01-03", 4.0)]
    rows = temporal.aggregate(
        observations, variable="rainfall_depth", method="sum",
        frequency="month", start=date(2024, 1, 1), end=date(2024, 1, 3),
    )
    assert rows[0].value == pytest.approx(7.0)
    assert rows[0].contributing == 2
    assert rows[0].expected == 3
    assert rows[0].missing == 1


def test_a_period_with_no_usable_value_is_missing_not_zero():
    observations = [obs("2024-05-01", None, "missing")]
    rows = temporal.aggregate(
        observations, variable="rainfall_depth", method="sum",
        frequency="month", start=date(2024, 5, 1), end=date(2024, 5, 31),
    )
    assert rows[0].value is None
    assert rows[0].status == "missing"


def test_a_season_does_not_absorb_out_of_season_observations():
    observations = [
        obs("2024-01-15", 100.0),
        obs("2024-04-01", 10.0),
    ]
    rows = temporal.aggregate(
        observations, variable="rainfall_depth", method="sum",
        frequency="season", start=date(2024, 1, 1), end=date(2024, 12, 31), season="MAM",
    )
    assert rows[0].value == pytest.approx(10.0)


def test_suspect_values_contribute_but_are_counted():
    observations = [obs("2024-06-01", 5.0), obs("2024-06-02", 200.0, "suspect")]
    rows = temporal.aggregate(
        observations, variable="rainfall_depth", method="sum",
        frequency="month", start=date(2024, 6, 1), end=date(2024, 6, 30),
    )
    assert rows[0].value == pytest.approx(205.0)
    assert rows[0].suspect == 1


def test_invalid_values_do_not_contribute():
    observations = [obs("2024-06-01", 5.0), obs("2024-06-02", -3.0, "invalid")]
    rows = temporal.aggregate(
        observations, variable="rainfall_depth", method="sum",
        frequency="month", start=date(2024, 6, 1), end=date(2024, 6, 30),
    )
    assert rows[0].value == pytest.approx(5.0)
    assert rows[0].invalid == 1


def test_duplicate_dates_are_detected():
    duplicates = temporal.find_duplicates([obs("2024-01-01", 1.0), obs("2024-01-01", 2.0)])
    assert duplicates == [date(2024, 1, 1)]


def test_missing_dates_lists_the_gap():
    gap = temporal.missing_dates(
        [obs("2024-01-01", 1.0), obs("2024-01-03", 1.0)],
        date(2024, 1, 1), date(2024, 1, 3),
    )
    assert gap == [date(2024, 1, 2)]


def test_unknown_frequency_is_refused():
    with pytest.raises(ValueError):
        temporal.periods("fortnight", date(2024, 1, 1), date(2024, 2, 1))
