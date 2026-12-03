# Nyeri Climate Intelligence (NCI)

Climate intelligence and environmental monitoring platform for Nyeri County,
Kenya. Developed and operated by **OmniTrust Africa**.

> **Current state: Stage 08 — governance, administration and operations.** The application
> now has a design system with light and dark themes, a permission-aware
> navigation shell, a public overview, rainfall, temperature, drought,
> agriculture, environmental, risk, warning, prediction and institutional
> workspaces, a validated-boundary climate map, printable reports and CSV/GeoJSON
> exports. Every value is read from the stored Stage 05 and 06 results.
>
> **There is no live weather, no risk classification, no flood map, no official
> warning feed and no approved model.** The record ends 2025-12-31, so the alert
> gate is closed; the map draws validated boundaries only because no climate
> raster is published; and the institutional workspace is public because
> authentication is not configured. No restricted dataset exists to protect yet.
> The hosted Supabase project is reachable, its `nci-datasets` and `nci-reports`
> buckets are private, and all 19 migrations are applied through the Session
> pooler (61 tables, 98 policies, PostGIS 3.3); `/api/health/database` reports
> `status: ok`. It holds no data yet, so the working, populated database is still
> the project-local PostgreSQL 16 + PostGIS cluster. See
> `docs/NCI_DATABASE_SETUP.md`.
>
> Read `docs/STAGE_08_REPORT.md` for the governance/administration report,
> `docs/NCI_APPLICATION_ARCHITECTURE.md` for the structure,
> `docs/NCI_DATABASE_SETUP.md` for the database state,
> `docs/NCI_DATA_GOVERNANCE_FRAMEWORK.md` for data rights and lifecycle, and
> `docs/STAGE_06_REPORT.md` for the risk engine it presents.

NCI is not an official Kenya Meteorological Department product and is not
endorsed by the County Government of Nyeri. It does not issue official weather
forecasts or warnings.

## Scope of this repository

| Area | Path | State |
| --- | --- | --- |
| Public web application (Next.js) | `app/`, `components/` | Overview, map, rainfall, temperature, drought, agriculture, environment, warnings, predictions, risk, institutional, reports, data and about pages; design-system shell; MapLibre map; CSV/GeoJSON exports; read proxies |
| Status register (single source of truth) | `lib/platform-status.ts` | Implemented |
| Supabase schema and RLS | `supabase/migrations/` | 19 migrations with a checksum ledger; applied and exercised on a project-local PostgreSQL 16 + PostGIS 3.5 with real Nyeri geography, processed products, analytics, risk events and Stage 08 governance tables. The hosted project has the same schema applied (2026-11-29) and is empty of data |
| Scientific computation service (FastAPI) | `services/climate-api/` | `/health` + `/geo/*` + `/processing/*` + `/analytics/*` + `/risk/*` reads, plus one operator-gated alert transition route |
| Climate processing (`nci-process`) | `services/climate-api/nci_process/` | Variable dictionary, unit/temporal harmonisation, quality control, POWER and DEM products, provenance, PostGIS persistence |
| Climate analytics (`nci-analytics`) | `services/climate-api/nci_analytics/` | 33-indicator registry, baselines and climatology, anomalies, daily extremes, SPI, Mann-Kendall/Sen/OLS trends, confidence classes, spatial independence check, run provenance |
| Climate risk (`nci-risk`) | `services/climate-api/nci_risk/` | 14-hazard registry, exposure/vulnerability registries, hazard-only risk framework, drought persistence, extreme-event detection, seasonal agriculture, GFS cycle adapter, three evaluated models, alert lifecycle with human approval and append-only audit |
| Geospatial package (`nci-geo`) | `services/climate-api/nci_geo/` | Boundary validation, hierarchy, CRS, raster metadata, zonal statistics, loader |
| Ingestion package (`nci-ingest`) | `services/climate-api/nci_ingest/` | 11 connectors, 16-source catalogue, validation, job register |
| Acquired data | `data/objects/` (local store) | 7 datasets, 27 files, SHA-256 per file |
| Processed products | `data/derived/nci-process/` | 6 POWER products + 1 DEM ward product, each with a run manifest |
| Analytical products | `data/derived/nci-analytics/` | 6 analysis payloads (4 676 indicator rows each) + `indicator_results` in PostgreSQL |
| Risk products | `risk_runs` and 16 Stage 6 tables | 42 hazard assessments, 9,059 extreme events, drought and seasonal records, 3 model versions with evaluations, stored experimental predictions |
| Governance and administration | `app/admin`, `app/api/admin`, `nci_governance`, migrations 0014–0019 | Dataset classification/licence review, submission state machine, model promotion guards, integration registry (empty), access reviews, audit. Admin page is server-gated; authorised view unverified |
| Documentation | `docs/` | Foundation, acquisition, geospatial, processing, analytics, risk, application and Stage 08 governance/operations sets + reports |
| Supabase project | `xuegpdkxkgnotkkoszma` | **API and private Storage reachable, schema not applied**: direct database host is IPv6-only and did not resolve; use the Session pooler URI, then apply migrations. Python/Next database code and tests are configured |
| Administration | `/admin`, `/admin/login`, `/auth/callback` | Server-gated `system_admin` centre and protected admin APIs. Public readers need no account; the hosted profiles schema is applied but no administrator account exists yet, so the authorised dashboard is unverified |
| Institutional dashboards, live forecast feed | — | Not started. Risk models exist but are experimental and undeployed |

## Stack

- **Web:** Next.js 15 (App Router), React 19, TypeScript (strict), Tailwind CSS 4,
  MapLibre GL JS 5.
- **Data platform:** Supabase PostgreSQL 15+, PostGIS, Supabase Auth, Storage and
  Row Level Security.
- **Science:** Python + FastAPI; NumPy/Pandas/Xarray/GeoPandas/Rasterio/Shapely/
  PyProj/Scikit-learn installed only where computation runs.
- **Deployment:** not yet deployed. Target architecture is in
  `docs/CLOUD_DEPLOYMENT.md`.

## Local development

```bash
bun install
cp .env.example .env.local   # fill in Supabase values when a project exists
bun run dev                  # http://127.0.0.1:3000
```

Checks:

```bash
bun run typecheck
bun run build
bun run verify:app            # 23 route, parity, export and boundary checks
curl -s http://127.0.0.1:3000/api/health
curl -s http://127.0.0.1:3000/api/risk/hazards | head -c 400
```

`verify:app` expects the Next.js dev server on `127.0.0.1:49310` and the climate
service on `127.0.0.1:8787`; override with `NCI_APP_URL` and
`NCI_CLIMATE_API_URL`.

Python checks (Stage 06 tests need the local cluster):

```bash
cd services/climate-api
NCI_TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55435/nci \
  .venv/bin/python -m pytest tests/test_risk_*.py -q
```

### Database

Migrations are numbered and applied in order:

```
supabase/migrations/20261127000100_extensions_identity.sql
supabase/migrations/20261127000200_data_platform.sql
supabase/migrations/20261127000300_observations_forecasts_models.sql
supabase/migrations/20261127000400_row_level_security.sql
supabase/migrations/20261127000500_storage.sql
supabase/migrations/20261127000600_ingestion_operations.sql
supabase/migrations/20261127000700_geospatial_foundation.sql
supabase/migrations/20261127000800_admin_hierarchy_and_county_map_row.sql
supabase/migrations/20261127000900_climate_processing.sql
supabase/migrations/20261127001000_climate_analytics.sql
supabase/migrations/20261127001100_analytics_latest_run.sql
supabase/migrations/20261127001200_climate_risk.sql
```

### Processing

```bash
cd services/climate-api
python -m nci_process.cli variables                 # canonical dictionary
python -m nci_process.cli report --products ...     # summarise a run
python -m nci_process.cli power --path <power.json> --output <out.json>
python -m nci_process.cli elevation --dem <dem.tif> --adm3 <adm3.geojson> --output <out.json>
NCI_DATABASE_URL=... python -m nci_process.cli load --products <out.json> --manifest <out.manifest.json>
```

See `docs/PROCESSING_OPERATIONS_GUIDE.md`.

### Analytics

Indicators are computed from the validated Stage 04 products. Analytics runs on
the command line, never in a request:

```bash
cd services/climate-api
export NCI_DATABASE_URL=postgresql://postgres@127.0.0.1:55435/nci
.venv/bin/python -m nci_analytics.cli registry            # 33 indicators with status
.venv/bin/python -m nci_analytics.cli run \
  --product ../../data/derived/nci-process/nasa-power/nasa-power-daily-*.json \
  --persist --compare
.venv/bin/python -m nci_analytics.cli inspect --analysis ../../data/derived/nci-analytics/nasa-power-daily/Kieni.json
.venv/bin/python -m nci_analytics.cli freshness
```

Serving: `uvicorn app.main:app --host 127.0.0.1 --port 8787` exposes
`/analytics/*`; the web app proxies them at `/api/analytics/*` using
`NCI_CLIMATE_API_URL` (default `http://127.0.0.1:8787`) and renders
`/analytics`. Status semantics are strict: 22 indicators are implemented with
limitations, 4 are experimental (SPI at 3/6/12 months and percentile heat
events), 2 are planned, and 5 are unavailable because a required dataset is
missing. Nothing here is a forecast and no indicator is an official KMD product.

See `docs/CLIMATE_ANALYTICS_ARCHITECTURE.md` and
`docs/CLIMATE_ANALYTICS_API.md`.

### Risk and early warning

Stage 06 consumes the Stage 04 products and Stage 05 indicators. It detects
extremes, monitors drought persistence, summarises rainfall seasons, evaluates
three one-month model candidates and runs a human-gated alert workflow:

```bash
cd services/climate-api
export NCI_DATABASE_URL=postgresql://postgres@127.0.0.1:55435/nci
.venv/bin/python -m nci_risk.cli hazards          # registry with status
.venv/bin/python -m nci_risk.cli monitor \
  --product '../../data/derived/nci-process/nasa-power/nasa-power-daily-*.json' --persist
.venv/bin/python -m nci_risk.cli forecast \
  --grib '../../data/objects/nci-datasets/datasets/noaa-gfs-subset/gfs-20261127-00z/raw/gfs-0p25-20261127-00z-f000.grib2' \
  --product '../../data/derived/nci-process/nasa-power/nasa-power-daily-kieni.json' --persist
.venv/bin/python -m nci_risk.cli freshness
```

The API serves `/risk/*` from stored rows only: `hazards`, `exposure`,
`vulnerability`, `methodology`, `coverage`, `drought`, `extremes`, `agriculture`,
`forecast`, `projections`, `models`, `predictions`, `alerts`,
`alerts/performance` and `alerts/{id}`. The web app proxies reads at
`/api/risk/*` and renders `/risk`.

The only write route is `POST /risk/alerts/{id}/transition`. It requires
`X-NCI-Operator-Key` matching `NCI_RISK_REVIEWER_KEY` (review actions) or
`NCI_RISK_APPROVER_KEY` (publication). It returns 503 when no key is configured,
enforces separation of duties, and writes an append-only audit row. The Next.js
app has no proxy for it, so a browser cannot approve an alert.

Measured state: 14 hazards (0 operational), 42 hazard-only assessments, 9,059
detected events, 3 model versions `evaluating`, 0 approved, 0 deployed, 0 alerts
issued. The latest observation is 2025-12-31, 333 days before the run, so the
alert gate is closed and the page says so. Rainfall predictions do not beat
climatology; temperature predictions improve MAE by 7.5%; no model is used
operationally.

### Application

The Stage 07–08 application is a server-rendered Next.js workspace. It reads stored
results through the climate service; no climate value is computed in a request
or in the browser.

```bash
bun run dev -- --port 49310       # http://127.0.0.1:49310
bun run verify:app                 # routes, data parity, exports, proxy boundary
```

Workspaces: overview · climate map · rainfall · temperature · drought ·
agriculture · environment · early warnings · climate risk · predictive
intelligence · institutional · reports · data & methods · about. Light is the
default theme; dark is a stored preference. The map uses validated geoBoundaries
geometry and states why no climate raster is drawn.

Reports are printable HTML (`/reports/climate-overview`, `/reports/rainfall`,
`/reports/drought`, `/reports/data-quality`); exports are
`/api/export/series` (CSV with metadata) and `/api/export/areas` (GeoJSON).
Public pages require no sign-in and hold no restricted data. `/admin` requires an
authenticated `system_admin`; unauthorised requests receive a gate page or 401,
and the authorised view remains unverified until a first administrator account is
created in the hosted project.

See `docs/STAGE_06_REPORT.md` for the risk engine and the Stage 07 documents
listed below for the application.

`scripts/verify-schema.sh` and `scripts/verify-geo-schema.sh` bootstrap the
Supabase-provided objects, substitute `text` for geometry columns and apply
every migration to a throwaway cluster. They verify structure, constraints,
policies and view definitions, not spatial behaviour.

For real spatial behaviour, a project-local PostgreSQL 16 + PostGIS 3.5 cluster
is available. It lives under `.local/` (git-ignored) and uses port 55435:

```bash
scripts/local-pgis-cluster.sh install   # micromamba + PostgreSQL/PostGIS prefix
scripts/local-pgis-cluster.sh start
scripts/local-pgis-cluster.sh apply     # compat shim + every migration
scripts/local-pgis-cluster.sh load      # validated Nyeri ADM1-ADM3 edition
scripts/local-pgis-cluster.sh psql      # inspect the loaded geography
scripts/local-pgis-cluster.sh stop
```

This proves the spatial DDL, the GiST indexes, the `geo_*` functions and the
loader against real geometry. It is a developer harness, not a Supabase
emulator: there is no PostgREST, no Auth and no Storage service, so the web map
still reads only from the hosted project.

Against a real PostGIS database (the only run that proves the spatial DDL):

```bash
set -a; . ./.env.local; set +a   # NCI_DATABASE_URL must be set
scripts/apply-geo-migrations.sh --check   # inspect the target first
scripts/apply-geo-migrations.sh           # apply pending migrations
```

The local target has all 19 migrations recorded and the Python integration
suite passes. The hosted project now records the same 19 migrations, applied
through the Session pooler; the direct database host remains IPv6-only on this
network. The hosted database is empty, so to load the validated boundaries there:

```bash
cd services/climate-api
.venv/bin/python -m nci_geo.cli load --county 019 \
  --adm1 ../../data/objects/nci-datasets/datasets/geoboundaries-ken/gbopen-2026-11-02/derived/nyeri-adm1.geojson \
  --adm2 ../../data/objects/nci-datasets/datasets/geoboundaries-ken/gbopen-2026-11-02/derived/nyeri-adm2.geojson \
  --adm3 ../../data/objects/nci-datasets/datasets/geoboundaries-ken/gbopen-2026-11-02/derived/nyeri-adm3.geojson \
  --dataset-slug geoboundaries-ken --version gbopen-2026-11-02
```

With the Supabase CLI and a local Docker runtime:

```bash
supabase init          # only if supabase/config.toml does not exist yet
supabase start
supabase db reset      # applies migrations, requires the PostGIS image
```

The migrations require a PostgreSQL instance with PostGIS available. The
project-local cluster above is fully migrated (real PostGIS, real geometry). The
hosted Supabase project is migrated too, through its `NCI_DATABASE_URL` Session
pooler URI, and holds no data. See `docs/NCI_DATABASE_SETUP.md` for the current
state and `docs/STAGE_03_REPORT.md` for what was measured where.

### Scientific service

```bash
cd services/climate-api
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pip install -e ".[dev,ingestion,geo]"
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
.venv/bin/pytest
```

Geospatial commands (details in `docs/SPATIAL_PROCESSING.md`):

```bash
.venv/bin/nci-geo validate --county 019 --adm1 … --adm2 … --adm3 …
.venv/bin/nci-geo load     --county 019 --adm1 … --dataset-slug geoboundaries-ken --version gbopen-2026-11-02
.venv/bin/nci-geo raster   --path …/nyeri-dem-30m-window.tif --layer-slug nyeri-dem-30m --dry-run
.venv/bin/nci-geo zonal    --raster … --raster-product-id … --variable elevation --units m --level ward
```

Acquisition (see `services/climate-api/README.md` for all commands):

```bash
export NCI_DATABASE_URL=postgresql://...   # any PostgreSQL with the migrations applied
export NCI_DATA_ROOT=data
.venv/bin/nci-ingest sources
.venv/bin/nci-ingest run --source geoboundaries-ken
.venv/bin/nci-ingest report
```

## Environment

Copy `.env.example` to `.env.local`. Public values (`NEXT_PUBLIC_*`) are exposed
to the browser and protected by Row Level Security. `SUPABASE_SERVICE_ROLE_KEY`,
provider credentials and the database URL are server-only and must never appear
in client bundles, logs or commits.

## Documentation

| Document | Purpose |
| --- | --- |
| `docs/PROJECT_OVERVIEW.md` | Product intent, audiences, honest current state |
| `docs/PRODUCT_REQUIREMENTS.md` | Functional and non-functional requirements by module |
| `docs/SYSTEM_ARCHITECTURE.md` | Components, boundaries, data flow, integration rules |
| `docs/DATABASE_ARCHITECTURE.md` | Schema, relationships, PostGIS, migrations, RLS model |
| `docs/DATA_STRATEGY.md` | Source register, access routes, acquisition state |
| `docs/DATA_SOURCES.md` | Every investigated source, access class and Stage 02 outcome |
| `docs/DATA_ACQUISITION_REPORT.md` | What was acquired: files, checksums, validation, failures, gaps |
| `docs/DATA_GOVERNANCE.md` | Provenance, layers, validation, dataset approval, model lifecycle |
| `docs/SECURITY_REQUIREMENTS.md` | Threat model, controls, secrets, audit |
| `docs/USER_ROLES_AND_PERMISSIONS.md` | Roles, permissions, route and table access |
| `docs/GEOSPATIAL_ARCHITECTURE.md` | Geographic engine: data flow, entities, services, limits |
| `docs/ADMINISTRATIVE_BOUNDARIES.md` | Boundary source, provenance, hierarchy, measured validation |
| `docs/COORDINATE_REFERENCE_SYSTEMS.md` | CRS roles, UTM 37S justification, transformation rules |
| `docs/POSTGIS_SCHEMA.md` | Tables, functions, indexes, RLS, verification |
| `docs/SPATIAL_PROCESSING.md` | Validation, repair, point lookup, zonal statistics methods |
| `docs/MAP_SERVING_ARCHITECTURE.md` | Serving path, component architecture, cartography, caching |
| `docs/GEOSPATIAL_DATA_GOVERNANCE.md` | Boundary versioning, approval, audit, licences, access |
| `docs/STAGE_03_REPORT.md` | Stage 03 technical report with measured results |
| `docs/STAGE_04_REPORT.md` | Stage 04 processing report |
| `docs/CLIMATE_ANALYTICS_ARCHITECTURE.md` | Analytics layers, modules, flow, database, service boundaries |
| `docs/CLIMATE_INDICATOR_REGISTRY.md` | Every indicator: definition, unit, resolution, status |
| `docs/RAINFALL_ANALYTICS_METHODS.md` | Rainfall aggregation, wet/dry days, extremes, anomalies |
| `docs/TEMPERATURE_ANALYTICS_METHODS.md` | Temperature aggregation, percentile extremes, limits |
| `docs/CLIMATE_BASELINES_AND_ANOMALIES.md` | Baseline framework and anomaly suppression rules |
| `docs/DROUGHT_MONITORING_METHODOLOGY.md` | SPI method, preconditions, validation, what is unavailable |
| `docs/VEGETATION_MONITORING_METHODS.md` | Required vegetation processing and why none is published |
| `docs/STATISTICAL_TREND_METHODS.md` | Mann-Kendall, Sen's slope, OLS, interpretation rules |
| `docs/CLIMATE_ANALYTICS_API.md` | Endpoints, parameters, response shapes, errors |
| `docs/STAGE_05_REPORT.md` | Stage 05 technical report: results, tests, gaps, next steps |
| `docs/CLIMATE_RISK_ARCHITECTURE.md` | Risk framework, components, data flow, database, access model |
| `docs/HAZARD_REGISTRY.md` | 14 hazards: definition, detection, thresholds, status, limits |
| `docs/EXPOSURE_AND_VULNERABILITY_METHODS.md` | Dataset registries, aggregation contract, privacy, refusal logic |
| `docs/DROUGHT_RISK_METHODOLOGY.md` | SPI, persistence, escalation, alert gate, validation needs |
| `docs/FLOOD_ASSESSMENT_METHODOLOGY.md` | Required hydrology, what exists, why no flood map is published |
| `docs/AGRICULTURAL_CLIMATE_RISK.md` | Seasonal indicators, measured results, crop-data gaps |
| `docs/PREDICTIVE_MODELLING_ARCHITECTURE.md` | Protocol, leakage control, metrics, measured backtests |
| `docs/MODEL_GOVERNANCE.md` | Registry, lifecycle, approval, retraining, monitoring |
| `docs/EARLY_WARNING_GOVERNANCE.md` | Alert fields, levels, state machine, review, verification |
| `docs/CLIMATE_PROJECTIONS_METHODOLOGY.md` | Projection source requirements and why none is displayed |
| `docs/STAGE_06_REPORT.md` | Stage 06 technical report A–H with measured results |
| `docs/NCI_APPLICATION_ARCHITECTURE.md` | Application structure, routes, integration, failure behaviour |
| `docs/NCI_DESIGN_SYSTEM.md` | Tokens, typography, components, charts, themes, print |
| `docs/NCI_NAVIGATION_AND_ROLES.md` | Navigation registry, proposed roles, actual enforcement |
| `docs/NCI_MAP_EXPERIENCE.md` | Boundary source, layer register, selection semantics |
| `docs/NCI_DASHBOARD_DATA_CONTRACTS.md` | Endpoints, fields, metadata, empty states |
| `docs/NCI_REPORTING_AND_EXPORTS.md` | Report types, CSV/GeoJSON, permissions |
| `docs/NCI_ACCESSIBILITY_AND_RESPONSIVENESS.md` | Accessibility, keyboard, breakpoints, verified checks |
| `docs/STAGE_07_REPORT.md` | Stage 07 implementation report A–I |
| `docs/NCI_DATA_GOVERNANCE_FRAMEWORK.md` | Dataset identity, licences, classification, provenance, retention |
| `docs/NCI_DATASET_ONBOARDING.md` | Controlled intake, review states, quarantine, publication |
| `docs/NCI_ACCESS_CONTROL_AND_ROLES.md` | Roles, permissions, RLS, admin sessions, reviews |
| `docs/NCI_INSTITUTIONAL_INTEGRATION.md` | Integration registry, agreements, connector states |
| `docs/NCI_ALERT_GOVERNANCE.md` | Alert classes, review gates, publication, disclaimers |
| `docs/NCI_MODEL_GOVERNANCE.md` | Model lifecycle, evaluations, promotion, rollback |
| `docs/NCI_ADMINISTRATION_GUIDE.md` | Admin centre sections, APIs, user management |
| `docs/NCI_MONITORING_AND_OBSERVABILITY.md` | Logs, request ids, metrics, health, proposed alerting |
| `docs/NCI_SECURITY_HARDENING.md` | Findings, remediations, residual risk, dependency audits |
| `docs/NCI_BACKUP_AND_DISASTER_RECOVERY.md` | Executed restore drill, RPO/RTO proposals, recovery procedures |
| `docs/NCI_CLOUD_DEPLOYMENT_GUIDE.md` | Environments, configuration, deployment sequence, blockers |
| `docs/NCI_OPERATIONAL_RUNBOOKS.md` | Fourteen operational incident procedures |
| `docs/NCI_PRIVACY_AND_DATA_PROTECTION.md` | Personal-data inventory, retention, third parties, legal review |
| `docs/NCI_INSTITUTIONAL_HANDOVER.md` | Demonstration and institutional handover guide |
| `docs/STAGE_08_REPORT.md` | Stage 08 audit, implementation, tests and blockers |
| `docs/CLOUD_DEPLOYMENT.md` | Target topology, environments, operations |
| `docs/IMPLEMENTATION_ROADMAP.md` | Stages 02–12 with acceptance criteria |
| `docs/TECHNICAL_DECISIONS.md` | Decision log with alternatives and trade-offs |

## Engineering rules

Scientific integrity rules are not style preferences. They are enforced in the
schema (`product_type`, forecast provenance columns, model approval
constraints) and stated in `docs/DATA_GOVERNANCE.md`. In short: no fabricated
observations, no unlabelled forecasts, no confidence values without a measured
basis, and no dataset marked available until it has actually been acquired.

## Ownership

© OmniTrust Africa. All rights reserved unless a separate licence is added.
