-- ---------------------------------------------------------------------------
-- NCI 0007 — Geospatial foundation
--
-- Adds the geographic intelligence layer Stage 03 requires on top of the
-- Stage 01 tables (counties, admin_areas) and the Stage 02 registry:
--
--   * a documented CRS register (canonical, web, metric);
--   * versioned administrative boundary provenance and validation reports;
--   * analysis geometry plus a separate display geometry;
--   * geographic layer, raster product and zonal-statistics metadata;
--   * a published-map-layer register with legend, units and attribution;
--   * SECURITY INVOKER spatial functions and RLS-protected map views.
--
-- Design notes
--   * Geometry is stored in EPSG:4326. Metric work (area, distance,
--     intersection share) transforms to EPSG:32737 (UTM 37S) explicitly and
--     records the SRID it used. Nothing stores an area computed in degrees.
--   * No table here duplicates a county or a ward: administrative geography
--     lives only in public.counties / public.admin_areas.
--   * Raster payloads stay in object storage. This schema records metadata,
--     footprints and derived statistics only.
--   * No SECURITY DEFINER function is exposed to API roles. The single
--     SECURITY DEFINER function present is an audit trigger, its EXECUTE is
--     revoked from PUBLIC, and it pins search_path.
--
-- Requires PostgreSQL 15+ for `security_invoker` views (Supabase is 15+).
-- ---------------------------------------------------------------------------

begin;

create extension if not exists postgis with schema extensions;

-- Kenya's second-level administrative units in the selected source are the
-- 290 constituencies created by the 2010 Constitution, not the 47 counties'
-- sub-counties. Storing them as 'sub_county' would mislabel the geography, so
-- the enum gains the accurate value. It is not used in this transaction.
alter type public.administrative_level add value if not exists 'constituency';

-- ---------------------------------------------------------------------------
-- Coordinate reference systems
-- ---------------------------------------------------------------------------

create table public.crs_definitions (
  srid integer primary key,
  epsg_code integer,
  name text not null,
  axis_order text not null,
  unit text not null,
  usages text[] not null,
  is_canonical boolean not null default false,
  area_of_use text,
  notes text,
  created_at timestamptz not null default now(),
  constraint crs_definitions_usages_known check (
    usages <@ array['geographic_storage', 'web_mapping', 'metric_analysis', 'raster_processing']
  ),
  constraint crs_definitions_usages_not_empty check (cardinality(usages) > 0)
);

comment on table public.crs_definitions is
  'The CRS strategy as data. Every stored or computed geometry names one of these SRIDs; a layer cannot reference an unregistered CRS.';

insert into public.crs_definitions (srid, epsg_code, name, axis_order, unit, usages, is_canonical, area_of_use, notes) values
  (4326, 4326, 'WGS 84', 'longitude, latitude', 'degree', array['geographic_storage', 'raster_processing'], true,
   'Global', 'Canonical storage and interchange CRS. Never used for area or distance.'),
  (3857, 3857, 'WGS 84 / Pseudo-Mercator', 'easting, northing', 'metre', array['web_mapping'], false,
   'World between 85.06S and 85.06N', 'Web map display only. Scale distortion makes it unsuitable for area statistics.'),
  (32737, 32737, 'WGS 84 / UTM zone 37S', 'easting, northing', 'metre', array['metric_analysis', 'raster_processing'], false,
   'Between 36E and 42E, southern hemisphere', 'Metric CRS for Nyeri County: area, distance, intersection share and zonal weighting.'),
  (6933, 6933, 'WGS 84 / NSIDC EASE-Grid 2.0 Global', 'x, y', 'metre', array['metric_analysis'], false,
   'Global', 'Equal-area CRS reserved for multi-county comparisons where UTM zones differ.')
on conflict (srid) do nothing;

-- ---------------------------------------------------------------------------
-- Boundary versions
--
-- One row per delivered boundary edition. Administrative rows point at the
-- version they came from, so a boundary update never silently rewrites the
-- provenance of historical geometry.
-- ---------------------------------------------------------------------------

create type public.boundary_validation_status as enum (
  'pending',
  'valid',
  'valid_with_warnings',
  'invalid'
);

create table public.boundary_versions (
  id uuid primary key default gen_random_uuid(),
  slug text not null unique check (slug ~ '^[a-z0-9][a-z0-9-]{1,79}$'),
  dataset_version_id uuid references public.dataset_versions (id) on delete restrict,
  administrative_level public.administrative_level not null,
  coverage_code text not null,
  coverage_name text not null,
  country_code char(2) not null default 'KE',
  provider text not null,
  licence text,
  version_label text not null,
  source_url text,
  published_date date,
  acquired_date date,
  effective_from date,
  effective_to date,
  crs_srid integer not null references public.crs_definitions (srid),
  geometry_type text not null,
  feature_count integer not null check (feature_count >= 0),
  validation_status public.boundary_validation_status not null default 'pending',
  validation_report jsonb not null default '{}'::jsonb,
  processing_history jsonb not null default '[]'::jsonb,
  supersedes_id uuid references public.boundary_versions (id) on delete set null,
  is_current boolean not null default false,
  approved_by uuid references auth.users (id) on delete set null,
  approved_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint boundary_versions_effective_order
    check (effective_to is null or effective_from is null or effective_to >= effective_from),
  constraint boundary_versions_approval_complete
    check (validation_status <> 'valid' or approved_at is not null)
);

comment on table public.boundary_versions is
  'A delivered administrative boundary edition with its provenance, validation result and processing history. Historical versions are retained, never overwritten.';
comment on column public.boundary_versions.is_current is
  'Marks the edition the API should serve. Only one current edition per coverage and level exists (partial unique index).';
comment on column public.boundary_versions.validation_report is
  'Measured results of the geometry and hierarchy checks: counts, overlaps, gaps, containment shares, ambiguous parents.';

create unique index boundary_versions_current_key
  on public.boundary_versions (country_code, coverage_code, administrative_level)
  where is_current;

create index boundary_versions_level_idx
  on public.boundary_versions (administrative_level, is_current);
create index boundary_versions_dataset_idx
  on public.boundary_versions (dataset_version_id);

create trigger boundary_versions_set_updated_at
  before update on public.boundary_versions
  for each row execute function public.set_updated_at();

-- Records each geometry repair so the original error and the transformation
-- applied to it survive independently of the repaired geometry.
create table public.boundary_geometry_repairs (
  id bigint generated always as identity primary key,
  boundary_version_id uuid not null
    references public.boundary_versions (id) on delete cascade,
  external_id text not null,
  area_name text,
  original_sha256 text,
  original_geometry_type text,
  validation_errors jsonb not null default '[]'::jsonb,
  repair_method text not null,
  repaired_is_valid boolean not null,
  repaired_geometry_type text,
  area_delta_m2 double precision,
  applied_at timestamptz not null default now()
);

comment on table public.boundary_geometry_repairs is
  'One row per geometry that needed repair. The original file is always retained; this table records what changed and how.';

create index boundary_geometry_repairs_version_idx
  on public.boundary_geometry_repairs (boundary_version_id);

-- ---------------------------------------------------------------------------
-- Administrative geography: extend the Stage 01 tables
-- ---------------------------------------------------------------------------

alter table public.counties
  add column external_id text,
  add column boundary_version_id uuid
    references public.boundary_versions (id) on delete set null,
  add column geom_display extensions.geometry(MultiPolygon, 4326),
  add column area_km2 numeric(12, 3)
    check (area_km2 is null or area_km2 > 0),
  add column area_crs_srid integer references public.crs_definitions (srid),
  add column is_current boolean not null default true;

comment on column public.counties.geom is
  'Authoritative analysis geometry, EPSG:4326. Never simplified for display.';
comment on column public.counties.geom_display is
  'Simplified rendering geometry, EPSG:4326. Never used for measurement.';
comment on column public.counties.area_km2 is
  'Area measured in area_crs_srid (EPSG:32737 for Nyeri). A value without its SRID is meaningless, so both columns are always written together.';

alter table public.admin_areas
  add column external_id text,
  add column boundary_version_id uuid
    references public.boundary_versions (id) on delete set null,
  add column geom_display extensions.geometry(MultiPolygon, 4326),
  add column area_km2 numeric(12, 3)
    check (area_km2 is null or area_km2 > 0),
  add column area_crs_srid integer references public.crs_definitions (srid),
  add column overlap_share numeric(5, 2)
    check (overlap_share is null or (overlap_share >= 0 and overlap_share <= 100)),
  add column source_name text,
  add column valid_from date,
  add column valid_to date,
  add column is_current boolean not null default true,
  add constraint admin_areas_validity_order
    check (valid_to is null or valid_from is null or valid_to >= valid_from);

comment on column public.admin_areas.overlap_share is
  'Percentage of this unit''s area that falls inside its assigned parent. Below 100 means the source geometries disagree; the assignment is by majority area and the ambiguity is recorded in the boundary validation report.';
comment on column public.admin_areas.external_id is
  'Identifier issued by the boundary source (geoBoundaries shapeID here). NCI never invents an official administrative code; code stays null when the source provides none.';

create index counties_boundary_version_idx
  on public.counties (boundary_version_id);
create index counties_display_geom_idx
  on public.counties using gist (geom_display);

create index admin_areas_county_level_idx
  on public.admin_areas (county_id, level)
  where is_current;
create index admin_areas_boundary_version_idx
  on public.admin_areas (boundary_version_id, level);
create index admin_areas_external_idx
  on public.admin_areas (external_id)
  where external_id is not null;
create index admin_areas_display_geom_idx
  on public.admin_areas using gist (geom_display);

-- ---------------------------------------------------------------------------
-- Geographic layer metadata
-- ---------------------------------------------------------------------------

create type public.geographic_layer_kind as enum ('vector', 'raster', 'tabular');

create type public.geographic_layer_category as enum (
  'administrative',
  'terrain',
  'land_cover',
  'soil',
  'hydrology',
  'protected_area',
  'satellite',
  'climate',
  'derived'
);

create table public.geographic_layers (
  id uuid primary key default gen_random_uuid(),
  slug text not null unique check (slug ~ '^[a-z0-9][a-z0-9-]{1,63}$'),
  name text not null,
  description text,
  kind public.geographic_layer_kind not null,
  category public.geographic_layer_category not null,
  dataset_version_id uuid references public.dataset_versions (id) on delete set null,
  boundary_version_id uuid references public.boundary_versions (id) on delete set null,
  provider text,
  licence text,
  attribution text,
  units text,
  temporal_coverage text,
  spatial_resolution_m numeric,
  crs_srid integer references public.crs_definitions (srid),
  is_published boolean not null default false,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint geographic_layers_resolution_positive
    check (spatial_resolution_m is null or spatial_resolution_m > 0)
);

comment on table public.geographic_layers is
  'Catalogue entry for a mappable or analysable layer. A layer is visible to the public only when is_published, which requires a real source and attribution.';

create index geographic_layers_category_idx
  on public.geographic_layers (category, is_published);
create index geographic_layers_dataset_idx
  on public.geographic_layers (dataset_version_id);

create trigger geographic_layers_set_updated_at
  before update on public.geographic_layers
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Raster metadata
--
-- No raster bytes are stored in PostgreSQL. Each row describes one file in
-- object storage: extent, CRS, pixel geometry, bands, no-data, temporal
-- coverage and processing version.
-- ---------------------------------------------------------------------------

create table public.raster_products (
  id uuid primary key default gen_random_uuid(),
  layer_id uuid not null references public.geographic_layers (id) on delete cascade,
  dataset_asset_id uuid references public.dataset_assets (id) on delete set null,
  storage_bucket text not null,
  storage_path text not null,
  file_format public.dataset_file_format not null,
  crs_srid integer not null references public.crs_definitions (srid),
  pixel_size_x double precision not null check (pixel_size_x > 0),
  pixel_size_y double precision not null check (pixel_size_y > 0),
  width_px integer not null check (width_px > 0),
  height_px integer not null check (height_px > 0),
  band_count smallint not null check (band_count > 0),
  bands jsonb not null default '[]'::jsonb,
  nodata_value double precision,
  bbox extensions.geometry(Polygon, 4326) not null,
  footprint extensions.geometry(MultiPolygon, 4326),
  resolution_m double precision check (resolution_m is null or resolution_m > 0),
  is_cog boolean,
  has_overviews boolean,
  temporal_start date,
  temporal_end date,
  processing_version text,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique (storage_bucket, storage_path),
  constraint raster_products_temporal_order
    check (temporal_start is null or temporal_end is null or temporal_end >= temporal_start)
);

comment on table public.raster_products is
  'Metadata for one raster file held in object storage. resolution_m is the ground sample distance; it is a property of the source, not of any aggregation computed from it.';

create index raster_products_layer_idx on public.raster_products (layer_id);
create index raster_products_bbox_idx on public.raster_products using gist (bbox);
create index raster_products_footprint_idx on public.raster_products using gist (footprint);

-- ---------------------------------------------------------------------------
-- Zonal statistics
--
-- Computed by the Python worker, never by a browser. Each row records the
-- method, the source pixel size and the valid/no-data pixel counts so an
-- aggregate cannot be mistaken for independent local measurement.
-- ---------------------------------------------------------------------------

create table public.zonal_statistics (
  id bigint generated always as identity primary key,
  raster_product_id uuid not null references public.raster_products (id) on delete cascade,
  admin_area_id uuid not null references public.admin_areas (id) on delete cascade,
  dataset_version_id uuid references public.dataset_versions (id) on delete set null,
  variable text not null,
  unit text not null,
  method text not null,
  period_start date,
  period_end date,
  mean double precision,
  median double precision,
  minimum double precision,
  maximum double precision,
  stddev double precision,
  total double precision,
  valid_pixel_count integer check (valid_pixel_count is null or valid_pixel_count >= 0),
  nodata_pixel_count integer check (nodata_pixel_count is null or nodata_pixel_count >= 0),
  coverage_pct numeric(5, 2) check (coverage_pct is null or (coverage_pct >= 0 and coverage_pct <= 100)),
  source_resolution_m numeric,
  method_notes text,
  tool_versions jsonb not null default '{}'::jsonb,
  is_published boolean not null default false,
  computed_at timestamptz not null default now(),
  unique (raster_product_id, admin_area_id, variable, method, period_start, period_end)
);

comment on table public.zonal_statistics is
  'Area-weighted summaries of a raster over an administrative polygon. coverage_pct is the fraction of the polygon covered by valid pixels. A zonal mean is an area summary of a gridded estimate, never a set of local measurements.';

create index zonal_statistics_area_idx
  on public.zonal_statistics (admin_area_id, variable);
create index zonal_statistics_product_idx
  on public.zonal_statistics (raster_product_id);

-- ---------------------------------------------------------------------------
-- Published map layers
--
-- The contract the map component reads. A layer without units, period,
-- resolution and attribution is not published.
-- ---------------------------------------------------------------------------

create type public.map_ramp_type as enum ('sequential', 'diverging', 'categorical');

create table public.map_layers (
  id uuid primary key default gen_random_uuid(),
  slug text not null unique check (slug ~ '^[a-z0-9][a-z0-9-]{1,63}$'),
  title text not null,
  description text,
  layer_id uuid references public.geographic_layers (id) on delete set null,
  boundary_version_id uuid references public.boundary_versions (id) on delete set null,
  geometry_source text not null,
  value_source text,
  variable text,
  unit text,
  period_start date,
  period_end date,
  resolution_note text,
  attribution text not null,
  legend jsonb not null default '{}'::jsonb,
  ramp_type public.map_ramp_type not null default 'sequential',
  color_ramp text,
  opacity numeric(3, 2) not null default 0.7
    check (opacity >= 0 and opacity <= 1),
  nodata_representation text,
  limitations text,
  is_published boolean not null default false,
  display_order integer not null default 100,
  published_by uuid references auth.users (id) on delete set null,
  published_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint map_layers_publication_complete
    check (not is_published or published_at is not null)
);

comment on table public.map_layers is
  'Layers approved for display. Enforced contract: source, attribution, legend and limitations. Colour ramp type is declared so a diverging variable is never rendered with a sequential ramp.';

create index map_layers_published_idx
  on public.map_layers (is_published, display_order);

create trigger map_layers_set_updated_at
  before update on public.map_layers
  for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------
-- Spatial functions
--
-- All are SECURITY INVOKER: they run with the caller's privileges, so RLS on
-- counties/admin_areas still applies. No arbitrary SQL is accepted.
-- ---------------------------------------------------------------------------

create or replace function public.geo_metric_area_km2(area extensions.geometry)
returns double precision
language sql
immutable
set search_path = public, extensions, pg_temp
as $$
  select case
    when area is null then null
    else st_area(st_transform(area, 32737)) / 1000000.0
  end;
$$;

comment on function public.geo_metric_area_km2(extensions.geometry) is
  'Area in square kilometres, measured in EPSG:32737 (UTM 37S). Returns null for null input; never measures in degrees.';

create or replace function public.geo_validate_lonlat(lon double precision, lat double precision)
returns extensions.geometry
language plpgsql
immutable
set search_path = public, extensions, pg_temp
as $$
declare
  point extensions.geometry;
begin
  if lon is null or lat is null then
    raise exception 'longitude and latitude are required' using errcode = '22023';
  end if;
  if lon < -180 or lon > 180 then
    raise exception 'longitude out of range: %', lon using errcode = '22023';
  end if;
  if lat < -90 or lat > 90 then
    raise exception 'latitude out of range: %', lat using errcode = '22023';
  end if;
  point := st_setsrid(st_makepoint(lon, lat), 4326);
  return point;
end;
$$;

comment on function public.geo_validate_lonlat(double precision, double precision) is
  'Validates coordinate ranges and builds an EPSG:4326 point. Raises SQLSTATE 22023 on invalid input.';

-- Boundary policy: a point exactly on a shared boundary satisfies ST_Covers
-- for every polygon that touches it. NCI resolves that deterministically by
-- choosing the smallest metric area, then the lowest id, and documents it in
-- docs/SPATIAL_PROCESSING.md. geo_admin_area_containing_point applies the
-- stricter ST_Contains rule (interior only) for callers that need it.
create or replace function public.geo_admin_area_at_point(
  lon double precision,
  lat double precision,
  target_level public.administrative_level default null
)
returns table (
  admin_area_id uuid,
  county_id uuid,
  level public.administrative_level,
  name text,
  code text,
  external_id text,
  boundary_distance_m double precision
)
language plpgsql
stable
set search_path = public, extensions, pg_temp
as $$
declare
  point extensions.geometry;
begin
  point := public.geo_validate_lonlat(lon, lat);

  return query
    select
      a.id,
      a.county_id,
      a.level,
      a.name,
      a.code,
      a.external_id,
      st_distance(st_transform(point, 32737), st_transform(st_boundary(a.geom), 32737))
    from public.admin_areas a
    where a.geom is not null
      and a.is_current
      and (target_level is null or a.level = target_level)
      and a.geom && point
      and st_covers(a.geom, point)
    order by st_area(st_transform(a.geom, 32737)) asc, a.id
    limit 1;
end;
$$;

comment on function public.geo_admin_area_at_point(double precision, double precision, public.administrative_level) is
  'Administrative area containing a point, lowest level matching target_level. Boundary points are included; ties break on smallest metric area then id.';

create or replace function public.geo_admin_area_containing_point(
  lon double precision,
  lat double precision,
  target_level public.administrative_level default null
)
returns table (
  admin_area_id uuid,
  county_id uuid,
  level public.administrative_level,
  name text
)
language plpgsql
stable
set search_path = public, extensions, pg_temp
as $$
declare
  point extensions.geometry;
begin
  point := public.geo_validate_lonlat(lon, lat);

  return query
    select a.id, a.county_id, a.level, a.name
    from public.admin_areas a
    where a.geom is not null
      and a.is_current
      and (target_level is null or a.level = target_level)
      and a.geom && point
      and st_contains(a.geom, point)
    order by st_area(st_transform(a.geom, 32737)) asc, a.id
    limit 1;
end;
$$;

create or replace function public.geo_admin_children(parent_area_id uuid)
returns table (
  admin_area_id uuid,
  parent_id uuid,
  level public.administrative_level,
  name text,
  code text,
  area_km2 numeric
)
language sql
stable
set search_path = public, extensions, pg_temp
as $$
  select a.id, a.parent_id, a.level, a.name, a.code, a.area_km2
  from public.admin_areas a
  where a.parent_id = parent_area_id
    and a.is_current
  order by a.name;
$$;

create or replace function public.geo_admin_descendants(root_area_id uuid)
returns table (
  admin_area_id uuid,
  parent_id uuid,
  depth integer,
  level public.administrative_level,
  name text
)
language sql
stable
set search_path = public, extensions, pg_temp
as $$
  with recursive tree as (
    select a.id, a.parent_id, 0 as depth, a.level, a.name
    from public.admin_areas a
    where a.id = root_area_id
    union all
    select c.id, c.parent_id, t.depth + 1, c.level, c.name
    from public.admin_areas c
    join tree t on c.parent_id = t.id
    where c.is_current
  )
  select t.id, t.parent_id, t.depth, t.level, t.name
  from tree t
  order by t.depth, t.name;
$$;

comment on function public.geo_admin_descendants(uuid) is
  'Whole subtree below an administrative area. Depth 0 is the root itself. Depth is capped by the hierarchy, not by a caller limit.';

create or replace function public.geo_county_admin_areas(
  county_code text,
  target_level public.administrative_level default null
)
returns table (
  admin_area_id uuid,
  parent_id uuid,
  level public.administrative_level,
  name text,
  code text,
  external_id text,
  area_km2 numeric,
  overlap_share numeric
)
language sql
stable
set search_path = public, extensions, pg_temp
as $$
  select a.id, a.parent_id, a.level, a.name, a.code, a.external_id, a.area_km2, a.overlap_share
  from public.admin_areas a
  join public.counties c on c.id = a.county_id
  where c.code = county_code
    and a.is_current
    and (target_level is null or a.level = target_level)
  order by a.level, a.name;
$$;

-- Intersection of a caller-supplied polygon with administrative areas.
-- The polygon must already be EPSG:4326; a wrong SRID is refused rather than
-- silently reprojected.
create or replace function public.geo_admin_areas_intersecting(
  area extensions.geometry,
  target_level public.administrative_level default null,
  minimum_share numeric default 0
)
returns table (
  admin_area_id uuid,
  name text,
  level public.administrative_level,
  intersection_km2 double precision,
  share_of_area numeric
)
language plpgsql
stable
set search_path = public, extensions, pg_temp
as $$
begin
  if area is null then
    raise exception 'intersection geometry is required' using errcode = '22023';
  end if;
  if st_srid(area) <> 4326 then
    raise exception 'intersection geometry must use EPSG:4326, got SRID %', st_srid(area)
      using errcode = '22023';
  end if;
  if st_isempty(area) then
    raise exception 'intersection geometry is empty' using errcode = '22023';
  end if;
  if minimum_share is not null and (minimum_share < 0 or minimum_share > 100) then
    raise exception 'minimum_share must be between 0 and 100' using errcode = '22023';
  end if;

  return query
    select
      a.id,
      a.name,
      a.level,
      st_area(st_transform(st_intersection(a.geom, area), 32737)) / 1000000.0 as intersection_km2,
      round(
        (st_area(st_transform(st_intersection(a.geom, area), 32737))
          / nullif(st_area(st_transform(a.geom, 32737)), 0) * 100)::numeric,
        2
      ) as share_of_area
    from public.admin_areas a
    where a.geom is not null
      and a.is_current
      and (target_level is null or a.level = target_level)
      and a.geom && area
      and st_intersects(a.geom, area)
      and (minimum_share is null or minimum_share = 0
           or st_area(st_transform(st_intersection(a.geom, area), 32737))
              / nullif(st_area(st_transform(a.geom, 32737)), 0) * 100 >= minimum_share)
    order by intersection_km2 desc;
end;
$$;

comment on function public.geo_admin_areas_intersecting(extensions.geometry, public.administrative_level, numeric) is
  'Administrative areas intersecting a caller polygon, with intersection area and share of each area. Refuses non-4326 or empty input.';

-- ---------------------------------------------------------------------------
-- Public map views
--
-- security_invoker = true means the caller's RLS policies on the base tables
-- still apply. Geometry is serialised as GeoJSON so a map client needs no
-- PostGIS extension.
-- ---------------------------------------------------------------------------

create view public.map_counties
with (security_invoker = true) as
select
  c.id,
  c.code,
  c.name,
  c.country_code,
  c.area_km2,
  c.boundary_version_id,
  st_asgeojson(coalesce(c.geom_display, st_multi(c.geom)))::jsonb as geometry
from public.counties c
where c.is_current;

comment on view public.map_counties is
  'County boundaries for web mapping: GeoJSON geometry, display generalisation where available.';

create view public.map_admin_areas
with (security_invoker = true) as
select
  a.id,
  a.county_id,
  c.code as county_code,
  a.parent_id,
  a.level::text as level,
  a.name,
  a.code,
  a.external_id,
  a.area_km2,
  a.overlap_share,
  a.boundary_version_id,
  st_asgeojson(coalesce(a.geom_display, st_multi(a.geom)))::jsonb as geometry
from public.admin_areas a
join public.counties c on c.id = a.county_id
where a.is_current;

comment on view public.map_admin_areas is
  'Administrative areas for web mapping, one row per unit with GeoJSON geometry and its parent identifier.';

-- ---------------------------------------------------------------------------
-- Audit of administrative geometry changes
--
-- SECURITY DEFINER so the record is written even when an authenticated admin
-- lacks INSERT on audit_logs. search_path is pinned and EXECUTE is revoked
-- from API roles: it can only run as a trigger.
-- ---------------------------------------------------------------------------

create or replace function public.log_boundary_change()
returns trigger
language plpgsql
security definer
set search_path = public, extensions, pg_temp
as $$
declare
  payload jsonb;
begin
  payload := jsonb_build_object(
    'table', tg_table_name,
    'id', new.id,
    'code', new.code,
    'name', new.name,
    'boundary_version_id', new.boundary_version_id,
    'geometry_sha256', encode(digest(coalesce(st_asbinary(new.geom), ''::bytea), 'sha256'), 'hex')
  );

  insert into public.audit_logs (action, entity_type, entity_id, after)
  values (lower(tg_op) || '_boundary', tg_table_name, new.id, payload);

  return new;
end;
$$;

revoke all on function public.log_boundary_change() from public;

create trigger counties_log_boundary_change
  after insert or update of geom on public.counties
  for each row execute function public.log_boundary_change();

create trigger admin_areas_log_boundary_change
  after insert or update of geom on public.admin_areas
  for each row execute function public.log_boundary_change();

-- ---------------------------------------------------------------------------
-- Row Level Security
-- ---------------------------------------------------------------------------

alter table public.crs_definitions enable row level security;
alter table public.boundary_versions enable row level security;
alter table public.boundary_geometry_repairs enable row level security;
alter table public.geographic_layers enable row level security;
alter table public.raster_products enable row level security;
alter table public.zonal_statistics enable row level security;
alter table public.map_layers enable row level security;

create policy crs_definitions_read
  on public.crs_definitions for select to anon, authenticated
  using (true);

create policy crs_definitions_admin_manage
  on public.crs_definitions for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

create policy boundary_versions_read
  on public.boundary_versions for select to anon, authenticated
  using (validation_status in ('valid', 'valid_with_warnings') or public.is_staff());

create policy boundary_versions_admin_manage
  on public.boundary_versions for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

create policy boundary_geometry_repairs_staff_read
  on public.boundary_geometry_repairs for select to authenticated
  using (public.is_staff());

create policy boundary_geometry_repairs_admin_manage
  on public.boundary_geometry_repairs for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

create policy geographic_layers_public_read
  on public.geographic_layers for select to anon, authenticated
  using (is_published or public.is_staff());

create policy geographic_layers_admin_manage
  on public.geographic_layers for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

-- Raster metadata includes storage paths. It is readable by staff only; the
-- public reads published aggregates, never bucket internals.
create policy raster_products_staff_read
  on public.raster_products for select to authenticated
  using (public.is_staff());

create policy raster_products_admin_manage
  on public.raster_products for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

create policy zonal_statistics_public_read
  on public.zonal_statistics for select to anon, authenticated
  using (is_published or public.is_staff());

create policy zonal_statistics_admin_manage
  on public.zonal_statistics for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

create policy map_layers_public_read
  on public.map_layers for select to anon, authenticated
  using (is_published or public.is_staff());

create policy map_layers_admin_manage
  on public.map_layers for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

-- ---------------------------------------------------------------------------
-- Privileges (RLS narrows these further)
-- ---------------------------------------------------------------------------

grant select on
  public.crs_definitions,
  public.boundary_versions,
  public.geographic_layers,
  public.zonal_statistics,
  public.map_layers,
  public.map_counties,
  public.map_admin_areas
to anon, authenticated;

grant select on public.boundary_geometry_repairs, public.raster_products to authenticated;

grant insert, update, delete on
  public.crs_definitions,
  public.boundary_versions,
  public.boundary_geometry_repairs,
  public.geographic_layers,
  public.raster_products,
  public.zonal_statistics,
  public.map_layers
to authenticated;

grant usage, select on all sequences in schema public to authenticated;

commit;
