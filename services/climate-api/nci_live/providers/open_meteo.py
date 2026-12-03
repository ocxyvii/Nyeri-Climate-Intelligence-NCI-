"""Open-Meteo numerical forecast connector.

Request shape (documented at https://open-meteo.com/en/docs):
  * one request covers every configured point by passing comma-separated
    latitude/longitude lists; the response is an array in the same order;
  * hourly and daily variables arrive as parallel arrays keyed by ISO time in
    the requested timezone (UTC here);
  * `hourly_units` / `daily_units` carry the real units, which are stored with
    each value rather than assumed.

This is a model forecast. It is stored with `value_kind = 'forecast'` and is
never described as a station observation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Sequence, Tuple
from urllib.parse import urlencode

BASE_URL = "https://api.open-meteo.com/v1/forecast"

HOURLY_VARIABLES: Tuple[str, ...] = (
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "precipitation",
    "precipitation_probability",
    "cloud_cover",
    "surface_pressure",
    "uv_index",
    "wind_speed_10m",
    "wind_direction_10m",
    "wind_gusts_10m",
    "soil_moisture_0_to_10cm",
    "et0_fao_evapotranspiration",
    "weather_code",
)

DAILY_VARIABLES: Tuple[str, ...] = (
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "precipitation_probability_max",
    "wind_speed_10m_max",
    "wind_gusts_10m_max",
    "uv_index_max",
    "et0_fao_evapotranspiration_sum",
    "weather_code",
)

HOURLY_HORIZON_DAYS = 3
DAILY_HORIZON_DAYS = 7


def build_url(locations: Sequence[Dict[str, Any]], model: str) -> str:
    query = {
        "latitude": ",".join(f"{loc['latitude']:.5f}" for loc in locations),
        "longitude": ",".join(f"{loc['longitude']:.5f}" for loc in locations),
        "hourly": ",".join(HOURLY_VARIABLES),
        "daily": ",".join(DAILY_VARIABLES),
        "forecast_days": str(DAILY_HORIZON_DAYS),
        "forecast_hours": str(HOURLY_HORIZON_DAYS * 24),
        "timezone": "UTC",
        # NCI stores canonical units. Open-Meteo defaults wind to km/h; request
        # m/s so warning thresholds and displayed units cannot disagree.
        "wind_speed_unit": "ms",
        "precipitation_unit": "mm",
        "temperature_unit": "celsius",
        "models": model,
    }
    return f"{BASE_URL}?{urlencode(query)}"


def _iso(value: str) -> datetime:
    """Open-Meteo returns 'YYYY-MM-DDTHH:MM' (UTC) or 'YYYY-MM-DD'."""

    text = value if "T" in value else f"{value}T00:00"
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def _series(block: Dict[str, Any], key: str) -> Iterable[Tuple[int, Any]]:
    times = block.get("time") or []
    values = block.get(key) or []
    for index, value in enumerate(values):
        if index < len(times):
            yield index, value


def _locations(payload: Any, locations: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Pass a single point through the same list shape as multiple points."""

    if isinstance(payload, dict):
        return [{**locations[0], "response": payload}] if locations else []
    if not isinstance(payload, list) or len(payload) != len(locations):
        raise ValueError(
            "Open-Meteo returned "
            f"{len(payload) if isinstance(payload, list) else 'a non-list'} for "
            f"{len(locations)} requested locations"
        )
    return [{**location, "response": point} for location, point in zip(locations, payload)]


def parse(
    payload: Any,
    *,
    spec,
    locations: Sequence[Dict[str, Any]],
    retrieved_at: datetime,
    source_url: str,
) -> Dict[str, Any]:
    hourly: List[Dict[str, Any]] = []
    daily: List[Dict[str, Any]] = []
    points: List[Dict[str, Any]] = []
    warnings: List[str] = []

    for entry in _locations(payload, locations):
        point = entry["response"]
        if not isinstance(point, dict):
            raise ValueError("Open-Meteo returned a point without an object body")
        if point.get("error"):
            raise ValueError(f"Open-Meteo error: {point.get('reason') or point.get('error')}")

        hourly_block = point.get("hourly") or {}
        hourly_units = point.get("hourly_units") or {}
        daily_block = point.get("daily") or {}
        daily_units = point.get("daily_units") or {}

        points.append(
            {
                "location_slug": entry["slug"],
                "requested_latitude": entry["latitude"],
                "requested_longitude": entry["longitude"],
                "model_latitude": point.get("latitude"),
                "model_longitude": point.get("longitude"),
                "elevation_m": point.get("elevation"),
                "timezone": point.get("timezone"),
            }
        )

        for index, timestamp in _series(hourly_block, "time"):
            valid_at = _iso(timestamp)
            for variable in HOURLY_VARIABLES:
                values = hourly_block.get(variable) or []
                if index >= len(values):
                    continue
                value = values[index]
                if value is None:
                    continue
                hourly.append(
                    {
                        "location_slug": entry["slug"],
                        "admin_area_id": entry.get("admin_area_id"),
                        "latitude": entry["latitude"],
                        "longitude": entry["longitude"],
                        "variable": variable,
                        "unit": hourly_units.get(variable, "unknown"),
                        "observed_at": valid_at,
                        "value": float(value),
                    }
                )

        for index, timestamp in _series(daily_block, "time"):
            valid_at = _iso(timestamp)
            for variable in DAILY_VARIABLES:
                values = daily_block.get(variable) or []
                if index >= len(values):
                    continue
                value = values[index]
                if value is None:
                    continue
                daily.append(
                    {
                        "location_slug": entry["slug"],
                        "admin_area_id": entry.get("admin_area_id"),
                        "variable": variable,
                        "unit": daily_units.get(variable, "unknown"),
                        "valid_at": valid_at,
                        "value": float(value),
                    }
                )

    if not hourly:
        warnings.append("Payload contained no hourly values")

    hourly_times = [row["observed_at"] for row in hourly]
    daily_times = [row["valid_at"] for row in daily]
    meta = {
        "provider": spec.provider_name,
        "product": spec.product_slug,
        "model_requested": spec.model_name,
        "generation_time_ms": (
            payload[0].get("generationtime_ms") if isinstance(payload, list) and payload else
            payload.get("generationtime_ms") if isinstance(payload, dict) else None
        ),
        "points": points,
        "hourly_variables": list(HOURLY_VARIABLES),
        "daily_variables": list(DAILY_VARIABLES),
        "retrieved_at": retrieved_at.isoformat(),
        "source_url": source_url,
        "note": (
            "Model forecast output on the provider grid. Not a station observation and not an "
            "official Kenya Meteorological Department forecast."
        ),
    }

    return {
        "hourly": hourly,
        "daily": daily,
        "meta": meta,
        "warnings": warnings,
        "valid_from": min(hourly_times) if hourly_times else None,
        "valid_to": (max(daily_times) if daily_times else None),
    }
