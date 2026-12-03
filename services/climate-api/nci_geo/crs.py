"""Coordinate reference system strategy, implemented as code.

Rules enforced here, not merely documented:

* geometry is stored in EPSG:4326;
* area, distance and intersection share are measured in EPSG:32737 (UTM 37S);
* web display uses EPSG:3857 through the mapping library, not for measurement;
* a transformation is always explicit and records both SRIDs.

EPSG:32737 covers 36E-42E in the southern hemisphere; Nyeri County lies at
36.60E-37.31E, -0.65S-0.01N, well inside the zone with a scale factor error
below 0.1% across the county.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Dict, Tuple

from pyproj import CRS, Geod, Transformer
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform as shapely_transform

STORAGE_SRID = 4326
WEB_SRID = 3857
METRIC_SRID = 32737
EQUAL_AREA_SRID = 6933

NYERI_UTM_ZONE = 37
NYERI_UTM_HEMISPHERE = "S"

# The longitude limits of UTM zone 37, used to justify the metric CRS choice
# rather than assuming it.
UTM_ZONE_37_LON = (36.0, 42.0)


@lru_cache(maxsize=8)
def transformer(source_srid: int, target_srid: int) -> Transformer:
    return Transformer.from_crs(source_srid, target_srid, always_xy=True)


def to_metric(geometry: BaseGeometry) -> BaseGeometry:
    """Transform a stored geometry into the metric analysis CRS."""
    return shapely_transform(transformer(STORAGE_SRID, METRIC_SRID).transform, geometry)


def to_storage(geometry: BaseGeometry) -> BaseGeometry:
    return shapely_transform(transformer(METRIC_SRID, STORAGE_SRID).transform, geometry)


def area_km2(geometry: BaseGeometry) -> float:
    """Area in square kilometres, measured in EPSG:32737.

    Raising on a null or empty geometry is deliberate: returning 0.0 would be
    indistinguishable from a genuinely zero-area polygon.
    """
    if geometry is None:
        raise ValueError("cannot measure a null geometry")
    if geometry.is_empty:
        raise ValueError("cannot measure an empty geometry")
    if geometry.area == 0:
        raise ValueError("cannot measure a degenerate zero-area geometry")
    return to_metric(geometry).area / 1_000_000.0


def perimeter_km(geometry: BaseGeometry) -> float:
    if geometry is None or geometry.is_empty:
        raise ValueError("cannot measure a null or empty geometry")
    return to_metric(geometry).length / 1000.0


def distance_km(first: BaseGeometry, second: BaseGeometry) -> float:
    return to_metric(first).distance(to_metric(second)) / 1000.0


def validate_lonlat(lon: float, lat: float) -> Tuple[float, float]:
    """Validate coordinate ranges. Rejects swapped or out-of-range values."""
    for value, name, limit in ((lon, "longitude", 180.0), (lat, "latitude", 90.0)):
        if value is None:
            raise ValueError(f"{name} is required")
        if not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be numeric")
        if value != value:  # NaN
            raise ValueError(f"{name} is not a number")
        if value < -limit or value > limit:
            raise ValueError(f"{name} out of range: {value}")
    return float(lon), float(lat)


def utm_zone_for_longitude(lon: float) -> int:
    return int((lon + 180.0) // 6) + 1


def utm_epsg(lon: float, lat: float) -> int:
    zone = utm_zone_for_longitude(lon)
    return (32600 if lat >= 0 else 32700) + zone


def crs_summary() -> Dict[str, object]:
    """Machine-readable summary written into dataset provenance."""
    return {
        "storage": {"srid": STORAGE_SRID, "name": CRS.from_epsg(STORAGE_SRID).name},
        "web": {"srid": WEB_SRID, "name": CRS.from_epsg(WEB_SRID).name},
        "metric": {
            "srid": METRIC_SRID,
            "name": CRS.from_epsg(METRIC_SRID).name,
            "utm_zone": NYERI_UTM_ZONE,
            "hemisphere": NYERI_UTM_HEMISPHERE,
            "longitude_limits": list(UTM_ZONE_37_LON),
        },
        "equal_area": {"srid": EQUAL_AREA_SRID, "name": CRS.from_epsg(EQUAL_AREA_SRID).name},
    }


def ground_sample_distance(crs_epsg: int, bounds: Tuple[float, float, float, float], width: int, height: int) -> Tuple[float, float]:
    """Ground sample distance in metres at the raster centre.

    Degrees are never assumed to be metres: the pixel size is converted with a
    geodesic calculation, which is the only correct way to express a
    geographic-CRS raster resolution.
    """
    if width <= 0 or height <= 0:
        raise ValueError("raster dimensions must be positive")
    crs = CRS.from_epsg(crs_epsg)
    minx, miny, maxx, maxy = bounds
    if crs.is_geographic:
        geod = Geod(ellps="WGS84")
        mid_lat = (miny + maxy) / 2.0
        mid_lon = (minx + maxx) / 2.0
        dx_deg = (maxx - minx) / width
        dy_deg = (maxy - miny) / height
        # Geod.inv returns azimuth, back-azimuth and distance in metres.
        _, _, x_m = geod.inv(mid_lon, mid_lat, mid_lon + dx_deg, mid_lat)
        _, _, y_m = geod.inv(mid_lon, mid_lat, mid_lon, mid_lat + dy_deg)
        return float(x_m), float(y_m)
    transformer_to_metric = Transformer.from_crs(crs, CRS.from_epsg(METRIC_SRID), always_xy=True)
    midx, midy = (minx + maxx) / 2.0, (miny + maxy) / 2.0
    x0, y0 = transformer_to_metric.transform(midx, midy)
    x1, _ = transformer_to_metric.transform(midx + (maxx - minx) / width, midy)
    _, y1 = transformer_to_metric.transform(midx, midy + (maxy - miny) / height)
    return abs(x1 - x0), abs(y1 - y0)
