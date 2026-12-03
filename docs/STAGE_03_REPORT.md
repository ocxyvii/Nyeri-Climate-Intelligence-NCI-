# Stage 03 — Geospatial foundation and geographic intelligence engine

Technical report. Date: 2026-11-27. Project: Nyeri Climate Intelligence,
OmniTrust Africa.

Read this with the four implementation documents: `GEOSPATIAL_ARCHITECTURE.md`,
`ADMINISTRATIVE_BOUNDARIES.md`, `POSTGIS_SCHEMA.md`, `SPATIAL_PROCESSING.md`.

## 1. Existing implementation assessment

Before Stage 03 the repository contained a Next.js 15 app, six Supabase
migrations, an RLS model with four roles and 49 policies, a Python ingestion
service (`nci_ingest`) with 16 registered sources, and seven acquired datasets
(27 files, 127,361,581 bytes, all checksummed). `counties` and `admin_areas`
existed with `MultiPolygon` columns but were empty; `counties.boundary_version_id`
pointed at a table that did not exist yet. The map was a basemap with no NCI
layer.

Nothing was replaced. `counties` and `admin_areas` were extended in place, the
Stage 02 registry (`dataset_versions`, `dataset_assets`) was reused as the
provenance anchor, and the ingestion package's `Registry` and `Check` types are
reused by the geospatial store.

The Supabase project configured in `.env.local`
(`xuegpdkxkgnotkkoszma.supabase.co`) was probed over REST: it answers, but
`public.counties` is missing (`PGRST205`) and the storage bucket list is empty.
**No NCI migration has ever been applied to it.** `.env.local` also lacks
`NCI_DATABASE_URL`, so no DDL can be executed from this environment.

## 2. Geographic data sources investigated

| Source | Verdict |
| --- | --- |
| geoBoundaries gbOpen KEN ADM1/2/3 | **Selected.** Public, versioned, licensed, 1/6/30 features for Nyeri |
| Kenya National Bureau of Statistics publications | No machine-readable geometry located; not used |
| IEBC constituency/ward boundaries | Legal reference for codes and constituency identity; no open geometry obtained |
| RCMRD GeoPortal | Upstream of geoBoundaries ADM1; not separately downloaded |
| OpenStreetMap administrative relations | Not authoritative for legal boundaries; not used |
| GADM | Licence forbids commercial redistribution; not used |
| HDX / OCHA COD-AB Kenya | Not obtained in this stage; a candidate for cross-checking |

The selection is documented with its limitations rather than presented as
survey-accurate: geoBoundaries is a harmonised open dataset, not a cadastral
survey.

## 3. Actual geographic files acquired

Acquired in Stage 02 and used unchanged:

| Layer | File | Bytes | SHA-256 (first 16) |
| --- | --- | ---: | --- |
| ADM1 | `geoBoundaries-KEN-ADM1.geojson` | 7,955,858 | `5daff5ae86c21c1b` |
| ADM2 | `geoBoundaries-KEN-ADM2.geojson` | 10,888,579 | `5aad558bf35bbd54` |
| ADM3 | `geoBoundaries-KEN-ADM3.geojson` | 5,628,049 | `904690cd7680e0ae` |

Nyeri subsets used for processing:
`data/objects/nci-datasets/datasets/geoboundaries-ken/gbopen-2026-11-02/derived/nyeri-adm{1,2,3}.geojson`.

New Stage 03 artefacts:

| File | Content |
| --- | --- |
| `docs/reports/boundary-validation-019.json` | Full validation report, 8 checks, measured values |
| `supabase/migrations/20261127000700_geospatial_foundation.sql` | Schema, functions, views, RLS |
| `services/climate-api/nci_geo/*` | Processing, store, service, API, CLI |
| `app/api/geo/areas/route.ts`, `app/api/geo/layers/route.ts` | Map data routes |
| `components/map/admin-boundary-map.tsx` | Reusable map component |

No DEM, soil or satellite file was modified or re-acquired.

## 4. Boundary source provenance

| Field | Value |
| --- | --- |
| Provider | geoBoundaries, William & Mary geoLab |
| Dataset | gbOpen KEN ADM1/ADM2/ADM3 |
| Edition | snapshot 2026-11-02 |
| Licence | ADM1 public domain; ADM2 CC BY 3.0 IGO; ADM3 CC BY 4.0 |
| Attribution | geoBoundaries (William & Mary geoLab); Kenya ADM1 source RCMRD GeoPortal |
| Original CRS | EPSG:4326 |
| Geometry | `Polygon` per feature, stored as `MultiPolygon` |
| Acquired | 2026-11-27 |
| Registry anchor | `datasets.slug = geoboundaries-ken`, `dataset_versions.version_label = gbopen-2026-11-02` |
| Processing | extracted Nyeri subset (Stage 02); validated, generalised for display, hierarchy assigned (Stage 03) |

## 5. Verified administrative hierarchy

```
Nyeri County (code 019, ISO KE-36, 3,335.59 km²)
├── Kieni        8 wards
├── Mathira      6 wards
├── Mukurweni    4 wards
├── Nyeri Town   5 wards
├── Othaya       4 wards
└── Tetu         3 wards
                 30 wards total
```

Every ward has exactly one parent; every parent has wards. Assignment is by
measured majority area because the source carries no parent identifier.

| Verified | Result |
| --- | --- |
| County boundary | 1 feature, valid, 3,335.59 km² (published 3,325; +0.32%) |
| Second level | 6 features = the six constituencies, **not** the eight sub-counties |
| Third level | 30 features = the 30 wards |
| Ward↔constituency | 30/30 assigned; 7 below 95% agreement |
| Duplicate identifiers | none |
| Overlaps | none |
| Unparented units | none |

Not verified, because the source does not contain it: the eight sub-counties,
and official ward/constituency codes. Both are documented as gaps, not filled.

## 6. Geometry validation results

Status: `valid_with_warnings`.

| Check | Result |
| --- | --- |
| Geometry types polygonal | pass |
| Duplicate geometry / duplicate source id | pass (0 / 0) |
| Repairs required | pass (0) |
| Units inside county outline | pass — 8 units exceed by ≤ 14.0 m² (generalisation residual) |
| Overlaps between units | pass — 0 pairs |
| County coverage by wards | warning — 98.89%, 37.16 km² uncovered |
| Ward→constituency hierarchy | warning — 7 ambiguous assignments |
| Parents without wards | pass |

Largest ambiguity: Mahiga (59.79% Othaya / 35.41% Tetu) and Ruguru (71.22%
Mathira / 28.72% Kieni).

## 7. Coordinate reference system decisions

| Role | EPSG | Justification |
| --- | --- | --- |
| Storage | 4326 | GeoJSON/RFC 7946, provider-native, interchange |
| Web | 3857 | MapLibre display only |
| Metric | 32737 | Nyeri is at 36.60–37.31°E, inside UTM zone 37S; southern-hemisphere code verified |
| Equal-area | 6933 | Reserved for multi-county comparison |

Enforced in `crs_definitions` (FK from every geometry table),
`nci_geo/crs.py`, SQL `geo_validate_lonlat`/`geo_metric_area_km2`, and the
raster inspector. No area is computed in degrees.

## 8. Supabase and PostGIS configuration

- Required extension: `postgis`, installed into the `extensions` schema (Supabase
  default). `pgcrypto` is already used by Stage 01.
- Migration role must own, or be able to create, objects in `public`; storage
  policies tolerate `insufficient_privilege` and report a notice.
- Views require PostgreSQL 15+ (`security_invoker`).
- **State:** the hosted project has no schema (probed: `public.counties` absent).
  `NCI_DATABASE_URL` is empty, so `scripts/apply-geo-migrations.sh` could not be
  run. No claim is made that the production database has been updated.

## 9. Database schema and migrations

New migration: `supabase/migrations/20261127000700_geospatial_foundation.sql`
(seven migrations total).

New tables (7): `crs_definitions`, `boundary_versions`,
`boundary_geometry_repairs`, `geographic_layers`, `raster_products`,
`zonal_statistics`, `map_layers`.

Extended tables (2): `counties` (+6 columns), `admin_areas` (+10 columns,
+1 constraint).

New enum values: `administrative_level.constituency`; new enums:
`boundary_validation_status`, `geographic_layer_kind`,
`geographic_layer_category`, `map_ramp_type`.

New views (2): `map_counties`, `map_admin_areas`, both `security_invoker`.

Full column and constraint detail: `docs/POSTGIS_SCHEMA.md`.

## 10. Spatial indexes

| Index | Type |
| --- | --- |
| `admin_areas_geom_idx`, `admin_areas_display_geom_idx`, `counties_geom_idx`, `counties_display_geom_idx` | GiST |
| `raster_products_bbox_idx`, `raster_products_footprint_idx` | GiST |
| `admin_areas_county_level_idx` (partial `is_current`), `admin_areas_boundary_version_idx`, `admin_areas_parent_idx`, `admin_areas_external_idx`, `admin_areas_code_key` | btree / unique |
| `boundary_versions_current_key` | unique partial |
| `zonal_statistics_area_idx`, `zonal_statistics_product_idx`, unique key on raster×area×variable×method×period | btree / unique |

The schema script confirms `boundary_versions_current_key` exists and rejects a
second current edition.

## 11. Spatial functions implemented

`geo_metric_area_km2`, `geo_validate_lonlat`, `geo_admin_area_at_point`,
`geo_admin_area_containing_point`, `geo_admin_children`,
`geo_admin_descendants`, `geo_county_admin_areas`,
`geo_admin_areas_intersecting`, plus the trigger-only `log_boundary_change`.

All spatial functions are `SECURITY INVOKER`, `STABLE`, with pinned
`search_path`. Boundary policy for points on edges: `ST_Covers`, tie-break on
smallest metric area then id, documented in the function comment.

## 12. Raster–vector processing capabilities

Implemented and tested:

- metadata inspection (CRS, grid, bands, no-data, geodesic resolution, COG
  detection, footprint from valid-data envelope);
- area-weighted zonal statistics with exact boundary-pixel overlap, valid and
  no-data pixel counts, coverage percentage, source resolution and method notes;
- refusal of CRS-less rasters, non-polygons, non-overlapping polygons and
  excessive boundary pixels;
- registration of a raster product and its statistics in the database
  (idempotent; not executed, no database).

Tested on the real DEM: 2,545 × 2,354, EPSG:4326, 30.0 m, no no-data value,
deflate/tiled but not a COG (no overviews). A small Nyeri box returned a
plausible elevation mean with >90% coverage and 30 m source resolution.

## 13. API services implemented

FastAPI, `/geo` prefix: `crs`, `counties`, `counties/{code}`, `areas`,
`areas/{id}`, `areas/{id}/children`, `areas/{id}/hierarchy`, `point`,
`intersections`, `layers`, `layers/{slug}`, `map-layers`, `rasters`,
`rasters/{id}`, `zonal-statistics`. `/health` now reports the six implemented
geospatial capabilities and whether a database is configured.

Next.js: `/api/geo/areas` and `/api/geo/layers`, cached, RLS-scoped, returning
`503 geography_not_loaded` when the schema is absent.

## 14. Mapping foundation implemented

- `components/map/admin-boundary-map.tsx`: reusable, county-agnostic; fetches
  validated GeoJSON, draws county/constituency/ward layers, toggles visibility,
  selects features, shows area/parent share/source id, legend, attribution,
  loading and error states.
- `components/nyeri-map.tsx`: Nyeri configuration only.
- `lib/map-style.ts`: basemap, boundary styling, sequential/diverging/categorical
  ramp families, no-data colour, attribution strings.
- `lib/geo.ts`: types and typed fetch errors.

No boundary is bundled and none is invented. The geography was subsequently
loaded into the project-local PostgreSQL 16 + PostGIS 3.5 cluster (1 county, 6
constituencies, 30 wards), so all 37 map rows exist there. The hosted Supabase
project still has no schema, so the public map against it shows the error panel,
which is the intended behaviour when geography is unavailable.

## 15. Geographic versioning approach

`boundary_versions` is the edition register: provenance, validation, processing
history, `supersedes_id`, `is_current`, approval. One current edition per
country/coverage/level (partial unique index). Historical rows are never
overwritten; `admin_areas.is_current` and `valid_from/valid_to` support
retention. Rules and the change procedure are in
`docs/GEOSPATIAL_DATA_GOVERNANCE.md`.

## 16. Security and RLS test results

Verified by `scripts/verify-geo-schema.sh`:

- 63 policies in `public` (49 before Stage 03); RLS enabled on all 7 new tables.
- Second current boundary edition → unique violation (rejected).
- `admin_areas` with `level = 'county'` → check violation (rejected).
- Raster with an unregistered CRS → foreign key violation (rejected).
- `raster_products` is not granted to `anon` (static test).
- Exactly one `SECURITY DEFINER` declaration, with `EXECUTE` revoked.

Also verified on the real PostGIS cluster: 63 policies survive the real apply, 9
GiST indexes are created, and constraint enforcement was exercised with real
rows (second current edition rejected; `level = 'county'` rejected; a missing
period in `climate_aggregates` must store `NULL` after Stage 04).

Not verified: policy behaviour for a real `authenticated` JWT, because no auth
user exists locally and the hosted database has no schema. The policies are
written against `public.is_admin()` / `is_staff()`, which Stage 01 tested.

## 17. Performance tests

Measured with `EXPLAIN ANALYZE` on the project-local PostgreSQL 16.10 +
PostGIS 3.5.0 cluster, 37 loaded features, warm session (18 MB database):

| Query | Plan | Execution |
| --- | --- | ---: |
| `geo_admin_area_at_point(36.95, -0.42, 'ward')` | function scan, GiST `&&` + `st_covers` | 0.52 ms |
| All wards in a county | `admin_areas_county_level_idx` + `counties_code_key` | 2.11 ms |
| `geo_admin_children(constituency)` | function scan over `admin_areas_parent_idx` | 2.90 ms |
| `geo_admin_areas_intersecting(0.05° box)` | GiST `&&` + `st_intersects` | 12.29 ms |
| `map_admin_areas where level = 'ward'` (with GeoJSON) | sequential scan, 30 rows | 11.83 ms |

Cold first calls cost 40–110 ms because PROJ initialises per backend; the same
query in a warm session is sub-millisecond. At this volume the planner correctly
prefers a sequential scan for a bare `level` filter.

Not yet measured: 5. rasters intersecting a ward (`raster_products_bbox_idx`),
6. published zonal statistics for one ward (`zonal_statistics_area_idx`). Both
tables are empty, so a plan would be meaningless.

## 18. Automated test results

`cd services/climate-api && .venv/bin/python -m pytest -q` → **104 passed, 1
skipped** at the end of Stage 03. With the project-local PostGIS cluster
authenticated through `NCI_TEST_DATABASE_URL`, the same suite is **105 passed,
0 skipped**; the Stage 02 database integration test then runs for real.

After Stage 04 the full service suite is **212 passed, 0 skipped**; the Stage 03
cases are unchanged and still pass.

New Stage 03 tests (68 cases):

| File | Cases | Covers |
| --- | ---: | --- |
| `test_geo_crs.py` | 7 | UTM 37S choice, degree-vs-metre area, range validation, resolution |
| `test_geo_geometry.py` | 10 | invalid/empty/null, repair provenance, duplicates, overlaps, gap, simplification |
| `test_geo_boundaries.py` | 11 | real files: counts, hierarchy, gap, ambiguity, ids, display, outputs |
| `test_geo_raster.py` | 7 | real DEM metadata, CRS refusal, weighting, no-data, coverage, partial pixels |
| `test_geo_api.py` | 25 | validation, pagination, bbox, coordinates, intersection limits, errors, 503 |
| `test_geo_schema.py` | 8 | migration contract: tables, functions, views, indexes, RLS, grants |

`bun run typecheck` passes.

`scripts/verify-geo-schema.sh` applies all seven migrations: 31 tables,
26 enums, 63 policies, 8 `geo_*` functions, 2 map views, 4 CRS rows.

Geometry-related data tests run against the **real** Nyeri files. Synthetic
geometries (bow-tie polygon, 4×4 grid) are labelled and used only for software
behaviour, never presented as Nyeri data.

## 19. Unresolved data and infrastructure requirements

| Requirement | Blocks | Action |
| --- | --- | --- |
| `NCI_DATABASE_URL` (Supabase session pooler URI) | Applying migrations, loading boundaries, any hosted map data | Add to `.env.local`; run `scripts/apply-geo-migrations.sh` |
| ~~PostGIS on the target~~ | ~~Spatial DDL and predicates~~ | Resolved locally: project-local PostgreSQL 16 + PostGIS 3.5 cluster, real DDL, real geometry, measured plans (`scripts/local-pgis-cluster.sh`). Supabase still needs `--check` before use |
| `.env.local` repair | Supabase client reads an empty anon key because the JWT sits on an unlabelled line; `NCI_SUPABASE_URL` and `NCI_SUPABASE_SERVICE_ROLE_KEY` are empty | Corrected in this stage for the keys that could be copied from existing values; the database URI is still required |
| Official sub-county dataset | Sub-county reporting | Obtain or obtain an official crosswalk |
| Official ward codes | Stable joins across sources | Obtain IEBC/county codes |
| Earthdata / CDS credentials, CHIRPS host reachability | Rainfall, IMERG, MODIS, ERA5 | Unchanged from Stage 02 |
| Production basemap decision | Launch | Provider/usage decision |
| Approval UI | Formal edition approval | Institutional release |

## 20. Recommended next stage

**Stage 04 — Hydrometeorological baseline and rainfall intelligence**, on the
foundation built here:

1. apply the migrations and load the 37 features; run the seven measured queries
   and record plans;
2. compute and publish a first, honest zonal product from data already held
   (DEM elevation/slope per ward, with 30 m resolution and coverage recorded);
3. retry CHIRPS and add ERA5-Land/IMERG once credentials exist, then build the
   rainfall baseline with an explicit method and anomaly definition;
4. add a boundary-edition comparison command before a second edition is loaded;
5. only then expose analytical layers through `map_layers`, with legends, units,
   periods and limitations.

Stage 03 deliberately ships no climate layer. The geography, the provenance, the
resolution-aware statistics and the publish contract are in place; the science
is not, and the platform does not pretend otherwise.
