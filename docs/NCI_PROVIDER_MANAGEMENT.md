# NCI Provider Management

**Stage 13 — Data provider administration**

This document describes the provider products the NCI platform can acquire,
how an administrator inspects and controls them, which licences and coverage
apply, and how credentials are handled. Provider records come from the service
register in `services/climate-api/nci_live/config.py`, stored schedules in
`live_sync_schedule`, and recorded health in `source_health`.

The console does not invent a provider, a status or a coverage claim. A product
that has never run reads `never_run`, not `healthy`.

---

## 1. Registered products

| Provider | Product | Kind | Native resolution | Cadence |
| --- | --- | --- | --- | --- |
| Open-Meteo | `open-meteo-forecast` | Forecast | Model grid (≈11 km ECMWF IFS / ICON); grid cell, not station | Hourly request, 72 h hourly horizon, 7-day daily aggregates |
| NASA POWER | `nasa-power-daily` | Observation | MERRA-2 grid cell (0.5° × 0.625°); point sample, not station | Daily, published with multi-day latency |

Both products sample the same six verified constituency centroids in Nyeri
County. Values describe a provider grid cell; they are not ward, farm or station
measurements.

### Open-Meteo variables

`temperature_2m`, `relative_humidity_2m`, `dew_point_2m`, `precipitation`,
`precipitation_probability`, `cloud_cover`, `wind_speed_10m`,
`wind_direction_10m`, `wind_gusts_10m`, `soil_moisture_0_to_10cm`,
`et0_fao_evapotranspiration`, `weather_code`.

### NASA POWER variables

`T2M`, `T2M_MAX`, `T2M_MIN`, `PRECTOTCORR`, `RH2M`, `WS2M`.

---

## 2. Licences and attribution

### Open-Meteo

- Licence: Open-Meteo data CC BY 4.0; API free for non-commercial use under
  Open-Meteo terms.
- Attribution shown in the console and on public surfaces: “Weather data by
  Open-Meteo.com (CC BY 4.0)”.
- Access class: `public_api`.

### NASA POWER

- Licence: NASA open data; attribution requested, no warranty.
- Attribution: “NASA POWER (NASA Langley Research Center)”.
- Access class: `public_api`.

Neither product requires a secret for the current public endpoints. Any future
credentialed product must be configured server-side; it must not be stored in a
`NEXT_PUBLIC_` variable, in browser storage or in an audit payload.

---

## 3. Credentials and secret handling

The provider console never reads, returns or displays credentials. The Python
service holds acquisition configuration in its own environment.

Relevant server-only variables:

| Variable | Use |
| --- | --- |
| `NCI_DATABASE_URL` | PostgreSQL connection for jobs, schedules and stored values. |
| `NCI_OPEN_METEO_MODEL` | Optional Open-Meteo model selection, default `best_match`. |
| `NCI_LIVE_HTTP_TIMEOUT` / `NCI_LIVE_HTTP_RETRIES` | Bounded acquisition timeouts and retries. |
| `NCI_USER_AGENT` | Identifies NCI to providers. |
| `NCI_COUNTY_CODE` | County scope, default `019` (Nyeri). |

Future credentialed sources use their own server-side variables, for example
`EARTHDATA_USERNAME`, `EARTHDATA_PASSWORD`, `CDSAPI_TOKEN`,
`COPERNICUS_CLIENT_ID` and `COPERNICUS_CLIENT_SECRET`. These belong in the
service environment or secret manager, never in the repository.

If a provider requires a credential, rotate it in the environment and restart
the service. Do not paste a credential into the console, an audit note or a
support ticket.

---

## 4. Provider page

`/admin/providers` shows one card per stored schedule. Each card contains:

- product and provider identity, display name and state (`enabled` or
  `disabled`);
- connection status from the latest stored health row, with `never_run` when no
  attempt exists;
- last attempt, last successful synchronisation, latest available data and next
  recorded run;
- update schedule in minutes;
- consecutive failures;
- access class and provider website;
- stored observation and forecast-run counts;
- licence and attribution text;
- geographic coverage and native resolution;
- available variables;
- **Synchronise now**, **Enable/Disable provider** and interval controls.

The counts use exact `HEAD` counts per provider product. A large observation
table is not silently truncated to the first page.

The register fallback matters: a product with no health row still shows its
registered display name, licence, attribution and website rather than a blank
or a schedule description.

---

## 5. Enabling and disabling

Disabling a product updates `live_sync_schedule.enabled` and stops new
acquisitions on the next worker pass.

- Stored observations, forecast runs, job history, source health and audit rows
  are retained.
- A manual synchronisation is refused for a disabled product.
- Re-enabling allows future acquisitions; it does not backfill missed history.
- Every change records the administrator and a note in `audit_logs`.

Enabling a product does not change its licence, its coverage or the scientific
meaning of its values.

---

## 6. Schedules and freshness

The schedule is stored in minutes and shown on the provider card and in
**Settings**. Current defaults are conservative:

- Open-Meteo: hourly (`60` minutes).
- NASA POWER: twice daily (`720` minutes), reflecting multi-day publication
  latency.

Freshness bands are operational labels, not data-quality verdicts:

| Band | Open-Meteo | NASA POWER |
| --- | --- | --- |
| Recent | 90 minutes | 36 hours |
| Delayed | 180 minutes | 72 hours |
| Stale | 720 minutes | 10 days |

The API validates an interval of 5–10,080 minutes. A disabled product must be
enabled before its interval can be changed.

---

## 7. Manual synchronisation

**Synchronise now** calls the real acquisition service, not a placeholder. The
service:

1. takes a PostgreSQL advisory lock for the provider product;
2. checks for a recent running job (20-minute window);
3. writes a job row with `trigger_source = manual` and `requested_by`;
4. fetches and validates provider data;
5. writes observations or a forecast run with provenance;
6. updates `source_health`;
7. closes the job as `succeeded` or `failed` with a bounded error summary.

If another run is active, the request is refused instead of creating a duplicate
ingestion. A failed attempt retains its error. A retry records
`trigger_source = retry` and preserves the original failure.

A transient remote-database SSL timeout was observed during Stage 13
verification; the retry succeeded and stored 5,184 observations and 336 forecast
values. That is one observed event, not a claim that the provider is always
available.

---

## 8. Connection status and failures

`source_health` is written after a real attempt. The console displays the latest
recorded result per provider product:

- `healthy` — the last request completed and passed validation;
- `failing` — the last request failed;
- `never_run` — no attempt is stored;
- `unknown` — a stored value the console does not recognise.

A failure card shows a safe error summary. Credentials, full URLs with tokens and
raw payloads are not displayed. Consecutive failures are counted from stored job
history.

The **System health** page additionally reports enabled products whose
`next_sync_at` is in the past. That is an overdue schedule, not proof that the
provider is down.

---

## 9. Coverage and scientific limits

- Coverage is Nyeri County at constituency level, using six verified centroids.
- Open-Meteo values are model grid cells at roughly 11 km; they are not station
  observations.
- NASA POWER values are MERRA-2 reanalysis grid cells at 0.5° × 0.625°; a
  reanalysis describes a grid cell, not a ward, farm or resident.
- Forecast values are numerical weather prediction output, not official warnings.
- Official warnings remain attributed to the issuing authority. NCI does not
  relabel a provider forecast as an official warning.

---

## 10. Onboarding a new provider

Before a provider is enabled:

1. Record its real product name, licence, attribution, access class, variables,
   temporal resolution and spatial resolution in the service register.
2. Confirm the licence permits the intended use and redistribution.
3. Add the credential to the server environment or secret manager, never the
   repository.
4. Add a disabled schedule and a product entry.
5. Run one controlled synchronisation and inspect the stored values, coverage,
   quality result and provenance.
6. Confirm the provider card shows the correct identity and licence.
7. Enable it only after verification.

An unregistered product cannot be toggled or synchronised through the console.
The API validates the provider and product slugs on the server.

---

## 11. API surface

Provider operations are served by the Python climate service behind the guarded
Next.js route:

| Method | Python route | Purpose |
| --- | --- | --- |
| `GET` | `/admin/providers` | Provider register joined to schedules, health and counts. |
| `PATCH` | `/admin/providers/{slug}` | Enable/disable with an audit note. |
| `POST` | `/admin/sync/{provider}` | Manual synchronisation. |
| `GET` | `/admin/health` | Provider and worker health summary. |

Every route requires `X-NCI-Admin-Key`. The browser reaches them only through
`/api/admin/operations` after the session guard has verified `system_admin`.

---

## 12. Related documents

- `NCI_DATA_OPERATIONS_GUIDE.md` — job lifecycle, retries and ingestion.
- `NCI_DATA_PROVIDER_REGISTRY.md` — the wider provider catalogue.
- `NCI_PROVIDER_ACCESS_AND_LICENSING.md` — licensing detail.
- `NCI_LIVE_DATA_ARCHITECTURE.md` — acquisition architecture.
- `NCI_ADMIN_GUIDE.md` — console entry and common tasks.
