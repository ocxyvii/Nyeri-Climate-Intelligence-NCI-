# NCI Data and Feature Dependencies — Stage 15

**Date:** 2026-12-03

This register binds each product feature to the dataset that actually feeds it. A feature with no acquired dataset is listed as such; it is not backed by a placeholder.

---

## 1. Acquired and working

### 1.1 Open-Meteo numerical forecast

| Attribute | Value |
|---|---|
| Provider | Open-Meteo (aggregator; default `best_match` selects ECMWF IFS or ICON) |
| Product | `open-meteo-forecast` |
| Kind | Model forecast |
| Spatial resolution | Model grid ≈11 km; point sample at six constituency centroids |
| Temporal resolution | Hourly, 72-hour horizon; daily aggregates, 7 days |
| Variables stored | `temperature_2m`, `relative_humidity_2m`, `dew_point_2m`, `precipitation`, `precipitation_probability`, `cloud_cover`, `surface_pressure`, `uv_index`, `wind_speed_10m`, `wind_direction_10m`, `wind_gusts_10m`, `soil_moisture_0_to_10cm`, `et0_fao_evapotranspiration`, `weather_code` |
| Daily variables | `temperature_2m_max`, `temperature_2m_min`, `precipitation_sum`, `precipitation_probability_max`, `wind_speed_10m_max`, `wind_gusts_10m_max`, `uv_index_max`, `et0_fao_evapotranspiration_sum`, `weather_code` |
| Units | Stored as returned; canonical wind `m/s`, precipitation `mm`, temperature `°C`, pressure `hPa` |
| Refresh | On demand (`nci-live sync`); no scheduler currently running |
| Licence | Open-Meteo data CC BY 4.0; free non-commercial API terms |
| Latest verified run | `2026-12-03T00:44:36Z`, 6,048 hourly values, 378 daily values |
| Features fed | Home today/hourly/seven-day, `/forecast`, forecast signals, verification |

### 1.2 Stored analytical indicators (from validated daily data)

| Attribute | Value |
|---|---|
| Product | NCI analytics results |
| Kind | Computed indicator |
| Coverage | Six monitoring points, record through 2025-12-31 |
| Baseline | `wmo-1991-2020` |
| Indicators used by the interface | monthly rainfall, seasonal rainfall, annual rainfall, rainfall anomaly, SPI-3/6/12, consecutive dry days, wet days, max 1-day and 5-day rainfall, SDII, monthly mean/min/max temperature, temperature anomaly, trends |
| Refresh | `nci-analytics` runs; last successful per site 2026-11-30 |
| Features fed | `/rainfall`, `/temperature`, `/drought` (values), `/agriculture` (seasonal), home key conditions, insights, risk rules |
| Limitation | A value describes a MERRA-2 grid-cell extraction, not a ward or farm |

### 1.3 Administrative geography

| Attribute | Value |
|---|---|
| Provider | geoBoundaries gbOpen 2026-11-02 |
| Kind | Vector boundary |
| Levels | County, constituency, ward (37 wards) |
| CRS | EPSG:4326 storage, EPSG:32737 metric measurement |
| Licence | CC BY 4.0 |
| Features fed | `/map`, area selection, export, coverage denominators |
| Limitation | Sub-county level absent; seven ward-to-constituency overlaps below 95% are flagged |

### 1.4 Basemap

| Attribute | Value |
|---|---|
| Provider | OpenStreetMap raster tiles |
| Kind | Orientation only, not a climate dataset |
| Features fed | `/map` background |

---

## 2. Configured but not producing data

### 2.1 NASA POWER daily reanalysis

| Attribute | Value |
|---|---|
| Provider | NASA POWER (NASA Langley) |
| Product | `nasa-power-daily`, MERRA-2 |
| Kind | Reanalysis (not observation) |
| Variables registered | `T2M`, `T2M_MAX`, `T2M_MIN`, `PRECTOTCORR`, `RH2M`, `WS2M` |
| Spatial resolution | MERRA-2 0.5° × 0.625°; point sample |
| Temporal resolution | Daily, multi-day publication latency |
| Status | `never_run`; `observation_count: 0`; `latest_data_at: null` |
| Features blocked | Home recent rainfall, `/forecast` reanalysis panel, cross-source validation, observed-vs-forecast verification |
| Action | Run `nci-live sync --provider nasa-power --force`, then schedule |

### 2.2 Multi-model forecast registry

| Attribute | Value |
|---|---|
| Registered models | ECMWF IFS, and additional models exposed by `/forecast/models` |
| Status | Registered; multi-model ingest not run for the current window |
| Features blocked | Model comparison and spread on `/forecast`, forecast disagreement product |

---

## 3. Not acquired

| Dataset | Why it matters | Consequence in the product |
|---|---|---|
| Station observations (KMD / county AWS) | True current conditions and forecast verification | No observation label is used anywhere; "current" is model output |
| Official KMD warnings | Authoritative early warning | Warning surfaces state "not integrated" |
| ERA5-Land soil moisture | Agricultural and drought monitoring | Soil-moisture rules are skipped with a recorded reason |
| Sentinel-2 NDVI/EVI composite | Vegetation condition | Map layer "no data"; insight rule skipped |
| ESA WorldCover land cover | Exposure and land-surface context | No land-cover layer |
| Crop calendar and crop distribution | Crop-specific advice | Agriculture page refuses crop advice and names each missing input |
| Hydrological observations | Flood and hydrological drought | Hazards registered but not assessable |
| Sub-county boundaries | Administrative granularity | Hierarchy stops at constituency and ward |
| Population, roads, facilities, water infrastructure | Exposure and impact | Risk classification withheld; `/risk` states why |

---

## 4. Feature-to-dataset map

| Feature | Primary dataset | Secondary | Status |
|---|---|---|---|
| Home "Today at {area}" | Open-Meteo daily | — | Working |
| Home hourly (12 h) | Open-Meteo hourly | — | Working |
| Home seven-day | Open-Meteo daily | — | Working |
| Home recent rainfall | NASA POWER daily | — | Blocked: provider never run |
| Home active alerts | `alerts` table | — | Working; zero active |
| Home insights | NCI insights | Analytical indicators | Working; 6 low-severity |
| Home coverage/freshness | Analytics freshness | Verification | Working |
| `/forecast` hourly | Open-Meteo hourly | — | Working |
| `/forecast` daily | Open-Meteo daily | — | Working |
| `/forecast` model comparison | Multi-model registry | — | Blocked: ingest not run |
| `/forecast` provider health | Provider job table | — | Working |
| `/rainfall` | Analytical rainfall indicators | — | Working |
| `/temperature` | Analytical temperature indicators | — | Working |
| `/map` boundaries | geoBoundaries | OpenStreetMap basemap | Working |
| `/map` climate layers | Gridded climate product | — | Not acquired |
| `/risk` | Hazard registry + risk run | Analytical indicators | Registry working; assessments empty |
| `/drought` | Risk drought output | SPI indicators | Blocked: risk rows absent |
| `/agriculture` | Risk agriculture output | Seasonal rainfall | Blocked: risk rows absent |
| `/warnings` | Alerts table | Official warning feed | Working; official feed absent |
| `/insights` | NCI insight engine | Analytical indicators | Working |
| `/predictions` | Statistical model registry | Analytical indicators | Working; model outputs as stored |
| `/analytics` | Indicator catalogue | Analytical results | Working |
| `/reports` | Stored products | — | Working |
| `/data` exports | Stored series and areas | — | Working |
| `/methodology` | Verification and methodology records | — | Working |
| `/admin/*` | All operational tables | Provider health | Working |

---

## 5. Dependency rules

1. **No dataset, no feature.** A page whose dataset is absent renders a named unavailable state; it does not draw a zero, an average or a placeholder.
2. **Unit follows the payload.** The displayed unit is the stored unit. This is what closed the `km/h` / `m/s` defect.
3. **Reanalysis is not observation.** NASA POWER values are labelled `reanalysis` wherever they appear.
4. **One point is not an area.** Six centroids cannot support a county-wide surface; the map does not interpolate.
5. **Latency is disclosed.** A provider publication delay is shown as an absent recent day, never back-filled.
6. **Skipped is not passed.** A rule without its dataset is recorded as skipped with the reason, as the insight run does for soil moisture, vegetation and SPEI.
