"""Raster metadata inspection and area-weighted zonal statistics.

Two rules drive this module:

1. Metadata is read from the file, never assumed from the provider's catalogue.
2. A zonal statistic reports the source resolution and the valid-pixel coverage
   beside the value, so a coarse grid cannot be presented as local measurement.

Zonal weighting: pixels wholly inside the polygon get weight 1. Pixels the
polygon boundary crosses get their exact fractional overlap, computed with
Shapely in the pixel grid's own CRS. Statistics are then weighted by those
fractions, and the method string records that fact.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window
from rasterio.warp import transform_geom
from shapely.geometry import box, mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from . import crs as crs_module
from . import geometry as geom


class RasterError(RuntimeError):
    pass


@dataclass
class RasterMetadata:
    path: str
    driver: str
    crs: Optional[str]
    crs_epsg: Optional[int]
    width: int
    height: int
    band_count: int
    dtypes: List[str]
    nodata: Optional[float]
    pixel_size_x: float
    pixel_size_y: float
    resolution_m_x: float
    resolution_m_y: float
    bounds: Tuple[float, float, float, float]
    bbox_geojson: Dict[str, Any]
    footprint_geojson: Dict[str, Any]
    is_cog: bool
    has_overviews: bool
    block_shapes: List[Tuple[int, int]]
    compression: Optional[str]
    bands: List[Dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "driver": self.driver,
            "crs": self.crs,
            "crs_epsg": self.crs_epsg,
            "width": self.width,
            "height": self.height,
            "band_count": self.band_count,
            "dtypes": self.dtypes,
            "nodata": self.nodata,
            "pixel_size_x": self.pixel_size_x,
            "pixel_size_y": self.pixel_size_y,
            "resolution_m": round(max(self.resolution_m_x, self.resolution_m_y), 3),
            "resolution_m_axis": [round(self.resolution_m_x, 3), round(self.resolution_m_y, 3)],
            "bounds": list(self.bounds),
            "bbox": self.bbox_geojson,
            "footprint": self.footprint_geojson,
            "is_cog": self.is_cog,
            "has_overviews": self.has_overviews,
            "block_shapes": [list(block) for block in self.block_shapes],
            "compression": self.compression,
            "bands": self.bands,
        }


def _is_cog(path: Path) -> bool:
    """Detect a Cloud Optimized GeoTIFF from its structure.

    A COG is a tiled GeoTIFF whose imagery is laid out after the internal
    directories (``LAYOUT=IFDS_BEFORE_DATA``) and which advertises overviews.
    Checking the raw header is the only reliable way; file size and
    compression alone prove nothing.
    """
    try:
        with path.open("rb") as handle:
            head = handle.read(16384)
    except OSError:
        return False
    if b"LAYOUT=IFDS_BEFORE_DATA" not in head:
        return False
    try:
        with rasterio.open(path) as source:
            return source.driver == "GTiff" and source.profile.get("tiled", False)
    except rasterio.errors.RasterioIOError:
        return False


def inspect_raster(path: Path, *, compute_footprint: bool = True) -> RasterMetadata:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"raster not found: {path}")
    with rasterio.open(path) as source:
        if source.crs is None:
            raise RasterError(f"{path.name} has no CRS definition; refusing to guess one")
        epsg = source.crs.to_epsg()
        minx, miny, maxx, maxy = source.bounds
        notes = source.tags(ns="IMAGE_STRUCTURE")
        res_x, res_y = crs_module.ground_sample_distance(
            epsg, (minx, miny, maxx, maxy), source.width, source.height
        ) if epsg else (abs(source.transform.a), abs(source.transform.e))

        bbox_geom = shape(
            transform_geom(source.crs, "EPSG:4326", mapping(box(minx, miny, maxx, maxy)))
        )
        footprint = bbox_geom
        if compute_footprint:
            footprint = _valid_data_footprint(source) or bbox_geom

        bands = []
        for index in range(1, source.count + 1):
            band = source.tags(index)
            bands.append(
                {
                    "index": index,
                    "dtype": source.dtypes[index - 1],
                    "nodata": source.nodatavals[index - 1],
                    "description": source.descriptions[index - 1],
                    "tags": {key: band[key] for key in sorted(band)},
                }
            )

        metadata = RasterMetadata(
            path=str(path),
            driver=source.driver,
            crs=str(source.crs),
            crs_epsg=epsg,
            width=source.width,
            height=source.height,
            band_count=source.count,
            dtypes=list(source.dtypes),
            nodata=source.nodatavals[0],
            pixel_size_x=float(abs(source.transform.a)),
            pixel_size_y=float(abs(source.transform.e)),
            resolution_m_x=float(res_x),
            resolution_m_y=float(res_y),
            bounds=(minx, miny, maxx, maxy),
            bbox_geojson=mapping(geom.to_multipolygon(bbox_geom)),  # type: ignore[arg-type]
            footprint_geojson=mapping(geom.to_multipolygon(footprint)),  # type: ignore[arg-type]
            is_cog=_is_cog(path),
            has_overviews=bool(source.overviews(1)),
            block_shapes=[tuple(block) for block in source.block_shapes],
            compression=notes.get("COMPRESSION"),
            bands=bands,
        )
        return metadata


def _valid_data_footprint(source: rasterio.DatasetReader) -> Optional[BaseGeometry]:
    """Footprint from the outer envelope where data exists.

    Reading a decimated overview keeps this cheap for large rasters. A dataset
    without a no-data value returns its full extent, which is the honest
    answer: nothing in the file says where data stops.
    """
    if source.nodata is None and source.count > 1:
        return None
    try:
        factor = max(1, min(source.width, source.height) // 512)
        data = source.read(1, out_shape=(max(1, source.height // factor), max(1, source.width // factor)), masked=True)
    except Exception:  # pragma: no cover - unreadable overview fallback
        return None
    if not np.ma.is_masked(data):
        return None
    valid = ~np.ma.getmaskarray(data)
    if not valid.any():
        return None
    rows = np.where(valid.any(axis=1))[0]
    cols = np.where(valid.any(axis=0))[0]
    transform = source.transform * source.transform.scale(
        source.width / valid.shape[1], source.height / valid.shape[0]
    )
    minx, maxy = transform * (int(cols[0]), int(rows[0]))
    maxx, miny = transform * (int(cols[-1]) + 1, int(rows[-1]) + 1)
    envelope = box(minx, miny, maxx, maxy)
    return shape(transform_geom(source.crs, "EPSG:4326", mapping(envelope)))


def _pixel_polygons(
    transform: rasterio.Affine, row: int, col: int, count: int = 1
) -> BaseGeometry:
    """Exact pixel footprint(s) in the raster CRS."""
    x0, y0 = transform * (col, row)
    x1, y1 = transform * (col + count, row + count)
    return box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


DEFAULT_STATISTICS = ("mean", "median", "minimum", "maximum", "stddev", "sum")


def zonal_statistics(
    raster_path: Path,
    area: BaseGeometry,
    *,
    band: int = 1,
    statistics: Sequence[str] = DEFAULT_STATISTICS,
    area_weighted: bool = True,
    max_boundary_pixels: int = 200_000,
) -> Dict[str, Any]:
    """Statistics of one raster band inside a polygon.

    The polygon must be EPSG:4326. The method, source resolution and valid
    coverage are always returned with the numbers.
    """
    if area is None or area.is_empty:
        raise ValueError("zonal statistics require a non-empty polygon")
    if area.geom_type not in geom.ALLOWED_GEOMETRY_TYPES:
        raise ValueError(f"zonal statistics require a polygon, got {area.geom_type}")

    with rasterio.open(raster_path) as source:
        if source.crs is None:
            raise RasterError(f"{raster_path.name} has no CRS; cannot relate it to a polygon")
        area_native = shape(transform_geom("EPSG:4326", source.crs, mapping(area)))
        if area_native.is_empty:
            raise ValueError("polygon does not overlap the raster CRS area")

        window = geometry_window(source, [mapping(area_native)], pad_x=1, pad_y=1)
        data = source.read(band, window=window, masked=True)
        transform = source.window_transform(window)
        if source.nodatavals[band - 1] is not None:
            data = np.ma.masked_invalid(data)
        values = np.ma.asarray(data).astype("float64")

        # Interior pixels: centre inside the polygon.
        interior = geometry_mask(
            [mapping(area_native)],
            out_shape=(window.height, window.width),
            transform=transform,
            invert=True,
            all_touched=False,
        )
        weights = np.zeros(interior.shape, dtype="float64")
        weights[interior] = 1.0

        method = "pixel_centre"
        if area_weighted:
            touching = geometry_mask(
                [mapping(area_native)],
                out_shape=(window.height, window.width),
                transform=transform,
                invert=True,
                all_touched=True,
            )
            boundary = touching & ~interior
            boundary_count = int(boundary.sum())
            if boundary_count > max_boundary_pixels:
                raise ValueError(
                    f"{boundary_count} boundary pixels exceeds the {max_boundary_pixels} limit; "
                    "reduce the polygon, or run the aggregation in the background worker"
                )
            if boundary_count:
                rows, cols = np.where(boundary)
                for row, col in zip(rows, cols):
                    pixel = _pixel_polygons(transform, int(row), int(col))
                    overlap = pixel.intersection(area_native).area / pixel.area
                    weights[row, col] = min(max(overlap, 0.0), 1.0)
            method = "area_weighted_pixel_overlap"

        valid = (~np.ma.getmaskarray(values)) & np.isfinite(np.ma.filled(values, np.nan))
        valid &= weights > 0
        pixel_weights = weights[valid]
        pixel_values = np.asarray(values[valid], dtype="float64")

        nodata_count = int(((~valid) & (weights > 0)).sum())
        total_weight = float(weights[valid].sum() + weights[(~valid) & (weights > 0)].sum())
        coverage_pct = (float(pixel_weights.sum()) / total_weight * 100.0) if total_weight else 0.0
        pixel_area_km2 = _pixel_area_km2(transform, source.crs)
        covered_area_km2 = float(pixel_weights.sum()) * pixel_area_km2

        result: Dict[str, Any] = {
            "method": method,
            "band": band,
            "valid_pixel_count": int(pixel_weights.size),
            "nodata_pixel_count": nodata_count,
            "coverage_pct": round(coverage_pct, 2),
            "covered_area_km2": round(covered_area_km2, 4),
            "pixel_area_km2": round(pixel_area_km2, 8),
            "source_crs": str(source.crs),
            "source_resolution_m": _resolution_metres(source, transform),
            "no_data_value": source.nodatavals[band - 1],
            "values": {},
        }

        if pixel_values.size == 0:
            result["values"] = {name: None for name in statistics}
            result["warning"] = "no valid pixels inside the polygon"
            return result

        weight_sum = float(pixel_weights.sum())
        computed: Dict[str, Optional[float]] = {}
        for name in statistics:
            if name == "mean":
                computed[name] = float(np.average(pixel_values, weights=pixel_weights))
            elif name == "sum":
                computed[name] = float(pixel_values.sum())
            elif name == "weighted_sum":
                computed[name] = float(np.sum(pixel_values * pixel_weights))
            elif name == "median":
                # Unweighted: a weighted median of a raster would need a stated
                # convention and is not silently approximated here.
                computed[name] = float(np.median(pixel_values))
            elif name == "minimum":
                computed[name] = float(pixel_values.min())
            elif name == "maximum":
                computed[name] = float(pixel_values.max())
            elif name == "stddev":
                if pixel_values.size < 2:
                    computed[name] = None
                else:
                    mean = np.average(pixel_values, weights=pixel_weights)
                    variance = np.average((pixel_values - mean) ** 2, weights=pixel_weights)
                    computed[name] = float(math.sqrt(max(variance, 0.0)))
            elif name == "count":
                computed[name] = float(pixel_values.size)
            else:
                raise ValueError(f"unsupported statistic: {name}")
        result["values"] = computed
        result["weighted_pixel_sum"] = round(weight_sum, 6)
        if method == "pixel_centre":
            result["method_notes"] = (
                "Pixel-centre inclusion: a pixel contributes when its centre lies inside the polygon. "
                "Coverage is the share of intersecting pixel area with valid data."
            )
        else:
            result["method_notes"] = (
                "Area-weighted: pixels crossed by the polygon boundary contribute their exact overlap "
                "fraction; interior pixels contribute 1. Median is computed unweighted over valid pixels."
            )
        return result


def _resolution_metres(source: rasterio.DatasetReader, transform: rasterio.Affine) -> float:
    if source.crs and source.crs.to_epsg():
        width, height = crs_module.ground_sample_distance(
            source.crs.to_epsg(),
            (source.bounds.left, source.bounds.bottom, source.bounds.right, source.bounds.top),
            source.width,
            source.height,
        )
        return round(max(width, height), 3)
    return round(max(abs(transform.a), abs(transform.e)), 3)


def _pixel_area_km2(transform: rasterio.Affine, crs_value: Any) -> float:
    """Pixel area in square kilometres, computed in the metric CRS."""
    from pyproj import CRS, Transformer

    crs_obj = CRS.from_user_input(crs_value)
    if crs_obj.is_projected and crs_obj.axis_info[0].unit_name in ("metre", "meter"):
        return abs(transform.a * transform.e) / 1_000_000.0
    transformer = Transformer.from_crs(crs_obj, CRS.from_epsg(crs_module.METRIC_SRID), always_xy=True)
    x, y = transform * (0, 0)
    x1, y1 = transformer.transform(x, y)
    x2, y2 = transformer.transform(x + transform.a, y)
    _, y3 = transformer.transform(x, y + transform.e)
    return abs((x2 - x1) * (y3 - y1)) / 1_000_000.0
