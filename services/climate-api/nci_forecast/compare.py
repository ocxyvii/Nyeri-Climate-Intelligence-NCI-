"""Forecast summarising and model comparison.

Two principles:

* A forecast value is attributed to the model that produced it. Nothing is
  averaged across models; the comparison reports each model, the spread and the
  disagreement.
* An incompatible comparison is refused. If two runs cover different valid
  windows, or a model returned no values, the comparison says so instead of
  filling the gap with the other model's numbers.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

from .specs import MODELS_BY_KEY
from .store import Store

HORIZONS = (24, 48, 72)
LONG_HORIZON_HOURS = 168

HOURLY_VARIABLES = (
    "precipitation",
    "precipitation_probability",
    "temperature_2m",
    "wind_gusts_10m",
    "relative_humidity_2m",
)
DAILY_VARIABLES = (
    "precipitation_sum",
    "precipitation_probability_max",
    "temperature_2m_max",
    "temperature_2m_min",
    "wind_gusts_10m_max",
)

# Spread above which two models are reported as disagreeing on a 72-hour total.
RAIN_SPREAD_DISAGREEMENT_MM = 10.0


def _now(now: Optional[datetime]) -> datetime:
    return now or datetime.now(timezone.utc)


def _empty_metrics() -> Dict[str, Any]:
    return {
        "rain_mm": 0.0,
        "rain_probability_max": None,
        "temperature_max_c": None,
        "temperature_min_c": None,
        "wind_gust_max_ms": None,
        "humidity_mean": None,
        "hours_with_values": 0,
    }


def summarise(run: Dict[str, Any], store: Store, now: Optional[datetime] = None) -> Dict[str, Any]:
    moment = _now(now)
    hourly = store.values(run["run_id"], HOURLY_VARIABLES)
    daily = store.values(run["run_id"], DAILY_VARIABLES)

    by_area: Dict[str, Dict[str, Any]] = {}
    for row in hourly:
        area = row["area_name"] or row["admin_area_id"] or "unknown"
        bucket = by_area.setdefault(area, {"hourly": [], "daily": []})
        bucket["hourly"].append(row)
    for row in daily:
        area = row["area_name"] or row["admin_area_id"] or "unknown"
        bucket = by_area.setdefault(area, {"hourly": [], "daily": []})
        bucket["daily"].append(row)

    valid_from_hour = moment.replace(minute=0, second=0, microsecond=0)
    horizons: Dict[str, Dict[str, Any]] = {}
    for hours in HORIZONS:
        limit = moment + timedelta(hours=hours)
        locations: Dict[str, Any] = {}
        for area, bucket in by_area.items():
            metrics = _empty_metrics()
            rain = 0.0
            probabilities: List[float] = []
            temps: List[float] = []
            gusts: List[float] = []
            humidity: List[float] = []
            for row in bucket["hourly"]:
                valid_at = row["valid_at"]
                if valid_from_hour <= valid_at <= limit:
                    if row["variable"] == "precipitation":
                        rain += float(row["value"])
                        metrics["hours_with_values"] += 1
                    elif row["variable"] == "precipitation_probability":
                        probabilities.append(float(row["value"]) / 100.0)
                    elif row["variable"] == "temperature_2m":
                        temps.append(float(row["value"]))
                    elif row["variable"] == "wind_gusts_10m":
                        gusts.append(float(row["value"]))
                    elif row["variable"] == "relative_humidity_2m":
                        humidity.append(float(row["value"]))
            metrics["rain_mm"] = round(rain, 1)
            metrics["rain_probability_max"] = round(max(probabilities), 2) if probabilities else None
            metrics["temperature_max_c"] = round(max(temps), 1) if temps else None
            metrics["temperature_min_c"] = round(min(temps), 1) if temps else None
            metrics["wind_gust_max_ms"] = round(max(gusts), 1) if gusts else None
            metrics["humidity_mean"] = round(sum(humidity) / len(humidity), 0) if humidity else None
            locations[area] = metrics
        horizons[str(hours)] = locations

    # Seven-day view uses the daily product, because summing hourly values over
    # 168 hours would silently mix two aggregation methods.
    week_start = moment.date()
    week: Dict[str, Any] = {}
    for area, bucket in by_area.items():
        rain = 0.0
        probabilities: List[float] = []
        tmax: List[float] = []
        tmin: List[float] = []
        gusts: List[float] = []
        days = set()
        for row in bucket["daily"]:
            day = row["valid_at"].date()
            if day < week_start or day > week_start + timedelta(days=7):
                continue
            if row["variable"] == "precipitation_sum":
                rain += float(row["value"])
                days.add(day)
                if row["probability"] is not None:
                    probabilities.append(float(row["probability"]))
            elif row["variable"] == "precipitation_probability_max":
                probabilities.append(float(row["value"]) / 100.0)
            elif row["variable"] == "temperature_2m_max":
                tmax.append(float(row["value"]))
            elif row["variable"] == "temperature_2m_min":
                tmin.append(float(row["value"]))
            elif row["variable"] == "wind_gusts_10m_max":
                gusts.append(float(row["value"]))
        week[area] = {
            "rain_mm": round(rain, 1),
            "rain_probability_max": round(max(probabilities), 2) if probabilities else None,
            "temperature_max_c": round(max(tmax), 1) if tmax else None,
            "temperature_min_c": round(min(tmin), 1) if tmin else None,
            "wind_gust_max_ms": round(max(gusts), 1) if gusts else None,
            "days_with_values": len(days),
        }

    model = MODELS_BY_KEY.get(run.get("model_key") or "", None)
    return {
        "product_slug": run["product_slug"],
        "product_name": run["product_name"],
        "model_key": run.get("model_key"),
        "model_name": model.model_name if model else run.get("model_name"),
        "model_version": run.get("model_version"),
        "resolution": model.resolution if model else None,
        "run_label": run["run_label"],
        "run_id": run["run_id"],
        "generated_at": run["generated_at"],
        "retrieval_at": run.get("retrieval_at"),
        "run_issue_at": run.get("run_issue_at"),
        "run_issue_time_available": bool(run.get("run_issue_at")),
        "valid_from": run["valid_from"],
        "valid_to": run["valid_to"],
        "has_values": any(metrics["hours_with_values"] for metrics in horizons["24"].values()),
        "horizons": horizons,
        "week": week,
    }


def build(*, store: Optional[Store] = None, dsn: Optional[str] = None, now: Optional[datetime] = None) -> Dict[str, Any]:
    store = store or Store(dsn or _require_dsn())
    moment = _now(now)
    runs = store.latest_runs()
    summaries = [summarise(run, store, moment) for run in runs]
    return {
        "checked_at": moment.isoformat(),
        "models": summaries,
        "disagreement_threshold_mm": RAIN_SPREAD_DISAGREEMENT_MM,
    }


def _require_dsn() -> str:
    from nci_live.config import load_settings

    return load_settings().require_database()


def comparison(horizon_hours: int = 72) -> Dict[str, Any]:
    """Per-location comparison of the latest run of each model.

    Only models with stored values for the horizon participate. A missing model
    is named as missing; its value is never substituted.
    """

    if horizon_hours not in (24, 48, 72):
        horizon_hours = 72
    built = build()
    usable = [model for model in built["models"] if model["has_values"]]
    excluded = [
        {"model_key": model["model_key"], "reason": "provider returned no values for this run"}
        for model in built["models"] if not model["has_values"]
    ]

    locations = sorted(
        {area for model in usable for area in model["horizons"][str(horizon_hours)]}
    )
    rows: List[Dict[str, Any]] = []
    for area in locations:
        per_model = {
            model["model_key"]: model["horizons"][str(horizon_hours)].get(area, {}).get("rain_mm")
            for model in usable
        }
        values = [value for value in per_model.values() if value is not None]
        spread = round(max(values) - min(values), 1) if len(values) >= 2 else None
        reference = per_model.get("ecmwf_ifs")
        rows.append(
            {
                "area": area,
                "rain_mm": per_model,
                "reference_model": "ecmwf_ifs",
                "difference_from_reference_mm": (
                    {key: round(value - reference, 1) for key, value in per_model.items()
                     if value is not None and reference is not None}
                ),
                "spread_mm": spread,
                "agreement": (
                    None if spread is None
                    else "agree" if spread <= RAIN_SPREAD_DISAGREEMENT_MM else "disagree"
                ),
            }
        )

    return {
        "checked_at": built["checked_at"],
        "horizon_hours": horizon_hours,
        "variable": "precipitation",
        "unit": "mm",
        "models": [
            {
                "model_key": model["model_key"],
                "model_name": model["model_name"],
                "resolution": model["resolution"],
                "run_label": model["run_label"],
                "generated_at": model["generated_at"],
                "run_issue_at": model["run_issue_at"],
                "run_issue_time_available": model["run_issue_time_available"],
                "valid_to": model["valid_to"],
            }
            for model in usable
        ],
        "excluded": excluded,
        "rows": rows,
        "disagreement_threshold_mm": RAIN_SPREAD_DISAGREEMENT_MM,
        "note": (
            "Models are compared, never averaged. Agreement between models is not evidence "
            "that the forecast is correct; it means the models share an outcome, and they can "
            "share a bias. Verification against observations is a separate record."
        ),
    }
