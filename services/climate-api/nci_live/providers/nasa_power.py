"""NASA POWER daily point connector.

POWER returns one value per requested day per parameter. A missing day arrives
as the documented fill value -999, which is dropped and counted, never stored as
a measurement. The product is MERRA-2 reanalysis sampled at a grid cell, so its
values are stored with `value_kind = 'reanalysis'`.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Sequence
from urllib.parse import urlencode

BASE_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"

PARAMETERS: tuple[str, ...] = ("T2M", "T2M_MAX", "T2M_MIN", "PRECTOTCORR", "RH2M", "WS2M")
FILL_VALUE = -999.0


def build_url(location: Dict[str, Any], start: date, end: date) -> str:
    query = {
        "parameters": ",".join(PARAMETERS),
        "community": "AG",
        "longitude": f"{location['longitude']:.5f}",
        "latitude": f"{location['latitude']:.5f}",
        "start": start.strftime("%Y%m%d"),
        "end": end.strftime("%Y%m%d"),
        "format": "JSON",
    }
    return f"{BASE_URL}?{urlencode(query)}"


def window(retrieved_at: datetime, days: int = 10) -> tuple[date, date]:
    end = retrieved_at.date()
    return end - timedelta(days=days), end


def parse(
    payload: Any,
    *,
    spec,
    location: Dict[str, Any],
    retrieved_at: datetime,
    source_url: str,
) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("NASA POWER returned a non-object payload")
    if payload.get("messages"):
        messages = payload["messages"]
        raise ValueError(f"NASA POWER reported: {messages}")

    properties = payload.get("properties") or {}
    parameters = properties.get("parameter") or {}
    units_by_parameter = {
        name: (definition or {}).get("units", "unknown")
        for name, definition in (payload.get("parameters") or {}).items()
    }

    observations: List[Dict[str, Any]] = []
    missing = 0
    received = 0

    for parameter in PARAMETERS:
        values = parameters.get(parameter) or {}
        for day, value in values.items():
            received += 1
            if value is None or float(value) <= FILL_VALUE + 0.001:
                missing += 1
                continue
            observations.append(
                {
                    "location_slug": location["slug"],
                    "admin_area_id": location.get("admin_area_id"),
                    "latitude": location["latitude"],
                    "longitude": location["longitude"],
                    "variable": parameter,
                    "unit": units_by_parameter.get(parameter, "unknown"),
                    # POWER days are UTC dates; store midnight UTC explicitly.
                    "observed_at": datetime.strptime(day, "%Y%m%d").replace(tzinfo=timezone.utc),
                    "value": float(value),
                }
            )

    return {
        "observations": observations,
        "meta": {
            "provider": spec.provider_name,
            "product": spec.product_slug,
            "model": spec.model_name,
            "fill_values_dropped": missing,
            "values_received": received,
            "header": payload.get("header", {}),
            "source_url": source_url,
            "retrieved_at": retrieved_at.isoformat(),
            "note": (
                "MERRA-2 reanalysis sampled at a grid cell, published with multi-day latency. "
                "Not a station observation."
            ),
        },
        # A missing tail is the product's normal latency, not a fault, so it is
        # recorded in metadata rather than raised as a warning.
        "warnings": [],
    }
