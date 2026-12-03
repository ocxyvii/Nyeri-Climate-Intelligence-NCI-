# NCI Data Availability Report

**Snapshot:** 1 December 2026, 03:50 EAT
**Question answered:** what can the dashboard show right now, from which source, at what resolution, and how old is it?

---

## 1. Live layer availability

| Product | Data available | Latest valid time | Retrieved | Resolution | Freshness | Where shown |
| --- | --- | --- | --- | --- | --- | --- |
| Open-Meteo hourly forecast | 72 hourly steps × 12 variables × 6 points (5,184 rows) | 2026-12-04 02:00 EAT | 2026-12-01 03:45 EAT | ~11 km model grid | **Fresh** (5 min) | Overview panel, `/forecast` hourly table, `/api/live/forecast` |
| Open-Meteo daily forecast | 7 days × 8 variables × 6 points (336 values) | 2026-12-07 03:00 EAT | 2026-12-01 03:45 EAT | same grid | **Fresh** | `/forecast` seven-day table |
| NASA POWER daily | 6 days × 6 variables × 6 points (216 rows) | 2026-11-26 00:00 UTC | 2026-12-01 03:37 EAT | MERRA-2 grid cell | **Delayed by product latency** (5 days, inside its 10-day window) | `/forecast` POWER panel, `/api/live/observations` |

Locations: Kieni, Mathira, Mukurweni, Nyeri Town, Othaya, Tetu — centroid of each verified constituency polygon.

## 2. Historical record availability (unchanged)

| Module | Availability | Latest period | Note |
| --- | --- | --- | --- |
| Rainfall (monthly, seasonal, annual, extremes, SPI) | Available | 2025-12 | Historical reanalysis; no 2026 value exists |
| Temperature (monthly mean/min/max, anomalies, extremes) | Available | 2025-12 | Historical reanalysis |
| Drought (SPI-3/6/12) | Available, experimental | 2025-12 | Precipitation-only |
| Agriculture (seasonal totals, dry spells) | Available | 2025 seasonal | Derived from the same point series |
| Risk, predictions, institutional | Available | 2025-12 / 2026-01 prediction | Model outputs, not observations |
| Map boundaries | Available | edition 2026-11-02 | 37 features |
| Climate map layers | Not available | — | No raster product published |
| Vegetation, soil moisture, SPEI, flood, agricultural/hydrological drought | Not available | — | Inputs not acquired |
| Official KMD forecast or warning | Not available | — | Restricted access |

## 3. What the UI now states

Every live surface carries four facts: **provider, model/product, retrieval or valid time, and freshness**. Specifically:

- **Overview** — "Live sources" panel: run issued time, valid-until, 24-hour rainfall total (sum of provider hourly values), next-hour temperature and conditions, freshness with age in minutes, provider count and attribution. It links to the full forecast. The page intro no longer claims there is no live feed; it names the two live sources and states that neither is a KMD product or an observation.
- **/forecast** — run label, generated/valid times, model, native resolution, 24-hour hourly table, seven-day table, provider health (last attempt, last success, next sync, interval, failure count, last error), POWER daily rainfall with `value_kind`, licence and attribution.
- **/api/live/providers** — machine-readable health and freshness for every scheduled provider.
- **404 responses** explain why: e.g. `No stored observation for nasa-power / NDVI. The provider may not have published this period yet; run the live worker to check.`

## 4. Availability states in use

| State | Meaning | Present example |
| --- | --- | --- |
| Fresh | Within the provider's fast threshold | Open-Meteo, 5 min old |
| Recently updated | Inside the normal cadence | — |
| Delayed | Past the expected cadence but inside the stale window | NASA POWER, 5 days (by design) |
| Stale | Older than the stale threshold | — |
| Failed | Last attempt failed; last valid values retained | Seen during the intentional 400 test, recovered |
| Not configured | No schedule/health row | CHIRPS, IMERG |
| Restricted | Access requires permission | KMD |
| Processing | A job is running | `/live/providers` exposes `running` |

"Not configured", "restricted" and "failed" are distinguished on purpose. An empty panel must say which applies.

## 5. Repaired "no data" behaviour

| Before | After |
| --- | --- |
| Forecast surfaces had no source at all | Hourly and seven-day model forecast, labelled, with age |
| "No climate raster served" with no alternative | Unchanged for raster (true), but a live forecast is now offered |
| Empty vegetation/soil modules with no explanation | Available report text states inputs were never acquired; freshness API reports `not_configured` rather than pretending a feed exists |
| Provider failure would be invisible | Health row, last error, failure count and 15-minute retry window are exposed |
| No place showed when data was retrieved | Retrieval and validity times appear on every live surface |

## 6. Known limitations visible to users

- Six points, two MERRA-2 grid cells for the historical record; the live forecast is on an ~11 km grid. Neither resolves a ward, farm or household.
- POWER's most recent published day lags by about five days; the page states the latest stored day rather than implying today.
- The seven-day outlook is a model product with no official warning status.
- No live value enters the indicator pipeline; indicators remain the validated historical record through 2025-12-31.
- The Open-Meteo `best_match` model is chosen by the provider; NCI records the requested model, not a guaranteed underlying model.
