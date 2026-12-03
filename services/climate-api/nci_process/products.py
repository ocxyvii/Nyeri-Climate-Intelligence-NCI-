"""Analysis-ready product builders.

Two products are implemented against data that genuinely exists in the
repository:

* NASA POWER daily series for six Nyeri sites, 1991-01-01 to 2025-12-31.
  Produces daily validated series, monthly/seasonal/annual aggregates with
  completeness, and a quality report per variable.
* Copernicus DEM GLO-30 for the Nyeri window, aggregated to the validated
  ADM3 wards. Produces elevation statistics with the source resolution and the
  valid-pixel coverage attached.

Nothing is interpolated, gap-filled or extended beyond the observations.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from . import temporal
from .quality import assess_series, summarise_reports
from .types import Observation
from .variables import CANONICAL_VARIABLES, mappings_for, resolve, variable as get_variable

NASA_POWER_POINT_RESOLUTION = (
    "NASA POWER daily values are extracted for a single point and represent the "
    "containing MERRA-2 / POWER grid cell (nominally 0.5 x 0.625 degrees). They are "
    "not a ward measurement and must not be presented as one."
)


@dataclass
class PowerSeries:
    path: Path
    site: str
    latitude: float
    longitude: float
    elevation_m: Optional[float]
    time_standard: str
    fill_value: Optional[float]
    declared_start: Optional[date]
    declared_end: Optional[date]
    parameter_units: Dict[str, str]
    parameter_longnames: Dict[str, str]
    observations: Dict[str, List[tuple]] = field(default_factory=dict)

    @property
    def parameters(self) -> List[str]:
        return sorted(self.parameter_units)


def site_name(path: Path) -> str:
    """Derive the site label from the acquired filename without inventing one."""
    stem = Path(path).stem
    prefix = "nasa-power-daily-"
    if stem.startswith(prefix):
        return stem[len(prefix):].replace("-", " ").title()
    return stem


def read_power_file(path: Path) -> PowerSeries:
    """Read a NASA POWER daily JSON response as acquired.

    Only the fields the file itself declares are used: the fill value comes from
    `header.fill_value`, units from `parameters.<name>.units`, and the coordinate
    and elevation from `geometry`.
    """
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if "header" not in payload or "parameters" not in payload:
        raise ValueError(f"{path} is not a NASA POWER JSON response")

    header = payload["header"]
    geometry = payload.get("geometry") or {}
    coordinates = geometry.get("coordinates") or [None, None, None]
    # `parameters` holds per-parameter metadata (units, longname); the date-keyed
    # values live under `properties.parameter`.
    parameter_metadata = payload.get("parameters") or {}
    parameter_data = payload.get("properties", {}).get("parameter") or {}

    if not parameter_data:
        raise ValueError(f"{path} contains no parameter values")

    units: Dict[str, str] = {}
    longnames: Dict[str, str] = {}
    observations: Dict[str, List[tuple]] = {}
    for name, values in parameter_data.items():
        meta = parameter_metadata.get(name) or {}
        units[name] = meta.get("units", "")
        longnames[name] = meta.get("longname", "")
        if not units[name]:
            raise ValueError(
                f"{path.name}: {name} has no declared unit; refusing to guess one"
            )
        series = [
            (temporal.parse_date(day), value)
            for day, value in sorted(values.items())
        ]
        observations[name] = series

    fill = header.get("fill_value")
    return PowerSeries(
        path=Path(path),
        site=site_name(path),
        latitude=float(coordinates[0]) if coordinates[0] is not None else float("nan"),
        longitude=float(coordinates[1]) if coordinates[1] is not None else float("nan"),
        elevation_m=float(coordinates[2]) if len(coordinates) > 2 and coordinates[2] is not None else None,
        time_standard=str(header.get("time_standard", "unknown")),
        fill_value=float(fill) if fill is not None else None,
        declared_start=temporal.parse_date(header["start"]) if header.get("start") else None,
        declared_end=temporal.parse_date(header["end"]) if header.get("end") else None,
        parameter_units=units,
        parameter_longnames=longnames,
        observations=observations,
    )


def validate_power_series(
    series: PowerSeries, *, dataset_slug: str = "nasa-power-daily"
) -> tuple:
    """Assess every mapped parameter and return observations, reports, conversions."""
    reports = []
    observations: Dict[str, List[Observation]] = {}
    conversions = []
    unmapped = []

    for parameter in series.parameters:
        try:
            mapping = resolve(dataset_slug, parameter)
        except KeyError:
            unmapped.append(parameter)
            continue
        canonical = get_variable(mapping.variable)
        flagged, report = assess_series(
            canonical,
            series.observations[parameter],
            fill_value=series.fill_value,
            expected_start=series.declared_start,
            expected_end=series.declared_end,
        )
        observations[mapping.variable] = flagged
        reports.append(report)
        from .units import describe_conversion

        relation = describe_conversion(mapping.source_unit, canonical.unit)
        conversions.append(
            {
                "source_parameter": parameter,
                "source_unit": mapping.source_unit,
                "variable": mapping.variable,
                "canonical_unit": canonical.unit,
                "conversion": mapping.conversion,
                "relation": relation,
                "documentation": mapping.documentation,
            }
        )

    return observations, reports, conversions, unmapped


def aggregate_products(
    observations: Dict[str, List[Observation]],
    *,
    start: date,
    end: date,
    minimum_completeness: float = 90.0,
) -> List[dict]:
    """Monthly, seasonal and annual aggregates for every mapped variable."""
    rows: List[dict] = []
    for name, flagged in sorted(observations.items()):
        canonical = CANONICAL_VARIABLES[name]
        temporal.validate_aggregation(canonical.kind, canonical.aggregation)
        for frequency in ("month", "year"):
            for aggregate in temporal.aggregate(
                flagged,
                variable=name,
                method=canonical.aggregation,
                frequency=frequency,
                start=start,
                end=end,
                minimum_completeness=minimum_completeness,
            ):
                row = aggregate.as_dict()
                row["unit"] = canonical.unit
                row["quality_status"] = _period_quality(row)
                rows.append(row)
        if name in {"rainfall_depth", "air_temperature_mean"}:
            for season in ("MAM", "OND"):
                for aggregate in temporal.aggregate(
                    flagged,
                    variable=name,
                    method=canonical.aggregation,
                    frequency="season",
                    start=start,
                    end=end,
                    season=season,
                    minimum_completeness=minimum_completeness,
                ):
                    row = aggregate.as_dict()
                    row["unit"] = canonical.unit
                    row["quality_status"] = _period_quality(row)
                    rows.append(row)
    return rows


def _period_quality(row: dict) -> str:
    if row["status"] == "missing":
        return "missing"
    if row["status"] == "complete":
        return "complete"
    return "incomplete"


def build_power_products(
    path: Path,
    *,
    minimum_completeness: float = 90.0,
    dataset_slug: str = "nasa-power-daily",
) -> dict:
    """Complete analysis-ready payload for one acquired POWER file."""
    series = read_power_file(path)
    observations, reports, conversions, unmapped = validate_power_series(
        series, dataset_slug=dataset_slug
    )
    usable_dates = [obs.date for flagged in observations.values() for obs in flagged]
    start = min(usable_dates) if usable_dates else series.declared_start
    end = max(usable_dates) if usable_dates else series.declared_end
    if start is None or end is None:
        raise ValueError(f"{path} contains no dated observations")

    aggregates = aggregate_products(
        observations, start=start, end=end, minimum_completeness=minimum_completeness
    )

    availability = []
    for report in reports:
        canonical = get_variable(report.variable)
        availability.append(
            {
                "variable": report.variable,
                "label": canonical.label,
                "unit": canonical.unit,
                "first_date": report.first_date.isoformat() if report.first_date else None,
                "last_date": report.last_date.isoformat() if report.last_date else None,
                "completeness_pct": report.completeness_pct,
                "status": report.status,
            }
        )

    daily = {
        name: [
            {
                "date": obs.date.isoformat(),
                "value": obs.value,
                "flag": obs.flag,
                "reasons": list(obs.reasons),
            }
            for obs in flagged
        ]
        for name, flagged in observations.items()
    }

    return {
        "product": "nasa-power-daily-validated",
        "dataset_slug": dataset_slug,
        "site": series.site,
        "location": {
            "latitude": series.latitude,
            "longitude": series.longitude,
            "elevation_m": series.elevation_m,
            "crs": "EPSG:4326",
            "spatial_representation": NASA_POWER_POINT_RESOLUTION,
        },
        "source": {
            "path": str(series.path),
            "format": "NASA POWER daily JSON",
            "time_standard": series.time_standard,
            "fill_value": series.fill_value,
            "declared_start": series.declared_start.isoformat() if series.declared_start else None,
            "declared_end": series.declared_end.isoformat() if series.declared_end else None,
            "parameters": series.parameter_longnames,
            "units_as_delivered": series.parameter_units,
            "unmapped_parameters": unmapped,
        },
        "canonical_variables": [CANONICAL_VARIABLES[name].as_dict() for name in sorted(observations)],
        "mappings": mappings_for(dataset_slug),
        "conversions": conversions,
        "quality": summarise_reports(reports),
        "availability": availability,
        "aggregates": aggregates,
        "daily": daily,
        "limitations": [
            NASA_POWER_POINT_RESOLUTION,
            "POWER is a reanalysis-derived product (MERRA-2, SRB), not a gauge observation; "
            "it is not interchangeable with station rainfall.",
            "Values are reported with their provider date convention (local solar time); "
            "no daylight saving applies in Kenya, so the calendar date is preserved.",
            "Missing and invalid observations are excluded from aggregates and counted in "
            "completeness; nothing is interpolated or filled.",
            "Suspect values remain in the products and are counted in the quality report.",
        ],
    }


def build_elevation_products(
    dem_path: Path,
    adm3_path: Path,
    *,
    band: int = 1,
) -> dict:
    """Elevation statistics per validated ADM3 ward from the real DEM.

    Uses pixel-centre sampling (not area weighting) and reports the valid-pixel
    coverage and source resolution so the numbers cannot be read as more precise
    than the 30 m source allows.
    """
    from shapely.geometry import shape

    from nci_geo.raster import inspect_raster, zonal_statistics

    metadata = inspect_raster(Path(dem_path))
    collection = json.loads(Path(adm3_path).read_text(encoding="utf-8"))
    features = collection.get("features") or []
    if not features:
        raise ValueError(f"{adm3_path} contains no features")

    results = []
    for feature in features:
        properties = feature.get("properties") or {}
        name = properties.get("shapeName") or properties.get("name")
        if not name:
            raise ValueError("ADM3 feature without a name; refusing to label a product")
        geometry = shape(feature["geometry"])
        stats = zonal_statistics(Path(dem_path), geometry, band=band, area_weighted=False)
        results.append(
            {
                "ward": name,
                "external_id": properties.get("shapeID"),
                "geometry_type": geometry.geom_type,
                "statistics": {
                    key: value
                    for key, value in stats.items()
                    if key in {"mean", "min", "max", "std", "median", "valid_pixel_count",
                               "nodata_pixel_count", "coverage_pct", "covered_area_km2"}
                },
            }
        )

    return {
        "product": "copernicus-dem-glo30-ward-elevation",
        "dataset_slug": "copernicus-dem-glo30",
        "variable": CANONICAL_VARIABLES["elevation"].as_dict(),
        "source": {
            "path": str(dem_path),
            "crs": metadata.crs,
            "resolution_m": round(max(metadata.resolution_m_x, metadata.resolution_m_y), 3),
            "shape": [metadata.height, metadata.width],
            "nodata": metadata.nodata,
            "is_cog": metadata.is_cog,
        },
        "aggregation": {
            "method": "pixel_centre",
            "statistics": "unweighted over pixel centres inside the ward polygon",
            "reason": "elevation mean is dominated by terrain, not by boundary slivers; "
                      "coverage is reported so partial wards are visible",
        },
        "areas": results,
        "limitations": [
            "Elevation is sampled at 30 m; a ward mean hides the terrain range within the ward.",
            "Wards with a low coverage_pct are only partially inside the DEM window.",
            "Elevation is a static property, not a climate measurement.",
        ],
    }
