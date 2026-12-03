"""Numerical weather prediction integration.

One NOAA GFS 0.25 degree cycle is held on disk. It contains four surface/2 m
fields at forecast hour 0. That is an **analysis**, not a forecast with lead
time, and it contains no precipitation accumulation. NCI therefore reports the
cycle as reference metadata and does not claim a rainfall forecast capability.

No official KMD warning or forecast is integrated. The source registry states
that plainly instead of inventing a live feed.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence

COMPONENT_PATTERN = re.compile(r"f(?P<hour>\d{3})\.grib2$", re.IGNORECASE)
NAME_PATTERN = re.compile(r"gfs-(?P<grid>[0-9p]+)-(?P<date>\d{8})-(?P<hour>\d{2})z", re.IGNORECASE)

SOURCES: List[dict] = [
    {
        "id": "noaa-gfs-0p25",
        "provider": "NOAA NCEP",
        "product": "GFS 0.25 degree",
        "model_name": "GFS",
        "access_method": "NOMADS filter service / public GRIB2",
        "licence": "US Government open data",
        "spatial_resolution": "0.25 degree",
        "temporal_resolution": "hourly to 120 h, then 3-hourly",
        "max_horizon_hours": 384,
        "status": "acquired",
        "limitations": [
            "Only one cycle (2026-11-27 00Z) at forecast hour 0 is held: it is an analysis, not a forecast.",
            "The held subset has four fields and no precipitation accumulation.",
            "No bias correction or downscaling has been applied for Nyeri.",
        ],
        "notes": "Reference cycle for adapter development; not used for public forecasts.",
    },
    {
        "id": "kmd-official",
        "provider": "Kenya Meteorological Department",
        "product": "Official forecasts and warnings",
        "model_name": "KMD operational",
        "access_method": "Institutional agreement required",
        "licence": "Government of Kenya; redistribution terms must be agreed",
        "spatial_resolution": "not stated without the agreement",
        "temporal_resolution": "not stated without the agreement",
        "max_horizon_hours": None,
        "status": "not_requested",
        "limitations": [
            "No KMD feed is integrated, so NCI displays no official warning.",
            "Official warnings must retain KMD wording, issue time and validity when integrated.",
        ],
        "notes": "Requires a formal institutional request; not assumed to be open.",
    },
    {
        "id": "ecmwf-ifs",
        "provider": "ECMWF",
        "product": "IFS / open data",
        "model_name": "IFS",
        "access_method": "ECMWF licence and API",
        "licence": "ECMWF licence; redistribution restricted",
        "spatial_resolution": "0.25 degree (open subset)",
        "temporal_resolution": "3-hourly",
        "max_horizon_hours": 240,
        "status": "not_acquired",
        "limitations": ["No ECMWF access or licence is held.", "Redistribution terms would have to be reviewed before display."],
        "notes": "Not acquired.",
    },
]


def registry() -> List[dict]:
    return [dict(item) for item in SOURCES]


def _band_identity(comment: str, short_name: str) -> tuple:
    text = f"{comment} {short_name}".lower()
    if "humidity" in text or "rh" in text.split():
        return "relative_humidity_2m", "%"
    if "temperature" in text and "htgl" in text:
        return "temperature_2m", "degC"
    if "temperature" in text:
        return "temperature_surface", "degC"
    if "pressure" in text:
        return "surface_pressure", "Pa"
    return comment.strip() or short_name or "unknown", "unknown"


def read_cycle(path: str | Path) -> dict:
    """Read one GFS GRIB2 subset and describe it exactly."""
    import rasterio

    file_path = Path(path)
    digest = hashlib.sha256(file_path.read_bytes()).hexdigest()
    match = NAME_PATTERN.search(file_path.name)
    if not match:
        raise ValueError(f"cannot read cycle identity from {file_path.name!r}")
    run_time = datetime.strptime(match.group("date") + match.group("hour"), "%Y%m%d%H").replace(tzinfo=timezone.utc)
    hour_match = COMPONENT_PATTERN.search(file_path.name)
    if not hour_match:
        raise ValueError(f"cannot read forecast hour from {file_path.name!r}")
    forecast_hour = int(hour_match.group("hour"))
    valid_time = run_time + timedelta(hours=forecast_hour)

    with rasterio.open(file_path) as source:
        bands = []
        for index in range(1, source.count + 1):
            tags = source.tags(index)
            name, unit = _band_identity(tags.get("GRIB_COMMENT", ""), tags.get("GRIB_SHORT_NAME", ""))
            bands.append({
                "index": index,
                "name": name,
                "unit": unit,
                "grib_comment": tags.get("GRIB_COMMENT"),
                "grib_short_name": tags.get("GRIB_SHORT_NAME"),
            })
        bounds = source.bounds
        payload = {
            "path": str(file_path),
            "sha256": digest,
            "source_id": "noaa-gfs-0p25",
            "model": "GFS 0.25",
            "run_time": run_time.isoformat(),
            "forecast_hour": forecast_hour,
            "valid_time": valid_time.isoformat(),
            "is_forecast": forecast_hour > 0,
            "grid_shape": f"{source.height} x {source.width}",
            "bounds": [round(bounds.left, 4), round(bounds.bottom, 4), round(bounds.right, 4), round(bounds.top, 4)],
            "crs": source.crs.to_string() if source.crs else None,
            "variables": [band["name"] for band in bands],
            "bands": bands,
            "units_note": (
                "Variable identity comes from the file's own GRIB metadata. No unit conversion is "
                "applied and no variable is renamed beyond the metadata mapping."
            ),
            "capability_note": (
                "Forecast hour 0 is an analysis. It is not a prediction and carries no lead time."
                if forecast_hour == 0 else
                f"A single {forecast_hour}-hour forecast step; not a verified forecast system."
            ),
        }
    return payload


def extract_points(cycle: dict, points: Sequence[dict]) -> List[dict]:
    """Read each point's containing GFS cell values from the held cycle.

    Cell lookup is computed from the stated bounds and grid shape rather than a
    library index helper, so a flipped latitude axis cannot silently return the
    wrong cell. A point outside the grid returns an explicit miss.
    """
    import numpy as np
    import rasterio

    left, bottom, right, top = cycle["bounds"]
    height, width = (int(part) for part in cycle["grid_shape"].split(" x "))
    x_resolution = (right - left) / width
    y_resolution = (top - bottom) / height

    extracted = []
    with rasterio.open(cycle["path"]) as source:
        arrays = {band["index"]: source.read(band["index"]) for band in cycle["bands"]}
        for point in points:
            latitude, longitude = float(point["latitude"]), float(point["longitude"])
            column = int((longitude - left) / x_resolution)
            row = int((top - latitude) / y_resolution)
            inside = 0 <= row < height and 0 <= column < width
            values = []
            for band in cycle["bands"]:
                value = float(arrays[band["index"]][row, column]) if inside else float("nan")
                values.append({
                    "variable": band["name"],
                    "unit": band["unit"],
                    "value": None if np.isnan(value) else round(value, 2),
                    "grid_row": row if inside else None,
                    "grid_column": column if inside else None,
                })
            extracted.append({
                "site": point["site"],
                "latitude": latitude,
                "longitude": longitude,
                "inside_grid": inside,
                "valid_time": cycle["valid_time"],
                "forecast_hour": cycle["forecast_hour"],
                "is_forecast": cycle["is_forecast"],
                "coordinate_warning": point.get("coordinate_warning"),
                "values": values,
            })
    return extracted


def capability() -> dict:
    held = [item for item in SOURCES if item["status"] == "acquired"]
    return {
        "forecast_horizon_available": False,
        "official_warnings_integrated": False,
        "sources_held": [item["id"] for item in held],
        "reason": (
            "The held GFS file is forecast hour 0 with four fields and no precipitation. "
            "That is an analysis cycle, not a forecast, so NCI does not publish rainfall or "
            "temperature forecasts. No KMD warning feed is integrated, so the warning centre "
            "shows no official warning rather than a substitute."
        ),
        "required_for_operational_forecasting": [
            "A multi-hour, multi-cycle NWP feed including precipitation accumulation.",
            "Bias assessment against Nyeri observations.",
            "An institutional agreement for any official KMD product and its wording.",
        ],
    }
