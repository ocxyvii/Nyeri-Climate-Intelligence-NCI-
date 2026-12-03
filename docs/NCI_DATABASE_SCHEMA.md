# NCI Database Schema

The schema is defined only by the versioned SQL in `supabase/migrations/`. No
schema is created by application code at runtime.

## Migrations

Applied in filename order (`scripts/apply-geo-migrations.sh`). Each file depends
on the ones before it.

| Migration | Adds |
| --- | --- |
| `20261127000100_extensions_identity.sql` | `extensions` schema, PostGIS/pgcrypto, `app_role` and `permission_category` enums, `profiles`, permissions and role grants, helper functions |
| `20261127000200_data_platform.sql` | data providers, datasets, variables, versions, assets, ingestion jobs, counties, admin areas, stations |
| `20261127000300_observations_forecasts_models.sql` | climate observations/aggregates, model versions, experiments and evaluations, forecast products/runs/values |
| `20261127000400_row_level_security.sql` | RLS enablement, policies, public/staff/admin functions, grants |
| `20261127000500_storage.sql` | private `nci-datasets` and `nci-reports` buckets and storage policies |
| `20261127000600_ingestion_operations.sql` | ingestion job events, acquisition metadata and operational views |
| `20261127000700_geospatial_foundation.sql` | CRS registry, boundary versions and repairs, layers, raster products, zonal statistics, `geo_*` functions |
| `20261127000800_admin_hierarchy_and_county_map_row.sql` | administrative hierarchy and county map row |
| `20261127000900_climate_processing.sql` | variable dictionary, processing runs, products, quality reports |
| `20261127001000_climate_analytics.sql` | indicator registry, baselines, series, anomalies, trends, SPI, completeness, freshness, provenance |
| `20261127001100_analytics_latest_run.sql` | current-run view/support for published indicator results |
| `20261127001200_climate_risk.sql` | hazards, exposure, vulnerability, assessments, events, predictions, alerts and audit |
| `20261129000100_service_role_privileges.sql` | SQL grants for `service_role` on the public schema and future objects |

The migration ledger lives in `public.nci_schema_migrations` (filename,
SHA-256 checksum, applied timestamp). It is operational metadata, not domain
data. A changed applied file is refused; add a new migration instead.

## Verified local schema

Measured on the project-local PostgreSQL 16.10 + PostGIS 3.5 database:

```text
public base tables          56 (55 domain + migration ledger)
recorded migrations         13
RLS policies                87 in public, 3 on storage
GiST spatial indexes        9
counties                    1
admin areas                 36
PostGIS                     3.5 (installed in extensions)
```

The hosted project has **no** NCI tables yet; see the setup document.

## Organising principles

- **Identity and access.** `profiles.id` references `auth.users(id)`. Roles are
  `member`, `institutional_analyst`, `institutional_manager`, `system_admin`.
  Permissions are data, not hard-coded checks.
- **Provenance.** Datasets, versions, assets, processing runs, analytics runs,
  model versions and risk runs are first-class rows. Scientific results point at
  the run that produced them; an alert points at its assessment and audit
  entries.
- **No missing value becomes zero.** Observation and aggregate columns are
  nullable; the UI and API render absence explicitly. Constraints reject
  impossible values where the method defines a range.
- **Time.** Timestamps are `timestamptz` in UTC. Period labels and seasons are
  stored explicitly; no timezone is inferred from the server.
- **Geometry.** Boundaries and layers use SRID 4326 geometry with GiST indexes.
  Distance/area work casts to `geography` where appropriate. CRS definitions are
  registered rather than assumed.
- **Status.** Hazard statuses do not include an operational/issued state; alert
  publication is a separate human-gated lifecycle. The schema does not encode a
  composite risk score without exposure and vulnerability.
- **Storage.** Bucket objects are referenced by bucket + path in dataset assets;
  the database does not store file bytes.

## Inspecting the schema

```bash
# tables and sizes
psql "$NCI_DATABASE_URL" -c "\dt+ public.*"

# policies on a table
psql "$NCI_DATABASE_URL" -c "select policyname, cmd, roles from pg_policies where schemaname='public' and tablename='risk_assessments';"

# spatial objects
psql "$NCI_DATABASE_URL" -c "select f_table_name, f_geometry_column, srid from geometry_columns;"

# migration ledger
psql "$NCI_DATABASE_URL" -c "select filename, applied_at from public.nci_schema_migrations order by filename;"
```

Application-facing contracts are documented in
`NCI_DASHBOARD_DATA_CONTRACTS.md`, `CLIMATE_ANALYTICS_API.md`,
`CLIMATE_RISK_ARCHITECTURE.md`, `GEOSPATIAL_ARCHITECTURE.md` and
`POSTGIS_SCHEMA.md`.

## Changing the schema

1. Add a new timestamped file under `supabase/migrations/`. Never edit an applied
   file.
2. Make it additive and safe: `create table if not exists`, `add column if not
   exists`, backfill explicitly, then add constraints.
3. Preserve existing rows; no `drop table`, destructive `alter` or data deletion
   without an approved migration plan.
4. Apply locally, run the Python suite and the application checks, then inspect
   `--check` before applying to a hosted environment.
5. Record the operational impact and rollback approach in the pull request.
