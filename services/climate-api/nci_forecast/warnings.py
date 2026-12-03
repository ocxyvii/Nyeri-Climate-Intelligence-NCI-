"""Deterministic hazard detection and alert drafting.

Thresholds are fixed constants with a documented basis. They are NCI **detection
triggers**: they decide when a signal deserves a drafted alert and human review.
They are not official KMD warning criteria, and no rule can publish an alert.

Rules are separate per hazard and may require more than one model to cross a
threshold before the signal is raised to a higher level. A single model crossing
a threshold is stored as an `information` signal, not a `warning`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import compare

SEVERITY_RANK = {"information": 0, "advisory": 1, "watch": 2, "warning": 3, "emergency": 4}

# WMO conventional rainfall classes: 50 mm in 24 h is heavy rain, 100 mm in 24 h
# is very heavy / torrential. Applied to a model forecast total, so the result is
# a forecast class, never an observed one.
HEAVY_RAIN_24H_MM = 50.0
VERY_HEAVY_RAIN_24H_MM = 100.0
# 72-hour totals for rainfall-triggered flood concern. No runoff or river model
# is involved: this is a rainfall accumulation signal only.
FLOOD_CONCERN_72H_MM = 100.0
FLOOD_CONCERN_HIGH_72H_MM = 150.0
# Beaufort force 8 (gale) and force 10 (storm).
GALE_MS = 17.2
STORM_MS = 24.5
# A seven-day forecast total below this is a dry-spell signal.
DRY_WEEK_MM = 1.0
# SPI-3 thresholds, McKee et al. (1993).
SPI_ADVISORY = -1.0
SPI_WATCH = -1.5

DETECTION_MIN_MODELS = 2


UNAVAILABLE_RULES = (
    {
        "rule_id": "extreme_heat_forecast",
        "hazard": "extreme_heat_event",
        "requires": "daily maximum-temperature climatology for the forecast dates",
        "reason": (
            "NCI stores monthly temperature aggregates only. A heat threshold needs a daily "
            "percentile climatology, so no heat alert is raised rather than inventing one."
        ),
    },
    {
        "rule_id": "riverine_flood_forecast",
        "hazard": "riverine_flood",
        "requires": "catchment model, river network, streamflow or verified inundation observations",
        "reason": (
            "NCI holds none of these. A rainfall accumulation cannot establish riverine flooding, "
            "flood depth or inundation extent."
        ),
    },
    {
        "rule_id": "agricultural_drought_alert",
        "hazard": "soil_moisture_deficit",
        "requires": "measured soil moisture, crop calendar and vegetation condition",
        "reason": "No soil-moisture or crop dataset is held, so no agricultural drought alert is drafted.",
    },
    {
        "rule_id": "hydrological_drought_alert",
        "hazard": "water_scarcity",
        "requires": "streamflow, groundwater or reservoir observations",
        "reason": "NCI holds no hydrological observations; rainfall indicators cannot establish water scarcity.",
    },
    {
        "rule_id": "landslide_forecast",
        "hazard": "landslide_susceptibility",
        "requires": "slope, soil and land-cover layers plus rainfall thresholds validated locally",
        "reason": "No terrain or landslide susceptibility layer is processed, and no local threshold study is held.",
    },
)


@dataclass
class Detection:
    rule_id: str
    hazard_id: str
    severity: str
    confidence: str
    area_scope: str
    location_slug: Optional[str]
    admin_area_id: Optional[str]
    title: str
    summary: str
    evidence: Dict[str, Any]
    valid_from: datetime
    valid_to: datetime
    trigger_threshold: str
    confidence_note: str
    evidence_class: str = "nci_experimental_prediction"
    recommended_action: Optional[str] = None

    @property
    def alert_key(self) -> str:
        day = self.valid_from.astimezone(timezone.utc).date().isoformat()
        return f"{self.rule_id}:{self.area_scope}:{day}"

    def as_signal(self) -> Dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "hazard_id": self.hazard_id,
            "location_slug": self.location_slug,
            "area_scope": self.area_scope,
            "severity": self.severity,
            "confidence": self.confidence,
            "evidence": self.evidence,
            "valid_from": self.valid_from,
            "valid_to": self.valid_to,
        }


def _float(value: Any) -> Optional[float]:
    return float(value) if value is not None else None


def _models_with(summaries: Sequence[Dict[str, Any]], horizon: str, area: str, key: str) -> List[Tuple[str, float]]:
    values: List[Tuple[str, float]] = []
    for model in summaries:
        if not model.get("has_values"):
            continue
        metrics = model.get("horizons", {}).get(horizon, {}).get(area)
        if not metrics:
            continue
        value = _float(metrics.get(key))
        if value is not None:
            values.append((model.get("model_key") or "unknown", value))
    return values


def detect(
    summaries: Sequence[Dict[str, Any]],
    spi: Dict[str, Dict[str, Any]],
    now: datetime,
    *,
    detection_models: Sequence[str] = ("ecmwf_ifs", "ecmwf_aifs", "noaa_gfs"),
) -> List[Detection]:
    """Apply every rule to the latest model summaries. Pure and testable."""

    usable = [
        model for model in summaries
        if model.get("has_values") and (model.get("model_key") in detection_models)
    ]
    detections: List[Detection] = []
    areas = sorted({area for model in usable for area in model.get("horizons", {}).get("72", {})})

    for area in areas:
        # Area names come from admin_areas; the alert row keeps the name and the
        # slug. admin_area_id is attached for SPI detections, where it is stored
        # with the indicator result.
        admin_area_id = None
        location_slug = area.lower().replace(" ", "-")

        # --- heavy rain in the next 24 hours -------------------------------
        rain24 = _models_with(usable, "24", area, "rain_mm")
        if rain24:
            maximum = max(value for _, value in rain24)
            over_heavy = [model for model, value in rain24 if value >= HEAVY_RAIN_24H_MM]
            over_very_heavy = [model for model, value in rain24 if value >= VERY_HEAVY_RAIN_24H_MM]
            if over_heavy:
                if len(over_heavy) >= DETECTION_MIN_MODELS and maximum >= VERY_HEAVY_RAIN_24H_MM:
                    severity = "watch"
                elif len(over_heavy) >= DETECTION_MIN_MODELS:
                    severity = "advisory"
                else:
                    severity = "information"
                detections.append(
                    Detection(
                        rule_id="heavy_rain_24h",
                        hazard_id="extreme_daily_rainfall",
                        severity=severity,
                        confidence="medium" if len(over_heavy) >= DETECTION_MIN_MODELS else "low",
                        area_scope=area,
                        location_slug=location_slug,
                        admin_area_id=admin_area_id,
                        title=f"{severity.capitalize()}: heavy rain forecast near {area} (next 24 h)",
                        summary=(
                            f"Numerical forecasts total up to {maximum:.1f} mm of rain in the next 24 hours "
                            f"at {area}; {len(over_heavy)} of {len(rain24)} models reach the 50 mm heavy-rain "
                            "class. This is a model forecast for a grid cell, not an observed total and not "
                            "an official warning."
                        ),
                        evidence={
                            "horizon_hours": 24,
                            "rain_mm_by_model": {model: round(value, 1) for model, value in rain24},
                            "models_at_or_above_heavy": over_heavy,
                            "models_at_or_above_very_heavy": over_very_heavy,
                            "thresholds_mm": {
                                "heavy": HEAVY_RAIN_24H_MM,
                                "very_heavy": VERY_HEAVY_RAIN_24H_MM,
                            },
                            "source": "WMO conventional rainfall classes applied to model output",
                        },
                        valid_from=now,
                        valid_to=now + timedelta(hours=24),
                        trigger_threshold=(
                            f"24 h forecast total >= {HEAVY_RAIN_24H_MM:.0f} mm "
                            f"(very heavy >= {VERY_HEAVY_RAIN_24H_MM:.0f} mm)"
                        ),
                        confidence_note=(
                            f"{len(over_heavy)} of {len(rain24)} detection models cross the threshold. "
                            "Model agreement is not proof of occurrence; no verification sample exists yet "
                            "for this location and lead time."
                        ),
                    )
                )

        # --- 72-hour rainfall accumulation and flood concern ---------------
        rain72 = _models_with(usable, "72", area, "rain_mm")
        if rain72:
            maximum72 = max(value for _, value in rain72)
            over = [model for model, value in rain72 if value >= FLOOD_CONCERN_72H_MM]
            if over:
                severity = (
                    "watch" if maximum72 >= FLOOD_CONCERN_HIGH_72H_MM and len(over) >= DETECTION_MIN_MODELS
                    else "advisory" if len(over) >= DETECTION_MIN_MODELS
                    else "information"
                )
                detections.append(
                    Detection(
                        rule_id="flood_rainfall_concern_72h",
                        hazard_id="heavy_5day_rainfall",
                        severity=severity,
                        confidence="low",
                        area_scope=area,
                        location_slug=location_slug,
                        admin_area_id=admin_area_id,
                        title=f"{severity.capitalize()}: 72-hour rainfall accumulation near {area}",
                        summary=(
                            f"Forecasts accumulate up to {maximum72:.1f} mm over 72 hours at {area}. "
                            "Heavy rainfall can overwhelm drainage and raise local flood concern, but NCI "
                            "has no catchment or river model: this is not a flood forecast, depth estimate "
                            "or inundation prediction."
                        ),
                        evidence={
                            "horizon_hours": 72,
                            "rain_mm_by_model": {model: round(value, 1) for model, value in rain72},
                            "models_at_or_above_threshold": over,
                            "thresholds_mm": {
                                "concern": FLOOD_CONCERN_72H_MM,
                                "high": FLOOD_CONCERN_HIGH_72H_MM,
                            },
                            "hydrological_inputs_held": [],
                            "note": "rainfall-triggered concern only; no runoff, river or inundation model",
                        },
                        valid_from=now,
                        valid_to=now + timedelta(hours=72),
                        trigger_threshold=f"72 h forecast total >= {FLOOD_CONCERN_72H_MM:.0f} mm",
                        confidence_note=(
                            "Rainfall is a flood precondition, not a flood observation. No catchment, "
                            "river-level or flood-observation data is held."
                        ),
                    )
                )

        # --- strong wind ----------------------------------------------------
        gusts = _models_with(usable, "24", area, "wind_gust_max_ms")
        if gusts:
            maximum_gust = max(value for _, value in gusts)
            over_gale = [model for model, value in gusts if value >= GALE_MS]
            if over_gale:
                severity = "watch" if maximum_gust >= STORM_MS and len(over_gale) >= DETECTION_MIN_MODELS else "advisory"
                detections.append(
                    Detection(
                        rule_id="strong_wind_24h",
                        hazard_id="strong_wind",
                        severity=severity,
                        confidence="medium" if len(over_gale) >= DETECTION_MIN_MODELS else "low",
                        area_scope=area,
                        location_slug=location_slug,
                        admin_area_id=admin_area_id,
                        title=f"{severity.capitalize()}: strong wind forecast near {area} (next 24 h)",
                        summary=(
                            f"Forecast gusts reach {maximum_gust:.1f} m/s at {area} within 24 hours "
                            f"(Beaufort force {8 if maximum_gust < STORM_MS else 10} or above). Exposed "
                            "ridges and open ground can be windier than the grid-cell value."
                        ),
                        evidence={
                            "horizon_hours": 24,
                            "gust_ms_by_model": {model: round(value, 1) for model, value in gusts},
                            "models_at_or_above_gale": over_gale,
                            "thresholds_ms": {"gale": GALE_MS, "storm": STORM_MS},
                            "source": "WMO Beaufort scale (force 8 = 17.2 m/s, force 10 = 24.5 m/s)",
                        },
                        valid_from=now,
                        valid_to=now + timedelta(hours=24),
                        trigger_threshold=f"24 h maximum forecast gust >= {GALE_MS} m/s",
                        confidence_note=(
                            "Grid-cell gust forecast; terrain exposure is not resolved. No station "
                            "anemometer record is held for verification."
                        ),
                    )
                )

        # --- dry week -------------------------------------------------------
        week_rain = [
            float(model["week"][area]["rain_mm"])
            for model in usable
            if area in model.get("week", {}) and model["week"][area].get("days_with_values")
        ]
        if week_rain:
            minimum_week = min(week_rain)
            if minimum_week < DRY_WEEK_MM:
                spi_value = (spi.get(area) or {}).get("value")
                severity = "advisory" if spi_value is not None and spi_value <= -0.5 else "information"
                detections.append(
                    Detection(
                        rule_id="dry_week_forecast",
                        hazard_id="agricultural_dry_spell",
                        severity=severity,
                        confidence="medium",
                        area_scope=area,
                        location_slug=location_slug,
                        admin_area_id=admin_area_id,
                        title=f"{severity.capitalize()}: little or no rain forecast for {area} over seven days",
                        summary=(
                            f"The driest model totals {minimum_week:.1f} mm over the next seven days at "
                            f"{area}. A dry week during a rainfall season can stress germinating crops, "
                            "but NCI holds no crop calendar or soil-moisture data, so this is not a crop "
                            "or planting advisory."
                        ),
                        evidence={
                            "week_rain_mm_by_model": {
                                model["model_key"]: model["week"][area]["rain_mm"]
                                for model in usable if area in model.get("week", {})
                            },
                            "threshold_mm": DRY_WEEK_MM,
                            "spi_3": spi_value,
                            "missing_inputs": ["soil_moisture", "crop_calendar"],
                        },
                        valid_from=now,
                        valid_to=now + timedelta(days=7),
                        trigger_threshold=f"seven-day forecast total < {DRY_WEEK_MM} mm",
                        confidence_note=(
                            "A forecast dry week is a meteorological signal. It does not measure soil "
                            "water or crop condition."
                        ),
                    )
                )

    # --- meteorological drought from stored SPI ----------------------------
    for area, row in spi.items():
        value = row.get("value")
        if value is None or value > SPI_ADVISORY:
            continue
        severity = "watch" if value <= SPI_WATCH else "advisory"
        location_slug = area.lower().replace(" ", "-")
        detections.append(
            Detection(
                rule_id="spi3_meteorological_drought",
                hazard_id="prolonged_rainfall_deficit",
                severity=severity,
                confidence="medium",
                area_scope=area,
                location_slug=location_slug,
                admin_area_id=row.get("admin_area_id"),
                title=f"{severity.capitalize()}: three-month rainfall deficit near {area}",
                summary=(
                    f"Stored SPI-3 for {area} is {value:+.2f} ({row.get('category', 'unclassified')}) "
                    f"for {row.get('period_label', 'the latest complete month')}. This is a meteorological "
                    "rainfall deficit from reanalysis, not a drought declaration, crop loss or water-supply "
                    "failure."
                ),
                evidence={
                    "indicator": "spi_3",
                    "value": value,
                    "category": row.get("category"),
                    "period_label": row.get("period_label"),
                    "period_end": str(row.get("period_end")) if row.get("period_end") else None,
                    "thresholds": {"advisory": SPI_ADVISORY, "watch": SPI_WATCH},
                },
                valid_from=now,
                valid_to=now + timedelta(days=30),
                trigger_threshold="SPI-3 <= -1.00 (advisory); <= -1.50 (watch)",
                confidence_note=(
                    "SPI is fitted from a reanalysis point series over 1991–2020 and is marked "
                    "experimental in the NCI registry."
                ),
                evidence_class="nci_analysis",
            )
        )

    return detections
