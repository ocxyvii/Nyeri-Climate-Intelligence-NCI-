# Climate indicator registry

The registry is implemented in `services/climate-api/nci_analytics/registry.py`
and mirrored into `public.climate_indicators`. It is the only place an
indicator's status is declared; the API returns that status and the frontend
displays it.

31 indicators were registered at the first Stage 05 run; 33 after monthly
minimum and maximum temperature were added. Current totals:

| Status | Count | Meaning |
| --- | --- | --- |
| `implemented_with_limitations` | 22 | Computed from real data; a documented limitation applies to every result. |
| `experimental` | 4 | Computed and method-documented, not validated against an operational product. |
| `planned` | 2 | Designed, not computed. |
| `unavailable` | 5 | A required dataset does not exist in the platform. |

`implemented` (without qualification) is currently unused: every indicator here
rests on a reanalysis point sample, so none is free of limitations.

## Rainfall

| ID | Definition | Unit | Resolution | Status |
| --- | --- | --- | --- | --- |
| `rainfall_monthly_total` | Sum of validated daily depths in a calendar month | mm | monthly | implemented_with_limitations |
| `rainfall_seasonal_total` | Sum over MAM or OND | mm | seasonal | implemented_with_limitations |
| `rainfall_annual_total` | Sum over the calendar year | mm | annual | implemented_with_limitations |
| `rainfall_wet_days` | Days with depth ≥ 1.0 mm | days | annual from daily | implemented_with_limitations |
| `rainfall_dry_days` | Days with depth < 1.0 mm | days | annual from daily | implemented_with_limitations |
| `rainfall_max_1day` | Rx1day: largest single-day depth | mm | annual from daily | implemented_with_limitations |
| `rainfall_max_5day` | Rx5day: largest consecutive 5-day total | mm | annual from daily | implemented_with_limitations |
| `rainfall_consecutive_dry_days` | CDD: longest run below 1.0 mm | days | annual from daily | implemented_with_limitations |
| `rainfall_consecutive_wet_days` | CWD: longest run at or above 1.0 mm | days | annual from daily | implemented_with_limitations |
| `rainfall_sdii` | SDII: annual total ÷ wet days | mm per wet day | annual from daily | implemented_with_limitations |
| `rainfall_very_wet_day_total` | R95p: annual total on days above the baseline 95th percentile of wet days | mm | annual from daily | implemented_with_limitations |
| `rainfall_anomaly` | Absolute and standardised departure from the baseline | mm | monthly, annual | implemented_with_limitations |
| `rainfall_percent_departure` | Departure as a percentage of the baseline mean | % | monthly | implemented_with_limitations |

## Temperature

| ID | Definition | Unit | Resolution | Status |
| --- | --- | --- | --- | --- |
| `temperature_mean_monthly` | Mean of daily mean temperature in a month | °C | monthly | implemented_with_limitations |
| `temperature_min_monthly` | Mean of daily minimum temperature in a month | °C | monthly | implemented_with_limitations |
| `temperature_max_monthly` | Mean of daily maximum temperature in a month | °C | monthly | implemented_with_limitations |
| `temperature_anomaly` | Departure from the baseline (absolute, plus standardised) | °C | monthly | implemented_with_limitations |
| `temperature_warm_days` | Days above the baseline P90 of maximum temperature for that calendar month | days | annual from daily | implemented_with_limitations |
| `temperature_cold_nights` | Days below the baseline P10 of minimum temperature for that calendar month | days | annual from daily | implemented_with_limitations |
| `temperature_heat_events` | Runs of ≥ 3 consecutive days above the calendar-month P90 | events | annual from daily | experimental |

## Variability and trend

| ID | Definition | Unit | Status |
| --- | --- | --- | --- |
| `rainfall_trend` | Mann-Kendall + Sen's slope + OLS on annual rainfall | mm/year | implemented_with_limitations |
| `temperature_trend` | Same three methods on annual mean temperature | °C/year | implemented_with_limitations |
| `seasonal_rainfall_variability` | Coefficient of variation of MAM and OND totals in the baseline | ratio | implemented_with_limitations |

## Drought

| ID | Definition | Unit | Status |
| --- | --- | --- | --- |
| `spi_3` | SPI over a 3-month accumulation | standard deviations | experimental |
| `spi_6` | SPI over a 6-month accumulation | standard deviations | experimental |
| `spi_12` | SPI over a 12-month accumulation | standard deviations | experimental |
| `spei` | Precipitation minus potential evapotranspiration, standardised | standard deviations | unavailable |
| `hydrological_drought` | Streamflow / groundwater / reservoir deficit | — | unavailable |

SPI is `experimental`, not operational: the gamma fit is estimated from each
point's own record, and no comparison against an operational SPI product has
been performed. `spei` is unavailable because no potential evapotranspiration
series exists and no substitute variable is used.

## Vegetation and environment

| ID | Definition | Status | Why |
| --- | --- | --- | --- |
| `ndvi_anomaly` | NDVI departure from its baseline composite | unavailable | No Sentinel-2 pixels acquired; only a scene inventory. |
| `soil_moisture_anomaly` | Root-zone soil moisture departure | unavailable | ERA5-Land not acquired (CDS token missing). |

## Agriculture and risk

| ID | Definition | Status | Why |
| --- | --- | --- | --- |
| `agricultural_drought` | Soil-moisture and vegetation deficit in the crop season | unavailable | Neither input exists; no verified Nyeri crop calendar. |
| `dry_spell_duration` | Longest dry spell inside a crop window | planned | No verified crop calendar defines the window. |
| `flood_indicator` | Flood exposure or event indicator | planned | No flood observation or validated flood model. |

## Rules the registry enforces

1. Every indicator declares its inputs, dataset, resolutions, baseline
   requirement and minimum completeness.
2. Every indicator carries at least one limitation.
3. `unavailable` entries name the missing input in their limitations.
4. An indicator with zero stored results must not be presented as operational;
   `indicator_coverage` lists it with a zero count.
5. Status is part of the API payload, so the frontend cannot silently drop it.

## Adding an indicator

1. Add the definition to `registry.py` with a conservative status.
2. Implement the computation in the relevant module, not in the engine.
3. Emit rows from `engine.analyse_product` with the registry's unit string.
4. Add tests with an independently verifiable expected value.
5. Re-run `nci-analytics run --persist`: the registry mirror updates and the
   coverage view picks the new indicator up. A changed registry changes
   `config_hash`, so a new run is created and earlier results are retained.
