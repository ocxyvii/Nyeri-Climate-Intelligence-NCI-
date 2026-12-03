"""Writes for the geospatial tables.

Every method is idempotent on the natural key of the row it writes, so a load
can be re-run without duplicating boundaries, layers or statistics. Geometry is
always sent as WKT with an explicit SRID: nothing is written without saying
which CRS it is in.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, Iterator, List, Optional

import psycopg
from psycopg.rows import dict_row
from shapely.wkt import dumps as wkt_dumps

from nci_ingest.types import Check

from . import crs
from .boundaries import BoundaryBundle
from .raster import RasterMetadata

GEOMETRY_SRID = crs.STORAGE_SRID


def _wkt(geometry: Any) -> str:
    if geometry is None:
        raise ValueError("refusing to write a null geometry")
    if geometry.is_empty:
        raise ValueError("refusing to write an empty geometry")
    return wkt_dumps(geometry, rounding_precision=-1)


@dataclass
class LoadedBoundaries:
    county_id: str
    boundary_version_ids: Dict[str, str]
    administrative_area_ids: Dict[str, str]
    repair_ids: List[int]


class GeoStore:
    def __init__(self, dsn: str) -> None:
        if not dsn:
            raise RuntimeError(
                "GeoStore requires NCI_DATABASE_URL. No geospatial write can be "
                "performed without a PostgreSQL/PostGIS connection."
            )
        self.dsn = dsn

    @contextmanager
    def connection(self) -> Iterator[psycopg.Connection]:
        from nci_db import connection as pooled_connection

        with pooled_connection(self.dsn) as connection:
            yield connection

    # -- boundaries ----------------------------------------------------------

    def ensure_boundary_version(
        self,
        *,
        slug: str,
        dataset_version_id: Optional[str],
        level: str,
        coverage_code: str,
        coverage_name: str,
        provider: str,
        licence: Optional[str],
        version_label: str,
        source_url: Optional[str],
        published_date: Optional[date],
        acquired_date: Optional[date],
        geometry_type: str,
        feature_count: int,
        validation_status: str,
        validation_report: Dict[str, Any],
        processing_history: List[Dict[str, Any]],
        is_current: bool,
        approved_by: Optional[str] = None,
        supersedes_slug: Optional[str] = None,
        country_code: str = "KE",
    ) -> str:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.boundary_versions
                  (slug, dataset_version_id, administrative_level, coverage_code,
                   coverage_name, country_code, provider, licence, version_label,
                   source_url, published_date, acquired_date, crs_srid,
                   geometry_type, feature_count, validation_status,
                   validation_report, processing_history, is_current,
                   approved_by, approved_at, supersedes_id)
                values (%s, %s, %s::public.administrative_level, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s::public.boundary_validation_status,
                        %s::jsonb, %s::jsonb, %s, %s,
                        case when %s::text is null then null else now() end,
                        (select id from public.boundary_versions where slug = %s))
                on conflict (slug) do update set
                  dataset_version_id = excluded.dataset_version_id,
                  provider = excluded.provider,
                  licence = excluded.licence,
                  version_label = excluded.version_label,
                  source_url = excluded.source_url,
                  published_date = excluded.published_date,
                  acquired_date = excluded.acquired_date,
                  geometry_type = excluded.geometry_type,
                  feature_count = excluded.feature_count,
                  validation_status = excluded.validation_status,
                  validation_report = excluded.validation_report,
                  processing_history = excluded.processing_history,
                  is_current = excluded.is_current,
                  approved_by = excluded.approved_by,
                  approved_at = excluded.approved_at
                returning id
                """,
                (
                    slug,
                    dataset_version_id,
                    level,
                    coverage_code,
                    coverage_name,
                    country_code,
                    provider,
                    licence,
                    version_label,
                    source_url,
                    published_date,
                    acquired_date,
                    GEOMETRY_SRID,
                    geometry_type,
                    feature_count,
                    validation_status,
                    _json(validation_report),
                    _json(processing_history),
                    is_current,
                    approved_by,
                    approved_by,
                    supersedes_slug,
                ),
            ).fetchone()
            return str(row["id"])

    def load_boundaries(
        self,
        bundle: BoundaryBundle,
        *,
        dataset_version_id: Optional[str],
        slug_prefix: str,
        provider: str,
        licence: Optional[str],
        version_label: str,
        source_url: Optional[str],
        published_date: Optional[date],
        acquired_date: Optional[date],
        approved_by: Optional[str] = None,
    ) -> LoadedBoundaries:
        """Write county, constituencies and wards in one transaction.

        Registry identities are resolved before any row is written, so a
        constraint failure cannot leave a half-loaded hierarchy.
        """
        reference = bundle.reference
        processing = [
            {
                "step": "validate",
                "tool": "nci_geo.boundaries",
                "checks": [check.name for check in bundle.checks],
            },
            {
                "step": "display_simplification",
                "tool": "shapely.simplify",
                "tolerance_m": bundle.report.get("display_tolerance_m"),
                "scope": "geom_display only; analysis geometry untouched",
            },
        ]
        if bundle.repairs:
            processing.append({"step": "geometry_repair", "count": len(bundle.repairs)})

        version_ids: Dict[str, str] = {}
        for level, areas in (
            ("county", [bundle.county]),
            ("constituency", bundle.constituencies),
            ("ward", bundle.wards),
        ):
            version_ids[level] = self.ensure_boundary_version(
                slug=f"{slug_prefix}-{level}",
                dataset_version_id=dataset_version_id,
                level=level,
                coverage_code=reference.code,
                coverage_name=reference.name,
                provider=provider,
                licence=licence,
                version_label=version_label,
                source_url=source_url,
                published_date=published_date,
                acquired_date=acquired_date,
                geometry_type=areas[0].geometry.geom_type if areas else "MultiPolygon",
                feature_count=len(areas),
                validation_status=bundle.status,
                validation_report=bundle.report,
                processing_history=processing,
                is_current=True,
                approved_by=approved_by,
            )

        with self.connection() as conn:
            county_row = conn.execute(
                """
                insert into public.counties
                  (code, name, country_code, geom, geom_display, external_id,
                   boundary_version_id, area_km2, area_crs_srid, is_current)
                values (%s, %s, 'KE',
                        st_multi(st_geomfromtext(%s, %s)),
                        st_multi(st_geomfromtext(%s, %s)),
                        %s, %s, %s, 32737, true)
                on conflict (code) do update set
                  name = excluded.name,
                  geom = excluded.geom,
                  geom_display = excluded.geom_display,
                  external_id = excluded.external_id,
                  boundary_version_id = excluded.boundary_version_id,
                  area_km2 = excluded.area_km2,
                  area_crs_srid = excluded.area_crs_srid,
                  is_current = true
                returning id
                """,
                (
                    reference.code,
                    reference.name,
                    _wkt(bundle.county.geometry),
                    GEOMETRY_SRID,
                    _wkt(bundle.county.display_geometry or bundle.county.geometry),
                    GEOMETRY_SRID,
                    bundle.county.external_id,
                    version_ids["county"],
                    bundle.county.area_km2,
                ),
            ).fetchone()
            county_id = str(county_row["id"])

            area_ids: Dict[str, str] = {}
            parent_ids: Dict[str, str] = {}
            for index, constituency in enumerate(bundle.constituencies):
                row = self._upsert_area(
                    conn,
                    county_id=county_id,
                    # A constituency's parent is the county, recorded by
                    # county_id. admin_areas.parent_id references admin_areas
                    # and a county is never an admin_area, so it stays null.
                    parent_id=None,
                    level="constituency",
                    name=constituency.name,
                    code=None,
                    external_id=constituency.external_id,
                    geometry=constituency.geometry,
                    display_geometry=constituency.display_geometry,
                    area_km2=constituency.area_km2,
                    overlap_share=constituency.parent_overlap_share
                    if constituency.parent_overlap_share is not None
                    else _share_inside(constituency.geometry, bundle.county.geometry),
                    source_name=constituency.source_properties.get("shapeName"),
                    boundary_version_id=version_ids["constituency"],
                )
                area_ids[f"constituency:{constituency.name}"] = row
                parent_ids[str(index)] = row

            for ward in bundle.wards:
                parent_id = (
                    parent_ids.get(str(ward.parent_index)) if ward.parent_index is not None else None
                )
                if parent_id is None:
                    raise ValueError(f"{ward.name}: no parent constituency resolved; refusing to load")
                row = self._upsert_area(
                    conn,
                    county_id=county_id,
                    parent_id=parent_id,
                    level="ward",
                    name=ward.name,
                    code=None,
                    external_id=ward.external_id,
                    geometry=ward.geometry,
                    display_geometry=ward.display_geometry,
                    area_km2=ward.area_km2,
                    overlap_share=ward.parent_overlap_share,
                    source_name=ward.source_properties.get("shapeName"),
                    boundary_version_id=version_ids["ward"],
                )
                area_ids[f"ward:{ward.name}"] = row

            repair_ids: List[int] = []
            for repair in bundle.repairs:
                repaired = next(
                    (area for area in [*bundle.constituencies, *bundle.wards] if area.name == repair["name"]),
                    None,
                )
                row = conn.execute(
                    """
                    insert into public.boundary_geometry_repairs
                      (boundary_version_id, external_id, area_name, original_sha256,
                       original_geometry_type, validation_errors, repair_method,
                       repaired_is_valid, repaired_geometry_type, area_delta_m2)
                    values (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s)
                    returning id
                    """,
                    (
                        version_ids["ward" if repaired and repaired.level == "ward" else "constituency"],
                        repair.get("external_id") or "unknown",
                        repair["name"],
                        repair.get("original_sha256"),
                        repair.get("original_geometry_type"),
                        _json(repair.get("validation_errors", [])),
                        repair["repair_method"],
                        repair["repaired_is_valid"],
                        repair.get("repaired_geometry_type"),
                        repair.get("area_delta_m2"),
                    ),
                ).fetchone()
                repair_ids.append(int(row["id"]))

        return LoadedBoundaries(
            county_id=county_id,
            boundary_version_ids=version_ids,
            administrative_area_ids=area_ids,
            repair_ids=repair_ids,
        )

    def _upsert_area(
        self,
        conn: psycopg.Connection,
        *,
        county_id: str,
        parent_id: Optional[str],
        level: str,
        name: str,
        code: Optional[str],
        external_id: Optional[str],
        geometry: Any,
        display_geometry: Any,
        area_km2: Optional[float],
        overlap_share: Optional[float],
        source_name: Optional[str],
        boundary_version_id: str,
    ) -> str:
        row = conn.execute(
            """
            insert into public.admin_areas
              (county_id, parent_id, level, code, name, external_id, geom,
               geom_display, area_km2, area_crs_srid, overlap_share, source_name,
               boundary_version_id, is_current)
            values (%s, %s, %s::public.administrative_level, %s, %s, %s,
                    st_multi(st_geomfromtext(%s, %s)),
                    st_multi(st_geomfromtext(%s, %s)),
                    %s, 32737, %s, %s, %s, true)
            on conflict (county_id, level, name) do update set
              parent_id = excluded.parent_id,
              code = coalesce(excluded.code, public.admin_areas.code),
              external_id = excluded.external_id,
              geom = excluded.geom,
              geom_display = excluded.geom_display,
              area_km2 = excluded.area_km2,
              area_crs_srid = excluded.area_crs_srid,
              overlap_share = excluded.overlap_share,
              source_name = excluded.source_name,
              boundary_version_id = excluded.boundary_version_id,
              is_current = true
            returning id
            """,
            (
                county_id,
                parent_id,
                level,
                code,
                name,
                external_id,
                _wkt(geometry),
                GEOMETRY_SRID,
                _wkt(display_geometry or geometry),
                GEOMETRY_SRID,
                area_km2,
                overlap_share,
                source_name,
                boundary_version_id,
            ),
        ).fetchone()
        return str(row["id"])

    def write_quality_reports(self, version_id: str, checks: List[Check]) -> None:
        from nci_ingest.registry import Registry

        Registry(self.dsn).replace_quality_reports(version_id, None, checks)

    # -- layers, rasters, statistics, map layers -----------------------------

    def upsert_layer(
        self,
        *,
        slug: str,
        name: str,
        kind: str,
        category: str,
        description: Optional[str] = None,
        dataset_version_id: Optional[str] = None,
        boundary_version_id: Optional[str] = None,
        provider: Optional[str] = None,
        licence: Optional[str] = None,
        attribution: Optional[str] = None,
        units: Optional[str] = None,
        temporal_coverage: Optional[str] = None,
        spatial_resolution_m: Optional[float] = None,
        crs_srid: Optional[int] = crs.STORAGE_SRID,
        is_published: bool = False,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.geographic_layers
                  (slug, name, description, kind, category, dataset_version_id,
                   boundary_version_id, provider, licence, attribution, units,
                   temporal_coverage, spatial_resolution_m, crs_srid,
                   is_published, metadata)
                values (%s, %s, %s, %s::public.geographic_layer_kind,
                        %s::public.geographic_layer_category, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s::jsonb)
                on conflict (slug) do update set
                  name = excluded.name,
                  description = excluded.description,
                  kind = excluded.kind,
                  category = excluded.category,
                  dataset_version_id = excluded.dataset_version_id,
                  boundary_version_id = excluded.boundary_version_id,
                  provider = excluded.provider,
                  licence = excluded.licence,
                  attribution = excluded.attribution,
                  units = excluded.units,
                  temporal_coverage = excluded.temporal_coverage,
                  spatial_resolution_m = excluded.spatial_resolution_m,
                  crs_srid = excluded.crs_srid,
                  is_published = excluded.is_published,
                  metadata = excluded.metadata
                returning id
                """,
                (
                    slug,
                    name,
                    description,
                    kind,
                    category,
                    dataset_version_id,
                    boundary_version_id,
                    provider,
                    licence,
                    attribution,
                    units,
                    temporal_coverage,
                    spatial_resolution_m,
                    crs_srid,
                    is_published,
                    _json(metadata or {}),
                ),
            ).fetchone()
            return str(row["id"])

    def upsert_raster_product(
        self,
        *,
        layer_id: str,
        metadata: RasterMetadata,
        storage_bucket: str,
        storage_path: str,
        file_format: str = "geotiff",
        dataset_asset_id: Optional[str] = None,
        temporal_start: Optional[date] = None,
        temporal_end: Optional[date] = None,
        processing_version: Optional[str] = None,
    ) -> str:
        if metadata.crs_epsg is None:
            raise ValueError("raster has no EPSG-coded CRS; register it explicitly first")
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.raster_products
                  (layer_id, dataset_asset_id, storage_bucket, storage_path,
                   file_format, crs_srid, pixel_size_x, pixel_size_y, width_px,
                   height_px, band_count, bands, nodata_value, bbox, footprint,
                   resolution_m, is_cog, has_overviews, temporal_start,
                   temporal_end, processing_version, metadata)
                values (%s, %s, %s, %s, %s::public.dataset_file_format, %s, %s, %s,
                        %s, %s, %s, %s::jsonb, %s,
                        st_geomfromgeojson(%s), st_multi(st_geomfromgeojson(%s)),
                        %s, %s, %s, %s, %s, %s, %s::jsonb)
                on conflict (storage_bucket, storage_path) do update set
                  layer_id = excluded.layer_id,
                  dataset_asset_id = excluded.dataset_asset_id,
                  file_format = excluded.file_format,
                  crs_srid = excluded.crs_srid,
                  pixel_size_x = excluded.pixel_size_x,
                  pixel_size_y = excluded.pixel_size_y,
                  width_px = excluded.width_px,
                  height_px = excluded.height_px,
                  band_count = excluded.band_count,
                  bands = excluded.bands,
                  nodata_value = excluded.nodata_value,
                  bbox = excluded.bbox,
                  footprint = excluded.footprint,
                  resolution_m = excluded.resolution_m,
                  is_cog = excluded.is_cog,
                  has_overviews = excluded.has_overviews,
                  temporal_start = excluded.temporal_start,
                  temporal_end = excluded.temporal_end,
                  processing_version = excluded.processing_version,
                  metadata = excluded.metadata
                returning id
                """,
                (
                    layer_id,
                    dataset_asset_id,
                    storage_bucket,
                    storage_path,
                    file_format,
                    metadata.crs_epsg,
                    metadata.pixel_size_x,
                    metadata.pixel_size_y,
                    metadata.width,
                    metadata.height,
                    metadata.band_count,
                    _json(metadata.bands),
                    metadata.nodata,
                    _json(metadata.bbox_geojson),
                    _json(metadata.footprint_geojson),
                    round(max(metadata.resolution_m_x, metadata.resolution_m_y), 3),
                    metadata.is_cog,
                    metadata.has_overviews,
                    temporal_start,
                    temporal_end,
                    processing_version,
                    _json(metadata.as_dict()),
                ),
            ).fetchone()
            return str(row["id"])

    def upsert_zonal_statistics(
        self,
        *,
        raster_product_id: str,
        admin_area_id: str,
        variable: str,
        unit: str,
        result: Dict[str, Any],
        period_start: Optional[date] = None,
        period_end: Optional[date] = None,
        dataset_version_id: Optional[str] = None,
        is_published: bool = False,
        tool_versions: Optional[Dict[str, Any]] = None,
    ) -> int:
        values = result.get("values", {})
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.zonal_statistics
                  (raster_product_id, admin_area_id, dataset_version_id, variable,
                   unit, method, period_start, period_end, mean, median, minimum,
                   maximum, stddev, total, valid_pixel_count, nodata_pixel_count,
                   coverage_pct, source_resolution_m, method_notes, tool_versions,
                   is_published)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s::jsonb, %s)
                on conflict (raster_product_id, admin_area_id, variable, method,
                             period_start, period_end) do update set
                  mean = excluded.mean,
                  median = excluded.median,
                  minimum = excluded.minimum,
                  maximum = excluded.maximum,
                  stddev = excluded.stddev,
                  total = excluded.total,
                  valid_pixel_count = excluded.valid_pixel_count,
                  nodata_pixel_count = excluded.nodata_pixel_count,
                  coverage_pct = excluded.coverage_pct,
                  source_resolution_m = excluded.source_resolution_m,
                  method_notes = excluded.method_notes,
                  tool_versions = excluded.tool_versions,
                  is_published = excluded.is_published,
                  computed_at = now()
                returning id
                """,
                (
                    raster_product_id,
                    admin_area_id,
                    dataset_version_id,
                    variable,
                    unit,
                    result["method"],
                    period_start,
                    period_end,
                    values.get("mean"),
                    values.get("median"),
                    values.get("minimum"),
                    values.get("maximum"),
                    values.get("stddev"),
                    values.get("sum", values.get("weighted_sum")),
                    result.get("valid_pixel_count"),
                    result.get("nodata_pixel_count"),
                    result.get("coverage_pct"),
                    result.get("source_resolution_m"),
                    result.get("method_notes"),
                    _json(tool_versions or {}),
                    is_published,
                ),
            ).fetchone()
            return int(row["id"])

    def upsert_map_layer(
        self,
        *,
        slug: str,
        title: str,
        geometry_source: str,
        attribution: str,
        description: Optional[str] = None,
        layer_id: Optional[str] = None,
        boundary_version_id: Optional[str] = None,
        value_source: Optional[str] = None,
        variable: Optional[str] = None,
        unit: Optional[str] = None,
        period_start: Optional[date] = None,
        period_end: Optional[date] = None,
        resolution_note: Optional[str] = None,
        legend: Optional[Dict[str, Any]] = None,
        ramp_type: str = "sequential",
        color_ramp: Optional[str] = None,
        opacity: float = 0.7,
        nodata_representation: Optional[str] = None,
        limitations: Optional[str] = None,
        is_published: bool = False,
        display_order: int = 100,
        published_by: Optional[str] = None,
    ) -> str:
        with self.connection() as conn:
            row = conn.execute(
                """
                insert into public.map_layers
                  (slug, title, description, layer_id, boundary_version_id,
                   geometry_source, value_source, variable, unit, period_start,
                   period_end, resolution_note, attribution, legend, ramp_type,
                   color_ramp, opacity, nodata_representation, limitations,
                   is_published, display_order, published_by, published_at)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s::jsonb, %s::public.map_ramp_type, %s, %s, %s, %s, %s, %s,
                        %s, case when %s then now() else null end)
                on conflict (slug) do update set
                  title = excluded.title,
                  description = excluded.description,
                  layer_id = excluded.layer_id,
                  boundary_version_id = excluded.boundary_version_id,
                  geometry_source = excluded.geometry_source,
                  value_source = excluded.value_source,
                  variable = excluded.variable,
                  unit = excluded.unit,
                  period_start = excluded.period_start,
                  period_end = excluded.period_end,
                  resolution_note = excluded.resolution_note,
                  attribution = excluded.attribution,
                  legend = excluded.legend,
                  ramp_type = excluded.ramp_type,
                  color_ramp = excluded.color_ramp,
                  opacity = excluded.opacity,
                  nodata_representation = excluded.nodata_representation,
                  limitations = excluded.limitations,
                  is_published = excluded.is_published,
                  display_order = excluded.display_order,
                  published_by = excluded.published_by,
                  published_at = excluded.published_at
                returning id
                """,
                (
                    slug,
                    title,
                    description,
                    layer_id,
                    boundary_version_id,
                    geometry_source,
                    value_source,
                    variable,
                    unit,
                    period_start,
                    period_end,
                    resolution_note,
                    attribution,
                    _json(legend or {}),
                    ramp_type,
                    color_ramp,
                    opacity,
                    nodata_representation,
                    limitations,
                    is_published,
                    display_order,
                    published_by,
                    is_published,
                ),
            ).fetchone()
            return str(row["id"])


def _json(payload: Any) -> str:
    import json

    return json.dumps(payload, default=str)


def _share_inside(child: Any, parent: Any) -> float:
    child_metric = crs.to_metric(child)
    parent_metric = crs.to_metric(parent)
    if child_metric.area <= 0:
        return 0.0
    return round(child_metric.intersection(parent_metric).area / child_metric.area * 100.0, 2)
