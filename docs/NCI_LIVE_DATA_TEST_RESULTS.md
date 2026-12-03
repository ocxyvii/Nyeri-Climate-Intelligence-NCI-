# NCI Live Data Test Results

**Executed:** 1 December 2026, 03:30–03:50 EAT against the project-local PostgreSQL database and the running FastAPI/Next.js services.
**Principle:** a connector is only reported as working because a request returned data, rows were written, the API served them and the page rendered them. Compilation is not evidence.

---

## 1. Environment

| Item | Value |
| --- | --- |
| Database | PostgreSQL 16.10 + PostGIS 3.5, `127.0.0.1:55435/nci`, 20 migrations recorded |
| Climate API | `http://127.0.0.1:8787` (uvicorn, `NCI_DATABASE_URL` set) |
| Dashboard | `http://127.0.0.1:49310` (Next.js dev, `NCI_CLIMATE_API_URL=http://127.0.0.1:8787`) |
| Worker | `nci-live` from `services/climate-api/.venv` |

## 2. Ten-point verification per provider

### Open-Meteo (`open-meteo-forecast`)

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Endpoint accessible | **Pass** | `GET https://api.open-meteo.com/v1/forecast` → HTTP 200 |
| 2 | Response valid | **Pass** | JSON parsed; `hourly_units` present; `error` absent |
| 3 | Geographic coverage correct | **Pass** | 6 locations stored: kieni, mathira, mukurweni, nyeri-town, othaya, tetu; coordinates match `ST_Centroid` of the verified constituency polygons |
| 4 | Timestamps correct | **Pass** | Stored 2026-12-01 03:00 → 2026-12-04 02:00 EAT (72 h); UTC in database, Africa/Nairobi in UI |
| 5 | Variables and units correct | **Pass** | 12 variables; units `°C, %, mm, km/h, °, m³/m³, wmo code` read from the provider's own unit block |
| 6 | Data stored | **Pass** | 5,184 rows in `data_observations`, 336 in `forecast_values`, 1 run in `forecast_runs` |
| 7 | Data processed | **Pass** | Run registered as `automated`, valid window and horizon stored, metadata carries checksum and retrieval time |
| 8 | API returns it | **Pass** | `/live/forecast?location=kieni` → `hours 72 days 7 state fresh` |
| 9 | Frontend displays it | **Pass** | `/forecast` shows run issued "01 Dec 2026, 03:36 GMT+3", hourly table, seven-day table and freshness badge; `/` shows the live panel |
| 10 | Next sync scheduled | **Pass** | `source_health.next_sync_at = 2026-12-01 04:44:59 EAT` (interval 60 min) |

### NASA POWER (`nasa-power-daily`)

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Endpoint accessible | **Pass** | `GET https://power.larc.nasa.gov/api/temporal/daily/point` → HTTP 200 |
| 2 | Response valid | **Pass** | JSON with `properties.parameter`; no `messages` error block |
| 3 | Geographic coverage correct | **Pass** | same 6 constituency centroids |
| 4 | Timestamps correct | **Pass** | 2026-11-21 → 2026-11-26 (UTC days); later days returned `-999` and were dropped |
| 5 | Variables and units correct | **Pass** | 6 parameters; units `C, mm/day, %, m/s` from the provider's `parameters` block |
| 6 | Data stored | **Pass** | 216 rows, `value_kind = reanalysis`, `quality = final` |
| 7 | Data processed | **Pass** | Provider/product registered; job stats record 42 received / 30 fill values dropped per point |
| 8 | API returns it | **Pass** | `/live/observations?variable=PRECTOTCORR&location=kieni&limit=3` → 3 rows, latest 2026-11-26 03:00 EAT, unit `mm/day` |
| 9 | Frontend displays it | **Pass** | `/forecast` POWER panel lists 26 → 21 November with `REANALYSIS` label |
| 10 | Next sync scheduled | **Pass** | `next_sync_at = 2026-12-01 15:37:24 EAT` (interval 720 min) |

## 3. Failure handling

**Test:** run Open-Meteo with an invalid model name (`NCI_OPEN_METEO_MODEL=not-a-model`).

```text
status: failed
error: FetchError: provider rejected the request with HTTP 400:
       {"reason":"Invalid value: Cannot initialize MultiDomains from invalid string not-a-model","error":true}
```

| Expectation | Observed |
| --- | --- |
| Failure recorded with the provider's message | `data_sync_logs` level `error`; `source_health.last_error` populated |
| Health reflects failure | `open-meteo → failing`, `failure_count = 1` |
| Other provider unaffected | `nasa-power → healthy` |
| Retry scheduled sooner than normal | `next_sync_at` = attempt + 15 min |
| Recovery works | Next valid run → `healthy`, `failure_count = 0` |

**Missing data test:** `/live/observations?provider=nasa-power&variable=NDVI` → **404** with `No stored observation for nasa-power / NDVI. The provider may not have published this period yet; run the live worker to check.`

**Unknown location test:** `/live/forecast?location=nowhere` → 200 with empty hourly/daily arrays and `level: null`; the UI falls back to a real location instead of rendering an empty chart.

**Proxy allowlist:** `/api/live/nope` → **404**, confirming only the four read paths are forwarded.

## 4. Duplicate ingestion

Three consecutive Open-Meteo runs (two forced within the same hour window):

| Step | `data_observations` |
| --- | ---: |
| Before re-runs | 5,400 |
| After run 1 | 5,400 |
| After run 2 | 5,400 |

Rows are updated in place on `(provider, product, location, variable, observed_at)`. No duplicate was created.

## 5. Scheduling

`nci-live sync --due` immediately after both providers ran returned `[]`: neither interval had elapsed. `nci-live status` reports `next_sync_at` for both. The scheduler is database-driven; no browser timer is involved.

## 6. Unit and static checks

| Check | Result |
| --- | --- |
| `pytest tests/test_live_providers.py` | **7 passed** — URL construction, unit capture, null rejection, point-count mismatch, POWER fill rejection, freshness thresholds, provider-kind separation |
| `bun run typecheck` | Pass |
| `bun run build` | Pass |
| Migration `20261130000100_live_data_sync.sql` | Applied; 20 migrations recorded; 66 public tables |

## 7. What was not tested

- No sustained `nci-live loop` was left running; scheduling was verified through `--due`, `status` and `next_sync_at`.
- No provider outage at the network level was simulated; the 400 path covers failure, logging and recovery, not a total connection failure (the HTTP client's timeout/backoff branch is covered by code and settings, not by a live outage test).
- No KMD product was ingested: there is no authorised automated route.
- No additional source beyond Open-Meteo and NASA POWER was exercised; CHIRPS/IMERG/ERA5 remain unconfigured.
- The hosted Supabase database was not modified or tested.
- Dark theme, mobile layout and screen-reader traversal of the new forecast page were not checked.
