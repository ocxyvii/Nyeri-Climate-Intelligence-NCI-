# NCI temperature intelligence

Stage 11 · written 2026-12-01. Data: NASA POWER / MERRA-2 `T2M`, `T2M_MIN`,
`T2M_MAX` daily series at six constituency centroids, 1991-01-01 → 2025-12-31.

## 1. What exists

| Quantity | Supported | Indicator |
| --- | --- | --- |
| Monthly mean temperature | Yes | `temperature_mean_monthly` |
| Monthly mean of daily minima | Yes | `temperature_min_monthly` |
| Monthly mean of daily maxima | Yes | `temperature_max_monthly` |
| Monthly anomaly | Yes | `temperature_anomaly` |
| Warm days | Yes, per year | `temperature_warm_days` |
| Cold nights | Yes, per year | `temperature_cold_nights` |
| Heat events | Yes, per year | `temperature_heat_events` |
| Trend | Yes | `temperature_trend` |
| Daily min/max values | Yes, in the Stage 04 daily payload | — |
| Forecast maximum temperature | Yes, as model output | `data_observations.temperature_2m` |
| Forecast temperature extremes ranked against normal | **No** | No daily temperature climatology is stored |

Daily minimum and maximum values exist in the validated daily series and are
used to build the monthly means and the day-count indicators. They are not
served as a separate daily table, so a request for "yesterday's minimum" is not
answerable from stored aggregates; the live observation layer holds forecast
values only.

## 2. Definitions

```
monthly_mean(p, y, m) = mean of validated daily T2M for that month
monthly_tmin(p, y, m) = mean of daily T2M_MIN for that month
monthly_tmax(p, y, m) = mean of daily T2M_MAX for that month
anomaly(p, y, m)      = monthly_mean − normal(p, m)
normal(p, m)          = mean of monthly means for that calendar month, 1991–2020
```

Temperature anomalies are absolute (°C), not percentages, because Celsius has no
meaningful zero. The baseline normal is stored with each result
(`detail.baseline_mean`) so a value can be checked without recomputing the
climatology.

## 3. Anomaly bands used by the insight engine

`TEMP_WARM_THRESHOLDS` in `nci_insights/rules.py`:

| Anomaly | Band |
| --- | --- |
| ≥ +2.0 °C | severe warm |
| ≥ +1.5 °C | high warm |
| ≥ +1.0 °C | moderate warm |
| ≥ +0.5 °C | low warm |
| −1.0 to +0.5 °C | near normal (not published) |
| ≤ −1.0 °C | low cool |

As with rainfall, "severe" describes the size of the departure from the normal,
not harm. NCI holds no exposure, health or crop data at this resolution.

The cool band is deliberately coarse: one class at ≤ −1.0 °C. Cold is treated
conservatively because the record's cold extremes are better represented by
`temperature_cold_nights` than by a monthly mean departure.

## 4. Latest stored month (December 2025)

| Point | Mean anomaly (°C) | Interpretation |
| --- | --- | --- |
| Kieni | +0.59 | Low warm band — one active insight |
| Mathira, Mukurweni, Nyeri Town, Othaya, Tetu | +0.33 | Inside ±0.5 °C — no insight, value still shown on the dashboard |

This is the intended behaviour: +0.33 °C is a real, stored departure, and the
dashboard displays it; it is simply below the threshold at which NCI publishes a
county-facing statement. Nothing is rounded up to manufacture an insight.

## 5. Heat events and extremes

- `temperature_heat_events` counts heat events per year, using the threshold
  documented in `TEMPERATURE_ANALYTICS_METHODS.md`; the threshold used is stored
  in the result's `detail`.
- `temperature_warm_days` and `temperature_cold_nights` are annual day counts,
  not current conditions.
- Neither is a heatwave declaration. A heatwave needs a sustained multi-day
  definition and a station series; NCI has a reanalysis point series and no
  operational definition adopted for warnings.

## 6. Trends

`temperature_trend` stores a trend estimate per point (12 rows, through 2025)
computed by `STATISTICAL_TREND_METHODS.md`. Stage 11 does not publish trend
insights, because a single trend number without its uncertainty and record
length makes a poor resident-facing statement. The trend is available on the
temperature dashboard with its method.

## 7. Forecast temperature

The live layer stores hourly `temperature_2m` for the next 72 hours and the
insight engine loads the maximum per point, but **does not** issue a temperature
insight. Ranking a forecast maximum against "normal" would require daily
temperature climatology, which is not stored; a raw 24 °C maximum with no
reference period is not an insight. The value is therefore evidence-only in the
forecast rule's payload and is not turned into a heat statement.

## 8. Limitations

1. Monthly means from a reanalysis cell, not station thermometers.
2. Five of six points share one cell.
3. Record ends 2025-12-31; no 2026 temperature statement is made.
4. Monthly means cannot describe a heatwave's duration or a single hot night.
5. No daily temperature climatology, so forecast extremes are unranked.
6. Heat and cold day counts are annual, not current.
