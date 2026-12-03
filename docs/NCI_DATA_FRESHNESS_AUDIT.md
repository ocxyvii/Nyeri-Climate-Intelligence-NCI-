# NCI Data Freshness Audit

**Audit date:** 1 December 2026 (Africa/Nairobi)
**Database audited:** project-local PostgreSQL 16.10 + PostGIS 3.5 at `127.0.0.1:55435/nci`, 20 recorded migrations
**Method:** direct SQL over every data table, inspection of the object store under `data/objects/nci-datasets`, inspection of the ingestion/processing/analytics code paths, and live HTTP checks of the external providers. Nothing in this report is estimated; each figure is a query result or an HTTP status observed during the audit.

> Scope note. The repository contains a hosted Supabase project configuration as well. This audit ran against the project-local cluster, which is the database the running API, the dashboard and the live worker use. The conclusions about which datasets are populated, stale or missing apply to that database.

---

## 1. Dataset inventory

### 1.1 Registered datasets

`datasets` contains **one** row.

| Dataset | Version | Status | Temporal coverage | Record count | Files | Bytes | Retrieved |
| --- | --- | --- | --- | ---: | ---: | ---: | --- |
| `geoboundaries-ken` | `gbopen-2026-11-02` | approved | n/a (administrative) | 37 features | 6 | 25,398,130 | 2026-11-27 13:00 EAT |

`data_providers` contains **one** row (`geoboundaries`). `dataset_versions` contains **one** row.

### 1.2 Files held but not registered

The object store holds **seven** dataset directories totalling **122 MB**:

| Directory | Size | Registry row |
| --- | ---: | --- |
| `copernicus-dem-glo30` | 85 MB | absent |
| `geoboundaries-ken` | 24 MB | present |
| `nasa-power-daily` | 12 MB | absent |
| `noaa-gfs-subset` | 4 KB | absent |
| `sentinel-1-grd` | 104 KB | absent |
| `sentinel-2-l2a` | 204 KB | absent |
| `soilgrids-v2` | 476 KB | absent |

`ingestion_jobs` records **14** jobs, all `completed`, but only one dataset and one version exist. The files were retrieved (the bytes are on disk with the expected names) and the jobs completed, yet the catalogue rows for six of the seven datasets are not present in this database. **This is a provenance gap, not a freshness claim:** the platform holds data whose registry entry cannot be produced from this database alone.

### 1.3 Processed climate record

`climate_aggregates` — **19,950 rows**, 7 variables, 6 distinct point locations, period **1991-01-31 to 2025-12-31**, every row `quality_status = complete`.

| Variable | Rows | First period end | Last period end | Points |
| --- | ---: | --- | --- | ---: |
| `air_temperature_max` | 2,730 | 1991-01-31 | 2025-12-31 | 6 |
| `air_temperature_mean` | 3,150 | 1991-01-31 | 2025-12-31 | 6 |
| `air_temperature_min` | 2,730 | 1991-01-31 | 2025-12-31 | 6 |
| `rainfall_depth` | 3,150 | 1991-01-31 | 2025-12-31 | 6 |
| `relative_humidity` | 2,730 | 1991-01-31 | 2025-12-31 | 6 |
| `solar_radiation` | 2,730 | 1991-01-31 | 2025-12-31 | 6 |
| `wind_speed` | 2,730 | 1991-01-31 | 2025-12-31 | 6 |

Two structural findings:

- **All 19,950 rows have `dataset_version_id = NULL`** and **all 19,950 have `admin_area_id = NULL`**; the location is carried only by `latitude`/`longitude`.
- The input files for these rows (`nasa-power-daily`, 1991-01-01 → 2025-12-31, six JSON files) exist in the object store but have no `dataset_versions` row.

Consequence: the processed record cannot be traced from a value back to a registered dataset version through the database. The source file names and the code path identify NASA POWER, but provenance is incomplete by the project's own standard.

### 1.4 Derived indicators

`indicator_results` — **48,552 rows**, 33 registered indicators, **26 with results**, 7 with none.

| Indicator | Results | Coverage |
| --- | ---: | --- |
| `rainfall_monthly_total` | 5,040 | 1991-01 → 2025-12 |
| `rainfall_anomaly` | 5,040 | 1991-01 → 2025-12 |
| `rainfall_percent_departure` | 5,040 | 1991-01 → 2025-12 |
| `temperature_anomaly` | 5,040 | 1991-01 → 2025-12 |
| `spi_3` | 5,016 | 1991-03 → 2025-12 |
| `spi_6` | 4,980 | 1991-06 → 2025-12 |
| `spi_12` | 4,908 | 1991-12 → 2025-12 |
| `temperature_mean/monthly max/monthly min` | 2,520 each | 1991-01 → 2025-12 |
| `rainfall_annual_total` and 11 other annual indicators | 420 each | 1991 → 2025 |
| `seasonal_rainfall_variability` | 24 | 2020 only |
| `rainfall_trend`, `temperature_trend` | 12 each | single trend row per site |
| `ndvi_anomaly`, `soil_moisture_anomaly`, `spei`, `agricultural_drought`, `hydrological_drought`, `flood_indicator`, `dry_spell_duration` | 0 | none |

No indicator result extends beyond **2025-12-31**.

### 1.5 Forecast and live tables

| Table | Rows before this stage | Rows after this stage |
| --- | ---: | ---: |
| `forecast_sources` | 3 (metadata only) | 3 |
| `forecast_products` | 0 | 1 (`open-meteo-forecast`) |
| `forecast_runs` | 0 | 1 (`automated`) |
| `forecast_values` | 0 | 336 |
| `data_observations` | n/a (new) | 5,400 |
| `source_health` | n/a (new) | 2 |

`forecast_sources` rows: `noaa-gfs-0p25` (status `acquired`, one analysis cycle, forecast hour 0), `kmd-official` (`not_requested`), `ecmwf-ifs` (`not_acquired`). **No forecast value of any kind was stored before this stage.**

### 1.6 Administrative geography

| Item | Count |
| --- | ---: |
| Counties | 1 (`019`) |
| `admin_areas` rows | 36 — 6 constituencies, 30 wards |
| Boundary version | `gbopen-2026-11-02`, approved, 37 features registered |
| Ward coverage of county | 98.89% (37.16 km² uncovered) |

---

## 2. Freshness by dataset

Thresholds below are the ones the platform now enforces (`nci_live/config.py`), derived from each provider's published cadence, not from a wish for recent data.

| Dataset | Latest data point | Age at audit | Expected cadence | Actual cadence | State |
| --- | --- | --- | --- | --- | --- |
| Stored climate record (`climate_aggregates`, `indicator_results`) | 2025-12-31 | ~11 months | Historical reanalysis; static after processing | One processing run on 2026-11-28 | **No current data** — historical only |
| Open-Meteo forecast | issue 2026-12-01 03:45 EAT; valid to 2026-12-07 03:00 | ~5 min | Hourly runs | Worker synced at 03:36 and 03:45 | **Fresh** |
| NASA POWER daily | 2026-11-26 00:00 UTC | 5 days (product latency) | Daily, published with multi-day lag | One sync at 03:37 EAT | **Delayed by product design** (within its 10-day stale window) |
| CHIRPS daily | none stored | — | Daily, weeks of latency | never acquired | **Not configured** |
| GPM IMERG | none stored | — | 30 min / daily, hours of latency | never acquired (credentialed connector only) | **Not configured** |
| Sentinel-2 / MODIS vegetation | none stored | — | 5-day revisit | inventory files only, no pixels | **No data** |
| ERA5-Land | none stored | — | Daily, ~5-day latency | never acquired (credentialed connector only) | **Not configured** |
| KMD county forecast / warnings | none stored | — | Daily / weekly as published | no authorised automated route | **Restricted access** |
| NOAA GFS | one analysis cycle, hour 0 | > 1 year | 6-hourly cycles | file held, not scheduled | **Stale** |
| SoilGrids | one file (476 KB) | static product | not time-varying | acquired, unregistered | **No historical coverage** (static soil) |
| Copernicus DEM | one 30.92 m window | static | not time-varying | acquired, unregistered | n/a (static) |

---

## 3. Why displays were empty

Each empty module was traced through frontend → API → query → data.

| Module | Display | Root cause found | Evidence |
| --- | --- | --- | --- |
| Current weather / hourly forecast / 7-day forecast | no forecast values anywhere | **No forecast ingestion existed.** `forecast_runs` and `forecast_values` were empty; the only feed was one GFS analysis file at forecast hour 0, and `forecast_sources.kmd-official` is `not_requested`. | Table counts above |
| Rainfall / temperature pages | data present, but stops at 2025-12-31 | **Historical record only.** Not a frontend defect: the query returns the last validated period, and no acquisition after 2025-12-31 had run. | `max(period_end) = 2025-12-31` |
| Vegetation / soil moisture / SPEI indicators | `Unavailable` | **Inputs never acquired.** No NDVI pixels, no soil-moisture field, no evapotranspiration series in the processing record. Indicators are registered, deliberately without results. | 0 rows for those indicator ids |
| Drought | SPI present, other drought classes absent | **By design**: only SPI is computed; agricultural/hydrological drought need inputs NCI does not hold. | 0 rows for `agricultural_drought`, `hydrological_drought` |
| Early warnings | `NOT INTEGRATED` | **No KMD warning feed exists.** KMD exposes publications via web pages and an eCitizen data request; there is no documented public warning API. Nothing is fabricated. | Access checks in `NCI_PROVIDER_ACCESS_AND_LICENSING.md` |
| Interactive map | boundaries render (after a frontend race was fixed earlier), no climate raster | **No raster product is published.** `raster_products` and `zonal_statistics` are empty; drawing a county-wide surface from six points would invent precision. | Table counts |
| Data / methods page | source register shows acquired vs not | **Accurate**: it reads the registry, which holds only the boundary dataset. | `datasets` count = 1 |

No empty display was caused by a schema mismatch or a date filter. Two genuine frontend defects were found and fixed in this stage: the map's data race (boundaries never drawn) and a provider-table query that mixed locations.

---

## 4. The ten most important data gaps

1. **No forecast of any kind was stored.** The dashboard's forecast surfaces had nothing to read. Now covered hourly for six constituency points by Open-Meteo.
2. **The stored climate record ends at 2025-12-31.** Eleven months of the current period are absent from every rainfall, temperature, SPI and annual module.
3. **Processed values have no dataset version link.** 19,950 `climate_aggregates` rows and 48,552 indicator rows cannot be traced to a registered version; `dataset_version_id` is null throughout.
4. **Six of seven held datasets are unregistered.** Files exist (122 MB) with no `datasets`/`dataset_versions`/`dataset_assets` rows, so the catalogue understates what is held and the audit trail is broken for them.
5. **No official KMD product is integrated.** County forecasts, warnings, seasonal outlooks and agro-met bulletins are unavailable to the platform; access requires an eCitizen request or institutional agreement.
6. **No satellite rainfall.** CHIRPS and IMERG are not acquired, so there is no independent rainfall estimate to compare with the reanalysis point series.
7. **No vegetation, soil-moisture or evapotranspiration series.** Five registered indicators cannot be computed; the environment page can only state status.
8. **No gridded/raster product.** The map cannot show any climate surface; everything is point values at six locations.
9. **Six points resolve to two MERRA-2 grid cells.** Cross-site comparisons are not independent observations, which limits every spatial claim.
10. **No automated synchronisation existed.** There was no schedule, job ledger, retry policy or health record; acquisition was a manual command with no record of when it would next run.

---

## 5. Verification status

- Every count and timestamp above was read from the database during this audit.
- HTTP statuses for Open-Meteo, NASA POWER and the KMD endpoints were observed on 1 December 2026 and are recorded in the access document.
- The stored record's last period (2025-12-31) was confirmed by query, not by reading the dashboard copy.
- Not verified: whether the hosted Supabase copy matches this database (no credentials were used in this audit), and whether the six unregistered object-store datasets correspond to the 14 completed ingestion jobs by checksum — the files carry no registry row to compare against.
