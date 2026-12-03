# NCI Live Data Architecture

**Status:** implemented and running (Stage 10)
**Service:** `services/climate-api/nci_live`
**Migration:** `supabase/migrations/20261130000100_live_data_sync.sql`

---

## 1. Position in the existing system

NCI already had a provider registry (`data_providers`, `datasets`, `dataset_versions`, `dataset_assets`, `ingestion_jobs`, `quality_reports`), a processing/analytics layer, and a read-only FastAPI boundary. The live layer adds the missing half: a **scheduled acquisition worker** and a **store for point values that arrive frequently**, without changing the scientific pipeline or the dashboard's architecture.

```
provider API ──► nci_live worker ──► PostgreSQL ──► FastAPI /live/* ──► Next.js proxy ──► pages
   (HTTPS)        (schedule,           (jobs,        (read-only,          (/api/live/*)     (/ and
                   retry, checksum,     observations, bounded,             allow-listed     /forecast)
                   idempotency)         runs, health) freshness)           params)
```

Nothing in the browser talks to a provider or holds a credential. Nothing in a request handler acquires data.

---

## 2. Components

| Component | File | Responsibility |
| --- | --- | --- |
| Settings | `nci_live/config.py` | DSN, timeouts, retries, user agent, provider identities, freshness thresholds |
| HTTP client | `nci_live/http.py` | One bounded request with exponential backoff, SHA-256 of the body, no retry on a 4xx |
| Provider parsers | `nci_live/providers/open_meteo.py`, `nasa_power.py` | `build_url()` and a pure `parse()` returning normalised point records |
| Store | `nci_live/store.py` | Jobs, logs, observations, forecast runs/values, health; every write idempotent |
| Orchestrator | `nci_live/sync.py` | Due check, execution, failure isolation, health update |
| Worker CLI | `nci_live/cli.py` | `sync`, `sync --due`, `status`, `loop` |
| Read API | `nci_live/api.py` | `/live/providers`, `/live/locations`, `/live/forecast`, `/live/observations` |
| Next proxy | `app/api/live/[...path]/route.ts` | Allow-listed path and parameter forwarding |
| Server loaders | `lib/live.ts` | Typed fetches and freshness mapping |
| Pages | `app/forecast/page.tsx`, `app/page.tsx` | Hourly, 7-day, observations, provider health |

---

## 3. Data model added

Additive only; existing scientific tables are untouched except one enum value.

| Table | Purpose | Key |
| --- | --- | --- |
| `live_sync_schedule` | Interval per provider product, enable flag | `(provider_slug, product_slug)` |
| `data_sync_jobs` | One row per attempt with checksum, counts, error, stats | `(provider_slug, product_slug, idempotency_key)` unique |
| `data_sync_logs` | Append-only job log | `job_id` |
| `data_observations` | Point values from any provider | `(provider_slug, product_slug, location_slug, variable, observed_at)` unique |
| `source_health` | Latest health, attempt, success, data time, next sync, failures | `(provider_slug, product_slug)` |

Forecasts reuse the existing `forecast_products`, `forecast_runs` and `forecast_values`. A new enum value `automated` marks a machine-ingested run: it carries no named human publisher and is not equivalent to a `published` run, which still requires `published_by` and `published_at`. `forecast_run_is_public()` was extended to include `automated` so the browser role can read these runs, consistent with them being clearly labelled provider output.

`data_observations` records:

```text
provider_slug, product_slug, location_slug, admin_area_id, latitude, longitude,
variable, unit, observed_at, value, value_kind(observation|forecast|reanalysis),
quality(reported|preliminary|final|flagged|suspect), source_url, retrieved_at, job_id
```

`value_kind` is the line between a forecast and an observation. Nothing labels a model value as an observation.

---

## 4. Idempotency and duplicate control

- A job is keyed by `provider:product:<run window>`. Re-running inside the same window updates that job rather than creating a second one.
- Observations upsert on `(provider, product, location, variable, observed_at)`. Re-ingesting the same forecast hour updates the value in place.
- Forecast runs are unique on `(product_id, run_label)`; their `forecast_values` are replaced for that run only, never for other runs.
- Measured effect: three consecutive Open-Meteo syncs left `data_observations` at **5,400** rows (5,184 forecast + 216 POWER).

Known consequence: because a retry within the same window reuses the job row, the job's final `status` overwrites a failed attempt. The failure itself is retained in `data_sync_logs` (2 error rows are present from the deliberate 400 test) and in `source_health.last_error`, but the job list shows the latest outcome only. This is documented rather than hidden.

---

## 5. Failure isolation and retry

- Each provider runs inside its own `try` in `run_due()`; one failure cannot stop the other.
- On failure: the job is marked `failed`, the error is written to `data_sync_logs` and `source_health.last_error`, health becomes `failing`, `failure_count` increments, and `next_sync_at` is set 15 minutes ahead instead of the normal interval.
- Verified: an invalid model name produced HTTP 400 from Open-Meteo; NASA POWER health stayed `healthy`, Open-Meteo became `failing` with the provider's own message; the next successful run reset `failure_count` to 0.

---

## 6. Time and freshness

- All timestamps are stored `timestamptz` (UTC instants).
- The UI formats every time in **Africa/Nairobi** with the GMT+3 label.
- Freshness is derived, not hard-coded. For each provider the state is a function of the age of the latest data and the provider's thresholds:

| State | Open-Meteo (hourly) | NASA POWER (daily, lagged) |
| --- | --- | --- |
| Fresh | ≤ 90 min | ≤ 36 h |
| Recently updated | ≤ 3 h | ≤ 72 h |
| Delayed | ≤ 12 h | ≤ 10 days |
| Stale | > 12 h | > 10 days |
| Failed | last attempt failed | last attempt failed |
| Not configured | no health row / no data | same |

For a forecast, `latest_data_at` is the run's retrieval time, not its furthest valid hour — a forecast always extends into the future and would otherwise always look fresh.

---

## 7. Geographic handling

- Locations are read from `admin_areas` at load time: the **six constituency centroids** of county `019` computed with PostGIS `ST_Centroid`.
- Wards are not used as forecast locations. A ward centroid is a point inside a polygon; presenting one grid-cell value as the whole ward would overstate precision.
- The county itself is held in `counties`, not as an `admin_areas` row, so it is not in the live location list. This is stated on the forecast page.
- Every observation stores the requested coordinates and the value kind; the forecast page names the native resolution (≈11 km model grid, MERRA-2 grid cell).
- No value is interpolated, downscaled or assigned to a ward.

---

## 8. Scheduling

See `NCI_DATA_SYNC_CONFIGURATION.md`. In short: intervals live in the database, the worker computes due providers from `source_health.last_attempt_at`, and `nci-live loop` polls. There is no browser timer anywhere in the path.

---

## 9. Security and access

- The Python worker connects with the server-side DSN (`NCI_DATABASE_URL`); it is never exposed to the browser.
- RLS on the new tables: `anon`/`authenticated` may read schedules, observations and health; job rows and logs are staff-only; all writes are service-role only.
- The Next.js proxy forwards only four read paths and a fixed parameter allowlist; it cannot start a sync.
- No API key is required by either integrated provider. No secret is stored in the repository.

---

## 10. What the layer deliberately does not do

- It does not compute, bias-correct, interpolate or downscale a provider value.
- It does not present a model forecast as a KMD product or as an observation.
- It does not fill a provider's unpublished tail (NASA POWER's recent days are absent, not zero).
- It does not auto-approve datasets or models. A live value is displayed; it does not enter the scientific indicator pipeline.
