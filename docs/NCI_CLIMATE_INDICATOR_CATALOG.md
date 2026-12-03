# NCI climate indicator catalogue

Stage 11 · Climate Intelligence Engine. Written 2026-12-01.

This catalogue lists what the NCI analytics registry defines, what is actually
stored in `indicator_results`, and what an insight can therefore be built on.
Counts below were read from the development database on 2026-12-01; they are not
targets.

| Fact | Value |
| --- | --- |
| Indicators registered in `climate_indicators` | 33 |
| Indicators with stored results | 26 |
| Registered indicators with no stored result | 7 |
| Stored indicator result rows | 48,552 |
| Monitoring points | 6 constituency centroids (Kieni, Mathira, Mukurweni, Nyeri Town, Othaya, Tetu) |
| Distinct MERRA-2 grid cells behind those points | 2 |
| Historical record | 1991-01-01 → 2025-12-31 |
| Reference climatology | 1991–2020 |
| Stored aggregate grains | monthly (17,640), annual (1,470), seasonal (840) — no daily grain |
| Stored daily rainfall | in the Stage 04 product payload (daily series), not in a daily aggregate table |

## 1. Indicators with stored results

`Rows` is the number of rows in `indicator_results` for that indicator across all
points and periods. Monthly indicators have one row per point-month; day-derived
extremes are stored per year.

### Rainfall

| Indicator | Unit | Grain | Rows | Period covered | Method |
| --- | --- | --- | --- | --- | --- |
| `rainfall_monthly_total` | mm | point-month | 5,040 | 1991-01 → 2025-12 | Sum of validated daily depth; incomplete month stored NULL |
| `rainfall_seasonal_total` | mm | point-season | 840 | MAM / OND seasons | Sum over the season |
| `rainfall_annual_total` | mm | point-year | 420 | 1991 → 2025 | Sum over the calendar year |
| `rainfall_anomaly` | mm (departure) | point-month | 5,040 | 1991-01 → 2025-12 | Departure from the 1991–2020 normal for the same calendar month |
| `rainfall_percent_departure` | % | point-month | 5,040 | 1991-01 → 2025-12 | Departure ÷ normal × 100 |
| `rainfall_dry_days` | days | point-year | 420 | 1991 → 2025 | Days with depth < 1.0 mm (ETCCDI convention) |
| `rainfall_wet_days` | days | point-year | 420 | 1991 → 2025 | Days with depth ≥ 1.0 mm |
| `rainfall_consecutive_dry_days` | days | point-year | 420 | 1991 → 2025 | Longest run of dry days (CDD) |
| `rainfall_consecutive_wet_days` | days | point-year | 420 | 1991 → 2025 | Longest run of wet days (CWD) |
| `rainfall_max_1day` | mm | point-year | 420 | 1991 → 2025 | Largest single-day total (RX1day) |
| `rainfall_max_5day` | mm | point-year | 420 | 1991 → 2025 | Largest 5-day running total (RX5day) |
| `rainfall_very_wet_day_total` | mm | point-year | 420 | 1991 → 2025 | Total on days above the very-wet percentile (R95p) |
| `rainfall_sdii` | mm/wet day | point-year | 420 | 1991 → 2025 | Simple daily intensity index |
| `rainfall_trend` | per year | point | 12 | through 2025 | Trend estimate over the record (`STATISTICAL_TREND_METHODS.md`) |

### Temperature

| Indicator | Unit | Grain | Rows | Method |
| --- | --- | --- | --- | --- |
| `temperature_mean_monthly` | °C | point-month | 2,520 | Mean of validated daily mean temperature |
| `temperature_min_monthly` | °C | point-month | 2,520 | Monthly mean of daily minima |
| `temperature_max_monthly` | °C | point-month | 2,520 | Monthly mean of daily maxima |
| `temperature_anomaly` | °C | point-month | 5,040 | Departure from the 1991–2020 normal for the same calendar month |
| `temperature_warm_days` | days | point-year | 420 | Days above the warm-day threshold |
| `temperature_cold_nights` | nights | point-year | 420 | Nights below the cold-night threshold |
| `temperature_heat_events` | events | point-year | 420 | Heat-event count (`TEMPERATURE_ANALYTICS_METHODS.md`) |
| `temperature_trend` | °C/decade | point | 12 | Trend estimate over the record |

### Drought

| Indicator | Unit | Grain | Rows | Method |
| --- | --- | --- | --- | --- |
| `spi_3` | standard deviations | point-month | 5,016 | 3-month SPI, gamma fit per calendar month, McKee classes |
| `spi_6` | standard deviations | point-month | 4,980 | 6-month SPI |
| `spi_12` | standard deviations | point-month | 4,908 | 12-month SPI |

### Variability

| Indicator | Unit | Rows | Note |
| --- | --- | --- | --- |
| `seasonal_rainfall_variability` | % | 24 | Only stored for 2020-12-31; never used for an insight |

## 2. Registered indicators with no stored result

These are definitions the platform knows about. They are not zero, normal or
"no concern": they were never computed, and no insight may be derived from them.

| Indicator | Category | Why there is no result |
| --- | --- | --- |
| `agricultural_drought` | agricultural | Needs soil moisture and a crop calendar; neither is held |
| `dry_spell_duration` | agricultural | Requires a crop-season window definition; NCI holds no verified crop calendar |
| `flood_indicator` | risk | Requires flood modelling or streamflow; out of scope for a rainfall point series |
| `hydrological_drought` | drought | Requires streamflow or groundwater observations; rainfall alone cannot establish it |
| `ndvi_anomaly` | vegetation | No satellite vegetation pixels are held (scene inventory only) |
| `soil_moisture_anomaly` | environmental | No measured soil-moisture series; the forecast product's 0–10 cm value is model output |
| `spei` | drought | No historical reference evapotranspiration series to pair with precipitation |

## 3. What Stage 11 adds

Five deterministic rules read the stored indicators above and write
`climate_insights`. Their ids, thresholds and evidence are in
[`NCI_AUTOMATED_INSIGHTS.md`](NCI_AUTOMATED_INSIGHTS.md). Four further rules are
declared unavailable with the missing input named; they appear in
`/insights/coverage` rather than as empty panels.

## 4. Resolution statement

Every indicator above describes a MERRA-2 reanalysis grid cell (approximately
0.5° × 0.625°) sampled at a constituency centroid, not a rain gauge in a ward.
Six points resolve to two cells, so Mathira, Mukurweni, Nyeri Town, Othaya and
Tetu share identical rainfall and temperature values; Kieni sits in the second
cell. Differences between those five names are a property of the sampling
design, not evidence of different local climate. Nothing in this catalogue
supports ward-level statements.
