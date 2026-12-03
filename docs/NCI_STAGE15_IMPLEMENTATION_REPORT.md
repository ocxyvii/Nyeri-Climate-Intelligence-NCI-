# NCI Stage 15 — Implementation Report

**Platform:** Nyeri Climate Intelligence (NCI)
**Stage:** 15 — World-class climate intelligence product implementation
**Date of record:** 2026-12-03
**Status:** Implemented with documented limitations. NCI is **not** a national meteorological service, **not** scientifically validated, and **not** operationally authoritative for warnings.

---

## 1. What this stage did

Stage 15 was run as a product-completion pass over the existing Stages 1–14 platform, not as a rebuild. The work followed the required process:

1. Audit the actual repository, database, APIs and prior deliverables.
2. Record defects and missing capabilities.
3. Correct the critical, safely correctable issues.
4. Integrate existing working services rather than duplicate them.
5. Test against real stored data.
6. Document what remains blocked and why.

The repository already contained a substantial product: 45 application routes, 13 administration pages, a FastAPI service with 13 routers, 82 database tables with 120 row-level-security policies, a verification engine, six Stage 14 reports and 119 documents. Stage 15 therefore concentrated on the public product experience and on making existing data visible and correctly labelled.

---

## 2. Defects found in the audit

| # | Defect | Evidence | Severity |
|---|--------|----------|----------|
| D1 | The home page's monitoring-point picker changed the analytical series but the live forecast stayed fixed on `nyeri-town`. Selecting "Mathira" still showed Nyeri Town's model values. | `app/page.tsx` called `loadForecast("nyeri-town")` unconditionally. | Critical (wrong location shown) |
| D2 | The seven-day forecast, today's summary and hourly outlook existed only on `/forecast`, not on the home page. | Home page rendered only run metadata and a 24-hour rain sum. | High |
| D3 | "Active NCI alerts" on the home page was hardcoded to `0`. | Literal `<Badge tone="muted">0</Badge>`, independent of stored alerts. | High (false statement) |
| D4 | The forecast page labelled wind in `km/h` while the provider had been changed in Stage 14 to store `m/s`. The unit label was hardcoded. | `formatNumber(...)} km/h` in `app/forecast/page.tsx`; stored unit after resync is `m/s`. | Critical (unit misstatement) |
| D5 | Dew point, cloud cover, gusts, pressure and UV were stored or requested but not displayed. | Provider request/hours payload versus table columns. | Medium |
| D6 | No pressure or UV variables were requested from the provider at all. | `HOURLY_VARIABLES` tuple. | Medium (feature gap) |
| D7 | Recent rainfall (NASA POWER reanalysis) appeared only on `/forecast`, never on the home page. | Home page had no observation panel. | Medium |
| D8 | The insight engine had never run against the current database, so the home page and `/insights` reported no active insight. | `/insights/summary` returned `last_run: null`, `by_category: []`. | High (empty product area) |
| D9 | The risk layer returned no drought, agriculture or coverage rows in this database. | `/risk/drought`, `/risk/agriculture` returned `items: []`; `/risk/coverage` returned `sites: [], latest_run: null`. | Critical (see gap register) |
| D10 | The live forecast had gone stale (run 2026-12-02T00:33Z, age ≈ 24 h) with no scheduled worker running. | `/live/forecast` freshness `stale`, `age_minutes 1449.9`. | High |

---

## 3. Changes made

### 3.1 Backend — live provider (Open-Meteo)

- `services/climate-api/nci_live/providers/open_meteo.py`
  - Added hourly `surface_pressure` and `uv_index` to the request and parser.
  - Added daily `uv_index_max`.
- `services/climate-api/nci_live/config.py`
  - Registered the new variables in the provider specification and updated the declared temporal resolution.

No table or column was added: `data_observations.variable` is free text and the forecast value store accepts the new names. The change is additive and does not alter existing rows.

### 3.2 Data refresh (real, not simulated)

A forced synchronisation was executed against the live Open-Meteo API:

```
nci-live sync --provider open-meteo --force
status: succeeded
job_id: 5bab6e8d-73ea-4c2a-9b2a-eaff78b3fd98
observations_written: 6048
forecast_values_written: 378
latest_data_at: 2026-12-03T00:44:36Z
```

This also **closed the Stage 14 unit warning** for new data: wind speed and gusts are now stored in `m/s` (observed range 0.25–3.43 m/s and 0.8–7.4 m/s), not `km/h`. Historically stored `km/h` rows were retained and remain flagged, as required by the Stage 14 rule against rewriting provider data.

### 3.3 Home page — public climate intelligence

`app/page.tsx` now:

- Resolves the selected monitoring point to its live location slug (name match against `/live/locations`), so the picker drives both the analytical record and the live forecast.
- Adds a **Today at {area}** panel with maximum and minimum temperature, rainfall total, rainfall probability, maximum gust and conditions.
- Adds a **Next 12 hours** table (time, temperature, rain, probability, wind, conditions).
- Adds a **Seven-day outlook** table (min, max, rain, rain chance, UV, conditions).
- Adds a **Recent rainfall** panel backed by NASA POWER daily reanalysis, with an explicit unavailable state when no observation is stored.
- Adds an **Active warnings and alerts** panel that counts only alerts in `approved`/`published` state whose `valid_to` is in the future. It renders `0` only because the single stored alert is expired, and states that an empty list is not evidence of safety.
- Replaces the hardcoded alert count in the existing "Early warnings" panel with the same computed value.
- Titles the page for the selected area and discloses provider, model, issue time, retrieval time, spatial resolution, licence and quality status under each live panel.

### 3.4 Forecast page — weather experience and units

`app/forecast/page.tsx` now:

- Reads wind and gust units from the stored payload instead of hardcoding them. The `km/h` misstatement is removed.
- Adds dew point, gust, cloud cover, UV index and surface pressure columns to the hourly table.
- Adds UV to the seven-day table.
- Adds a "Retrieved" summary statistic with quality status and temporal resolution.

### 3.5 Insight engine

`nci-insights generate` was executed against stored analytical evidence:

```
rules_evaluated: 25
insights_written: 6
rules_skipped: 19
evidence_rows: 18
finished_at: 2026-12-03T00:54:11Z
```

Six active insights now exist (5 rainfall, 1 temperature, all severity `low`). Nineteen rules were skipped with recorded reasons — for example no soil-moisture series, no vegetation pixels, no evapotranspiration series for SPEI. A skipped rule is not a pass.

### 3.6 Shared formatting

`lib/format.ts` gained `formatTime` and `formatDayName`, used by the hourly and daily product tables. All times render in Africa/Nairobi; stored timestamps remain UTC.

---

## 4. Verified behaviour

| Check | Command | Result |
|-------|---------|--------|
| TypeScript typecheck | `bun run typecheck` | exit 0 |
| Production build | `bun run build` | exit 0, 45 routes compiled |
| Provider and verification tests | `pytest tests/test_live_providers.py tests/test_verification.py` | 18 passed |
| Home page render (real data) | `GET /` | HTTP 200, 262 KB; sections "Today at Kieni", "Next 12 hours", "Seven-day outlook", "Recent rainfall", "Active NCI alerts" present |
| Forecast page render | `GET /forecast?location=kieni` | HTTP 200; 96 occurrences of `m/s`, 0 of `km/h`; dew point, gust, UV, pressure columns present |
| Live payload units | `GET /live/forecast?location=nyeri-town` | 14 hourly variables × 72 hours; wind `m/s`; pressure `hPa`; UV present; daily `uv_index_max` present |
| Insight summary | `GET /insights/summary` | 6 active insights, run `e70ac0b8…`, status `succeeded` |

The full results, including endpoints and empty states, are in `NCI_STAGE15_TEST_REPORT.md`.

---

## 5. What is genuinely operational

- Administrative boundaries (county, constituency, ward) with validated geometry.
- Open-Meteo model forecast at six constituency centroids, 72 hourly + 7 daily, refreshed on demand.
- Stored analytical indicators from validated daily rainfall and temperature (monthly, seasonal, annual, anomalies, SPI, extremes).
- Insight generation from stored indicators with evidence and skipped-rule reasons.
- Verification engine and its public summary.
- Administration console with server-side role checks, audit log and RLS.

## 6. What is not operational, and is not presented as operational

- **No station observations.** No KMD, county or automatic weather station feed exists. Every "current" value is a model value for the current hour.
- **No official warnings.** The KMD feed is not integrated; the interface states this on the home page, `/warnings` and `/alerts`.
- **No active NCI alert.** One stored alert exists and is expired; it is a Stage 13 lifecycle test record, labelled as such.
- **No risk-layer rows in this database.** Drought, agriculture and coverage endpoints return empty lists, so those pages render unavailable states rather than numbers.
- **No NASA POWER observations.** The provider is enabled but has never run; recent-rainfall panels state that no value is stored.
- **No climate raster, vegetation or soil-moisture layers.** The map draws boundaries only and the layer register says why.
- **No sunrise/sunset, visibility or "feels like" values.** Open-Meteo supplies them, but they are not in the stored variable set and are not displayed as if they were.

## 7. Honest product assessment

The public product now behaves like a coherent climate-intelligence product for the data NCI actually holds: it shows a selected area's model forecast, its seven-day outlook, the stored climate record, recent reanalysis where available, active alerts where any exist, and the provenance of each value.

It does **not** yet meet the completeness of a national meteorological service, and nothing in this stage claims that it does. The binding constraints are data, not interface: no observations, no official warning feed, no risk-engine outputs in the current database, and no satellite or soil-moisture products. Those are recorded in `NCI_PRODUCT_GAP_REGISTER.md` with the specific action each requires.
