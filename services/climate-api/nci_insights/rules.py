"""Deterministic insight rules.

Every threshold below is a fixed constant, documented in the deliverables, so a
result can be reproduced by hand. Rules never fetch data and never call a model.

Severity is about the indicator's own category, not about impact. NCI has no
exposure or vulnerability data at this resolution, so a "severe" rainfall
deficit means a large negative departure from the 1991–2020 normal — it does not
claim crop loss, water shortage or harm to people.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from .models import InsightDraft, RuleDefinition

# -- thresholds -------------------------------------------------------------

# Monthly rainfall departure from the 1991–2020 normal, in per cent.
RAIN_DEFICIT_THRESHOLDS = ((-60, "severe"), (-40, "high"), (-25, "moderate"), (-15, "low"))
RAIN_SURPLUS_THRESHOLDS = ((60, "high"), (40, "moderate"), (15, "low"))

# SPI-3 categories (McKee et al. 1993 convention).
SPI_THRESHOLDS = ((-2.0, "severe"), (-1.5, "high"), (-1.0, "moderate"), (-0.5, "low"))

# Monthly mean-temperature anomaly in °C.
TEMP_WARM_THRESHOLDS = ((2.0, "severe"), (1.5, "high"), (1.0, "moderate"), (0.5, "low"))
TEMP_COOL_THRESHOLD = -1.0

# 72-hour forecast rainfall total at a point (mm). No climatological ranking is
# applied because daily climatology is not stored; severity is therefore capped.
FORECAST_RAIN_NOTABLE_MM = 20.0
FORECAST_RAIN_HEAVY_MM = 50.0
FORECAST_DRY_MM = 1.0

HISTORICAL_VALIDITY_DAYS = 30


@dataclass
class ResultRow:
    indicator_id: str
    site: str
    period_label: str
    period_start: Optional[date]
    period_end: Optional[date]
    value: Optional[float]
    unit: str
    completeness_pct: Optional[float]
    detail: Dict[str, Any]
    computed_at: Optional[datetime] = None


@dataclass
class ForecastSummary:
    product: str
    provider: str
    run_label: str
    generated_at: datetime
    valid_to: datetime
    precipitation_72h: Dict[str, float]
    temperature_max_72h: Dict[str, Optional[float]]
    units: Dict[str, str]
    source_url: Optional[str] = None


@dataclass
class Evidence:
    results: Dict[Tuple[str, str], ResultRow] = field(default_factory=dict)
    forecast: Optional[ForecastSummary] = None

    def get(self, site: str, indicator: str) -> Optional[ResultRow]:
        return self.results.get((site, indicator))

    def sites(self) -> List[str]:
        return sorted({site for site, _ in self.results})


RULES: Tuple[RuleDefinition, ...] = (
    RuleDefinition(
        rule_id="rainfall_month_anomaly",
        name="Monthly rainfall departure",
        category="rainfall",
        inputs=("indicator_results.rainfall_anomaly", "climate_baselines 1991-2020"),
        description=(
            "Compares the latest complete stored month with the 1991–2020 normal for the "
            "same calendar month at the same point."
        ),
        method_ref="docs/NCI_RAINFALL_INTELLIGENCE.md#monthly-anomaly",
    ),
    RuleDefinition(
        rule_id="spi3_status",
        name="SPI-3 meteorological drought status",
        category="drought",
        inputs=("indicator_results.spi_3",),
        description="Latest 3-month SPI at the point, classified with the McKee thresholds.",
        method_ref="docs/NCI_DROUGHT_METHODOLOGY.md#spi",
    ),
    RuleDefinition(
        rule_id="temperature_month_anomaly",
        name="Monthly temperature departure",
        category="temperature",
        inputs=("indicator_results.temperature_anomaly",),
        description="Latest monthly mean-temperature departure from the 1991–2020 normal.",
        method_ref="docs/NCI_TEMPERATURE_INTELLIGENCE.md#anomaly",
    ),
    RuleDefinition(
        rule_id="forecast_rain_72h",
        name="72-hour forecast rainfall",
        category="forecast",
        inputs=("data_observations.open-meteo-forecast", "forecast_runs"),
        description=(
            "Sums the provider's hourly precipitation for the next 72 hours at each constituency "
            "point. A model total, not a climatological ranking."
        ),
        method_ref="docs/NCI_AUTOMATED_INSIGHTS.md#forecast-rain",
    ),
    RuleDefinition(
        rule_id="agricultural_rainfall_deficit",
        name="Agricultural rainfall deficit signal",
        category="agricultural",
        inputs=("indicator_results.rainfall_anomaly", "indicator_results.spi_3"),
        description=(
            "Fires when a monthly rainfall deficit and a negative SPI-3 coincide at the same "
            "point. Both derive from the same rainfall series, so this is not independent evidence."
        ),
        method_ref="docs/NCI_AGRICULTURAL_INTELLIGENCE.md#deficit-signal",
    ),
)


def _severity_at_or_below(value: float, thresholds) -> Optional[str]:
    """Deficit thresholds: the value is at or below a negative limit."""

    for limit, severity in thresholds:
        if value <= limit:
            return severity
    return None


def _severity_at_or_above(value: float, thresholds) -> Optional[str]:
    """Surplus/heat thresholds: the value reaches a positive limit.

    Thresholds are listed from the most extreme downward, so the first match is
    the strongest category the value reaches.
    """

    for limit, severity in thresholds:
        if value >= limit:
            return severity
    return None


def _validity(now: datetime) -> datetime:
    return now + timedelta(days=HISTORICAL_VALIDITY_DAYS)


def _rainfall_insights(evidence: Evidence, now: datetime) -> Tuple[List[InsightDraft], List[Tuple[str, str]]]:
    drafts: List[InsightDraft] = []
    skipped: List[Tuple[str, str]] = []

    for site in evidence.sites():
        row = evidence.get(site, "rainfall_anomaly")
        if row is None or row.value is None:
            continue
        departure = row.detail.get("percent_departure")
        if departure is None:
            skipped.append(("rainfall_month_anomaly", f"{site}: no percent departure stored"))
            continue
        departure = float(departure)

        severity = None
        direction = "below"
        if departure < 0:
            severity = _severity_at_or_below(departure, RAIN_DEFICIT_THRESHOLDS)
        else:
            direction = "above"
            severity = _severity_at_or_above(departure, RAIN_SURPLUS_THRESHOLDS)
        if severity is None:
            # Near-normal months are not published as insights; the stored
            # indicator already says "near normal" on the dashboard.
            skipped.append(("rainfall_month_anomaly", f"{site}: departure within ±15%"))
            continue

        category = row.detail.get("category", "uncategorised")
        baseline = row.detail.get("baseline_mean")
        area = site
        if direction == "below":
            title = f"{area}: rainfall {abs(departure):.0f}% below the 1991–2020 normal for {row.period_label}"
            summary = (
                f"Rainfall at {area} for {row.period_label} was {abs(departure):.0f}% below the "
                f"1991–2020 average for this month ({row.value:.1f} mm against a normal of "
                f"{baseline:.1f} mm). This is a {category} month."
            )
        else:
            title = f"{area}: rainfall {departure:.0f}% above the 1991–2020 normal for {row.period_label}"
            summary = (
                f"Rainfall at {area} for {row.period_label} was {departure:.0f}% above the "
                f"1991–2020 average for this month ({row.value:.1f} mm against a normal of "
                f"{baseline:.1f} mm). This is a {category} month."
            )

        drafts.append(
            InsightDraft(
                rule_id="rainfall_month_anomaly",
                category="rainfall",
                hazard="drought" if direction == "below" else "heavy_rain",
                title=title,
                summary=summary,
                explanation=(
                    f"The stored indicator rainfall_anomaly for {site} at period {row.period_label} "
                    f"reports a departure of {departure:+.1f}% from the baseline mean of "
                    f"{baseline:.2f} mm (standardised anomaly "
                    f"{row.detail.get('standardised_anomaly', 'not stored')}). Categories follow the "
                    "NCI departure bands; a negative departure is a rainfall deficit, not a drought "
                    "declaration on its own."
                ),
                geographic_scope="site",
                site=site,
                area_names=[site],
                period_start=row.period_start,
                period_end=row.period_end,
                severity=severity,
                confidence="high" if (row.completeness_pct or 0) >= 99 else "medium",
                confidence_note=(
                    f"Month completeness {row.completeness_pct}% against a 1991–2020 baseline. "
                    "The value is a MERRA-2 grid-cell estimate at the monitoring point, not a gauge."
                ),
                evidence={
                    "indicator": "rainfall_anomaly",
                    "period_label": row.period_label,
                    "value_mm": row.value,
                    "departure_mm": row.value,
                    "percent_departure": departure,
                    "baseline_mean_mm": baseline,
                    "category": category,
                    "standardised_anomaly": row.detail.get("standardised_anomaly"),
                    "completeness_pct": row.completeness_pct,
                    "thresholds": {
                        "deficit_percent": list(RAIN_DEFICIT_THRESHOLDS),
                        "surplus_percent": list(RAIN_SURPLUS_THRESHOLDS),
                    },
                },
                sources=["NASA POWER / MERRA-2 reanalysis", "NCI analytics rainfall_anomaly"],
                methodology=(
                    "Percent departure = (month total − 1991–2020 normal for the same calendar "
                    "month) / normal × 100, computed by the NCI analytics engine and stored in "
                    "indicator_results."
                ),
                method_ref="docs/NCI_RAINFALL_INTELLIGENCE.md#monthly-anomaly",
                valid_until=_validity(now),
            )
        )
    return drafts, skipped


def _spi_insights(evidence: Evidence, now: datetime) -> Tuple[List[InsightDraft], List[Tuple[str, str]]]:
    drafts: List[InsightDraft] = []
    skipped: List[Tuple[str, str]] = []

    for site in evidence.sites():
        row = evidence.get(site, "spi_3")
        if row is None or row.value is None:
            continue
        value = float(row.value)
        severity = _severity_at_or_below(value, SPI_THRESHOLDS)
        if severity is None:
            skipped.append(("spi3_status", f"{site}: SPI-3 {value:+.2f} above −0.5"))
            continue
        category = row.detail.get("category", "uncategorised")
        drafts.append(
            InsightDraft(
                rule_id="spi3_status",
                category="drought",
                hazard="drought",
                title=f"{site}: SPI-3 {value:+.2f} — {category}",
                summary=(
                    f"The three-month Standardised Precipitation Index at {site} ended "
                    f"{row.period_label} at {value:+.2f} ({category}). Values at or below −1.0 "
                    "indicate a meteorological rainfall deficit over three months."
                ),
                explanation=(
                    f"SPI-3 compares three-month precipitation with the same three-month window in "
                    f"the fitted historical distribution (1991–2020). Stored value {value:+.3f} "
                    f"standard deviations, category '{category}', three-month total "
                    f"{row.detail.get('total_mm', 'not stored')} mm. SPI is precipitation-only and "
                    "does not measure soil moisture, streamflow or crop condition."
                ),
                geographic_scope="site",
                site=site,
                area_names=[site],
                period_start=row.period_start,
                period_end=row.period_end,
                severity=severity,
                confidence="medium",
                confidence_note=(
                    "SPI is marked experimental in the NCI registry: fitted from a reanalysis point "
                    "series, not from station gauges, and not validated against an operational SPI product."
                ),
                evidence={
                    "indicator": "spi_3",
                    "period_label": row.period_label,
                    "spi_value": value,
                    "category": category,
                    "three_month_total_mm": row.detail.get("total_mm"),
                    "thresholds": list(SPI_THRESHOLDS),
                    "scale_months": 3,
                },
                sources=["NASA POWER / MERRA-2 reanalysis", "NCI analytics spi_3"],
                methodology=(
                    "SPI-3: three-month precipitation totals, fitted per calendar month with a "
                    "gamma distribution, transformed to standard normal scores. McKee et al. (1993) "
                    "classification."
                ),
                method_ref="docs/NCI_DROUGHT_METHODOLOGY.md#spi",
                valid_until=_validity(now),
            )
        )
    return drafts, skipped


def _temperature_insights(evidence: Evidence, now: datetime) -> Tuple[List[InsightDraft], List[Tuple[str, str]]]:
    drafts: List[InsightDraft] = []
    skipped: List[Tuple[str, str]] = []

    for site in evidence.sites():
        row = evidence.get(site, "temperature_anomaly")
        if row is None or row.value is None:
            continue
        value = float(row.value)
        severity = _severity_at_or_above(value, TEMP_WARM_THRESHOLDS)
        direction = "warm"
        if severity is None:
            if value <= TEMP_COOL_THRESHOLD:
                severity, direction = "low", "cool"
            else:
                skipped.append(("temperature_month_anomaly", f"{site}: departure {value:+.2f} °C within ±0.5 °C"))
                continue
        category = row.detail.get("category", "uncategorised")
        baseline = row.detail.get("baseline_mean")
        word = "warmer" if direction == "warm" else "cooler"
        drafts.append(
            InsightDraft(
                rule_id="temperature_month_anomaly",
                category="temperature",
                hazard=None if direction == "cool" else "heat",
                title=f"{site}: {row.period_label} mean temperature {abs(value):.1f} °C {word} than normal",
                summary=(
                    f"Mean temperature at {site} for {row.period_label} was {abs(value):.1f} °C "
                    f"{word} than the 1991–2020 average for this month "
                    f"({row.value:+.2f} °C anomaly, category '{category}')."
                ),
                explanation=(
                    f"The stored temperature_anomaly indicator reports {value:+.3f} °C departure from "
                    f"the baseline mean of {baseline:.2f} °C, standardised anomaly "
                    f"{row.detail.get('standardised_anomaly', 'not stored')}. This is a monthly mean; "
                    "it does not describe heatwave duration or daily extremes."
                ),
                geographic_scope="site",
                site=site,
                area_names=[site],
                period_start=row.period_start,
                period_end=row.period_end,
                severity=severity,
                confidence="high" if (row.completeness_pct or 0) >= 99 else "medium",
                confidence_note=(
                    f"Month completeness {row.completeness_pct}%. Monthly mean from a reanalysis grid "
                    "cell; heat extremes are a separate indicator and are not asserted here."
                ),
                evidence={
                    "indicator": "temperature_anomaly",
                    "period_label": row.period_label,
                    "anomaly_c": value,
                    "baseline_mean_c": baseline,
                    "category": category,
                    "completeness_pct": row.completeness_pct,
                    "thresholds": {"warm": list(TEMP_WARM_THRESHOLDS), "cool_at_or_below": TEMP_COOL_THRESHOLD},
                },
                sources=["NASA POWER / MERRA-2 reanalysis", "NCI analytics temperature_anomaly"],
                methodology=(
                    "Departure = monthly mean temperature − 1991–2020 normal for the same calendar "
                    "month at the same point, computed by the NCI analytics engine."
                ),
                method_ref="docs/NCI_TEMPERATURE_INTELLIGENCE.md#anomaly",
                valid_until=_validity(now),
            )
        )
    return drafts, skipped


def _forecast_insights(evidence: Evidence, now: datetime) -> Tuple[List[InsightDraft], List[Tuple[str, str]]]:
    forecast = evidence.forecast
    if forecast is None:
        return [], [("forecast_rain_72h", "no stored forecast run")]
    if not forecast.precipitation_72h:
        return [], [("forecast_rain_72h", "stored run has no precipitation values")]

    totals = forecast.precipitation_72h
    wettest = max(totals, key=totals.get)
    driest = min(totals, key=totals.get)
    maximum = totals[wettest]
    minimum = totals[driest]
    mean = sum(totals.values()) / len(totals)
    period_start = forecast.generated_at.date()
    period_end = forecast.valid_to.date()

    if maximum >= FORECAST_RAIN_NOTABLE_MM:
        severity = "moderate" if maximum >= FORECAST_RAIN_HEAVY_MM else "low"
        title = f"Forecast: up to {maximum:.0f} mm rain in the next 72 hours"
        summary = (
            f"The latest numerical forecast totals {maximum:.1f} mm over 72 hours at {wettest.title()} "
            f"and {mean:.1f} mm on average across the six constituency points. "
            + (
                "One point exceeds 50 mm."
                if maximum >= FORECAST_RAIN_HEAVY_MM
                else "No point reaches 50 mm."
            )
        )
    elif maximum < FORECAST_DRY_MM:
        severity = "low"
        title = "Forecast: little or no rain in the next 72 hours"
        summary = (
            f"The latest numerical forecast totals at most {maximum:.1f} mm over 72 hours across the "
            "six constituency points."
        )
    else:
        return [], [("forecast_rain_72h", f"totals between {minimum:.1f} and {maximum:.1f} mm; no notable signal")]

    drafts = [
        InsightDraft(
            rule_id="forecast_rain_72h",
            category="forecast",
            hazard="heavy_rain" if maximum >= FORECAST_RAIN_HEAVY_MM else "none",
            title=title,
            summary=summary,
            explanation=(
                "Hourly precipitation from the stored Open-Meteo run was summed over the next 72 "
                f"hours for each constituency point: "
                + ", ".join(f"{name} {value:.1f} mm" for name, value in sorted(totals.items()))
                + ". These are model grid-cell values, not observations, and are not ranked against "
                "climatology because daily climatology is not stored."
            ),
            geographic_scope="county",
            area_names=sorted(totals),
            period_start=period_start,
            period_end=period_end,
            severity=severity,
            confidence="medium",
            confidence_note=(
                f"{forecast.provider} {forecast.product} run {forecast.run_label}: deterministic model "
                "output at ~11 km resolution, retrieved "
                f"{forecast.generated_at.isoformat()}. Forecasts beyond 72 hours are less reliable."
            ),
            evidence={
                "forecast_product": forecast.product,
                "provider": forecast.provider,
                "run_label": forecast.run_label,
                "generated_at": forecast.generated_at.isoformat(),
                "valid_to": forecast.valid_to.isoformat(),
                "precipitation_72h_mm": totals,
                "units": forecast.units,
                "thresholds": {
                    "notable_mm": FORECAST_RAIN_NOTABLE_MM,
                    "heavy_mm": FORECAST_RAIN_HEAVY_MM,
                    "dry_mm": FORECAST_DRY_MM,
                },
            },
            sources=[f"{forecast.provider} — {forecast.product}"],
            methodology=(
                "Sum the provider's hourly precipitation field for hours 0–72 after the run "
                "retrieval time at each constituency centroid."
            ),
            method_ref="docs/NCI_AUTOMATED_INSIGHTS.md#forecast-rain",
            valid_until=forecast.valid_to,
        )
    ]
    return drafts, []


def _agricultural_insights(evidence: Evidence, now: datetime) -> Tuple[List[InsightDraft], List[Tuple[str, str]]]:
    drafts: List[InsightDraft] = []
    skipped: List[Tuple[str, str]] = []

    for site in evidence.sites():
        rain = evidence.get(site, "rainfall_anomaly")
        spi = evidence.get(site, "spi_3")
        if rain is None or spi is None or rain.value is None or spi.value is None:
            continue
        departure = rain.detail.get("percent_departure")
        if departure is None:
            continue
        departure = float(departure)
        spi_value = float(spi.value)
        if not (departure <= -25 and spi_value <= -1.0):
            skipped.append(
                ("agricultural_rainfall_deficit", f"{site}: departure {departure:+.1f}%, SPI-3 {spi_value:+.2f}")
            )
            continue

        drafts.append(
            InsightDraft(
                rule_id="agricultural_rainfall_deficit",
                category="agricultural",
                hazard="drought",
                title=f"{site}: rainfall deficit and negative SPI-3 coincide",
                summary=(
                    f"At {site}, {rain.period_label} rainfall was {abs(departure):.0f}% below normal and "
                    f"the three-month SPI was {spi_value:+.2f}. Both point to a rainfall shortage "
                    "affecting the current season; neither measures soil moisture or crop condition."
                ),
                explanation=(
                    "This insight combines two stored rainfall indicators at the same point: "
                    f"rainfall_anomaly {departure:+.1f}% (category "
                    f"'{rain.detail.get('category', 'uncategorised')}') and spi_3 {spi_value:+.3f} "
                    f"(category '{spi.detail.get('category', 'uncategorised')}'). Because SPI is "
                    "computed from the same precipitation series, the two are not independent "
                    "evidence. No soil-moisture, vegetation or crop data exists at this point, so NCI "
                    "does not classify an agricultural drought stage."
                ),
                geographic_scope="site",
                site=site,
                area_names=[site],
                period_start=rain.period_start,
                period_end=rain.period_end,
                severity="moderate",
                confidence="low",
                confidence_note=(
                    "Two correlated rainfall indicators; no soil-moisture or crop evidence is held. "
                    "Treat as a rainfall-deficit signal, not a crop-failure assessment."
                ),
                evidence={
                    "rainfall_anomaly_percent": departure,
                    "rainfall_category": rain.detail.get("category"),
                    "spi_3": spi_value,
                    "spi_category": spi.detail.get("category"),
                    "indicators_are_independent": False,
                    "missing_inputs": ["soil_moisture", "vegetation_index", "crop_calendar"],
                    "thresholds": {"max_departure_percent": -25, "max_spi": -1.0},
                },
                sources=[
                    "NASA POWER / MERRA-2 reanalysis",
                    "NCI analytics rainfall_anomaly, spi_3",
                ],
                methodology=(
                    "Boolean rule: monthly rainfall departure ≤ −25% AND SPI-3 ≤ −1.0 at the same "
                    "point and month."
                ),
                method_ref="docs/NCI_AGRICULTURAL_INTELLIGENCE.md#deficit-signal",
                valid_until=_validity(now),
            )
        )
    return drafts, skipped


_RULE_FUNCTIONS = {
    "rainfall_month_anomaly": _rainfall_insights,
    "spi3_status": _spi_insights,
    "temperature_month_anomaly": _temperature_insights,
    "forecast_rain_72h": _forecast_insights,
    "agricultural_rainfall_deficit": _agricultural_insights,
}


def evaluate_rules(evidence: Evidence, now: Optional[datetime] = None) -> Tuple[List[InsightDraft], List[Tuple[str, str]]]:
    now = now or datetime.now(timezone.utc)
    drafts: List[InsightDraft] = []
    skipped: List[Tuple[str, str]] = []
    for rule in RULES:
        rule_drafts, rule_skips = _RULE_FUNCTIONS[rule.rule_id](evidence, now)
        drafts.extend(rule_drafts)
        skipped.extend(rule_skips)
    return drafts, skipped


# Rules that cannot run because an input dataset is absent. Listed so the API can
# explain an empty section instead of leaving it blank.
UNAVAILABLE_RULES = (
    {
        "rule_id": "soil_moisture_trend",
        "category": "agricultural",
        "requires": "soil moisture series",
        "reason": (
            "No soil-moisture product is stored. Open-Meteo provides a forecast-only 0–10 cm value, "
            "which is not a measured soil-moisture series and cannot support a trend."
        ),
    },
    {
        "rule_id": "vegetation_anomaly",
        "category": "environmental",
        "requires": "NDVI/EVI time series with cloud masking",
        "reason": "No satellite vegetation pixels are held; only scene inventory exists.",
    },
    {
        "rule_id": "spei_status",
        "category": "drought",
        "requires": "precipitation and potential evapotranspiration series",
        "reason": "No reference evapotranspiration series is stored, so SPEI cannot be fitted.",
    },
    {
        "rule_id": "hydrological_drought",
        "category": "drought",
        "requires": "streamflow or groundwater observations",
        "reason": "NCI holds no hydrological observations; rainfall alone cannot establish hydrological drought.",
    },
)
