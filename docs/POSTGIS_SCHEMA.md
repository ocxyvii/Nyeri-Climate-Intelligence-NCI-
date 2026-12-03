# PostGIS schema

Migration: `supabase/migrations/20261127000700_geospatial_foundation.sql`
(Stage 03). It extends the Stage 01 tables rather than duplicating them.

Everything lives in `public`. No new schema was created: `counties` and
`admin_areas` already existed and are the single home of administrative
geography; a parallel `geo` schema would have split that ownership.

## 1. Extensions

```sql
create extension if not exists postgis with schema extensions;
```

Supabase installs PostGIS into `extensions` and includes that schema on the
default search path. On a self-hosted database, `postgis` must be installed and
the migration role must be able to create extensions. `scripts/apply-geo-migrations.sh`
checks `pg_available_extensions` before applying anything and exits if PostGIS
is absent.

PostGIS version: Supabase currently provides PostGIS 3.x. The schema uses only
long-stable functions (`ST_Covers`, `ST_Contains`, `ST_Intersects`,
`ST_Intersection`, `ST_Transform`, `ST_Area`, `ST_Distance`, `ST_MakeValid` is
not used in SQL — validation and repair run in Python).

## 2. Tables

### `crs_definitions`
| Column | Type | Notes |
| --- | --- | --- |
| `srid` | integer PK | EPSG code |
| `name`, `axis_order`, `unit` | text | Human-readable definition |
| `usages` | text[] | subset of `geographic_storage`, `web_mapping`, `metric_analysis`, `raster_processing` |
| `is_canonical` | boolean | exactly one canonical storage CRS is intended |
| `area_of_use`, `notes` | text | Justification text |

Seeded with 4326, 3857, 32737, 6933. Every geometry-bearing table references it.

### `boundary_versions`
One row per delivered boundary edition, per administrative level.

| Column | Purpose |
| --- | --- |
| `slug` | Stable identifier (`geoboundaries-ken-gbopen-2026-11-02-ward`) |
| `dataset_version_id` | FK to the Stage 02 registry version and its checksummed files |
| `administrative_level`, `coverage_code`, `coverage_name`, `country_code` | Scope |
| `provider`, `licence`, `version_label`, `source_url`, `published_date`, `acquired_date` | Provenance |
| `effective_from`, `effective_to` | Legal validity where known (NULL here: the source gives no effective date) |
| `crs_srid` | FK to `crs_definitions` |
| `geometry_type`, `feature_count` | Measured from the file |
| `validation_status` | `pending` / `valid` / `valid_with_warnings` / `invalid` |
| `validation_report` | Full JSON report: counts, overlaps, gaps, hierarchy, ambiguity |
| `processing_history` | Ordered list of transformations applied |
| `supersedes_id`, `is_current` | Version chain; only one current edition per coverage and level |
| `approved_by`, `approved_at` | Approval record |

Partial unique index `boundary_versions_current_key` prevents two current
editions for the same country, coverage and level — verified by the schema
script, which attempts the second insert and expects a unique violation.

### `boundary_geometry_repairs`
One row per repaired geometry: original validation errors, original SHA-256,
method, repaired validity and area delta. Empty for the current edition, because
nothing needed repair.

### `counties` (extended)
Added: `external_id`, `boundary_version_id`, `geom_display`,
`area_km2`, `area_crs_srid`, `is_current`.
Existing: `code` (three digits), `name`, `country_code`, `geom`.

### `admin_areas` (extended)
Added: `external_id`, `boundary_version_id`, `geom_display`, `area_km2`,
`area_crs_srid`, `overlap_share`, `source_name`, `valid_from`, `valid_to`,
`is_current`.
Existing constraints retained: `unique (county_id, level, name)`,
`level <> 'county'`, unique `(county_id, code)` where code is not null.
`overlap_share` is the measured share of the unit inside its assigned parent.

### `geographic_layers`
Catalogue of mappable layers: slug, name, kind (`vector`/`raster`/`tabular`),
category (`administrative`, `terrain`, `land_cover`, `soil`, `hydrology`,
`protected_area`, `satellite`, `climate`, `derived`), dataset version, boundary
version, provider, licence, attribution, units, temporal coverage, resolution,
CRS, `is_published`, free-form `metadata`.

### `raster_products`
Metadata for one raster file in object storage — never the bytes.

| Group | Columns |
| --- | --- |
| Identity | `id`, `layer_id`, `dataset_asset_id`, `storage_bucket`, `storage_path` |
| Grid | `crs_srid`, `pixel_size_x`, `pixel_size_y`, `width_px`, `height_px`, `band_count`, `bands` |
| Extent | `bbox` (4326), `footprint` (4326, MultiPolygon) |
| Data | `nodata_value`, `resolution_m`, `is_cog`, `has_overviews` |
| Time and provenance | `temporal_start`, `temporal_end`, `processing_version`, `metadata` |

`resolution_m` is the source ground sample distance. It is not the resolution of
any statistic derived from the raster.

### `zonal_statistics`
One row per raster × administrative area × variable × method × period.

`mean`, `median`, `minimum`, `maximum`, `stddev`, `total`,
`valid_pixel_count`, `nodata_pixel_count`, `coverage_pct`,
`source_resolution_m`, `method`, `method_notes`, `tool_versions`,
`is_published`.

The unique key is `(raster_product_id, admin_area_id, variable, method,
period_start, period_end)`, so a recomputation replaces rather than duplicates.

### `map_layers`
The display contract: slug, title, description, layer and boundary references,
`geometry_source`, `value_source`, variable, unit, period, `resolution_note`,
`attribution` (NOT NULL), `legend` (jsonb), `ramp_type`
(`sequential`/`diverging`/`categorical`), `color_ramp`, `opacity`,
`nodata_representation`, `limitations`, `is_published`, `display_order`,
`published_by/at`.

A row may only be published with `published_at` set (check constraint).

## 3. Views

Both use `security_invoker = true`, so the caller's RLS on the base tables still
applies. Geometry is serialised with `ST_AsGeoJSON` so a browser needs no
PostGIS-aware client.

| View | Rows | Purpose |
| --- | --- | --- |
| `map_counties` | current counties | `id, code, name, country_code, area_km2, boundary_version_id, geometry` |
| `map_admin_areas` | current admin areas | adds `county_code`, `parent_id`, `level` (text), `overlap_share`, `external_id` |

`geometry` prefers `geom_display` and falls back to `ST_Multi(geom)`.

## 4. Functions

All are `SECURITY INVOKER`, `STABLE`, and pin `search_path = public, extensions, pg_temp`.

| Function | Contract |
| --- | --- |
| `geo_metric_area_km2(geometry)` | `IMMUTABLE`; area in km² from EPSG:32737; NULL for NULL |
| `geo_validate_lonlat(lon, lat)` | range validation → 4326 point; SQLSTATE 22023 on bad input |
| `geo_admin_area_at_point(lon, lat, level)` | area containing the point, with distance to its boundary in metres; `ST_Covers` (boundary points included); tie-break smallest metric area then id |
| `geo_admin_area_containing_point(lon, lat, level)` | same with `ST_Contains` (interior only) |
| `geo_admin_children(uuid)` | immediate children, current only |
| `geo_admin_descendants(uuid)` | recursive subtree with depth; depth 0 is the root |
| `geo_county_admin_areas(county_code, level)` | all current areas of a county, ordered by level and name |
| `geo_admin_areas_intersecting(geometry, level, minimum_share)` | intersection area (km²) and share per area; refuses non-4326 or empty input |
| `log_boundary_change()` | trigger only; see §6 |

## 5. Indexes

| Index | Type | Query it serves |
| --- | --- | --- |
| `admin_areas_geom_idx` (existing) | GiST on `geom` | point-in-polygon, intersection, bbox |
| `admin_areas_display_geom_idx` | GiST on `geom_display` | map extent queries |
| `admin_areas_county_level_idx` | btree `(county_id, level) WHERE is_current` | "all wards in a county" |
| `admin_areas_parent_idx` (existing) | btree `parent_id` | children |
| `admin_areas_boundary_version_idx` | btree `(boundary_version_id, level)` | edition comparison |
| `admin_areas_external_idx` | btree `external_id WHERE NOT NULL` | source reconciliation |
| `counties_geom_idx`, `counties_display_geom_idx` | GiST | county lookup and map |
| `boundary_versions_current_key` | unique partial | one current edition |
| `boundary_versions_level_idx` | btree `(administrative_level, is_current)` | current edition per level |
| `raster_products_bbox_idx`, `raster_products_footprint_idx` | GiST | "rasters covering this area" |
| `zonal_statistics_area_idx` | btree `(admin_area_id, variable)` | ward statistics |
| `zonal_statistics_product_idx` | btree `raster_product_id` | recomputation and lineage |

Every spatial predicate in the functions is written as `geom && <arg> AND
ST_<predicate>(geom, <arg>)`, so the GiST index can be used rather than a
sequential scan.

## 6. Security

- RLS is enabled on all seven new tables (verified by script).
- Public (`anon`, `authenticated`) read: `crs_definitions`,
  `boundary_versions` (valid or valid_with_warnings only), published
  `geographic_layers`, published `zonal_statistics`, published `map_layers`,
  both map views.
- Staff-only read: `raster_products` (it contains storage paths),
  `boundary_geometry_repairs`.
- All writes require `public.is_admin()`; the API roles hold no INSERT/UPDATE
  privilege that RLS would allow for a non-admin.
- `raster_products` SELECT is **not** granted to `anon`, and the static schema
  test asserts that this stays true.
- `log_boundary_change()` is the only `SECURITY DEFINER` function in the
  migration. It exists because an authenticated administrator has no INSERT
  privilege on `audit_logs`; it pins `search_path`, and `EXECUTE` is revoked
  from `PUBLIC` so it can only run as a trigger. The static test fails if a
  second `SECURITY DEFINER` declaration appears.
- No function accepts SQL text. No dynamic SQL is built from a parameter.

## 7. Verification performed

Two runs exist, and only the second proves the spatial DDL.

**Stub run** — `scripts/verify-geo-schema.sh`, throwaway PostgreSQL 16 with
geometry substituted by `text`:

```
tables=31           (24 Stage 01/02 + 7 Stage 03)
enums=26
policies=63
geo_functions=8
geo_views=2
rls_enabled_geo=7
crs_rows=4
current_boundary_unique_index=1
```

**Real run** — `scripts/local-pgis-cluster.sh`, project-local PostgreSQL 16.10
with PostGIS 3.5.0, `scripts/apply-geo-migrations.sh` over all eight
migrations, then `nci-geo load` on the validated Nyeri edition:

```
postgis=3.5 USE_GEOS=1 USE_PROJ=1 USE_STATS=1
tables=31  geo_tables=7  spatial_indexes=9  policies=63
admin_areas=36  map_admin_areas=37 (1 county, 6 constituencies, 30 wards)
invalid_geoms=0  ward overlaps=0  audit_rows=37
county area stored 3335.590 km2, measured 3335.59 km2 in EPSG:32737
```

That run also found two defects the stub could not, both fixed in migration
0008: constituencies were written with the county id in `parent_id` (the
foreign key rejects it, because a county is never an `admin_areas` row), and
`map_admin_areas` contained no county row, so a `level = 'county'` request
returned nothing. The rule is now explicit and constrained:
`constituency` and `sub_county` carry a null `parent_id` and are linked by
`county_id`; deeper levels must name a parent area.

plus three behavioural assertions: a second current boundary version is
rejected, `level = 'county'` in `admin_areas` is rejected, and a raster with an
unregistered CRS is rejected.

**Limitation, stated plainly:** that run substitutes `text` for geometry, so it
proves DDL, constraints, indexes, policies and view definitions — not spatial
predicates or GiST behaviour. The spatial behaviour is exercised against real
geometry in the Python test suite, and must additionally be exercised on a
PostGIS database with:

```bash
set -a; . ./.env.local; set +a
scripts/apply-geo-migrations.sh --check   # inspect target
scripts/apply-geo-migrations.sh           # apply
```

That command has not been run, because `NCI_DATABASE_URL` is empty and the
hosted project has no schema yet.
