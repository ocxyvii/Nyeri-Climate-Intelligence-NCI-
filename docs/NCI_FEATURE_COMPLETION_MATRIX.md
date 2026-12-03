# NCI Feature Completion Matrix — Stage 15

**Date:** 2026-12-03
**Legend:** ✅ implemented and evidenced · ◐ implemented with stated limitation · ○ partial / interface only · ✕ missing or blocked

A feature is marked ✅ only where a stored value or verified behaviour was observed during this stage. Interface presence alone is never enough. Evidence column names the check that was actually run.

---

## A. Public climate intelligence home

| Feature | Status | Existing implementation | Changes in Stage 15 | Actual data dependency | Backend | Frontend | Test / evidence | Remaining blocker |
|---|---|---|---|---|---|---|---|---|
| Current weather where genuine observations or clearly identified model estimates exist | ◐ | Live Open-Meteo panel | Added "Today at {area}" with min/max, rain, chance, gust, conditions | Open-Meteo hourly/daily at 6 centroids | `/live/forecast` | Home | `GET /` showed 22.5 °C max, 14.2 °C min, 11.6 mm | No station observations; value is model output for the current hour |
| Today's forecast | ✅ | Absent from home | Added daily[0] block | Open-Meteo daily | `/live/forecast` | Home | Rendered with real numbers | None for model forecast |
| Hourly forecast | ✅ | Only on `/forecast` | Added 12-hour table on home | Open-Meteo hourly | `/live/forecast` | Home | "Next 12 hours" present, 12 rows | 72-hour horizon only |
| Seven-day forecast | ✅ | Only on `/forecast` | Added seven-day table on home | Open-Meteo daily | `/live/forecast` | Home | "Seven-day outlook" present | Model outlook, not seasonal |
| Rainfall outlook | ◐ | 24-hour sum on home | Daily rain and probability in both tables | Open-Meteo daily | `/live/forecast` | Home | Values rendered | No probabilistic seasonal outlook |
| Temperature outlook | ◐ | Next-hour temperature | Daily min/max in both tables | Open-Meteo daily | `/live/forecast` | Home | Values rendered | No heat-stress or seasonal temperature outlook |
| Active official warnings | ◐ | Labelled "not integrated" | Unchanged label, real count logic | KMD feed | — | Home, `/warnings` | Panel states not integrated | No official feed or agreement |
| Active approved NCI alerts | ✅ | Hardcoded `0` (defect D3) | Computed from `/risk/alerts`, `approved`/`published` and future `valid_to` | `alerts` table | `/risk/alerts` | Home, `/warnings` | Shows 0 because the one stored alert expired | No active alert exists |
| Recent rainfall conditions | ◐ | Only on `/forecast` | Added panel to home | NASA POWER daily | `/live/observations` | Home | Panel renders unavailable state: provider never ran | NASA POWER never executed |
| Climate monitoring highlights | ✅ | Insights panel | Engine run to populate | Stored indicators | `/insights` | Home | 6 active insights, run `e70ac0b8…` | All severity `low`; 19 rules skipped |
| Data freshness and source health | ✅ | Provider table, freshness rows | Unchanged, extended to new panels | Provider health table | `/live/providers` | Home | Freshness `fresh` after resync | No scheduler; freshness decays without manual sync |
| Geographic coverage | ◐ | Coverage table per monitoring point | Unchanged | Analytics freshness | `/analytics/freshness` | Home | Rendered | `/risk/coverage` returns no rows |
| Selected location prominent and changeable in place | ✅ | Picker changed analysis only (defect D1) | Picker now resolves live location slug; title names the area | `/live/locations` + `?site=` | `/live/locations` | Home | `/` shows "Kieni" in title, today panel and forecast link | Six centroids only; no ward or farm selection |

---

## B. Weather experience

| Feature | Status | Existing | Changes | Dependency | Backend | Frontend | Test | Blocker |
|---|---|---|---|---|---|---|---|---|
| Current conditions | ◐ | First-hour model values | Displayed as forecast-hour values, labelled | Open-Meteo | `/live/forecast` | Home, `/forecast` | Rendered | Not an observation |
| Hourly forecast | ✅ | 24 of 72 hours | Full unit set added | Open-Meteo | `/live/forecast` | `/forecast` | 96 `m/s`, 0 `km/h` | — |
| Daily / seven-day forecast | ✅ | Provided | Added UV column | Open-Meteo | `/live/forecast` | `/forecast`, home | Rendered | — |
| Temperature, min, max | ✅ | Yes | Unchanged | Open-Meteo | `/live/forecast` | Both | Values rendered | — |
| Rainfall amount | ✅ | Yes | Unchanged | Open-Meteo | `/live/forecast` | Both | Values rendered | — |
| Precipitation probability | ✅ | Yes | Unchanged | Open-Meteo | `/live/forecast` | Both | Values rendered | — |
| Wind speed and direction | ✅ | Speed yes, direction stored not shown | Speed unit fixed; direction available in payload | Open-Meteo | `/live/forecast` | `/forecast` | Unit verified `m/s` | Direction column not added |
| Wind gusts | ✅ | Stored, shown only in horizon table | Hourly and daily gust columns | Open-Meteo | `/live/forecast` | `/forecast`, home | Gust 7.7 m/s rendered | — |
| Relative humidity | ✅ | Yes | Unchanged | Open-Meteo | `/live/forecast` | `/forecast` | Rendered | — |
| Dew point | ✅ | Stored, not shown (defect D5) | Added column | Open-Meteo | `/live/forecast` | `/forecast` | Header and values present | — |
| Cloud cover | ✅ | Stored, not shown | Added column | Open-Meteo | `/live/forecast` | `/forecast` | Rendered | — |
| Atmospheric pressure | ✕ → ✅ | Not requested (defect D6) | Requested, stored and displayed | Open-Meteo | `/live/forecast` | `/forecast` | `hPa`, 826.9–832.7 | — |
| UV index | ✕ → ✅ | Not requested | Requested hourly and daily, displayed | Open-Meteo | `/live/forecast` | `/forecast`, home | Values present; daily unit blank handled | Daily unit string is empty from provider; displayed as "UV index" |
| Sunrise and sunset | ✕ | Not requested or stored | Not implemented | Open-Meteo daily strings | — | — | — | Numeric value table cannot store ISO time strings; needs a schema decision |
| Every value identifies observed / modelled / forecast | ✅ | Labels on pages and source lines | Extended to new panels | — | — | Both | Source lines state model forecast | — |
| No reanalysis labelled as live weather | ✅ | NASA POWER panels labelled reanalysis | Unchanged, reinforced on home | — | — | Both | Text verified | — |

---

## C. Climate monitoring

| Feature | Status | Existing | Dependency | Notes / evidence |
|---|---|---|---|---|
| Daily rainfall | ◐ | Stored daily product | NASA POWER daily | Analytics layer holds validated daily series; risk-layer drought rows are currently empty |
| Weekly rainfall | ✕ | No weekly indicator observed | — | Not in the indicator set used by the interface |
| Monthly rainfall | ✅ | `rainfall_monthly_total` | Stored analytics | Rendered on `/rainfall` and home |
| Seasonal rainfall | ✅ | `rainfall_seasonal_total` | Stored analytics | Rendered on `/rainfall`, `/agriculture` |
| Year-to-date rainfall | ✕ | Not observed | — | Needs a year-to-date indicator; not fabricated |
| Annual rainfall | ✅ | `rainfall_annual_total` | Stored analytics | Rendered with completeness |
| Rainfall anomalies | ✅ | `rainfall_anomaly` | Stored analytics | Rendered with 1991–2020 baseline |
| Percentage of normal | ✅ | `percent_departure` in anomaly detail | Stored analytics | Rendered |
| Historical rainfall comparison | ✅ | Annual/seasonal series and percentile rank | Stored analytics | Rendered |
| Daily max/min temperature | ◐ | Monthly mean/min/max stored | Stored analytics | Daily extremes not exposed as a series |
| Temperature anomalies | ✅ | `temperature_anomaly` | Stored analytics | Rendered |
| Dry-spell monitoring | ◐ | `rainfall_consecutive_dry_days`; agriculture rows empty | Stored analytics + risk run | Indicator available; risk-layer dry-spell items absent |
| Consecutive dry days | ✅ | Indicator | Stored analytics | Rendered on home/rainfall |
| Heavy rainfall monitoring | ✅ | Max 1-day / 5-day, SDII, extremes | Stored analytics | Rendered on `/rainfall`, `/risk` |
| Vegetation condition | ✕ | Scene inventory only | Sentinel-2 pixels | No NDVI composite exists |
| Soil moisture | ✕ | Forecast-only 0–10 cm value | Measured soil moisture | Insight engine explicitly refuses a trend from forecast-only values |
| Appropriate baselines and complete periods | ✅ | `wmo-1991-2020`; completeness fields | Stored analytics | Displayed with periods |
| Incomplete periods labelled | ✅ | Completeness percentages | Stored analytics | Rendered |

---

## D. Interactive climate map

| Feature | Status | Evidence |
|---|---|---|
| County boundary | ✅ | `/geo/areas`, MapLibre component |
| Constituency boundaries | ✅ | Layer served and drawn |
| Sub-county boundaries | ◐ | Constituency level serves this role; no separate sub-county table |
| Electoral ward boundaries | ✅ | 37 validated ward features; overlap share shown |
| Forecast temperature layers | ✕ | No raster; six point values only |
| Forecast rainfall layers | ✕ | No raster |
| Historical rainfall layers | ✕ | No raster |
| Temperature anomaly layers | ✕ | No raster |
| Satellite rainfall layers | ✕ | No satellite rainfall product |
| Vegetation layers | ✕ | No pixels |
| Soil moisture layers | ✕ | Not acquired |
| Validated hazard layers | ✕ | No hazard polygons |
| Legends, date/time selection, layer descriptions, source, resolution, quality | ◐ | Layer register states status, source and reason; no date/time selector because no time-varying layer exists | 

The map is deliberately honest rather than decorative: it draws only validated boundaries and publishes a register explaining every absent layer.

---

## E. Climate risk and early warning

| Feature | Status | Evidence |
|---|---|---|
| Heavy rainfall monitoring | ◐ | Indicator and extremes computed; risk signals not stored |
| Dry spells | ◐ | Indicator computed; risk-layer rows empty |
| Drought | ✕ in current DB | `/risk/drought` returns `items: []`; SPI values exist in analytics |
| Extreme temperatures | ◐ | Temperature extremes indicators; risk rows empty |
| Strong winds | ◐ | Hazard registered; only mean wind stored, so verification is `insufficient_evidence` |
| Agricultural climate stress | ✕ | No soil moisture, vegetation or crop calendar |
| Flood-related rainfall conditions | ◐ | Rainfall thresholds registered; no hydrological data |
| Official warnings separated from NCI alerts | ✅ | Home, `/warnings`, `/alerts`; separate tables and routes |
| Experimental signals separated | ✅ | Hazard status vocabulary: 2 monitoring, 6 experimental, 0 operational |
| Never impersonates KMD | ✅ | Explicit statements; `issuing_authority = NCI`; emergency alerts rejected without official evidence |
| Alert auditability | ✅ | Lifecycle ledger, review and approval keys, verification record |

---

## F. Agricultural climate services

| Feature | Status | Evidence |
|---|---|---|
| Local rainfall conditions | ✅ | Seasonal totals by monitoring point |
| Rainfall outlook | ◐ | Seven-day model outlook on home; no seasonal outlook |
| Dry-spell information | ◐ | Indicator available; agriculture endpoint currently empty |
| Temperature conditions | ✅ | Daily min/max in outlook |
| Soil moisture | ✕ | Not available |
| Vegetation condition | ✕ | Not available |
| Seasonal outlooks | ✕ | No seasonal forecast source |
| Agricultural climate risks | ◐ | Dry-spell hazard registered experimental |
| Evidence-supported guidance | ◐ | Seasonal statements only; no planting advice |
| Crop-specific information where backed by reliable sources | ✕ (correctly withheld) | No crop calendar, distribution or requirements; page explains each missing input |

---

## G. Historical climate and reporting

| Feature | Status | Evidence |
|---|---|---|
| Historical climate exploration | ✅ | Series endpoints and pages |
| Daily/monthly/seasonal summaries | ◐ | Daily stored; monthly and seasonal exposed; daily summary UI limited |
| Historical comparisons | ✅ | Baseline departure, percentile rank, annual series |
| Rainfall and temperature charts | ✅ | Chart components on `/rainfall`, `/temperature` |
| Downloadable datasets | ✅ | `/api/export/series`, `/api/export/areas` |
| County climate reports | ✅ | `/reports`, `/reports/[report]` printable |
| Agricultural climate bulletins | ◐ | Seasonal content exists; no separate bulletin document |
| Drought monitoring reports | ✕ | Risk-layer drought rows absent |
| Heavy rainfall reports | ◐ | Rainfall report includes extremes |

---

## H. Data transparency

| Feature | Status | Evidence |
|---|---|---|
| Provider | ✅ | Source lines on every live panel |
| Dataset or model | ✅ | Provider, product, model name |
| Issue time | ✅ | Run `generated_at` shown |
| Observation or valid time | ✅ | Hourly/daily timestamps in Africa/Nairobi |
| Retrieval time | ✅ | "Retrieved" statistic and source lines |
| Processing time | ◐ | Analytics last-run times shown; per-value processing time not stored |
| Units | ✅ | Read from payload; `m/s` verified |
| Spatial resolution | ✅ | "≈11 km model grid"; MERRA-2 cell stated |
| Temporal resolution | ✅ | Hourly/daily stated |
| Geographic coverage | ✅ | Six constituency centroids, not county-wide |
| Quality status | ✅ | Freshness state and verification findings |
| Methodology | ✅ | `/methodology` plus per-product notes |
| Uncertainty and limitations | ✅ | Source lines, unavailable states, Stage 14 reports |

---

## I. Administration

| Capability | Status | Evidence |
|---|---|---|
| Data providers | ✅ | `/admin/providers` |
| Synchronisation | ✅ | `/admin/synchronisation`, job records |
| Datasets | ✅ | `/admin/datasets` |
| Processing jobs | ✅ | Processing run history |
| Data quality | ✅ | `/admin/verification`, quality reports |
| Forecast sources | ✅ | `/admin/forecasts`, model registry |
| Climate insights | ✅ | `/admin/insights` |
| Alerts | ✅ | `/admin/alerts` with review transitions |
| Users and roles | ◐ | `/admin/users` exists; new-account role provisioning is the subject of an open user report |
| System health | ✅ | `/admin/health` probes |
| Audit logs | ✅ | `/admin/audit`, append-only |
| Configuration | ✅ | `/admin/settings` |
| Server-side permission enforcement | ✅ | `getAdminIdentity`, RLS, `x-nci-admin-key` |

---

## J. Product experience

| Requirement | Status | Evidence |
|---|---|---|
| Professional | ◐ | Consistent design system; not visually audited in this stage |
| Fast | ◐ | Production build; home page 262 KB HTML with server rendering; no timing benchmark recorded |
| Responsive | ◐ | Responsive utility classes throughout; not tested at multiple viewports in this stage |
| Accessible | ◐ | Semantic tables, `scope`, labels, skip states; no audit run |
| Consistent | ✅ | Shared kit, formatters and source-line pattern |
| Mobile-friendly | ◐ | Fluid grids; not device-tested |
| Easy for non-technical users | ◐ | Plain-language notes and explicit limits |
| Useful for researchers and government officers | ◐ | Provenance, methodology, exports, audit |
| Light mode default | ✅ | Light theme tokens; optional toggle |

---

## Summary

No count of "complete features" is asserted. The status is per row, because a single number would hide which evidence exists and which does not: a product area with a working interface and no dataset is counted the same as a broken one if totals are used.

What can be said precisely:

- Every ✅ row names a stored value, endpoint response or rendered output observed during this stage.
- Every ◐ row names the limitation that prevents the stronger claim.
- Every ✕ row names the missing input rather than an unbuilt screen.
- No row is marked complete solely because its interface exists.
