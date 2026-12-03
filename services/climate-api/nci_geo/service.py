"""Read-only geospatial queries.

These functions are the only SQL the API layer uses. Every parameter is bound;
no string is interpolated into a statement. Raster storage paths are never
returned, because the API has no business handing out bucket internals.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional, Sequence

import psycopg
from psycopg.rows import dict_row

MAX_PAGE_SIZE = 500
DEFAULT_PAGE_SIZE = 100


class NotFound(Exception):
    pass


class InvalidRequest(Exception):
    pass


def _clamp_limit(limit: Optional[int], default: int = DEFAULT_PAGE_SIZE) -> int:
    if limit is None:
        return default
    if limit < 1:
        raise InvalidRequest("limit must be at least 1")
    return min(limit, MAX_PAGE_SIZE)


def _clamp_offset(offset: Optional[int]) -> int:
    if offset is None:
        return 0
    if offset < 0:
        raise InvalidRequest("offset must not be negative")
    return offset


class GeoService:
    def __init__(self, dsn: str) -> None:
        if not dsn:
            raise RuntimeError("GeoService requires NCI_DATABASE_URL")
        self.dsn = dsn

    @contextmanager
    def connection(self) -> Iterator[psycopg.Connection]:
        from nci_db import connection as pooled_connection

        with pooled_connection(self.dsn) as conn:
            yield conn

    # -- administrative geography -------------------------------------------

    def counties(self) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            return [
                dict(row)
                for row in conn.execute(
                    """
                    select c.id, c.code, c.name, c.country_code, c.area_km2,
                           c.boundary_version_id, b.version_label as boundary_version
                    from public.counties c
                    left join public.boundary_versions b on b.id = c.boundary_version_id
                    where c.is_current
                    order by c.name
                    """
                ).fetchall()
            ]

    def county(self, code: str) -> Dict[str, Any]:
        with self.connection() as conn:
            row = conn.execute(
                """
                select c.id, c.code, c.name, c.country_code, c.area_km2,
                       c.boundary_version_id, b.version_label as boundary_version,
                       st_asgeojson(c.geom)::jsonb as geometry
                from public.counties c
                left join public.boundary_versions b on b.id = c.boundary_version_id
                where c.code = %s and c.is_current
                """,
                (code,),
            ).fetchone()
            if row is None:
                raise NotFound(f"county {code} not found")
            return dict(row)

    def areas(
        self,
        *,
        county_code: Optional[str] = None,
        level: Optional[str] = None,
        parent_id: Optional[str] = None,
        bbox: Optional[Sequence[float]] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        include_geometry: bool = False,
    ) -> Dict[str, Any]:
        page_limit = _clamp_limit(limit)
        page_offset = _clamp_offset(offset)

        area_conditions = ["a.is_current"]
        area_params: List[Any] = []
        county_conditions = ["c.is_current"]
        county_params: List[Any] = []

        if county_code:
            area_conditions.append("c.code = %s")
            area_params.append(county_code)
            county_conditions.append("c.code = %s")
            county_params.append(county_code)

        # `counties` is not an `admin_areas` row, so the county is added by a
        # union rather than a level filter on admin_areas. Asking for a deeper
        # level removes the county branch entirely.
        include_counties = level in (None, "county") and not parent_id
        if level == "county":
            area_conditions.append("false")
        elif level:
            area_conditions.append("a.level = %s::public.administrative_level")
            area_params.append(level)
        if parent_id:
            area_conditions.append("a.parent_id = %s")
            area_params.append(parent_id)

        if bbox:
            if len(bbox) != 4:
                raise InvalidRequest("bbox must be minx,miny,maxx,maxy")
            minx, miny, maxx, maxy = (float(value) for value in bbox)
            if not (-180 <= minx < maxx <= 180 and -90 <= miny < maxy <= 90):
                raise InvalidRequest("bbox is out of range or inverted")
            if (maxx - minx) > 10 or (maxy - miny) > 10:
                raise InvalidRequest("bbox is larger than the 10 degree query limit")
            envelope = "st_makeenvelope(%s, %s, %s, %s, 4326)"
            area_conditions.append(f"a.geom && {envelope}")
            area_params.extend([minx, miny, maxx, maxy])
            if include_counties:
                county_conditions.append(f"c.geom && {envelope}")
                county_params.extend([minx, miny, maxx, maxy])

        county_branch = ""
        if include_counties:
            county_branch = f"""
            union all
            select c.id, c.id, c.code, null::uuid, 'county', c.name,
                   c.name as official_name, c.name as display_name,
                   'verified' as verification_status,
                   'published' as geometry_status, null::text as geometry_note,
                   null::text as parent_display_name,
                   null::uuid as subcounty_id, null::text as subcounty_name,
                   c.code, c.external_id, c.area_km2, null::numeric,
                   c.boundary_version_id, c.geom
            from public.counties c
            where {' and '.join(county_conditions)}
            """
            area_params.extend(county_params)

        geometry_column = ", st_asgeojson(u.geom)::jsonb as geometry" if include_geometry else ""
        sql = f"""
            with units as (
              select a.id, a.county_id, c.code as county_code, a.parent_id,
                     a.level::text as level, a.name,
                     coalesce(a.official_name, a.name) as official_name,
                     coalesce(a.display_name, a.name) as display_name,
                     a.verification_status, a.geometry_status, a.geometry_note,
                     p.display_name as parent_display_name,
                     m.subcounty_id, sc.display_name as subcounty_name,
                     a.code, a.external_id,
                     a.area_km2, a.overlap_share, a.boundary_version_id, a.geom
              from public.admin_areas a
              join public.counties c on c.id = a.county_id
              left join public.admin_areas p on p.id = a.parent_id
              left join public.subcounty_ward_memberships m on m.ward_id = a.id
              left join public.admin_areas sc on sc.id = m.subcounty_id
              where {' and '.join(area_conditions)}
              {county_branch}
            )
            select u.id, u.county_id, u.county_code, u.parent_id, u.level, u.name,
                   u.official_name, u.display_name, u.verification_status,
                   u.geometry_status, u.geometry_note, u.parent_display_name,
                   u.subcounty_id, u.subcounty_name,
                   u.code, u.external_id, u.area_km2, u.overlap_share,
                   u.boundary_version_id, count(*) over() as total_count
                   {geometry_column}
            from units u
            order by u.level, u.display_name
            limit %s offset %s
        """
        with self.connection() as conn:
            rows = [dict(row) for row in conn.execute(sql, (*area_params, page_limit, page_offset)).fetchall()]
        total = int(rows[0].pop("total_count")) if rows else 0
        return {
            "items": rows,
            "total": total,
            "limit": page_limit,
            "offset": page_offset,
        }

    def area(self, area_id: str, *, include_geometry: bool = True) -> Dict[str, Any]:
        geometry_column = ", st_asgeojson(a.geom)::jsonb as geometry" if include_geometry else ""
        with self.connection() as conn:
            row = conn.execute(
                f"""
                select a.id, a.county_id, c.code as county_code, a.parent_id,
                       a.level::text as level, a.name,
                       coalesce(a.official_name, a.name) as official_name,
                       coalesce(a.display_name, a.name) as display_name,
                       a.verification_status, a.geometry_status, a.geometry_note,
                       p.display_name as parent_display_name,
                       m.subcounty_id, sc.display_name as subcounty_name,
                       a.code, a.external_id,
                       a.area_km2, a.overlap_share, a.boundary_version_id,
                       b.version_label as boundary_version
                       {geometry_column}
                from public.admin_areas a
                join public.counties c on c.id = a.county_id
                left join public.admin_areas p on p.id = a.parent_id
                left join public.subcounty_ward_memberships m on m.ward_id = a.id
                left join public.admin_areas sc on sc.id = m.subcounty_id
                left join public.boundary_versions b on b.id = a.boundary_version_id
                where a.id = %s and a.is_current
                """,
                (area_id,),
            ).fetchone()
            if row is None:
                # The county is not an admin_areas row; serve it from counties.
                row = conn.execute(
                    f"""
                    select c.id, c.id as county_id, c.code as county_code,
                           null::uuid as parent_id, 'county'::text as level,
                           c.name, c.name as official_name, c.name as display_name,
                           'verified' as verification_status,
                           'published' as geometry_status, null::text as geometry_note,
                           null::text as parent_display_name,
                           null::uuid as subcounty_id, null::text as subcounty_name,
                           c.code, c.external_id, c.area_km2,
                           null::numeric as overlap_share,
                           c.boundary_version_id,
                           b.version_label as boundary_version
                           {geometry_column.replace('a.geom', 'c.geom')}
                    from public.counties c
                    left join public.boundary_versions b on b.id = c.boundary_version_id
                    where c.id = %s and c.is_current
                    """,
                    (area_id,),
                ).fetchone()
            if row is None:
                raise NotFound(f"administrative area {area_id} not found")
            return dict(row)

    def children(self, area_id: str) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            return [
                dict(row)
                for row in conn.execute(
                    "select * from public.geo_admin_children(%s)", (area_id,)
                ).fetchall()
            ]

    def hierarchy(self, area_id: str) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = [
                dict(row)
                for row in conn.execute(
                    "select * from public.geo_admin_descendants(%s)", (area_id,)
                ).fetchall()
            ]
        if not rows:
            raise NotFound(f"administrative area {area_id} not found")
        return rows

    def subcounties(self, county_code: str = "019") -> List[Dict[str, Any]]:
        """Administrative sub-counties with their wards and constituency context.

        The membership join is what connects the administrative hierarchy to the
        electoral one without pretending they are the same hierarchy.
        """
        with self.connection() as conn:
            rows = conn.execute(
                """
                select s.id, coalesce(s.display_name, s.name) as display_name,
                       coalesce(s.official_name, s.name) as official_name,
                       s.geometry_status, s.geometry_note,
                       string_agg(distinct cp.display_name, ', ' order by cp.display_name)
                         as constituency_names,
                       json_agg(
                         json_build_object('id', w.id, 'name', w.display_name)
                         order by w.display_name
                       ) filter (where w.id is not null) as wards
                from public.admin_areas s
                join public.counties c on c.id = s.county_id
                left join public.subcounty_ward_memberships m on m.subcounty_id = s.id
                left join public.admin_areas w on w.id = m.ward_id
                left join public.admin_areas cp on cp.id = w.parent_id
                where s.level = 'sub_county' and c.code = %s and s.is_current
                group by s.id, s.display_name, s.name, s.official_name,
                         s.geometry_status, s.geometry_note
                order by display_name
                """,
                (county_code,),
            ).fetchall()
        return [dict(row) for row in rows]

    def search(
        self, query: str, *, county_code: str = "019", limit: int = 20
    ) -> Dict[str, Any]:
        """Search names and aliases, returning level and parent context.

        An alias never creates a second record: it only matches the area it is
        attached to. Results are ordered exact display name, exact official
        name, exact alias, then partial match.
        """
        text = query.strip()
        if len(text) < 2:
            return {"items": [], "total": 0, "query": text}

        pattern = f"%{text}%"
        page_limit = max(1, min(int(limit), 50))
        sql = """
            with candidates as (
              select a.id, a.level::text as level, a.name,
                     coalesce(a.display_name, a.name) as display_name,
                     coalesce(a.official_name, a.name) as official_name,
                     a.code, a.external_id, a.area_km2, a.geometry_status,
                     a.geometry_note,
                     p.display_name as parent_display_name,
                     (select string_agg(distinct cp.display_name, ', ' order by cp.display_name)
                        from public.subcounty_ward_memberships m2
                        join public.admin_areas w2 on w2.id = m2.ward_id
                        join public.admin_areas cp on cp.id = w2.parent_id
                       where m2.subcounty_id = a.id) as constituency_names,
                     m.subcounty_id, sc.display_name as subcounty_name,
                     case
                       when lower(coalesce(a.display_name, a.name)) = lower(%s) then 0
                       when lower(coalesce(a.official_name, a.name)) = lower(%s) then 1
                       when exists (
                         select 1 from public.geographic_aliases g
                          where g.admin_area_id = a.id and lower(g.alias) = lower(%s)
                       ) then 2
                       else 3
                     end as rank
              from public.admin_areas a
              join public.counties c on c.id = a.county_id
              left join public.admin_areas p on p.id = a.parent_id
              left join public.subcounty_ward_memberships m on m.ward_id = a.id
              left join public.admin_areas sc on sc.id = m.subcounty_id
              where c.code = %s and a.is_current
                and (
                  a.display_name ilike %s or a.official_name ilike %s or a.name ilike %s
                  or exists (
                    select 1 from public.geographic_aliases g
                     where g.admin_area_id = a.id and g.is_searchable and g.alias ilike %s
                  )
                )
            )
            select *, count(*) over() as total_count
            from candidates
            order by rank, level, display_name
            limit %s
        """
        with self.connection() as conn:
            rows = [
                dict(row)
                for row in conn.execute(
                    sql,
                    (text, text, text, county_code, pattern, pattern, pattern, pattern, page_limit),
                ).fetchall()
            ]
        total = int(rows[0].pop("total_count")) if rows else 0
        return {"items": rows, "total": total, "query": text}

    def area_at_point(
        self, lon: float, lat: float, level: Optional[str] = None
    ) -> Dict[str, Any]:
        with self.connection() as conn:
            row = conn.execute(
                "select * from public.geo_admin_area_at_point(%s, %s, %s::public.administrative_level)",
                (lon, lat, level),
            ).fetchone()
            if row is None:
                if level == "sub_county":
                    raise NotFound(
                        "no sub-county boundary is published; sub-county geometry is withheld "
                        "pending an authoritative boundary source"
                    )
                raise NotFound("point is outside the loaded administrative areas")
            result = dict(row)
            if result.get("admin_area_id"):
                detail = conn.execute(
                    """
                    select a.id, a.name, a.level::text as level, a.code, a.external_id,
                           c.code as county_code, a.parent_id, a.area_km2
                    from public.admin_areas a
                    join public.counties c on c.id = a.county_id
                    where a.id = %s
                    """,
                    (result["admin_area_id"],),
                ).fetchone()
                if detail:
                    result.update({k: v for k, v in dict(detail).items() if k not in {"name", "level"}})
                    result["name"] = detail["name"]
                    result["level"] = detail["level"]
            return result

    def intersecting(
        self, geojson_geometry: str, *, level: Optional[str] = None, minimum_share: float = 0
    ) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            return [
                dict(row)
                for row in conn.execute(
                    """
                    select * from public.geo_admin_areas_intersecting(
                      st_setsrid(st_geomfromgeojson(%s), 4326),
                      %s::public.administrative_level, %s)
                    """,
                    (geojson_geometry, level, minimum_share),
                ).fetchall()
            ]

    # -- layers, rasters, statistics ---------------------------------------

    def layers(self, *, category: Optional[str] = None) -> List[Dict[str, Any]]:
        conditions = ["is_published"]
        params: List[Any] = []
        if category:
            conditions.append("category = %s::public.geographic_layer_category")
            params.append(category)
        with self.connection() as conn:
            return [
                dict(row)
                for row in conn.execute(
                    f"""
                    select id, slug, name, description, kind::text as kind,
                           category::text as category, provider, licence, attribution,
                           units, temporal_coverage, spatial_resolution_m, crs_srid,
                           metadata
                    from public.geographic_layers
                    where {' and '.join(conditions)}
                    order by category, name
                    """,
                    params,
                ).fetchall()
            ]

    def layer(self, slug: str) -> Dict[str, Any]:
        with self.connection() as conn:
            row = conn.execute(
                """
                select id, slug, name, description, kind::text as kind,
                       category::text as category, provider, licence, attribution,
                       units, temporal_coverage, spatial_resolution_m, crs_srid,
                       metadata
                from public.geographic_layers
                where slug = %s and is_published
                """,
                (slug,),
            ).fetchone()
            if row is None:
                raise NotFound(f"layer {slug} not found")
            return dict(row)

    def raster_products(self, *, layer_slug: Optional[str] = None) -> List[Dict[str, Any]]:
        """Raster metadata without storage paths."""
        conditions = []
        params: List[Any] = []
        if layer_slug:
            conditions.append("l.slug = %s")
            params.append(layer_slug)
        where = f"where {' and '.join(conditions)}" if conditions else ""
        with self.connection() as conn:
            return [
                dict(row)
                for row in conn.execute(
                    f"""
                    select r.id, l.slug as layer_slug, r.file_format::text as file_format,
                           c.epsg_code as crs_epsg, r.pixel_size_x, r.pixel_size_y,
                           r.width_px, r.height_px, r.band_count, r.bands,
                           r.nodata_value, r.resolution_m, r.is_cog, r.has_overviews,
                           r.temporal_start, r.temporal_end, r.processing_version,
                           st_asgeojson(r.bbox)::jsonb as bbox,
                           st_asgeojson(r.footprint)::jsonb as footprint
                    from public.raster_products r
                    join public.geographic_layers l on l.id = r.layer_id
                    left join public.crs_definitions c on c.srid = r.crs_srid
                    {where}
                    order by l.name, r.created_at desc
                    """,
                    params,
                ).fetchall()
            ]

    def raster_product(self, product_id: str) -> Dict[str, Any]:
        items = self.raster_products()
        for item in items:
            if item["id"] == product_id:
                return item
        raise NotFound(f"raster product {product_id} not found")

    def zonal_statistics(
        self,
        *,
        admin_area_id: Optional[str] = None,
        variable: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        page_limit = _clamp_limit(limit)
        conditions = ["s.is_published"]
        params: List[Any] = []
        if admin_area_id:
            conditions.append("s.admin_area_id = %s")
            params.append(admin_area_id)
        if variable:
            conditions.append("s.variable = %s")
            params.append(variable)
        with self.connection() as conn:
            return [
                dict(row)
                for row in conn.execute(
                    f"""
                    select s.id, s.admin_area_id, a.name as admin_area_name,
                           a.level::text as admin_area_level, s.variable, s.unit,
                           s.method, s.period_start, s.period_end, s.mean, s.median,
                           s.minimum, s.maximum, s.stddev, s.total,
                           s.valid_pixel_count, s.nodata_pixel_count, s.coverage_pct,
                           s.source_resolution_m, s.method_notes, s.computed_at
                    from public.zonal_statistics s
                    join public.admin_areas a on a.id = s.admin_area_id
                    where {' and '.join(conditions)}
                    order by s.computed_at desc
                    limit %s
                    """,
                    (*params, page_limit),
                ).fetchall()
            ]

    def map_layers(self) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            return [
                dict(row)
                for row in conn.execute(
                    """
                    select slug, title, description, geometry_source, value_source,
                           variable, unit, period_start, period_end, resolution_note,
                           attribution, legend, ramp_type::text as ramp_type,
                           color_ramp, opacity, nodata_representation, limitations,
                           display_order
                    from public.map_layers
                    where is_published
                    order by display_order, title
                    """
                ).fetchall()
            ]
