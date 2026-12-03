# NCI Product Gap Register — Stage 15

**Date:** 2026-12-03
**Scope:** Gaps that prevent NCI from being a complete climate-intelligence product for Nyeri County.
**Status vocabulary:** **Closed** (fixed and verified this stage) · **Open** (no fix attempted) · **Blocked** (requires a third party, agreement or data NCI does not hold).

A gap is listed with the evidence that established it. No gap is closed by adding an interface.

---

## 1. Closed in Stage 15

| ID | Gap | Evidence before | Fix | Verification |
|---|---|---|---|---|
| G-01 | Home page picker did not change the live forecast location | `loadForecast("nyeri-town")` unconditionally | Resolve site name to live slug; pass to forecast and observation loaders | `/` rendered "Today at Kieni" and forecast link `location=kieni` |
| G-02 | Home page lacked today, hourly and seven-day outlook | Only run metadata and a 24-hour rain sum | Added three product panels driven by the daily/hourly payload | `/` HTTP 200 with all three sections |
| G-03 | Active alert count hardcoded to `0` | Literal `0` in two panels | Computed from alert status and validity | Home shows 0 with reason (expired alert), not a literal |
| G-04 | Forecast page stated wind in `km/h` while storage moved to `m/s` | Hardcoded `km/h` label | Read unit from payload | `/forecast` contains 96 `m/s`, 0 `km/h` |
| G-05 | Dew point, cloud, gust, UV and pressure were not displayed | Columns absent | Added to hourly and daily tables | Headers and values present |
| G-06 | Pressure and UV were not acquired | Provider request omitted them | Added hourly `surface_pressure`, `uv_index`; daily `uv_index_max` | Sync wrote 6,048 observations; payload shows `hPa` and UV |
| G-07 | Recent rainfall absent from home | Panel only on `/forecast` | Added reanalysis panel with unavailable state | Rendered; states provider never ran |
| G-08 | Insight engine had never run in this database | `/insights/summary` `last_run: null` | Ran `nci-insights generate` | 6 insights, 25 rules evaluated, 19 skipped with reasons |
| G-09 | Live forecast was 24 hours stale | `age_minutes 1449.9` | Forced Open-Meteo sync | Freshness `fresh`, age 0.5 min, run `2026-12-03T00:44:36Z` |
| G-10 | Stage 14 wind-unit warning remained for new data | Stored `km/h` | Provider request plus verified resync | Stored wind and gust now `m/s` |

---

## 2. Open — critical

### G-11 Risk-layer outputs are absent from the current database

- **Evidence:** `/risk/drought?site=Kieni` → `{"items":[],"total":0}`; `/risk/agriculture?site=Kieni` → `{"items":[],"total":0}`; `/risk/coverage` → `{"sites":[],"latest_run":null}`.
- **Impact:** `/drought` and `/agriculture` render unavailable states; the home alert-gate panel shows "Gate state not stored"; risk coverage cannot disclose which areas are well observed.
- **Why it matters:** These are core Stage 15 product areas (C, E, F). The analytical indicators exist; the risk run that derives drought and agriculture rows from them has not been executed in this database.
- **Required action:** Run the risk monitor against staged processing products and persist the run (`nci-risk monitor --product … --persist`). The CLI accepts product file paths; no local product bundle exists in `services/climate-api/data`, so the export step from the processing layer must be established first.
- **Blocking dependency:** none external; internal pipeline wiring.
- **Owner action:** data engineering.

### G-12 No observation source

- **Evidence:** NASA POWER provider health `never_run`, `observation_count: 0`; no station provider registered.
- **Impact:** No value on the platform is a measurement. "Current conditions" is a model value for the current hour.
- **Required action:** Execute the NASA POWER provider (reanalysis, not observation) at minimum; pursue a KMD or county AWS agreement for true observations.
- **Blocking dependency:** KMD agreement for station data; NASA POWER is available now but has never been scheduled.
- **Owner action:** partnerships plus data engineering.

### G-13 No official warning feed

- **Evidence:** `/official-warnings` empty; every warning surface states "not integrated".
- **Impact:** NCI cannot display an authoritative warning; users must consult KMD directly.
- **Required action:** Formal KMD feed or agreement. Until then the separation must remain explicit.
- **Blocking dependency:** institutional agreement.
- **Owner action:** institutional lead.

---

## 3. Open — high

### G-14 Manual synchronisation only

- **Evidence:** forecast reached 24 hours stale; freshness recovered only after a forced sync.
- **Impact:** the product silently becomes stale between manual runs; the interface labels it, but no one is notified.
- **Required action:** run `nci-live loop` (or an equivalent scheduler) under supervision, with alerting on failure. Stage 14 freshness monitoring already detects the condition.
- **Owner action:** operations.

### G-15 No weekly or year-to-date rainfall indicator

- **Evidence:** indicator set exposes monthly, seasonal and annual; no weekly or YTD series was found in the interface.
- **Impact:** requirement C is partially met.
- **Required action:** add both indicators in the analytics registry with defined complete-period rules, then expose them.
- **Owner action:** analytics.

### G-16 No sunrise/sunset

- **Evidence:** not requested; `data_forecast_values.value` is numeric.
- **Impact:** weather experience is incomplete relative to mature services.
- **Required action:** decide storage for ISO time strings (text column or minute-offset integer) before requesting the field.
- **Owner action:** backend plus schema.

### G-17 Map has no climate layer or time selector

- **Evidence:** layer register marks every climate raster "not served"; no date control exists.
- **Impact:** requirement D is largely unmet; the map is a boundary explorer, not a climate map.
- **Required action:** produce a real gridded product (not interpolation of six points) and register it as a raster layer with a time dimension.
- **Owner action:** geospatial.

### G-18 No vegetation or soil-moisture products

- **Evidence:** Sentinel-2 inventory only; ERA5-Land not acquired; insight engine records both as skipped with reasons.
- **Impact:** agricultural and environmental monitoring are limited to rainfall and temperature.
- **Required action:** acquire ERA5-Land soil moisture and produce a cloud-masked NDVI/EVI composite with a documented method.
- **Owner action:** remote sensing.

### G-19 Forecast comparison has no independent models running

- **Evidence:** `/forecast/summary` lists the default Open-Meteo product; `/forecast/models` registers ECMWF IFS and others but multi-model ingest has not been run for this window.
- **Impact:** no model spread or disagreement product; single-model outlook only.
- **Required action:** run `nci-forecast ingest` for the registered models and verify `/forecast/compare` shows spread.
- **Owner action:** forecasting.

---

## 4. Open — medium

| ID | Gap | Evidence | Action |
|---|---|---|---|
| G-20 | Wind direction stored but not displayed | hourly payload has `wind_direction_10m`; table has no column | Add a direction column with degrees and cardinal label |
| G-21 | Daily temperature extremes not exposed as a series | monthly min/max only | Add daily Tmax/Tmin series to the temperature page |
| G-22 | Agricultural bulletins and drought reports are not separate documents | reports are rainfall/temperature briefs | Add report templates after G-11 is closed |
| G-23 | No page-level performance measurement | build only | Record server response times for the six primary pages |
| G-24 | No accessibility audit | semantic markup only | Run an accessibility review; fix findings |
| G-25 | No mobile viewport verification | responsive classes only | Verify at 360 px and 768 px |
| G-26 | Forecast page shows 72 hours, not a full nowcast | provider horizon | Accept and label, or add a nowcasting source |

---

## 5. Blocked — external

| ID | Gap | Blocking dependency |
|---|---|---|
| G-27 | Station observations | KMD or county AWS data-sharing agreement |
| G-28 | Official warnings | KMD warning feed or formal agreement |
| G-29 | Hydrological drought and flood monitoring | Streamflow/groundwater data; no hydrological observations held |
| G-30 | Crop-specific advice | Verified crop calendar, crop distribution, variety requirements (KALRO/county) |
| G-31 | Sub-county administrative boundaries | A validated sub-county boundary source; current hierarchy is county → constituency → ward |

---

## 6. Reported by the operator (not yet analysed)

The operator reported that a newly created Supabase user cannot reach the administration area, and that a changed password for `africaomnitrust@gmail.com` is not accepted.

- The application performs magic-link authentication (`signInWithOtp`), not password authentication. A password changed in Supabase therefore cannot be what the login form validates.
- Administration requires `profiles.role = 'system_admin'` and `is_active = true`; a user created directly in Supabase Auth has no profile row and will be refused with "This account is inactive or has no NCI profile."
- This is recorded here as an unresolved operational gap. It was not diagnosed or changed during Stage 15 and must be handled as its own task.

---

## 7. Priority order

1. **G-11** risk-layer run — restores drought, agriculture and coverage surfaces.
2. **G-12 / G-14** acquire NASA POWER and schedule synchronisation — removes stale and empty live states.
3. **G-13 / G-27** institutional data agreements — the only path to observations and official warnings.
4. **G-17 / G-18** real gridded, vegetation and soil-moisture products — the map and agricultural product depend on them.
5. **G-15 / G-19 / G-16** indicator, multi-model and astronomical completeness.
6. **G-20 – G-26** interface completeness and assurance.
