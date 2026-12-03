# NCI Data Coverage Report

**Status:** Measured from stored rows; geographically narrow and single-source  
**Verification run:** `2d7765e7-1853-43cb-8dca-ea3dfdec8245` (2 December 2026)  
**Result:** 6 of 6 constituency centroids · 12 variables · 72 area-variable cells · 5,184 rows  
**Scientific claim:** None. Coverage is not uniform across Nyeri County.

## 1. What “coverage” means here

Coverage is counted from rows actually stored in `data_observations`, grouped by
constituency centroid and variable. It is **not** an area-weighted surface, a ward count or
a statement that every part of the county is observed.

The stored locations are six constituency centroids: Kieni, Mathira, Mukurweni,
Nyeri Town, Othaya and Tetu. The county has 30 wards; none has its own monitoring point.
A centroid value is not a farm, ward or resident measurement.

## 2. Geographic coverage

| Measure | Result |
|---|---|
| Areas expected | 6 constituency centroids |
| Areas observed | 6 |
| Areas missing | None in the stored set |
| Areas with limited coverage | None under the current threshold |
| Areas with poor coverage | None under the current threshold |
| Wards represented by their own point | 0 of 30 |

The “no limited or poor areas” result must be read with the definition: each of the six
centroids has the same number of stored hours. It does **not** mean the county is evenly
covered. The north/south and highland/lowland gradients, and all ward-level variation,
are unresolved.

## 3. Variable coverage

Each of 12 hourly variables has 432 rows: 6 areas × 72 hours (2–4 December 2026).

| Variable | Areas | Cells | Records |
|---|---:|---:|---:|
| `temperature_2m` | 6 | 6 | 432 |
| `relative_humidity_2m` | 6 | 6 | 432 |
| `dew_point_2m` | 6 | 6 | 432 |
| `precipitation` | 6 | 6 | 432 |
| `precipitation_probability` | 6 | 6 | 432 |
| `cloud_cover` | 6 | 6 | 432 |
| `wind_speed_10m` | 6 | 6 | 432 |
| `wind_direction_10m` | 6 | 6 | 432 |
| `wind_gusts_10m` | 6 | 6 | 432 |
| `soil_moisture_0_to_10cm` | 6 | 6 | 432 |
| `et0_fao_evapotranspiration` | 6 | 6 | 432 |
| `weather_code` | 6 | 6 | 432 |

Total: **72 area-variable cells**, **5,184 rows**, one source (`open-meteo`).

These are forecast-source hourly rows. They are not a reanalysis archive and they are not
station observations. No NASA POWER reanalysis row is stored, despite the provider being
enabled.

## 4. Temporal coverage

| Product | First stored | Last stored | Notes |
|---|---|---|---|
| Hourly observation table | 2026-12-02 00:00Z | 2026-12-04 23:00Z | 72 hours, 12 variables |
| Daily forecast values | 2026-12-02 | 2026-12-08 | 336 values, 8 variables |
| Forecast run | 2026-12-02T00:00Z | 168-hour horizon | One run retrieved 00:33Z |
| Analytics run | — | Last succeeded 2026-11-30 00:11Z | Older than the live data window |

There is no multi-year daily archive in `data_observations`. Historical processing
products exist elsewhere in the platform, but they are outside this live coverage count.
The report therefore does not claim complete seasonal or annual coverage.

## 5. Variables with missing records

No variable in the 12-variable live set has a missing area-hour inside the 72-hour window.
That is a statement about the stored product, not about the county.

Variables **not present** in the live observation table include:

- independent rainfall reanalysis (`PRECTOTCORR`);
- independent maximum/minimum temperature (`T2M_MAX`, `T2M_MIN`);
- station rainfall, temperature, humidity or wind;
- vegetation indices (NDVI/EVI);
- soil moisture from an independent product;
- official KMD warnings or observations.

## 6. Sources requiring improved access

| Source | Current state | Coverage consequence |
|---|---|---|
| NASA POWER daily | Enabled, never attempted | No independent reanalysis; forecast and alerts unverifiable |
| Station network / KMD | Not acquired | No ground truth at any scale |
| CHIRPS / GPM IMERG | Not acquired | No independent rainfall estimate |
| ERA5-Land | Not acquired | No independent soil moisture or temperature |
| Sentinel-2 / MODIS vegetation | Not acquired | No vegetation condition series |
| Event catalogue | Not acquired | Missed alerts cannot be assessed |

## 7. What the report does not imply

- It does not imply uniform coverage across Nyeri County.
- It does not imply that a centroid represents its constituency.
- It does not imply that 72 hours is a sufficient climate record.
- It does not imply that the single source is accurate.
- It does not imply that unobserved areas are dry, wet, hot or safe.

## 8. Reproduce

```bash
cd services/climate-api
set -a; . ../../.env.local; set +a
.venv/bin/python -m nci_verify.cli run --kind coverage
```

Public summary: `GET /verification/coverage` or `GET /verification/summary`.

```sql
select count(*) as cells, count(distinct variable) as variables,
       count(distinct location_slug) as areas
from (
  select variable, location_slug
  from public.data_observations
  group by 1, 2
) cells;
```

## 9. Priorities

1. Acquire an independent reanalysis series for the same areas and dates.
2. Add station or ward-level observations where access and licence permit.
3. Extend the live window beyond 72 hours and record gaps explicitly.
4. Report coverage by variable, area and period together, never as one headline percentage.
5. Keep the county-wide disclaimer beside every map and coverage figure.

**Conclusion:** The six stored centroids are evenly populated for 72 hours and 12
variables. That is useful operational coverage for those points, not county-wide or
scientifically representative coverage.
