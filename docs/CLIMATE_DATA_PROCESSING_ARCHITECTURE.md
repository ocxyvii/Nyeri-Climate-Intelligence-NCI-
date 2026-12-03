# Climate data processing architecture

Stage 4 turns acquired files into validated, harmonised, analysis-ready products.
This document describes what is implemented, where it runs and what it refuses
to do. Planned work is marked as planned.

## 1. Data states

Seven states are distinguished, and each has a different guarantee.

| State | Where it lives | Guarantee |
| --- | --- | --- |
| Raw | `data/objects/…/<dataset>/<version>/raw/` | Never overwritten. SHA-256 recorded at acquisition and again at processing. |
| Staged | In-memory or temporary within a run | Never published. The transformation is recorded in the run manifest. |
| Validated | Products file + `climate_aggregates` | Passed structural, temporal, spatial and scientific checks; the report travels with it. |
| Harmonised | Product payload | Units, timestamps and variable names follow the canonical dictionary. |
| Analysis-ready | `data/derived/nci-process/…` + `climate_aggregates` | Ready for aggregation and display, with source and processing history attached. |
| Derived | Same, `variable` is an indicator | Method, inputs, parameters and limitations recorded. |
| Quarantined | A failed run | Status `failed`, quality report preserved, no product written. |

A product is never promoted in place: the raw file stays raw.

## 2. Components

```
services/climate-api/
  nci_process/
    variables.py    canonical dictionary + source mappings (code is the source of truth)
    units.py        explicit conversions with formula records
    temporal.py     periods, leap years, dekads, seasons, completeness
    quality.py      variable-specific bounds, flags, run reports
    spatial.py      resampling and zonal-summary rules per variable class
    products.py     NASA POWER and DEM product builders
    provenance.py   run manifest, input/output hashes, config hash
    store.py        PostgreSQL/PostGIS persistence (service role)
    api.py          read-only FastAPI router
    cli.py          `nci-process` entry point
```

Reuse over duplication: raster arithmetic is `nci_geo.raster.zonal_statistics`
(Stage 3), administrative geometry is the Stage 3 tables, and the registry is the
Stage 1/2 `datasets` / `dataset_versions` / `dataset_assets` schema.

## 3. Processing flow

```
acquired file
   │  sha256 + declared metadata (units, fill value, time standard)
   ▼
read ─────────────► source parameters + units, unmapped parameters refused
   │
   ▼
validate ─────────► per-observation flags (valid / suspect / missing / invalid)
   │                 quality report (counts, coverage, warnings, status)
   ▼
harmonise ────────► canonical variable + unit conversion record
   │
   ▼
aggregate ────────► month / dekad / season / year, method from the variable
   │                 contributing vs expected count, completeness, quality status
   ▼
products file + manifest (hashes, config hash, code version, steps)
   │
   ▼
load ─────────────► climate_aggregates + processing_runs + processing_steps
```

Nothing in this chain runs inside an HTTP request. Requests read bounded rows.

## 4. Storage decisions

- **Scientific files stay in object storage** (`data/objects` locally, Supabase
  Storage in the hosted deployment). PostgreSQL holds metadata, period values and
  provenance — never a GeoTIFF or a NetCDF blob.
- **Analysis-ready products** are small JSON documents under
  `data/derived/nci-process/` and their period values are rows in
  `climate_aggregates`. The JSON keeps the full daily series; the database keeps
  the aggregates that pages and APIs need.
- **A processing run** is one row in `processing_runs`, keyed by
  `(pipeline, config_hash)`, so an identical rerun is idempotent.
- **Rasters are not registered into PostGIS** by Stage 4. Elevation statistics
  are computed from the file and published as a product; Stage 3 already owns
  raster metadata.

## 5. Where it runs

| Step | Environment |
| --- | --- |
| `nci-process power` / `elevation` | Operator machine or worker, command line |
| `nci-process load` | Worker with the service-role connection |
| `/processing/*` reads | FastAPI service, anon or authenticated caller |
| Scheduled runs | Not implemented. The CLI is cron-safe: idempotent, exit code 0/1. |

## 6. Integration with earlier stages

| Stage | What Stage 4 uses |
| --- | --- |
| 1 | `climate_aggregates`, `dataset_versions`, `quality_reports`, RLS helpers (`is_staff`, `is_admin`) |
| 2 | acquired files, SHA-256 per file, dataset slugs, `nci_ingest.units` linear table |
| 3 | `admin_areas` for area products, `nci_geo.raster.zonal_statistics`, CRS conventions |

Stage 1's `climate_aggregates.value` was `NOT NULL`; Stage 4 changed that, because
a period with no usable observation must store `NULL`. A check constraint now
enforces the pairing: `missing` ⇒ `NULL`, anything else ⇒ a value. Writing zero
for a missing period is a false claim that it did not rain.

## 7. Deliberate absences

- No gap filling, interpolation, downscaling or bias correction.
- No SPI, no drought declaration, no anomaly publication: the baseline
  framework is documented in `CLIMATE_INDICATORS_METHODS.md` and no anomaly is
  computed yet.
- No ERA5, CHIRPS, IMERG, MODIS or NDVI product: those files were not acquired,
  and the processing pipeline reports their absence instead of simulating them.
- No job queue, Dask cluster or scheduler: the workloads today are a 2 MB JSON
  series and a 30 m DEM window that finish in seconds. Infrastructure is added
  when a measurement requires it.
