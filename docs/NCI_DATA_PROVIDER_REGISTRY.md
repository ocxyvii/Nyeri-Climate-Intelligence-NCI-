# NCI Data Provider Registry

**Snapshot:** 1 December 2026, 03:45 EAT. Values read from `source_health`, `live_sync_schedule`, `data_observations`, `forecast_runs` and `forecast_products`.

---

## 1. Integrated providers

### Open-Meteo — numerical weather forecast

| Field | Value |
| --- | --- |
| Provider | Open-Meteo |
| Product | `open-meteo-forecast` |
| Model requested | `best_match` (Open-Meteo selects ECMWF IFS / ICON) |
| Access | Public HTTPS API, no key |
| Endpoint | `https://api.open-meteo.com/v1/forecast` |
| Licence | Open-Meteo data CC BY 4.0; API free for non-commercial use under Open-Meteo terms |
| Attribution | "Weather data by Open-Meteo.com (CC BY 4.0)" |
| Native resolution | Model grid ≈11 km; values are grid-cell, not station |
| Temporal | Hourly, 72 h horizon; daily aggregates, 7 days |
| Interval | 60 minutes |
| Enabled | yes |
| Health | `healthy` |
| Last attempt | 2026-12-01 03:44:59 EAT |
| Last success | 2026-12-01 03:44:59 EAT |
| Latest data (run retrieved) | 2026-12-01 03:45:00 EAT |
| Next sync | 2026-12-01 04:44:59 EAT |
| Failure count | 0 |
| Stored rows | 5,184 hourly values (12 variables × 72 h × 6 points) |
| Forecast run | `2026-12-01T00:00Z`, status `automated`, valid 2026-12-01 03:00 → 2026-12-07 03:00 EAT, 336 daily values |

Variables: `temperature_2m`, `relative_humidity_2m`, `dew_point_2m`, `precipitation`, `precipitation_probability`, `cloud_cover`, `wind_speed_10m`, `wind_direction_10m`, `wind_gusts_10m`, `soil_moisture_0_to_10cm`, `et0_fao_evapotranspiration`, `weather_code`; daily: max/min temperature, precipitation sum, precipitation probability max, wind max, gust max, ET₀ sum, weather code.

### NASA POWER — daily point meteorology

| Field | Value |
| --- | --- |
| Provider | NASA POWER (NASA Langley Research Center) |
| Product | `nasa-power-daily` |
| Model | MERRA-2 reanalysis |
| Access | Public HTTPS API, no key |
| Endpoint | `https://power.larc.nasa.gov/api/temporal/daily/point` |
| Licence | NASA open data; attribution requested, no warranty |
| Native resolution | MERRA-2 grid cell (0.5° × 0.625°) |
| Temporal | Daily, published with multi-day latency |
| Interval | 720 minutes |
| Enabled | yes |
| Health | `healthy` |
| Last attempt | 2026-12-01 03:37:24 EAT |
| Last success | 2026-12-01 03:37:24 EAT |
| Latest data | 2026-11-26 00:00 UTC (product latency) |
| Next sync | 2026-12-01 15:37:24 EAT |
| Failure count | 0 |
| Stored rows | 216 values (6 variables × 6 published days × 6 points) |

Variables: `T2M`, `T2M_MAX`, `T2M_MIN`, `PRECTOTCORR`, `RH2M`, `WS2M`.

The 10-day request window returned 30 fill values (`-999`) per point for 27–30 November; these were **dropped**, not stored as zero. That is why the latest stored day is 26 November.

---

## 2. Registered but not integrated

| Provider / product | Registry state | Why no values |
| --- | --- | --- |
| KMD official forecasts and warnings | `forecast_sources.kmd-official`, `not_requested` | No documented public API; station data and some products require an eCitizen data request or an institutional agreement. See `NCI_PROVIDER_ACCESS_AND_LICENSING.md`. |
| ECMWF IFS open data | `forecast_sources.ecmwf-ifs`, `not_acquired` | Licence/API enrolment not completed. Open-Meteo's `best_match` may select IFS output, but that is an Open-Meteo product, not a direct ECMWF feed, and is labelled as Open-Meteo. |
| NOAA GFS | `forecast_sources.noaa-gfs-0p25`, `acquired` | One analysis cycle at forecast hour 0 is held; it is not a forecast horizon and is not scheduled. |

## 3. Catalogue sources with no live connector

| Source | Stored data | Connector state |
| --- | --- | --- |
| CHIRPS v3 daily | none | Automated connector exists (`nci_ingest`), never successfully run against this database |
| GPM IMERG | none | Credentialed connector (Earthdata); no credentials configured |
| ERA5-Land | none | Credentialed (CDS); no token configured |
| Sentinel-1 / Sentinel-2 | inventory only (no pixels) | STAC connector; no imagery acquired |
| MODIS vegetation | none | Credentialed connector |
| SoilGrids | one 476 KB file, unregistered | Connector ran; registry row absent |
| Copernicus DEM | one 30.92 m window, unregistered | Connector ran; registry row absent |

---

## 4. Registry semantics

- **Enabled** — the schedule row exists and is `true`.
- **Health** — written after each attempt: `healthy`, `degraded` (succeeded with warnings), `failing`, `disabled`, `unknown`.
- **Latest data time** — for observations, the newest value timestamp; for forecasts, the run retrieval time.
- **Next sync** — attempt time plus the interval, or plus 15 minutes after a failure.
- **Failure count** — reset to 0 on a healthy run; incremented on each failed or degraded run.

A row in this registry is created by a real attempt. The migration seeds schedules only; it seeds no health, no status and no data time.
