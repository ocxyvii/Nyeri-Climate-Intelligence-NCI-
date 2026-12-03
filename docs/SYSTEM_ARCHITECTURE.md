# System architecture

## 1. Shape of the system

```
                     ┌──────────────────────────────────────────┐
  public / inst.     │  Next.js application (app/)              │
  users ────────────▶│  · server components for read paths      │
                     │  · route handlers for privileged actions │
                     │  · MapLibre GL client components         │
                     └───────┬───────────────────┬──────────────┘
                             │ supabase-js       │ HTTPS (server only)
                             │ user session      │
                             ▼                   ▼
                     ┌──────────────────┐  ┌──────────────────────────┐
                     │ Supabase         │  │ NCI computation service  │
                     │ · Postgres+PostGIS│ │ (FastAPI, services/)     │
                     │ · Auth            │ │ · acquisition workers    │
                     │ · Storage         │ │ · raster / NetCDF / Zarr │
                     │ · RLS             │ │ · aggregation, training  │
                     └────────┬─────────┘  └────────────┬─────────────┘
                              │ metadata + provenance   │ writes results
                              ▼                         ▼
                     ┌──────────────────────────────────────────────┐
                     │ Object storage (dataset files, artefacts)     │
                     └──────────────────────────────────────────────┘
                              ▲
                     ┌────────┴─────────┐
                     │ External sources │  CHIRPS, IMERG, ERA5-Land,
                     │ (documented APIs)│  Sentinel, MODIS, SRTM, KMD
                     └──────────────────┘
```

## 2. Component responsibilities

### 2.1 Next.js application

- Renders public and institutional experiences. Public read paths are server
  components; nothing sensitive is fetched in the browser.
- Uses the user-session Supabase client (`lib/supabase/server.ts`) for data
  subject to RLS, and a server-only privileged client for administrative
  operations after an explicit authorisation check.
- Holds no scientific computation. It requests derived products that were
  computed asynchronously and stored with provenance.
- Renders maps with MapLibre GL. Styles and sources are configuration, not
  hand-written geometry.

**Boundary rule:** the browser never receives the service-role key, a database
connection string, or a provider credential.

### 2.2 Supabase

- **PostgreSQL + PostGIS** is the system of record for metadata, provenance,
  approved aggregates, forecasts, risk assessments, roles and audit records.
- **Auth** issues sessions; the application never implements its own password
  handling.
- **Storage** holds source files and generated reports in private buckets.
- **RLS** is the enforcement point for row visibility, independent of the UI.

### 2.3 Computation service (FastAPI)

- Runs acquisition, transformation, aggregation, training and evaluation.
- Reads source data from object storage, never from a browser upload stream.
- Writes results into PostgreSQL tables and files into object storage, with
  job status tracked in `ingestion_jobs`.
- Deployed separately from the Next.js app so that a long raster job cannot
  affect page latency or availability.

**Boundary rule:** the service has database credentials; the web app's request
handlers do not perform heavy work. No computation endpoint returns a number
that is not stored with its provenance.

### 2.4 Background processing

Stage 01 fixes the requirement, not the vendor. The architecture requires:

- Durable job records with type, status, attempts, timestamps and error summary.
- Idempotent work units keyed by dataset version and stage.
- Retry with backoff and a terminal failure state that is visible to operators.
- No browser-held or in-memory-only job state.
- Scheduling separate from request handling.

The initial implementation will use PostgreSQL as the queue (`SELECT … FOR
SKIP LOCKED` or pgmq) because the job volume is modest and an extra broker would
add operational cost without a demonstrated need. A dedicated broker is a
recorded future option, not a current dependency.

## 3. Data flow for a product

1. A worker acquires a source file using a documented API or archive.
2. The file is stored in `nci-datasets`; a `dataset_assets` row records bucket,
   path, format, size and SHA-256 checksum.
3. A `dataset_versions` row records temporal and spatial extent and provenance.
4. A validation job checks structure, units, CRS, coverage and duplicates, and
   writes `validation_summary`.
5. Approval sets status `approved` with approver identity and timestamp
   (enforced by a CHECK constraint).
6. An aggregation job writes `climate_aggregates` against the exact version and
   administrative area, recording method and sample count.
7. The dataset is published; RLS exposes it to `anon` and `authenticated`.
8. The web application renders the aggregate with its version, method and
   period; the map displays only validated geometry.

## 4. Product classification rules

Every dataset row carries a `product_type`:

- `station_observation` — measured at a named station.
- `satellite_estimate` — retrieved from radiance or backscatter.
- `reanalysis` — model-constrained reconstruction, not measurement.
- `numerical_weather_prediction` — forecast model output from a named centre.
- `climatology` — a stated baseline average over a stated period.
- `derived_indicator` — computed by NCI or a provider using a documented method.
- `administrative_boundary`, `static_geography`, `other`.

Rules that follow from the classification:

1. Products of different types are never combined into a single unlabelled
   value or series.
2. Any chart mixing types must label each series with its type.
3. Reanalysis and satellite estimates may be compared with observations only
   when the comparison itself is the product, and the method is published.
4. A `derived_indicator` records the dataset versions and method that produced
   it.

## 5. Forecasting architecture

Forecast objects are separated into three levels:

- `forecast_products` — identity, provider, model name, `is_experimental`.
- `forecast_runs` — generation time, validity window, horizon, source dataset
  version, optional model version, publication identity.
- `forecast_values` — per area or station, per variable, per valid time, with
  optional bounds only when the source supplies them.

Presentation requirements enforced in review and later in UI tests:

- Experimental runs display "NCI experimental" and the model version.
- Generation time and validity window are always visible.
- No official KMD branding, warning colours or wording is reused.
- Withdrawal is a state change (`withdrawn`), not a deletion, so history remains
  auditable.

## 6. Model lifecycle

`draft → training → evaluating → approved → deployed → retired`, with `rejected`
as a terminal branch. Approval requires an approver and timestamp. Deployment
and rollback are versions of the same record, not overwrites. Evaluation rows
(`model_evaluations`) are separate from the model so that results accumulate and
cannot be edited into the model record.

Required evaluation evidence before approval:

- Temporal holdout over at least two independent seasons.
- Spatial holdout where the model claims spatial generalisation.
- Comparison against a stated baseline (climatology or persistence, as
  appropriate to the task).
- Error metrics appropriate to the variable, with sample sizes.

Performance claims in the UI must quote a stored evaluation row, never a
hand-entered figure.

## 7. Integration boundaries

| Integration | Method | Failure behaviour |
| --- | --- | --- |
| Supabase REST/PostgREST | `@supabase/supabase-js` with user session | Show an explicit data-unavailable state; never substitute cached or sample values |
| Supabase Storage | Signed URLs from server | Fall back to "file unavailable"; no public bucket fallback |
| Computation service | Server-to-server HTTPS with service token | Queue remains authoritative; UI shows job state |
| Data providers | Documented APIs/archives, credentials in server env | Job fails with recorded reason; last approved product stays visible with its timestamp |
| Maps | Vector/raster tiles from a chosen provider | Basemap failure must not blank data layers; attribution preserved |

## 8. Deployment topology (target)

Static and server rendering on a Next.js-compatible host, Supabase as managed
data platform, the computation service and workers on a container host with
scheduled jobs, and object storage for files. Details, including the open
basemap-provider decision, are in `CLOUD_DEPLOYMENT.md`.

## 9. Explicit non-goals for Stage 01

- No real-time streaming pipeline.
- No Kubernetes or multi-region setup.
- No custom authentication.
- No client-side scientific computation.
- No vector tile server until boundary data justifies one.
