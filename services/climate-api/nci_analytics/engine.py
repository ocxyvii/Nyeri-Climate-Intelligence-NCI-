"""Analytics engine: Stage 4 products in, indicators out.

Input is the validated Stage 4 product payload (`data/derived/nci-process/...`):
monthly, seasonal and annual aggregates plus the flagged daily series. Nothing
here re-reads the raw provider file, so the analytics layer inherits the quality
control and unit handling that already ran.

Every result row carries its indicator id, period, value, unit, completeness and
quality status. Method-level limitations travel with the payload, not only in the
documentation.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from statistics import mean
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from . import anomaly as anomaly_module
from . import baselines, extremes, registry
from .confidence import classify_for_site
from .spatial import series_signature
from .spi import compute_spi
from .trends import analyse_trend

POWER_SOURCE = "reanalysis"
RAINFALL = "rainfall_depth"
TMEAN = "air_temperature_mean"
TMIN = "air_temperature_min"
TMAX = "air_temperature_max"


@dataclass
class Product:
    path: Path
    payload: dict

    @property
    def site(self) -> str:
        return self.payload["site"]

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.path.read_bytes()).hexdigest()


def load_product(path: Path) -> Product:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("site", "daily", "aggregates", "location", "quality"):
        if key not in payload:
            raise ValueError(f"{path} is not a Stage 4 analysis-ready product (missing {key!r})")
    return Product(Path(path), payload)


def _monthly(product: Product, variable: str) -> List[Tuple[int, int, Optional[float]]]:
    rows = []
    for item in product.payload["aggregates"]:
        if item["variable"] != variable or item["frequency"] != "month":
            continue
        year, month = (int(part) for part in item["label"].split("-"))
        value = item["value"] if item.get("status") == "complete" else None
        rows.append((year, month, value))
    return sorted(rows)


def _annual(product: Product, variable: str) -> List[Tuple[int, Optional[float]]]:
    rows = []
    for item in product.payload["aggregates"]:
        if item["variable"] != variable or item["frequency"] != "year":
            continue
        value = item["value"] if item.get("status") == "complete" else None
        rows.append((int(item["label"]), value))
    return sorted(rows)


def _seasonal(product: Product, variable: str) -> List[Tuple[str, Optional[float]]]:
    rows = []
    for item in product.payload["aggregates"]:
        if item["variable"] != variable or item["frequency"] != "season":
            continue
        rows.append((item["label"], item["value"] if item.get("status") == "complete" else None))
    return sorted(rows)


def _daily_points(product: Product, variable: str) -> List[extremes.DailyPoint]:
    points = []
    for record in product.payload["daily"].get(variable, []):
        value = record["value"] if record["flag"] in {"valid", "suspect"} else None
        points.append(extremes.DailyPoint(date.fromisoformat(record["date"]), value))
    points.sort(key=lambda point: point.day)
    return points


def _completeness(product: Product, variable: str) -> Optional[float]:
    for item in product.payload["availability"]:
        if item["variable"] == variable:
            return item["completeness_pct"]
    return None


def _row(
    indicator: str,
    *,
    label: str,
    start: Optional[date],
    end: Optional[date],
    value,
    unit: str,
    quality: str = "complete",
    completeness_pct: Optional[float] = None,
    extra: Optional[dict] = None,
) -> dict:
    return {
        "indicator": indicator,
        "period_label": label,
        "period_start": start.isoformat() if start else None,
        "period_end": end.isoformat() if end else None,
        "value": value,
        "unit": unit,
        "quality_status": quality,
        "completeness_pct": completeness_pct,
        "detail": extra or {},
    }


def _month_bounds(year: int, month: int) -> Tuple[date, date]:
    last = [31, 29 if (year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)) else 28,
            31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1]
    return date(year, month, 1), date(year, month, last)


def _baseline_bounds(baseline: baselines.Baseline) -> Tuple[date, date]:
    return date(baseline.start_year, 1, 1), date(baseline.end_year, 12, 31)


def analyse_product(
    path: Path,
    *,
    baseline_key: str = "wmo-1991-2020",
    spi_scales: Sequence[int] = (3, 6, 12),
    include_series: bool = True,
) -> dict:
    """Full indicator set for one validated point product."""
    product = load_product(path)
    baseline = baselines.get_baseline(baseline_key)
    rows: List[dict] = []
    blocks: Dict[str, dict] = {}

    monthly_rain = _monthly(product, RAINFALL)
    annual_rain = _annual(product, RAINFALL)
    monthly_tmean = _monthly(product, TMEAN)
    annual_tmean = _annual(product, TMEAN)
    annual_tmax = _annual(product, TMAX)
    annual_tmin = _annual(product, TMIN)
    seasonal_rain = _seasonal(product, RAINFALL)

    years = [year for year, value in annual_rain if value is not None]
    record_years = (max(years) - min(years) + 1) if years else 0

    # -- 1. monthly and annual values -----------------------------------
    for year, month, value in monthly_rain:
        start, end = _month_bounds(year, month)
        rows.append(_row("rainfall_monthly_total", label=f"{year}-{month:02d}", start=start, end=end,
                         value=value, unit="mm",
                         quality="complete" if value is not None else "incomplete",
                         completeness_pct=_completeness(product, RAINFALL)))
    for year, value in annual_rain:
        rows.append(_row("rainfall_annual_total", label=str(year), start=date(year, 1, 1),
                         end=date(year, 12, 31), value=value, unit="mm",
                         quality="complete" if value is not None else "incomplete",
                         completeness_pct=_completeness(product, RAINFALL)))
    for label, value in seasonal_rain:
        rows.append(_row("rainfall_seasonal_total", label=label, start=None, end=None,
                         value=value, unit="mm",
                         quality="complete" if value is not None else "incomplete"))

    for indicator, variable in (
        ("temperature_mean_monthly", TMEAN),
        ("temperature_min_monthly", TMIN),
        ("temperature_max_monthly", TMAX),
    ):
        for year, month, value in _monthly(product, variable):
            start, end = _month_bounds(year, month)
            rows.append(_row(indicator, label=f"{year}-{month:02d}", start=start, end=end,
                             value=value, unit="degC",
                             quality="complete" if value is not None else "incomplete",
                             completeness_pct=_completeness(product, variable)))

    # -- 2. climatology --------------------------------------------------
    rain_climatology = baselines.monthly_climatology(monthly_rain, baseline)
    mean_climatology = baselines.monthly_climatology(monthly_tmean, baseline)
    annual_climatology = baselines.annual_climatology(annual_rain, baseline)
    blocks["climatology"] = {
        "rainfall": rain_climatology,
        "air_temperature_mean": mean_climatology,
        "annual_rainfall": annual_climatology,
    }
    baseline_sufficient = bool(rain_climatology["sufficient"])

    # -- 3. anomalies ----------------------------------------------------
    rain_by_month = {(year, month): value for year, month, value in monthly_rain}
    temp_by_month = {(year, month): value for year, month, value in monthly_tmean}
    climatology_by_month = {
        entry["month"]: entry for entry in rain_climatology["months"]
    }
    temp_climatology_by_month = {
        entry["month"]: entry for entry in mean_climatology["months"]
    }
    anomaly_rows = []
    for (year, month), value in sorted(rain_by_month.items()):
        entry = climatology_by_month.get(month) or {}
        result = anomaly_module.compute_anomaly(
            value, entry.get("mean"), entry.get("stdev"),
            baseline_years=entry.get("years_available", 0), unit="mm",
            allow_percentage=anomaly_module.aggregator_supports_percentage(RAINFALL),
            allow_standardised=anomaly_module.aggregator_supports_standardised(RAINFALL),
        )
        payload = result.as_dict()
        start, end = _month_bounds(year, month)
        anomaly_rows.append(
            _row("rainfall_anomaly", label=f"{year}-{month:02d}", start=start, end=end,
                 value=payload["absolute_anomaly"], unit="mm",
                 quality="complete" if value is not None else "incomplete",
                 completeness_pct=_completeness(product, RAINFALL),
                 extra={"percent_departure": payload["percent_departure"],
                        "standardised_anomaly": payload["standardised_anomaly"],
                        "category": payload["category"],
                        "baseline_mean": payload["baseline_mean"],
                        "reasons": payload["reasons"]})
        )
        if payload["percent_departure"] is not None:
            anomaly_rows.append(
                _row("rainfall_percent_departure", label=f"{year}-{month:02d}", start=start, end=end,
                     value=payload["percent_departure"], unit="%",
                     quality="complete", completeness_pct=_completeness(product, RAINFALL),
                     extra={"baseline_mean": payload["baseline_mean"]})
            )

    for (year, month), value in sorted(temp_by_month.items()):
        entry = temp_climatology_by_month.get(month) or {}
        result = anomaly_module.compute_anomaly(
            value, entry.get("mean"), entry.get("stdev"),
            baseline_years=entry.get("years_available", 0), unit="degC",
            allow_percentage=False,
            allow_standardised=True,
        )
        payload = result.as_dict()
        start, end = _month_bounds(year, month)
        anomaly_rows.append(
            _row("temperature_anomaly", label=f"{year}-{month:02d}", start=start, end=end,
                 value=payload["absolute_anomaly"], unit="degC",
                 quality="complete" if value is not None else "incomplete",
                 completeness_pct=_completeness(product, TMEAN),
                 extra={"standardised_anomaly": payload["standardised_anomaly"],
                        "category": payload["category"],
                        "baseline_mean": payload["baseline_mean"],
                        "reasons": payload["reasons"]})
        )
    rows.extend(anomaly_rows)
    blocks["anomaly_rules"] = anomaly_module.z_band_documentation()

    # -- 4. trends -------------------------------------------------------
    trend_rain = analyse_trend([value for _, value in annual_rain], unit="mm/year",
                               label="annual rainfall")
    trend_mean = analyse_trend([value for _, value in annual_tmean], unit="degC/year",
                               label="annual mean temperature")
    trend_max = analyse_trend([value for _, value in annual_tmax], unit="degC/year",
                              label="annual maximum temperature")
    trend_min = analyse_trend([value for _, value in annual_tmin], unit="degC/year",
                              label="annual minimum temperature")
    blocks["trends"] = {
        "annual_rainfall": trend_rain,
        "annual_temperature_mean": trend_mean,
        "annual_temperature_max": trend_max,
        "annual_temperature_min": trend_min,
    }
    trend_specs = [
        ("rainfall_trend", trend_rain, "annual_rainfall", "mm/year"),
        ("temperature_trend", trend_mean, "annual_temperature_mean", "degC/year"),
    ]
    for indicator, result, key, unit in trend_specs:
        if result["sufficient_data"]:
            start = date(int(annual_rain[0][0]), 1, 1) if annual_rain else None
            end = date(int(annual_rain[-1][0]), 12, 31) if annual_rain else None
            rows.append(
                _row(indicator, label=f"{start.year if start else '?'}-{end.year if end else '?'}",
                     start=start, end=end, value=result["sens_slope"]["slope"], unit=unit,
                     quality="complete",
                     completeness_pct=_completeness(product, RAINFALL if key.startswith("annual_rain") else TMEAN),
                     extra={"mann_kendall_p": result["mann_kendall"]["p_value"],
                            "significant": result["mann_kendall"]["significant"],
                            "confidence_interval": result["sens_slope"]["confidence_interval"],
                            "conclusion": result["conclusion"],
                            "n": result["n"]})
            )

    # -- 5. rainfall extremes -------------------------------------------
    rain_daily = _daily_points(product, RAINFALL)
    rainfall_extremes = []
    for year in sorted({point.day.year for point in rain_daily}):
        rainfall_extremes.append(extremes.annual_rainfall_extremes(rain_daily, year=year))
    blocks["rainfall_extremes"] = rainfall_extremes
    for item in rainfall_extremes:
        if not item.get("computable"):
            continue
        label = str(item["year"])
        start, end = date(item["year"], 1, 1), date(item["year"], 12, 31)
        for indicator, field, unit in [
            ("rainfall_wet_days", "wet_days", "days"),
            ("rainfall_dry_days", "dry_days", "days"),
            ("rainfall_max_1day", "max_1day_mm", "mm"),
            ("rainfall_max_5day", "max_5day_mm", "mm"),
            ("rainfall_consecutive_dry_days", "consecutive_dry_days", "days"),
            ("rainfall_consecutive_wet_days", "consecutive_wet_days", "days"),
            ("rainfall_sdii", "simple_daily_intensity_mm", "mm per wet day"),
        ]:
            rows.append(_row(indicator, label=label, start=start, end=end,
                             value=item.get(field), unit=unit, quality="complete",
                             completeness_pct=item["completeness_pct"]))

    very_wet = extremes.very_wet_day_indices(
        rain_daily, baseline_years=range(baseline.start_year, baseline.end_year + 1)
    )
    blocks["very_wet_days"] = very_wet
    if very_wet.get("available"):
        for year, values in very_wet["by_year"].items():
            rows.append(_row("rainfall_very_wet_day_total", label=str(year),
                             start=date(year, 1, 1), end=date(year, 12, 31),
                             value=values["very_wet_day_total_mm"], unit="mm",
                             quality="complete",
                             extra={"threshold_mm": very_wet["threshold_mm"],
                                    "very_wet_days": values["very_wet_day_count"],
                                    "share_of_annual_total_pct": values["share_of_annual_total_pct"]}))

    # -- 6. temperature extremes ----------------------------------------
    tmax_daily = _daily_points(product, TMAX)
    tmin_daily = _daily_points(product, TMIN)
    temperature_extremes = [
        extremes.temperature_extremes(
            tmax_daily, tmin_daily,
            baseline_years=range(baseline.start_year, baseline.end_year + 1),
            year=year,
        )
        for year in sorted({point.day.year for point in tmax_daily})
    ]
    blocks["temperature_extremes"] = temperature_extremes
    for item in temperature_extremes:
        if not item.get("computable"):
            continue
        label = str(item["year"])
        start, end = date(item["year"], 1, 1), date(item["year"], 12, 31)
        for indicator, field, unit in [
            ("temperature_warm_days", "warm_days", "days"),
            ("temperature_cold_nights", "cold_nights", "days"),
            ("temperature_heat_events", "heat_events", "events"),
        ]:
            rows.append(_row(indicator, label=label, start=start, end=end,
                             value=item.get(field), unit=unit, quality="complete",
                             completeness_pct=item.get("tmax_completeness_pct"),
                             extra={"definition": item.get("heat_event_definition")}
                             if indicator == "temperature_heat_events" else {}))

    # -- 7. SPI ----------------------------------------------------------
    spi_blocks = {}
    for scale in spi_scales:
        result = compute_spi(
            monthly_rain, scale=scale,
            baseline_start=baseline.start_year, baseline_end=baseline.end_year,
        )
        spi_blocks[f"spi_{scale}"] = result
        for value in result.get("values", []):
            if value["spi"] is None:
                continue
            start, end = _month_bounds(value["year"], value["month"])
            rows.append(
                _row(f"spi_{scale}", label=value["label"], start=start, end=end,
                     value=value["spi"], unit="standard deviations", quality="complete",
                     completeness_pct=_completeness(product, RAINFALL),
                     extra={"category": value["category"], "total_mm": value["total_mm"]})
            )
    blocks["spi"] = spi_blocks

    # -- 8. seasonal variability ----------------------------------------
    seasonal_variability = {}
    for season in ("MAM", "OND"):
        values = [
            value for label, value in seasonal_rain
            if label.endswith(season) and value is not None
            and baseline.start_year <= int(label.split("-")[0]) <= baseline.end_year
        ]
        if len(values) >= 20:
            average = mean(values)
            spread = (sum((value - average) ** 2 for value in values) / (len(values) - 1)) ** 0.5
            seasonal_variability[season] = {
                "years": len(values),
                "mean_mm": round(average, 2),
                "stdev_mm": round(spread, 2),
                "coefficient_of_variation": round(spread / average, 4) if average else None,
            }
            rows.append(_row("seasonal_rainfall_variability", label=f"{baseline.start_year}-{baseline.end_year} {season}",
                             start=date(baseline.start_year, 1, 1), end=date(baseline.end_year, 12, 31),
                             value=seasonal_variability[season]["coefficient_of_variation"],
                             unit="ratio", quality="complete",
                             extra=seasonal_variability[season]))
    blocks["seasonal_variability"] = seasonal_variability

    # -- 9. confidence ---------------------------------------------------
    confidence = classify_for_site(
        completeness_pct=_completeness(product, RAINFALL),
        record_years=record_years,
        baseline_sufficient=baseline_sufficient,
        source_type=POWER_SOURCE,
    )
    blocks["confidence"] = confidence

    latest_month = max(rain_by_month) if rain_by_month else None
    latest_annual = max((year for year, value in annual_rain if value is not None), default=None)
    latest_spi = {
        scale: next((value for value in reversed(block.get("values", [])) if value["spi"] is not None), None)
        for scale, block in spi_blocks.items()
    }

    return {
        "analysis": "nci-climate-analytics",
        "version": "0.5.0",
        "site": product.site,
        "dataset_slug": product.payload["dataset_slug"],
        "source_product": {
            "path": str(product.path),
            "sha256": product.sha256,
            "quality_status": product.payload["quality"]["status"],
        },
        "location": product.payload["location"],
        "series_signature": {
            variable: series_signature([point.value for point in _daily_points(product, variable)])
            for variable in (RAINFALL, TMEAN, TMAX, TMIN)
            if product.payload["daily"].get(variable)
        },
        "baseline": baseline.as_dict(),
        "record": {
            "first_year": annual_rain[0][0] if annual_rain else None,
            "last_year": annual_rain[-1][0] if annual_rain else None,
            "years": record_years,
            "latest_complete_month": f"{latest_month[0]}-{latest_month[1]:02d}" if latest_month else None,
            "latest_complete_year": latest_annual,
        },
        "indicators": sorted({row["indicator"] for row in rows}),
        "rows": rows,
        "blocks": blocks,
        "latest_spi": latest_spi,
        "confidence": confidence,
        "limitations": product.payload.get("limitations", []) + [
            "Indicators describe the observed record at one coarse grid cell; they are not "
            "forecasts, warnings or official government statistics.",
            "No indicator in this payload has been validated against an operational product "
            "or a ground observation series.",
        ],
        "provenance": {
            "engine": "nci_analytics",
            "engine_version": "0.5.0",
            "input_product_sha256": product.sha256,
            "baseline_key": baseline.key,
            "indicator_registry_version": "1.0",
        },
    }


def compare_sites(analyses: Sequence[dict], *, indicator: str = "rainfall_annual_total") -> dict:
    """Compare one indicator across the analysed points.

    Delegates to `spatial.spatial_comparison`, which also reports how many genuinely
    distinct source series underlie the requested points: several Nyeri sample
    coordinates can fall inside one coarse grid cell and then share a series.
    """
    from .spatial import spatial_comparison

    return spatial_comparison(analyses, indicator=indicator)
