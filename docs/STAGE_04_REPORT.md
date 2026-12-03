# Stage 04 report — Climate data engineering and analysis-ready pipelines

Date: 28 November 2026. Everything below was measured on this repository and
this machine; nothing is projected or assumed.

## A. Repository assessment

### What existed before Stage 4

| Stage | State verified | Evidence |
| --- | --- | --- |
| 1 — foundation | Next.js 15 app, FastAPI service, 24-table Supabase schema, RLS helpers, audit log | `supabase/migrations/0001–0004`, `app/`, `services/climate-api/` |
| 2 — acquisition | 11 connectors, 16-source catalogue, registry, validation, local object store, 7 datasets / 27 files | `nci_ingest/`, `data/objects/`, `tests/test_pipeline.py` |
| 3 — geospatial | 7 geo tables + functions + RLS, boundary validation, loader, `/geo` API, MapLibre map | `20261127000700`, `nci_geo/`, `components/map/` |

Stage 3 was finished at the start of this session: its migrations were applied
to a project-local PostgreSQL 16 + PostGIS 3.5 cluster, the real Nyeri edition
was loaded (36 areas, 37 map rows), and two defects were found and fixed in
migration `0008`. Details in `docs/STAGE_03_REPORT.md`.

### Prerequisites discovered

| Gap | Effect on Stage 4 | Resolution |
| --- | --- | --- |
| No PostgreSQL connection for the hosted Supabase project (`NCI_DATABASE_URL` empty) | Stage 4 tables cannot be applied to Supabase | Applied to the project-local cluster instead; hosted application remains blocked |
| No CHIRPS, IMERG, ERA5-Land, MODIS or NDVI files | No satellite/reanalysis cross-check, no vegetation product | Reported as unavailable; not simulated |
| POWER files are point extractions, not a grid | No ward-level rainfall field | Declared in every product's `limitations` |
| `climate_aggregates.value` was `NOT NULL` from Stage 1 | A missing period could only be stored as 0 | Changed in migration `0009`; a check constraint pairs `missing` with `NULL` |
| No registry version row for the POWER files | Products cannot link a `dataset_version_id` | Products link `processing_run_id`; schema requires one or the other. Registry linkage is listed in G |

## B. Implementation

### Architecture

`nci_process` (new package, version 0.4.0):

| Module | Responsibility |
| --- | --- |
| `variables.py` | 11 canonical variables, bounds, aggregation, 7 POWER source mappings |
| `units.py` | conversions returning formula records; rate→depth requires an interval |
| `temporal.py` | periods (dekad/month/season/year), leap years, UTC ↔ Nairobi, completeness |
| `quality.py` | per-observation flags, variable-specific bounds, run verdict |
| `spatial.py` | resampling and zonal-summary rules per variable class, categorical summaries |
| `products.py` | NASA POWER and DEM product builders |
| `provenance.py` | run manifests, input/output SHA-256, config hash, tool versions |
| `store.py` | idempotent persistence to PostgreSQL/PostGIS |
| `api.py` | read-only `/processing` router |
| `cli.py` | `nci-process variables / inspect / power / elevation / load / report` |

### Database changes — migration `20261127000900_climate_processing.sql`

New: `climate_variables`, `processing_runs`, `processing_steps`,
`dataset_dependencies`, view `data_availability`, enums
`processing_run_status` and `product_quality_status`.

Extended (not duplicated): `climate_aggregates` gained `processing_run_id`
(cascade), `period_label`, `latitude`, `longitude`, `contributing_count`,
`expected_count`, `completeness_pct`, `quality_status`; `admin_area_id`,
`dataset_version_id` and `value` became nullable, guarded by
`climate_aggregates_placement`, `climate_aggregates_source` and
`climate_aggregates_missing_has_no_value`.

RLS enabled on all four new tables; public read only for `climate_variables` and
`data_availability`; run/step/lineage reads are staff-only; no INSERT/UPDATE/
DELETE policy exists, so only the service role writes.

Applied for real: 35 tables, 67 policies, 11 CRS/variable reference rows,
`data_availability` returning 11 variables.

### Storage

Scientific files remain in object storage (`data/objects`); products are JSON in
`data/derived/nci-process/` plus rows in `climate_aggregates`. No raster or
NetCDF is stored in PostgreSQL.

### API

`/processing/variables`, `/processing/mappings`, `/processing/availability`,
`/processing/runs`, `/processing/runs/{id}`, `/processing/products`,
`/processing/quality/{run_id}`. Verified with `uvicorn` + `curl`: all 200
against the local database, 503 with an explicit message when no database is
configured. No endpoint starts a job or accepts a file.

### Documentation

`CLIMATE_DATA_PROCESSING_ARCHITECTURE`, `CLIMATE_VARIABLE_DICTIONARY`,
`TEMPORAL_HARMONISATION`, `SPATIAL_PROCESSING_STANDARDS`,
`DATA_QUALITY_FRAMEWORK`, `DATA_PROVENANCE_AND_VERSIONING`,
`CLIMATE_INDICATORS_METHODS`, `PROCESSING_OPERATIONS_GUIDE`, this report, plus
README and status-register updates.

## C. Data processed

### NASA POWER daily — six Nyeri sites

| Field | Value |
| --- | --- |
| Dataset | `nasa-power-daily`, version `1991-01-01-2025-12-31` |
| Provider | NASA LaRC POWER (MERRA-2 / SRB derived) |
| Sites | Kieni, Mathira, Mukurweni, Nyeri Town, Othaya, Tetu |
| Variables | `PRECTOTCORR`, `T2M`, `T2M_MIN`, `T2M_MAX`, `RH2M`, `WS2M`, `ALLSKY_SFC_SW_DWN` |
| Temporal coverage | 1991-01-01 → 2025-12-31, 12 784 daily records per parameter per site |
| Spatial coverage | six points inside Nyeri County (EPSG:4326) |
| Original format | NASA POWER daily JSON, 2.02 MB per site |
| Output | validated daily series + 3 325 period products per site (JSON) and 19 950 rows in `climate_aggregates` |
| Processing | read → unit/spelling harmonisation → per-observation assessment → monthly, seasonal (MAM/OND) and annual aggregation |
| Quality | every variable passed; 100 % completeness; 0 missing, 0 invalid, 0 duplicates, 0 suspect |
| Limitations | reanalysis, not a gauge; 0.5 × 0.625° grid cell, not a ward measurement; no cross-check against observations |

Scientific spot checks (recomputed independently from the raw JSON):

| Check | Result |
| --- | --- |
| Kieni 1991-01 rainfall | 90.73 mm = sum of the 31 daily values |
| Kieni 1991 annual rainfall | 1 147.91 mm = sum of all 365 daily values |
| Kieni 1991 MAM rainfall | 427.29 mm, 92/92 days, `complete` |
| Kieni 1991-01 mean temperature | 16.95 °C, between the monthly min and max |

### Copernicus DEM GLO-30 — ward elevation

| Field | Value |
| --- | --- |
| Dataset | `copernicus-dem-glo30`, window `nyeri-dem-30m-window.tif` |
| Variables | `elevation` (m) |
| Coverage | Nyeri window, 2 545 × 2 354 pixels, EPSG:4326, 30.92 m |
| Output | `data/derived/nci-process/elevation/nyeri-wards.json`, 30 wards |
| Processing | pixel-centre zonal statistics per validated ADM3 ward (`nci_geo.raster`) |
| Quality | per-ward valid pixel count and coverage percentage retained |
| Limitations | a ward mean hides the terrain range; elevation is static, not a climate measurement |

Runtime: 6.25 s for all 30 wards.

## D. Test results

`cd services/climate-api && NCI_TEST_DATABASE_URL=… .venv/bin/python -m pytest -q`
→ **212 passed, 0 failed, 0 skipped** with the local PostGIS cluster available.

| Suite | Cases | Covers |
| --- | ---: | --- |
| `test_process_units.py` | 15 | K↔°C, m→mm, rate→depth, refusals, formula records |
| `test_process_temporal.py` | 24 | dekad month-end, leap years, seasons, sums/means/min/max, partial and missing periods, duplicates |
| `test_process_quality.py` | 14 | fill values, bounds, suspect retention, duplicate flagging, verdict rules |
| `test_process_spatial.py` | 10 | resampling by class, categorical summaries, resolution notes |
| `test_process_variables.py` | 10 | dictionary completeness, mapping integrity, refusal of unknown parameters |
| `test_process_products.py` | 14 | real POWER file: independent rainfall recomputation, seasonal boundaries, manifest reproducibility |
| `test_process_schema.py` | 10 | migration contract: tables, view, RLS, no write grants |
| `test_process_api.py` | 7 | dictionary, validation errors, honest 503 |
| `test_process_store_integration.py` | 2 | real database: idempotent run, product replacement, missing period stored as NULL, lineage self-edge rejected |

`bun run typecheck` passes. The Stage 3 suites still pass unchanged.

Genuine-data workflows verified: all six POWER files processed end to end and
loaded; the DEM ward product computed from the delivered raster. No synthetic
fixture is reported as a real-data result; the only synthetic payload is the
store integration test, labelled as such in its module docstring.

## E. Scientific limitations

1. **No gauge validation.** No Kenyan station series was acquired, so POWER
   values are unverified against ground truth.
2. **Coarse point samples.** Six sites sample 0.5 × 0.625° model cells. County or
   ward statements from them are model statements.
3. **Single reanalysis family.** All rainfall and temperature come from one
   MERRA-2-derived product; no satellite rainfall (CHIRPS/IMERG) was acquired, so
   no cross-product comparison is possible.
4. **No vegetation product.** Sentinel-2 exists only as a scene inventory; no
   pixels, no cloud mask, no NDVI.
5. **No anomaly, SPI or drought product.** The baseline framework is documented,
   not applied; the 1991–2020 normal is available but not declared.
6. **Ward coverage gap.** 98.89 % of the county has a ward polygon; 37.16 km²
   does not, so area aggregates are not county-complete.
7. **Hosted deployment blocked.** The Supabase project is reachable but has no
   schema; `NCI_DATABASE_URL` is still empty, so nothing in Stage 4 exists there.

## F. Operational instructions

```bash
cd services/climate-api
python -m nci_process.cli variables
python -m nci_process.cli power --path <power.json> --output <product>.json
python -m nci_process.cli elevation --dem <dem.tif> --adm3 <adm3.geojson> --output <product>.json
NCI_DATABASE_URL=... python -m nci_process.cli load --products <product>.json --manifest <product>.manifest.json
python -m nci_process.cli report --products <product>.json
```

Inspect: `select * from public.data_availability;`, or `GET /processing/runs`,
`/processing/products`, `/processing/quality/{run_id}`. Adding a dataset and
diagnosing failures are covered in `docs/PROCESSING_OPERATIONS_GUIDE.md` §6–§7.

## G. Next steps

| Priority | Work | Why |
| ---: | --- | --- |
| 1 | Apply migrations to Supabase and load Stage 3 + Stage 4 data there | Nothing is user-visible until the hosted database has a schema |
| 2 | Register the POWER and DEM editions as approved `dataset_versions` and create lineage edges | Products currently link a run, not an approved source version |
| 3 | Acquire CHIRPS (or IMERG with Earthdata credentials) and run a second rainfall pipeline | Only a second independent product makes validation possible |
| 4 | Ward-level rainfall through the Stage 3 zonal path, with resolution caveats enforced in the API | Required before any ward-level claim |
| 5 | Declare and implement a 1991–2020 baseline plus rainfall/temperature anomalies | Stage 5 scope; the framework exists |
| 6 | Sentinel-2 NDVI with cloud masking and masked-pixel fractions | Vegetation capability is currently empty |
| 7 | Public product pages and an admin run view | Stage 5/6 scope; the API is ready |

SPI remains out of scope until the conditions in
`docs/CLIMATE_INDICATORS_METHODS.md` §3 are met.
