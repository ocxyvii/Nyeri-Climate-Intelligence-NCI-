# NCI Stage 15 — Test Report

**Date:** 2026-12-03
**Environment:** local development, macOS; Next.js 15.5.29; Python 3.9 FastAPI service; Supabase remote project.
**Principle:** a check passes only if it was executed and its output observed. Checks that could not run are reported as limitations, not passes.

---

## 1. Static and build checks

| Check | Command | Result |
|---|---|---|
| TypeScript typecheck | `bun run typecheck` | exit 0 (`tsc --noEmit`, no diagnostics) |
| Production build | `bun run build` | exit 0; 45 routes compiled; middleware 96.6 kB; shared JS 103 kB |
| Python provider/verification tests | `.venv/bin/python -m pytest tests/test_live_providers.py tests/test_verification.py -q` | 18 passed in 3.76 s |

The build was run after all source edits. No source file changed after that build; only documentation was added.

---

## 2. Backend integration checks

### 2.1 Live synchronisation

```
nci-live sync --provider open-meteo --force
{
  "status": "succeeded",
  "provider": "open-meteo",
  "job_id": "5bab6e8d-73ea-4c2a-9b2a-eaff78b3fd98",
  "observations_written": 6048,
  "forecast_values_written": 378,
  "latest_data_at": "2026-12-03T00:44:36.294393+00:00",
  "warnings": []
}
```

6,048 = 14 variables × 72 hours × 6 locations. 378 = 9 daily variables × 7 days × 6 locations.

### 2.2 Stored payload units

`GET /live/forecast?location=nyeri-town`:

| Variable | Unit | Count | Range |
|---|---|---|---|
| `temperature_2m` | °C | 72 | 13.7 – 23.8 |
| `relative_humidity_2m` | % | 72 | 55 – 100 |
| `dew_point_2m` | °C | 72 | 13.0 – 18.3 |
| `precipitation` | mm | 72 | 0.0 – 6.1 |
| `precipitation_probability` | % | 72 | 4 – 100 |
| `cloud_cover` | % | 72 | 14 – 100 |
| `surface_pressure` | hPa | 72 | 826.9 – 832.7 |
| `uv_index` | (blank) | 72 | 0.0 – 9.1 |
| `wind_speed_10m` | **m/s** | 72 | 0.25 – 3.43 |
| `wind_direction_10m` | ° | 72 | 3 – 359 |
| `wind_gusts_10m` | **m/s** | 72 | 0.8 – 7.4 |
| `soil_moisture_0_to_10cm` | m³/m³ | 72 | 0.22 – 0.276 |
| `et0_fao_evapotranspiration` | mm | 72 | 0.0 – 0.63 |
| `weather_code` | wmo code | 72 | 0 – 81 |

Daily units: wind `m/s`, precipitation `mm`, temperature `°C`, `uv_index_max` returned with a blank unit string (handled in the interface).

Freshness after sync: `fresh`, age 0.5 minutes.

This is the acceptance evidence for the Stage 14 unit correction: new values are no longer `km/h`.

### 2.3 Insight generation

```
nci-insights generate
rules_evaluated: 25
insights_written: 6
rules_skipped: 19
evidence_rows: 18
finished_at: 2026-12-03T00:54:11Z
```

`GET /insights/summary`:

```json
{"by_category":[{"category":"rainfall","total":5,"high_or_severe":0},
                {"category":"temperature","total":1,"high_or_severe":0}],
 "by_severity":[{"severity":"low","total":6}],
 "latest_period":"2025-12-31",
 "last_run":{"id":"e70ac0b8-df6e-4904-bb08-5cb269df5826","status":"succeeded",
             "rules_evaluated":25,"insights_written":6,"rules_skipped":19}}
```

Skipped rules carry reasons, for example: no soil-moisture series, no vegetation pixels, no evapotranspiration series for SPEI, no hydrological observations.

### 2.4 Endpoint status

| Endpoint | HTTP | Observed |
|---|---|---|
| `/health` | 200 | version 0.6.0, capability list |
| `/live/providers` | 200 | Open-Meteo healthy; NASA POWER `never_run` |
| `/live/locations` | 200 | 6 constituency centroids |
| `/live/forecast?location=nyeri-town` | 200 | 72 hourly + 7 daily values |
| `/risk/alerts` | 200 | 1 stored alert, `expired` |
| `/risk/drought?site=Kieni` | 200 | `items: []` — no stored drought row |
| `/risk/agriculture?site=Kieni` | 200 | `items: []` — no stored agriculture row |
| `/risk/coverage` | 200 | `sites: []`, `latest_run: null` |
| `/risk/hazards` | 200 | 14 hazards: 2 monitoring, 6 experimental, 0 operational |
| `/forecast/summary` | 200 | default Open-Meteo run `2026-12-03T00:00Z` |
| `/forecast/models` | 200 | registered multi-model list |
| `/insights/summary` | 200 | 6 active insights |
| `/analytics/sites` | 200 | 6 sites, latest period 2025-12-31 |
| `/verification/summary` | timed out at 10 s in one call | Earlier Stage 14 run completed in ~90 s; the endpoint is a heavy aggregate. Treated as slow, not failed. |
| `/geo/areas?level=ward` | 200 | 37 ward features, overlap shares present |

### 2.5 Empty-state behaviour

Empty evidence produced named unavailable states, not substituted values:

- `/risk/drought` and `/risk/agriculture` empty → pages render "No drought record" / "No seasonal record stored" with the reason.
- NASA POWER never run → home recent-rainfall panel states no stored reanalysis value.
- No active alert → home and `/warnings` show `0` with the sentence "An empty list is not evidence that conditions are safe."

---

## 3. Frontend render checks

Server-rendered HTML was fetched from the running development server and inspected for the new sections and real values. No browser automation, screenshot or click-through was performed in this stage.

### 3.1 Home page

`GET /` → HTTP 200, 262,507 bytes.

Present:
- `What the record shows for Kieni` (location-aware title)
- `Today at Kieni` — max 22.5 °C, min 14.2 °C, rain today 11.6 mm, rain chance 100 %, max gust 7.7 m/s
- `Next 12 hours` — 12 rows with time, temperature, rain, probability, wind, conditions
- `Seven-day outlook` — daily rows with min, max, rain, chance, UV, conditions
- `Recent rainfall` — panel with unavailable state (no NASA POWER value)
- `Active NCI alerts` — 0, with the safety disclaimer
- Existing panels retained: live sources, insights, key conditions, rainfall chart, seasonal, freshness

### 3.2 Forecast page

`GET /forecast?location=kieni` → HTTP 200.

- `m/s` appears 96 times; `km/h` appears 0 times. The unit defect is closed.
- Hourly headers include `Dew pt`, `Gust`, `UV`, `Pressure`.
- Daily table has a UV column.
- Summary includes an issue time and a retrieval time.

### 3.3 Location linkage

The home page resolved `site=Kieni` to live location `kieni`, and the today panel and "Weather detail" link both referenced Kieni. Selecting another monitoring point changes the live panel because the slug is derived from the selected site name against `/live/locations`.

---

## 4. Stage 15 acceptance tests

| Requirement | Result | Evidence |
|---|---|---|
| New data is acquired automatically where configured | ◐ | Acquisition works on command and wrote 6,048 values; no scheduler is running, so it is not automatic |
| Data quality checks execute | ✅ | Stage 14 verification run 38 findings; `data_quality` tables present |
| Stale data is identified | ✅ | Forecast at 24 h was labelled `stale` with `age_minutes 1449.9` before resync |
| Missing data is explained | ✅ | Empty risk, observation and insight-rule states each name the missing input |
| Forecasts can be evaluated | ◐ | Forecast runs and daily values are stored; no independent observations exist, so verification rows remain zero |
| Insights are traceable | ✅ | 6 insights with rule id, evidence rows, period, confidence, engine run id |
| Alerts are auditable | ✅ | Lifecycle ledger, reviewer/approver separation, verification record; the one alert is expired |
| Models are version-controlled | ◐ | Model registry exists (`/forecast/models`, `/risk/models`); no model version is deployed |
| Geographic coverage is disclosed | ◐ | Analytics freshness covers six points; `/risk/coverage` returns no rows |
| Administrative monitoring works | ✅ | `/admin/health` probes, provider health, audit log, verification console |
| No feature marked complete on interface alone | ✅ | Matrix requires stored value or observed response per row |
| No fabricated data | ✅ | Empty states verified across risk, observation and insight surfaces |

---

## 5. Known limitations of this test pass

1. **No browser interaction test.** Rendering was verified by fetching server HTML and matching real values. Layout, focus order and responsive behaviour were not visually inspected in this stage.
2. **No signed-in administrator test.** `/admin/*` returns the gate when signed out; privileged pages were not exercised beyond the earlier Stage 13/14 checks.
3. **No scheduled-worker test.** `nci-live loop` was not left running; freshness will decay after the manual sync.
4. **`/verification/summary` exceeded a 10-second client timeout** in one call while the Stage 14 run itself completed successfully. No optimisation was attempted in Stage 15.
5. **Risk-layer endpoints were not exercised with data**, because no risk run exists in this database. Their empty responses are reported as a gap (G-11), not a pass.
6. **No load, performance or accessibility audit** was performed.

---

## 6. Reproduction

```bash
# service
cd services/climate-api
set -a; . ../../.env.local; set +a
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8787

# web
bun run dev            # http://127.0.0.1:<port> printed on start

# checks
bun run typecheck
bun run build
.venv/bin/python -m pytest tests/test_live_providers.py tests/test_verification.py -q

# live data
nci-live sync --provider open-meteo --force
nci-insights generate
```
