# NCI rainfall intelligence

Stage 11 · written 2026-12-01. Data: NASA POWER / MERRA-2 `PRECTOTCORR` daily
rainfall at six constituency centroids, 1991-01-01 → 2025-12-31, harmonised and
quality-flagged in Stage 04, analysed in Stage 05, surfaced in Stage 11.

## 1. What exists, and at which grain

| Quantity | Supported | Where it comes from |
| --- | --- | --- |
| Daily accumulation | Yes — the validated daily series | Stage 04 daily product payload |
| Monthly accumulation | Yes | `climate_aggregates` (`period = monthly`), and `rainfall_monthly_total` |
| Seasonal accumulation | Yes — MAM and OND | `climate_aggregates` (`period = seasonal`) |
| Annual accumulation | Yes | `climate_aggregates` (`period = annual`) |
| Year-to-date | Derived, not stored | Sum of stored complete months in the current year |
| Monthly anomaly / percent of normal | Yes | `rainfall_anomaly`, `rainfall_percent_departure` |
| Dry days, consecutive dry days | Yes, per year | `rainfall_dry_days`, `rainfall_consecutive_dry_days` |
| Wet days, consecutive wet days | Yes, per year | `rainfall_wet_days`, `rainfall_consecutive_wet_days` |
| Max rolling 1-day rainfall | Yes, per year | `rainfall_max_1day` |
| Max rolling 5-day rainfall | Yes, per year | `rainfall_max_5day` |
| Heavy-rain day total | Yes, per year | `rainfall_very_wet_day_total` (R95p) |
| Weekly accumulation | **No** | No weekly grain is stored and no weekly indicator is registered |
| Rolling 30-day total at an arbitrary date | **No** | Would need a request-time computation; the API is read-only |

**Why weekly and arbitrary rolling windows are absent.** Stored aggregates are
monthly, seasonal and annual only (17,640 / 840 / 1,470 rows). The daily series
exists in the Stage 04 product payload, but no service persists a weekly
aggregate or answers a rolling-window query. Rather than compute a weekly total
in a request and label it an indicator, Stage 11 reports it as not implemented.

## 2. Reference climatology and anomaly

The baseline is 1991–2020, the WMO standard normal period available in the
record. For a month *m* in year *y* at point *p*:

```
normal(p, m)        = mean of monthly totals for that calendar month, 1991–2020
departure(p, y, m)  = total(p, y, m) − normal(p, m)
percent(p, y, m)    = departure ÷ normal(p, m) × 100
```

Class bands used on the dashboard and in insights (`RAIN_DEFICIT_THRESHOLDS`,
`RAIN_SURPLUS_THRESHOLDS` in `nci_insights/rules.py`):

| Percent departure | Band |
| --- | --- |
| ≤ −60 % | severe deficit |
| −40 % to −60 % | high deficit |
| −25 % to −40 % | moderate deficit |
| −15 % to −25 % | low deficit |
| −15 % to +15 % | near normal (not published as an insight) |
| +15 % to +40 % | low surplus |
| +40 % to +60 % | moderate surplus |
| ≥ +60 % | high surplus |

These are the NCI bands, not official drought categories. A surplus has no
"severe" class because a wet month is not an impact statement in either
direction.

## 3. Incomplete months and seasons

A month is complete only when every expected day contributed. Incomplete months
are stored as `NULL` with `quality_status = 'incomplete'`; they are never scaled
up and never written as zero. A season is complete only when all its months are
complete.

Stage 11 adds one rule on top of that invariant: the monthly insight uses the
latest month with a non-null total, and states its period label. **An incomplete
month is never compared with a complete one**, because there is no stored value
to compare. No partial-period extrapolation exists anywhere in the insight path.

**The analysed record ends 2025-12-31.** The latest complete month in
`indicator_results` is December 2025 (all six points at 100 % completeness).
The live layer does hold six days of 2026 NASA POWER values (2026-11-21 → 26),
but they are a short recent window that has not been aggregated, quality-checked
as a month, or analysed into indicators. Stage 11 therefore makes no 2026
rainfall statement, including "year to date": summing six days would be a
partial-period claim dressed as an accumulation.

## 4. What the latest stored month shows (December 2025)

| Point | Total (mm) | 1991–2020 normal (mm) | Departure |
| --- | --- | --- | --- |
| Kieni | 8.92 | 85.67 | +10.4 % |
| Mathira, Mukurweni, Nyeri Town, Othaya, Tetu | 17.91 | 94.10 | +19.0 % |

December 2025 was a dry month in absolute terms (8.9–17.9 mm), yet both values
sit **above** the December normal, because December is a short-rains month whose
1991–2020 normal is small in this cell. This is the kind of distinction the
engine is built to keep: "above normal" here does not mean "wet", and the
insight text reports both the total and the normal.

The five identical rows are one grid cell sampled at five centroids, not five
independent observations.

## 5. Dry spells and heavy rain

- A dry day has < 1.0 mm; a wet day ≥ 1.0 mm (ETCCDI convention, configurable in
  `extremes.WET_DAY_MM`; the threshold used is stored with each result).
- CDD/CWD are **annual** statistics: the longest run in each calendar year. They
  are historical extremes, not the current spell. NCI does not publish
  "consecutive dry days right now" because no daily aggregate is stored for the
  current period.
- RX1day / RX5day are annual maxima. They answer "how heavy was the heaviest
  event that year", not "how heavy is the forecast".

## 6. Forecast rainfall

The live layer stores an Open-Meteo hourly forecast (run 2026-12-01T00:00Z,
valid 2026-12-01 03:00 → 2026-12-07 03:00 EAT). The insight rule sums the next
72 hours at each of the six points:

| Point | 72-hour total (mm) |
| --- | --- |
| Mathira | 37.6 |
| Kieni | 24.6 |
| Othaya | 15.7 |
| Nyeri Town | 12.6 |
| Tetu | 9.9 |
| Mukurweni | 9.3 |

Mean 18.3 mm, maximum 37.6 mm. Severity is **capped at low** unless a point
reaches 50 mm (then moderate), because daily climatology is not stored and the
total therefore cannot be ranked against normal. The insight says "model total
for the next 72 hours", never "heavy rain warning".

## 7. Limitations

1. Reanalysis, not gauges: values are a MERRA-2 grid-cell estimate at a
   constituency centroid.
2. Two cells, six names: five points share one cell.
3. No 2026 observations: the historical record stops 2025-12-31.
4. No weekly or arbitrary rolling window.
5. Annual extremes describe past years only.
6. Forecast totals are deterministic model output at ~11 km, are not
   bias-corrected against the reanalysis, and carry no probability.
7. No statement about streamflow, soil water or crop water use is derived from
   rainfall alone.
