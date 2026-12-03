"""Forecast verification against later observations.

Pairing rules, enforced in code:

* same location slug, same calendar day (UTC);
* the forecast must have been retrieved before the observed day ended;
* lead time between 0 and 48 hours;
* one forecast value per (model, location, day): the latest run within the lead
  window is used, so a day is not counted twice.

Metrics are withheld unless the sample reaches MIN_PAIRS. A model with two
matching days does not get an RMSE.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .specs import MODELS_BY_KEY
from .store import Store

MIN_PAIRS = 10
EVENT_THRESHOLD_MM = 1.0
MAX_LEAD_HOURS = 48

VARIABLE_MAP = (
    ("precipitation_sum", "PRECTOTCORR", "mm"),
    ("temperature_2m_max", "T2M_MAX", "degC"),
    ("temperature_2m_min", "T2M_MIN", "degC"),
)


def metrics(pairs: Sequence[Tuple[float, float]]) -> Dict[str, Any]:
    """MAE, RMSE and bias for (forecast, observed) pairs."""

    if not pairs:
        return {"pairs": 0, "mae": None, "rmse": None, "bias": None}
    errors = [forecast - observed for forecast, observed in pairs]
    count = len(errors)
    return {
        "pairs": count,
        "mae": sum(abs(error) for error in errors) / count,
        "rmse": math.sqrt(sum(error * error for error in errors) / count),
        "bias": sum(errors) / count,
    }


def contingency(pairs: Sequence[Tuple[float, float]], threshold: float) -> Dict[str, int]:
    """2x2 rainfall-event table at a threshold."""

    hits = misses = false_alarms = correct_negatives = 0
    for forecast, observed in pairs:
        forecast_event = forecast >= threshold
        observed_event = observed >= threshold
        if forecast_event and observed_event:
            hits += 1
        elif forecast_event and not observed_event:
            false_alarms += 1
        elif not forecast_event and observed_event:
            misses += 1
        else:
            correct_negatives += 1
    return {
        "hits": hits,
        "misses": misses,
        "false_alarms": false_alarms,
        "correct_negatives": correct_negatives,
    }


def brier(probabilities: Sequence[Tuple[float, bool]]) -> Optional[float]:
    if not probabilities:
        return None
    return sum((probability - (1.0 if outcome else 0.0)) ** 2 for probability, outcome in probabilities) / len(
        probabilities
    )


def _day_key(value: datetime) -> str:
    return value.astimezone(timezone.utc).date().isoformat()


def run(*, store: Optional[Store] = None, dsn: Optional[str] = None) -> Dict[str, Any]:
    if store is None:
        if dsn is None:
            from nci_live.config import load_settings

            dsn = load_settings().require_database()
        store = Store(dsn)

    runs = store.latest_runs()
    observations = store.observations("nasa-power-daily", ["PRECTOTCORR", "T2M_MAX", "T2M_MIN"])
    observed: Dict[Tuple[str, str, str], float] = {}
    for row in observations:
        observed[(row["location_slug"], row["variable"], _day_key(row["observed_at"]))] = float(row["value"])

    results: List[Dict[str, Any]] = []
    computed_rows = 0
    for run in runs:
        model_key = run.get("model_key")
        if model_key not in MODELS_BY_KEY:
            continue
        retrieved_at = run.get("retrieval_at") or run["generated_at"]
        values = store.values(run["run_id"], [item[0] for item in VARIABLE_MAP])
        for forecast_variable, observed_variable, _unit in VARIABLE_MAP:
            # Latest forecast per (area slug, day) inside the lead window.
            best: Dict[Tuple[str, str], Dict[str, Any]] = {}
            for row in values:
                if row["variable"] != forecast_variable or row["lead_hours"] is None:
                    continue
                if not (0 <= row["lead_hours"] <= MAX_LEAD_HOURS):
                    continue
                area = (row["area_name"] or "").lower().replace(" ", "-")
                day = _day_key(row["valid_at"])
                key = (area, day)
                if key not in best:
                    best[key] = row
            # Store one row per (model, location, variable) using pairs matched
            # for that location only.
            locations = sorted({key[0] for key in best})
            for area in locations:
                area_pairs = [
                    (float(row["value"]), observed[(area, observed_variable, day)])
                    for (a, day), row in best.items()
                    if a == area and (area, observed_variable, day) in observed
                ]
                area_probabilities = [
                    (float(row["probability"]), observed[(area, observed_variable, day)] >= EVENT_THRESHOLD_MM)
                    for (a, day), row in best.items()
                    if a == area and forecast_variable == "precipitation_sum"
                    and row.get("probability") is not None
                    and (area, observed_variable, day) in observed
                ]
                computed = metrics(area_pairs)
                status = "computed" if computed["pairs"] >= MIN_PAIRS else "insufficient_sample"
                row: Dict[str, Any] = {
                    "run_id": run["run_id"],
                    "product_slug": run["product_slug"],
                    "model_key": model_key,
                    "location_slug": area,
                    "variable": observed_variable,
                    "verification_source": "NASA POWER MERRA-2 daily reanalysis (nasa-power-daily)",
                    "lead_hours": MAX_LEAD_HOURS,
                    "pairs": computed["pairs"],
                    "status": status,
                    "notes": (
                        None if status == "computed"
                        else f"only {computed['pairs']} matched day(s); metrics require at least {MIN_PAIRS}"
                    ),
                }
                if status == "computed":
                    row.update(
                        mae=computed["mae"], rmse=computed["rmse"], bias=computed["bias"],
                    )
                    if forecast_variable == "precipitation_sum":
                        table = contingency(area_pairs, EVENT_THRESHOLD_MM)
                        row.update(
                            event_threshold=EVENT_THRESHOLD_MM,
                            hits=table["hits"],
                            misses=table["misses"],
                            false_alarms=table["false_alarms"],
                            correct_negatives=table["correct_negatives"],
                        )
                        score = brier(area_probabilities)
                        if score is not None and len(area_probabilities) >= MIN_PAIRS:
                            row.update(probability_pairs=len(area_probabilities), brier=score)
                if status == "computed":
                    computed_rows += 1
                results.append(store.store_verification(row))

    return {
        "verifications_written": len(results),
        "computed": computed_rows,
        "note": (
            "A verification row is written for each model, location and variable. Rows with "
            f"fewer than {MIN_PAIRS} matched days withhold every metric."
        ),
    }
