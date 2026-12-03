"""Spatial comparison must not imply more independent observations than exist."""

from __future__ import annotations

from nci_analytics.spatial import independence_groups, series_signature, spatial_comparison


def analysis(site, signature, values):
    return {
        "site": site,
        "series_signature": {"rainfall_depth": signature},
        "rows": [
            {"indicator": "rainfall_annual_total", "period_label": str(2000 + index),
             "value": value}
            for index, value in enumerate(values)
        ],
    }


def test_signature_is_stable_and_sensitive():
    assert series_signature([1.0, 2.0, None]) == series_signature([1.0, 2.0, None])
    assert series_signature([1.0, 2.0]) != series_signature([1.0, 2.1])


def test_sites_sharing_a_cell_are_grouped():
    analyses = [
        analysis("A", "aaa", [100, 110]),
        analysis("B", "aaa", [100, 110]),
        analysis("C", "ccc", [90, 95]),
    ]
    groups = independence_groups(analyses)
    assert groups["distinct_series"] == 2
    assert groups["sites"] == 3
    assert groups["independent"] is False
    assert groups["groups"]["aaa"] == ["A", "B"]


def test_comparison_reports_spread_and_flags_shared_cells():
    analyses = [
        analysis("A", "aaa", [100, 110, 120]),
        analysis("B", "aaa", [100, 110, 120]),
        analysis("C", "ccc", [80, 85, 90]),
    ]
    result = spatial_comparison(analyses, indicator="rainfall_annual_total")
    assert result["available"]
    assert result["comparison"][-1]["spread"] == 30
    assert result["comparison"][-1]["highest"] == "A"
    assert result["independence"]["distinct_series"] == 2
    assert any("identical series" in note for note in result["notes"])


def test_comparison_without_common_periods_is_reported_not_forced():
    analyses = [
        {"site": "A", "series_signature": {"rainfall_depth": "a"},
         "rows": [{"indicator": "rainfall_annual_total", "period_label": "2000", "value": 1.0}]},
        {"site": "B", "series_signature": {"rainfall_depth": "b"},
         "rows": [{"indicator": "rainfall_annual_total", "period_label": "2001", "value": 2.0}]},
    ]
    result = spatial_comparison(analyses, indicator="rainfall_annual_total")
    assert result["available"] is False
    assert "no period" in result["reason"]


def test_missing_indicator_values_are_reported():
    result = spatial_comparison([analysis("A", "a", [1.0])], indicator="spi_12")
    assert result["available"] is False
    assert "no stored values" in result["reason"]
