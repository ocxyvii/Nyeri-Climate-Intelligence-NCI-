"""End-to-end analytics over a Stage 4 product.

Two kinds of test here, kept apart on purpose:

* a **synthetic** product with known arithmetic, testing the engine's wiring;
* a **real** acquisition product, where the expected value is recomputed from
  the daily series inside the test rather than copied from engine output.
"""

from __future__ import annotations

import json
import math
from datetime import date, timedelta
from pathlib import Path

import pytest

from nci_analytics.engine import analyse_product
from nci_analytics.registry import get
from nci_analytics.spatial import spatial_comparison

REAL_PRODUCT = (
    Path(__file__).resolve().parents[3]
    / "data/derived/nci-process/nasa-power/nasa-power-daily-kieni.json"
)

MONTH_DAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def _days(year):
    start = date(year, 1, 1)
    total = 366 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 365
    return [start + timedelta(days=index) for index in range(total)]


def _rain(day):
    # A deterministic seasonal cycle with a fixed dry spell in February.
    day_of_year = day.timetuple().tm_yday
    if day.month == 2 and 10 <= day.day <= 20:
        return 0.0
    return max(0.0, 4.0 + 6.0 * math.sin(2 * math.pi * day_of_year / 365.0))


def _temp(day, base):
    return base + 1.2 * math.sin(2 * math.pi * day.timetuple().tm_yday / 365.0)


def synthetic_product(site="Test", years=range(1991, 2021), incomplete_month=None):
    daily = {"rainfall_depth": [], "air_temperature_mean": [],
             "air_temperature_max": [], "air_temperature_min": []}
    monthly = {"rainfall_depth": {}, "air_temperature_mean": {},
               "air_temperature_max": {}, "air_temperature_min": {}}
    yearly = {name: {} for name in daily}
    seasonal = {name: {} for name in daily}

    for year in years:
        for day in _days(year):
            rain = _rain(day)
            if incomplete_month and (year, day.month) == incomplete_month and day.day > 25:
                rain = None
            values = {
                "rainfall_depth": rain,
                "air_temperature_mean": _temp(day, 17.0),
                "air_temperature_max": _temp(day, 24.0),
                "air_temperature_min": _temp(day, 11.0),
            }
            for name, value in values.items():
                daily[name].append(
                    {"date": day.isoformat(), "value": value,
                     "flag": "valid" if value is not None else "missing", "reasons": []}
                )
                if value is None:
                    monthly[name].setdefault((year, day.month), []).append(None)
                else:
                    monthly[name].setdefault((year, day.month), []).append(value)

    aggregates = []
    for name, months in monthly.items():
        for (year, month), values in sorted(months.items()):
            complete = all(value is not None for value in values)
            value = sum(v for v in values if v is not None) if name == "rainfall_depth" else (
                sum(v for v in values if v is not None) / max(1, sum(1 for v in values if v is not None))
            )
            aggregates.append({
                "variable": name, "frequency": "month", "label": f"{year}-{month:02d}",
                "value": value, "status": "complete" if complete else "incomplete",
                "unit": "mm" if name == "rainfall_depth" else "degC",
            })
            yearly[name].setdefault(year, []).append(value if complete else None)

    for name, years_map in yearly.items():
        for year, values in sorted(years_map.items()):
            complete = all(value is not None for value in values) and len(values) == 12
            usable = [value for value in values if value is not None]
            if not usable:
                total = None
            elif name == "rainfall_depth":
                total = sum(usable)
            else:
                total = sum(usable) / len(usable)
            aggregates.append({
                "variable": name, "frequency": "year", "label": str(year),
                "value": total,
                "status": "complete" if complete else "incomplete",
                "unit": "mm" if name == "rainfall_depth" else "degC",
            })

    for year in years:
        for season, months in (("MAM", (3, 4, 5)), ("OND", (10, 11, 12))):
            selected = [
                value for (y, month), values in monthly["rainfall_depth"].items()
                if y == year and month in months for value in values if value is not None
            ]
            aggregates.append({
                "variable": "rainfall_depth", "frequency": "season",
                "label": f"{year}-{season}", "value": sum(selected),
                "status": "complete", "unit": "mm",
            })

    return {
        "product": "nasa-power-daily", "dataset_slug": "nasa-power-daily", "site": site,
        "location": {"latitude": -0.4, "longitude": 36.9},
        "source": {"provider": "synthetic"},
        "quality": {"status": "passed"},
        "limitations": ["synthetic test product"],
        "daily": daily,
        "aggregates": aggregates,
        "availability": [
            {"variable": name, "completeness_pct": 100.0 if incomplete_month is None else 99.0}
            for name in daily
        ],
    }


@pytest.fixture()
def synthetic_path(tmp_path: Path) -> Path:
    path = tmp_path / "synthetic.json"
    path.write_text(json.dumps(synthetic_product()), encoding="utf-8")
    return path


def test_engine_produces_the_expected_row_families(synthetic_path):
    analysis = analyse_product(synthetic_path)
    indicators = set(analysis["indicators"])
    assert {
        "rainfall_monthly_total", "rainfall_annual_total", "rainfall_seasonal_total",
        "rainfall_wet_days", "rainfall_consecutive_dry_days", "spi_3", "spi_6", "spi_12",
        "temperature_anomaly", "rainfall_trend", "temperature_trend",
        "temperature_warm_days", "seasonal_rainfall_variability",
    } <= indicators
    assert analysis["record"]["first_year"] == 1991
    assert analysis["record"]["last_year"] == 2020
    assert analysis["baseline"]["key"] == "wmo-1991-2020"
    assert analysis["series_signature"]["rainfall_depth"]


def test_every_row_matches_its_indicator_unit(synthetic_path):
    analysis = analyse_product(synthetic_path)
    for row in analysis["rows"]:
        assert row["unit"] == get(row["indicator"]).unit, row["indicator"]
        assert row["quality_status"] in {"complete", "incomplete", "missing"}


def test_monthly_and_annual_totals_are_independently_reproducible(synthetic_path):
    payload = json.loads(synthetic_path.read_text())
    analysis = analyse_product(synthetic_path)
    july_1995 = [d["value"] for d in payload["daily"]["rainfall_depth"]
                 if d["date"].startswith("1995-07")]
    expected_month = sum(july_1995)
    expected_year = sum(d["value"] for d in payload["daily"]["rainfall_depth"]
                        if d["date"].startswith("1995"))

    rows = {(row["indicator"], row["period_label"]): row for row in analysis["rows"]}
    assert rows[("rainfall_monthly_total", "1995-07")]["value"] == pytest.approx(expected_month)
    assert rows[("rainfall_annual_total", "1995")]["value"] == pytest.approx(expected_year)

    mam = [d["value"] for d in payload["daily"]["rainfall_depth"]
           if d["date"].startswith("1995") and d["date"][5:7] in ("03", "04", "05")]
    assert rows[("rainfall_seasonal_total", "1995-MAM")]["value"] == pytest.approx(sum(mam))


def test_an_incomplete_month_is_null_not_scaled_or_zeroed(tmp_path):
    path = tmp_path / "incomplete.json"
    path.write_text(json.dumps(synthetic_product(incomplete_month=(2005, 6))), encoding="utf-8")
    analysis = analyse_product(path)
    rows = {(row["indicator"], row["period_label"]): row for row in analysis["rows"]}
    june = rows[("rainfall_monthly_total", "2005-06")]
    assert june["value"] is None
    assert june["quality_status"] == "incomplete"
    # Anomaly is also null for that month rather than being computed from a partial value.
    assert rows[("rainfall_anomaly", "2005-06")]["value"] is None


def test_baseline_is_recorded_on_every_analysis(synthetic_path):
    analysis = analyse_product(synthetic_path, baseline_key="observed-full")
    assert analysis["baseline"]["key"] == "observed-full"
    assert analysis["baseline"]["start_year"] == 1991
    assert analysis["provenance"]["baseline_key"] == "observed-full"


def test_trend_block_reports_methods_and_caveats(synthetic_path):
    analysis = analyse_product(synthetic_path)
    rainfall = analysis["blocks"]["trends"]["annual_rainfall"]
    assert rainfall["sufficient_data"] is True
    assert rainfall["n"] == 30
    assert set(rainfall["mann_kendall"]) >= {
        "method", "n", "p_value", "direction", "significant", "confidence_interval"
    }


def test_spi_block_documents_its_method_and_limits(synthetic_path):
    analysis = analyse_product(synthetic_path)
    spi = analysis["blocks"]["spi"]["spi_3"]
    assert spi["available"]
    assert spi["baseline"] == {"start": 1991, "end": 2020}
    assert any("meteorological" in note for note in spi["limitations"])
    assert analysis["latest_spi"]["spi_3"]["category"]


def test_confidence_is_a_class_with_reasons(synthetic_path):
    analysis = analyse_product(synthetic_path)
    confidence = analysis["confidence"]
    assert confidence["level"] in {"high", "moderate", "limited", "insufficient"}
    assert confidence["reasons"]
    assert any("not a direct measurement" in reason for reason in confidence["reasons"])


def test_identical_sites_are_reported_as_one_series(tmp_path):
    analyses = []
    for site in ("A", "B"):
        path = tmp_path / f"{site}.json"
        path.write_text(json.dumps(synthetic_product(site=site)), encoding="utf-8")
        analyses.append(analyse_product(path))
    comparison = spatial_comparison(analyses, indicator="rainfall_annual_total")
    assert comparison["available"]
    assert comparison["independence"]["distinct_series"] == 1
    assert any("identical series" in note for note in comparison["notes"])


# -- real data --------------------------------------------------------------

@pytest.mark.skipif(not REAL_PRODUCT.exists(), reason="real Stage 4 product not present")
def test_real_product_1991_rainfall_recomputed_from_the_daily_series():
    payload = json.loads(REAL_PRODUCT.read_text(encoding="utf-8"))
    analysis = analyse_product(REAL_PRODUCT)
    rows = {(row["indicator"], row["period_label"]): row for row in analysis["rows"]}

    annual = sum(d["value"] for d in payload["daily"]["rainfall_depth"]
                 if d["date"].startswith("1991") and d["value"] is not None)
    mam = sum(d["value"] for d in payload["daily"]["rainfall_depth"]
              if d["date"].startswith("1991") and d["date"][5:7] in ("03", "04", "05")
              and d["value"] is not None)

    assert rows[("rainfall_annual_total", "1991")]["value"] == pytest.approx(annual, abs=0.011)
    assert rows[("rainfall_seasonal_total", "1991-MAM")]["value"] == pytest.approx(mam, abs=0.011)
    assert len(analysis["rows"]) > 3000


@pytest.mark.skipif(not REAL_PRODUCT.exists(), reason="real Stage 4 product not present")
def test_real_product_has_no_zero_where_a_value_is_missing():
    analysis = analyse_product(REAL_PRODUCT)
    for row in analysis["rows"]:
        if row["quality_status"] == "incomplete":
            assert row["value"] is None
