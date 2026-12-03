# NCI Climate API

Scientific, geospatial and data-acquisition service for Nyeri Climate
Intelligence. Three responsibilities: a FastAPI boundary that serves validated
geography and layer metadata, the `nci_geo` package that validates and loads
administrative boundaries and computes raster statistics, and the `nci_ingest`
package that discovers, downloads, validates and registers climate datasets.

## Local development

Requires Python 3.9+ for the API shell. The ingestion extras (shapely, rasterio,
pyproj, psycopg) are installed with the `ingestion` extra.

```bash
cd services/climate-api
python3 -m venv .venv
.venv/bin/pip install -e ".[dev,ingestion,geo]"
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
.venv/bin/pytest                      # 104 pass, 1 skip; DB integration skips without a DSN
```

Health check: `GET http://127.0.0.1:8000/health`. Interactive API documentation
is at `/docs` outside production.

## Geospatial

`nci_geo` validates boundary editions, loads them into PostGIS, registers raster
metadata and computes zonal statistics. Long-running work stays on the command
line; the HTTP API only reads.

```bash
nci-geo validate --county 019 --adm1 … --adm2 … --adm3 …
nci-geo load     --county 019 --adm1 … --dataset-slug geoboundaries-ken --version gbopen-2026-11-02
nci-geo raster   --path …/nyeri-dem-30m-window.tif --layer-slug nyeri-dem-30m --dry-run
nci-geo zonal    --raster … --raster-product-id … --variable elevation --units m --level ward
```

Read endpoints: `/geo/crs`, `/geo/counties`, `/geo/areas`, `/geo/areas/{id}`,
`/geo/areas/{id}/children`, `/geo/areas/{id}/hierarchy`, `/geo/point`,
`POST /geo/intersections`, `/geo/layers`, `/geo/map-layers`, `/geo/rasters`,
`/geo/zonal-statistics`.

Methods and thresholds (repair policy, boundary-point policy, area weighting,
coverage) are in `docs/SPATIAL_PROCESSING.md`. Schema and indexes are in
`docs/POSTGIS_SCHEMA.md`.

Without `NCI_DATABASE_URL` the read endpoints answer `503` with a message naming
the missing variable; they never fall back to a mock.

## Ingestion

The command-line entry point is `nci-ingest` (or
`.venv/bin/python -m nci_ingest.cli`).

```bash
nci-ingest sources                         # catalogue status per source
nci-ingest run --source geoboundaries-ken  # acquire one source
nci-ingest run --source nasa-power --dry-run
nci-ingest recover --older-than 30         # fail jobs abandoned by a dead worker
nci-ingest report                          # registry summary
nci-ingest inspect --file path/to/file.tif # format detection without ingestion
```

Environment:

| Variable | Purpose |
| --- | --- |
| `NCI_DATABASE_URL` | PostgreSQL with the NCI migrations applied. Registry writes are skipped when unset |
| `NCI_DATA_ROOT` | Staging and local object store root (default `data`) |
| `NCI_OBJECT_STORE` | `local` or `supabase` |
| `NCI_SUPABASE_URL`, `NCI_SUPABASE_SERVICE_ROLE_KEY`, `NCI_STORAGE_BUCKET` | Supabase Storage target; server-side only |
| `NCI_HTTP_TIMEOUT`, `NCI_HTTP_RETRIES`, `NCI_MAX_DOWNLOAD_BYTES` | Bounded download behaviour |
| `CDSAPI_TOKEN`, `EARTHDATA_*`, `COPERNICUS_*` | Only for the credentialed connectors that need them |

What the pipeline guarantees:

- Files land in `raw`/`derived` layers under
  `datasets/{slug}/{version}/{layer}/{file}` with a SHA-256 per file.
- A version is `validated` only when no check failed; warnings keep it
  `validated` but the job becomes `completed_with_warnings`.
- A failed job carries a specific reason and never leaves a version pretending
  to be complete. Re-runs are idempotent on dataset, version and asset.
- Credentialed sources raise `AccessBlocked` before any request when their token
  is absent.

## Live data

`nci_live` fetches scheduled point data from public provider APIs and stores it
in the tables created by migration `20261130000100_live_data_sync.sql`.

```bash
nci-live sync --provider open-meteo --force   # one provider now
nci-live sync --due                           # every provider whose interval elapsed
nci-live status                               # health, last/next sync, failures
nci-live loop --interval 300                  # long-running scheduler
```

Read endpoints: `/live/providers`, `/live/locations`, `/live/forecast`,
`/live/observations`. The dashboard reaches them through `/api/live/*`.

Schedules live in `live_sync_schedule`; freshness thresholds derive from each
provider's cadence. See `docs/NCI_LIVE_DATA_ARCHITECTURE.md`,
`docs/NCI_DATA_SYNC_CONFIGURATION.md` and `docs/NCI_DATA_PROVIDER_REGISTRY.md`.
A provider without a documented, permitted access route is not connected
(`docs/NCI_PROVIDER_ACCESS_AND_LICENSING.md`).

## Rules

- No endpoint returns fabricated or placeholder climate values.
- Every derived value must carry its source dataset version and method.
- Privileged database access uses a server-side connection; request handlers
  never hold write credentials for the metadata catalogue.
- A connector may only use a documented, licensed access route recorded in
  `nci_ingest/catalogue/sources.yaml`.
