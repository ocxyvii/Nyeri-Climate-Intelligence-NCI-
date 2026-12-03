"""Baselines, climatology and anomalies."""

from __future__ import annotations

import pytest

from nci_analytics import anomaly as anomaly_module
from nci_analytics.baselines import (
    BASELINES,
    Baseline,
    annual_climatology,
    coverage_check,
    get_baseline,
    monthly_climatology,
    percentile,
)

BASELINE = Baseline(
    key="test-30", label="test", start_year=1991, end_year=2020,
    method="mean", minimum_completeness_pct=90.0, version="1", note="test baseline",
)


def test_percentile_interpolates_like_numpy():
    assert percentile([1, 2, 3, 4, 5], 0.5) == pytest.approx(3.0)
    assert percentile([1, 2, 3, 4], 0.5) == pytest.approx(2.5)
    assert percentile([1, 2, 3, 4], 0.25) == pytest.approx(1.75)
    assert percentile([7], 0.9) == pytest.approx(7.0)
    assert percentile([], 0.5) is None


def test_registered_baselines_are_documented_and_ordered():
    for baseline in BASELINES.values():
        assert baseline.end_year >= baseline.start_year
        assert baseline.method
        assert baseline.note
        assert baseline.years == baseline.end_year - baseline.start_year + 1


def test_unknown_baseline_is_an_error_not_a_default():
    with pytest.raises(KeyError):
        get_baseline("1991-2020")


def test_monthly_climatology_computes_mean_median_and_spread():
    rows = [(1991 + index, 1, 10.0 + index) for index in range(30)]
    result = monthly_climatology(rows, BASELINE)
    january = result["months"][0]
    assert january["years_available"] == 30
    assert january["completeness_pct"] == 100.0
    assert january["mean"] == pytest.approx(24.5)
    assert january["median"] == pytest.approx(24.5)
    assert january["stdev"] == pytest.approx(8.8034, abs=1e-3)
    assert january["sufficient"] is True
    # February has no data at all: absent, not a normal of zero.
    assert result["months"][1]["mean"] is None
    assert result["months"][1]["sufficient"] is False
    assert result["sufficient"] is False


def test_incomplete_months_are_excluded_and_counted_not_zeroed():
    rows = [(1991 + index, 6, None if index % 5 == 0 else 40.0) for index in range(30)]
    result = monthly_climatology(rows, BASELINE)
    june = result["months"][5]
    assert june["years_available"] == 24
    assert june["mean"] == pytest.approx(40.0)
    assert result["excluded_incomplete_months"] == 6
    assert june["sufficient"] is False  # 24 of 30 years is 80%, below the 90% rule


def test_values_outside_the_baseline_period_are_ignored():
    rows = [(1991 + index, 3, 5.0) for index in range(40)]
    result = monthly_climatology(rows, BASELINE)
    assert result["months"][2]["years_available"] == 30
    assert result["months"][2]["mean"] == pytest.approx(5.0)


def test_annual_climatology_reports_an_insufficient_record():
    rows = [(2000 + index, 800.0) for index in range(10)]
    result = annual_climatology(rows, BASELINE)
    assert result["annual"]["years_available"] == 10
    assert result["annual"]["sufficient"] is False
    assert "at least 20 years" in result["annual"]["reason"]


def test_coverage_check_distinguishes_a_normal_from_an_analysis():
    result = coverage_check(range(1991, 2011), BASELINE)
    assert result["years_present_in_period"] == 20
    assert result["sufficient_for_analysis"] is True
    assert result["sufficient_for_normal"] is False


# -- anomalies --------------------------------------------------------------

def test_absolute_and_standardised_anomaly():
    result = anomaly_module.compute_anomaly(
        120.0, 100.0, 20.0, baseline_years=30, unit="mm"
    )
    payload = result.as_dict()
    assert payload["absolute_anomaly"] == pytest.approx(20.0)
    assert payload["percent_departure"] == pytest.approx(20.0)
    assert payload["standardised_anomaly"] == pytest.approx(1.0)
    assert payload["category"] == "above normal"


def test_percentage_departure_is_refused_for_a_near_zero_baseline():
    result = anomaly_module.compute_anomaly(3.0, 0.2, 0.5, baseline_years=30, unit="mm")
    payload = result.as_dict()
    assert payload["absolute_anomaly"] == pytest.approx(2.8)
    assert payload["percent_departure"] is None
    assert any("too close to zero" in reason for reason in payload["reasons"])


def test_percentage_and_z_are_refused_below_twenty_baseline_years():
    payload = anomaly_module.compute_anomaly(120.0, 100.0, 20.0, baseline_years=12, unit="mm").as_dict()
    assert payload["absolute_anomaly"] == pytest.approx(20.0)
    assert payload["percent_departure"] is None
    assert payload["standardised_anomaly"] is None


def test_zero_baseline_spread_yields_no_standardised_anomaly():
    payload = anomaly_module.compute_anomaly(105.0, 100.0, 0.0, baseline_years=30, unit="mm").as_dict()
    assert payload["absolute_anomaly"] == pytest.approx(5.0)
    assert payload["standardised_anomaly"] is None
    assert payload["category"] is None


def test_temperature_get_no_percentage_departure():
    payload = anomaly_module.compute_anomaly(
        18.5, 17.0, 0.8, baseline_years=30, unit="degC", allow_percentage=False
    ).as_dict()
    assert payload["absolute_anomaly"] == pytest.approx(1.5)
    assert payload["percent_departure"] is None
    assert payload["standardised_anomaly"] == pytest.approx(1.875)
    assert not anomaly_module.aggregator_supports_percentage("air_temperature_mean")


def test_missing_observed_value_produces_no_anomaly():
    payload = anomaly_module.compute_anomaly(None, 100.0, 20.0, baseline_years=30, unit="mm").as_dict()
    assert payload["absolute_anomaly"] is None
    assert "observed value is missing" in payload["reasons"]


@pytest.mark.parametrize(
    "z,label",
    [(2.0, "much above normal"), (0.7, "above normal"), (0.0, "near normal"),
     (-0.7, "below normal"), (-2.0, "much below normal")],
)
def test_standardised_bands(z, label):
    assert anomaly_module.categorise(z) == label


def test_band_documentation_states_it_is_not_a_drought_classification():
    documentation = anomaly_module.z_band_documentation()
    assert len(documentation["bands"]) == 5
    assert "not a drought classification" in documentation["note"]
