# Database architecture

Supabase PostgreSQL is the system of record. This document describes what is
actually in `supabase/migrations/`, not an aspiration.

## 1. Migration set

| File | Contents |
| --- | --- |
| `20261127000100_extensions_identity.sql` | `extensions` schema, `pgcrypto`, `postgis`, `app_role` and permission enums, `profiles`, `permissions`, `role_permissions`, authorisation helpers, `updated_at` trigger, role-escalation guard |
| `20261127000200_data_platform.sql` | Product/version/job/administrative enums, `data_providers`, `datasets`, `dataset_variables`, `dataset_versions`, `dataset_assets`, `ingestion_jobs`, `counties`, `admin_areas` |
| `20261127000700_geospatial_foundation.sql` | `crs_definitions`, `boundary_versions`, `boundary_geometry_repairs`, `geographic_layers`, `raster_products`, `zonal_statistics`, `map_layers`; extends `counties`/`admin_areas`; 8 spatial functions; 2 map views |
| `20261127000300_observations_forecasts_models.sql` | `observation_stations`, `climate_observations`, `climate_aggregates`, `model_versions`, `model_experiments`, `model_evaluations`, `forecast_products`, `forecast_runs`, `forecast_values`, `risk_assessments`, `notifications`, `audit_logs` |
| `20261127000400_row_level_security.sql` | Visibility helpers, RLS on every table, 48 policies, explicit table privileges |
| `20261127000500_storage.sql` | Private `nci-datasets` and `nci-reports` buckets and their policies |
| `20261127000600_ingestion_operations.sql` | Ingestion job lifecycle values, asset layers, quality checks, asset provenance columns, version `coverage`/`processing`, `quality_reports` and its read policy |

Migrations are applied in filename order. They are additive and must never be
edited after being applied to a shared environment; corrections go in a new
migration.

## 2. Entity map

```
auth.users 1──1 profiles ──▶ role_permissions ──▶ permissions
                                     ▲
                                  app_role

data_providers 1───* datasets 1───* dataset_variables
                         │
                         └──* dataset_versions 1──* dataset_assets
                                     │  ▲
                                     │  └──* ingestion_jobs
                                     │
counties 1──* admin_areas ───────────┼──* climate_aggregates
   ▲                                 │
   └── observation_stations 1──* climate_observations

model_versions 1──* model_experiments
              1──* model_evaluations
                    ▲
forecast_products 1──* forecast_runs ──* forecast_values
                            │
risk_assessments ───────────┘ (area, dataset version, model version)
notifications        audit_logs (append-only)
```

## 3. Key design decisions

### 3.1 Versions are the unit of provenance

A dataset is a stable identity; a `dataset_versions` row is what was actually
acquired, validated and approved. Derived data (`climate_aggregates`,
`climate_observations`, forecast values via their run) references the version,
never just the dataset. Approval is only complete when an approver and timestamp
are present — a CHECK constraint, so an incomplete approval cannot be inserted
by any client.

### 3.2 Files stay out of the database

`dataset_assets` stores bucket, path, format, byte size, SHA-256 and free-form
metadata. Raster, NetCDF, GRIB, Zarr and Parquet payloads are never stored in
PostgreSQL. The application has no code path that loads a whole scientific file
into a request.

### 3.3 Aggregates, not rasters, serve the UI

`climate_aggregates` holds per-area statistics with the dataset version, period,
method and sample count. A page reads small numeric rows; a worker does the
zonal statistics. This keeps query cost bounded and makes each displayed number
explainable.

### 3.4 Forecast provenance is mandatory

`forecast_runs` records generation time, validity window, horizon, optional
source dataset version and model version, and requires publisher identity for
the `published` state. `forecast_values` stores bounds only where the source
provides them; there is no column for a synthesised confidence score.

### 3.5 Audit log is append-only

`audit_logs` has no UPDATE/DELETE privilege for API roles and a trigger that
raises on modification. There is deliberately no INSERT policy: server-side code
with the service role writes entries.

### 3.6 Geography keeps its source

`counties` and `admin_areas` each carry `boundary_dataset_version_id`, so a
polygon can be traced to the exact boundary release. `admin_areas` disallows
`level = 'county'` (counties have their own table) and enforces uniqueness of
`(county_id, level, name)` plus `(county_id, code)` where a code exists.

### 3.7 Ingestion operations are first-class rows

Acquisition is not a log line. `ingestion_jobs` records the attempt
(`job_type`, `status`, `attempts`, `parameters`, `bytes_transferred`,
`warnings`, `error_summary`, timestamps). `dataset_assets` records what each
file is (`layer`: raw/validated/processed/derived), where it lives, its format,
byte size, SHA-256, original filename, source URL, ETag and last-modified
header, and retrieval time. `quality_reports` stores one row per check with
`status` in `pass | warning | fail | missing`.

`dataset_versions.coverage` and `.processing` hold the measured extent, unit and
CRS decisions and the connector's processing steps. A job that fails writes a
specific reason; it does not delete or overwrite an existing version.

## 4. PostGIS

- Geometry is stored in `extensions.geometry(…, 4326)`, WGS 84.
- `MultiPolygon` for counties, administrative areas and spatial extents;
  `Point` for stations; `Polygon` for dataset bounding boxes.
- GiST indexes on `counties.geom`, `admin_areas.geom`,
  `observation_stations.location`, `datasets.coverage_bbox`,
  `dataset_versions.spatial_extent`.
- Area computations use a metric CRS (EPSG:32737, UTM 37S for Nyeri), never
  degrees. `counties.area_km2` and `admin_areas.area_km2` were added in Stage 03
  together with `area_crs_srid`, so an area is never stored without its CRS.
- Stage 03 adds `boundary_versions` (edition provenance and validation),
  `boundary_geometry_repairs`, `geographic_layers`, `raster_products`,
  `zonal_statistics`, `map_layers` and `crs_definitions`, plus GiST indexes on
  `geom_display`, raster `bbox` and `footprint`. Full detail:
  `docs/POSTGIS_SCHEMA.md`.
- Display geometry is a separate 60 m simplification derivative; analysis
  geometry is never simplified. Vector tiles are not introduced: 37 features do
  not justify one (`docs/MAP_SERVING_ARCHITECTURE.md`).

## 5. Row Level Security model

Helpers are `SECURITY DEFINER` with `search_path = public, pg_temp` and graded
`EXECUTE` grants: `current_app_role()`, `is_staff()`, `is_admin()`,
`has_permission(text)`, plus visibility helpers `dataset_is_public`,
`dataset_version_is_public`, `forecast_run_is_public`,
`model_version_is_public`.

| Table group | anon | authenticated member | institutional | admin |
| --- | --- | --- | --- | --- |
| counties, admin_areas, providers, stations | read | read | read | manage |
| datasets / versions / variables | published only | published only | read all, create/update drafts | manage, approve |
| dataset_assets | — | — | read, upload | manage |
| ingestion_jobs | — | — | read, operate | manage |
| observations / aggregates | approved + good quality | same | all | manage |
| model_versions / evaluations | approved, deployed, retired | same | all | manage, approve |
| forecast products / runs / values | published | published | all | manage, publish |
| risk_assessments | published | published | all | manage, publish |
| profiles | — | own row | own row | all |
| notifications | — | own rows | own rows | all |
| audit_logs | — | — | — | read |

Publishing a dataset requires `dataset.approve`; updating a row to `published`
without that permission fails the policy's `WITH CHECK`.

## 6. Constraints that encode governance

- `dataset_versions_approval_complete`, `forecast_runs_publication_complete`,
  `risk_assessments_publication_complete`,
  `model_versions_approval_complete` — no published/approved state without an
  accountable actor and timestamp.
- `climate_observations` unique on `(station_id, variable, observed_at)` —
  duplicate observations are rejected, not averaged.
- `climate_aggregates` unique on version, area, variable, period, period start
  and method — a recomputation must be a new method or version, not a silent
  overwrite.
- `forecast_values_single_locus` — every value belongs to an area or a station.
- `forecast_values_bounds_order` — lower bound cannot exceed upper bound.
- `risk_assessments_validity_order`, `forecast_runs_validity_order` — validity
  windows must be coherent.
- `profiles_guard_role` trigger — a signed-in user cannot change their own role
  even if a policy were misconfigured.

## 7. Validation performed

Executed on 27 November 2026 against a scratch PostgreSQL 16.16 instance, and
repeatable with `scripts/verify-schema.sh`:

- All six migrations apply without error, in filename order.
- Result: 24 tables, 22 enums, 49 policies, `quality_reports` present.
- Ingestion exercised end to end: 7 dataset versions, 27 assets, 12 jobs and 97
  quality reports written by the real connectors (not fixtures).
- RLS smoke tests (Stage 01): member sees 1 profile and 1 published dataset,
  sees 0 audit rows; own-profile update succeeds; role escalation raises
  `Only a system administrator may change a profile role`; `anon` is denied
  `profiles`; admin sees both profiles.

**Stage 03 addition:** `scripts/verify-geo-schema.sh` applies all seven
migrations to a fresh cluster with the same PostGIS substitution and reports 31
tables, 26 enums, 63 policies, 8 `geo_*` functions, 2 map views, 4 CRS rows, RLS
enabled on all 7 new tables, and three behavioural assertions (second current
boundary edition rejected, `level = 'county'` rejected, unregistered raster CRS
rejected).

**Limitation:** PostGIS is not installed on the development machine. Both
verification runs substitute `text` for geometry columns and remove GiST index
methods so that DDL, constraints, functions, policies and views can be executed.
Spatial types, GiST indexes and spatial predicates are therefore **not yet
executed by PostGIS**, and no boundary geometry has been loaded into `counties`
or `admin_areas`. The Python tests exercise the same operations on real Nyeri
files with Shapely/PyProj. Applying the unmodified migrations through
`scripts/apply-geo-migrations.sh` against a PostGIS instance remains the first
task of provisioning.

## 8. Not yet in the schema

Deliberately deferred: report/export records, saved map views, user watchlists,
dataset licences as a separate table, spatial refinement (sub-county-level
materialised views), and partitioning of observations by time. Each will be
added when the stage that needs it is implemented, not in advance.
