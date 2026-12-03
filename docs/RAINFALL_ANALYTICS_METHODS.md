# Rainfall analytics methods

Input: `rainfall_depth` in millimetres from the Stage 04 NASA POWER products
(`PRECTOTCORR`, reported by the provider in mm/day, already harmonised and
quality-flagged). Daily series exist for 1991-01-01 to 2025-12-31 at six points.

## 1. Aggregation

| Quantity | Method |
| --- | --- |
| Monthly total | Sum of validated daily depths in the calendar month |
| Seasonal total | Sum over March-May (`MAM`) or October-December (`OND`) |
| Annual total | Sum over the calendar year |

A month is **complete** only when every expected day contributed. An incomplete
month is stored as `NULL` with `quality_status = 'incomplete'`; it is never
scaled up to a full month and never written as zero. Stage 04 performs the
aggregation; Stage 05 reads it rather than recomputing sums from the daily
series, so there is one aggregation implementation, not two.

## 2. Wet and dry days

- A **wet day** has depth ≥ 1.0 mm.
- A **dry day** has depth < 1.0 mm.

The 1.0 mm threshold is the ETCCDI convention (used by PRCPTOT, CDD, CWD and
R95p) and is configurable in `extremes.WET_DAY_MM`; every stored result records
the threshold used in its `detail`. It is a convention, not a biological
wetness limit, and it does not describe plant-available water.

## 3. Extreme indices

| Index | Definition | Constraint |
| --- | --- | --- |
| Rx1day | Maximum single-day depth in the year | Year ≥ 90 % daily coverage |
| Rx5day | Maximum total over 5 *consecutive* days | No gap inside the window |
| CDD | Longest run of days below 1.0 mm | A missing day breaks the run |
| CWD | Longest run of days at or above 1.0 mm | A missing day breaks the run |
| SDII | Annual total ÷ wet days | `NULL` when there are no wet days |
| R95p | Annual total falling on days above the baseline 95th percentile of wet-day totals | ≥ 100 baseline wet days |

R95p's percentile is estimated from the **baseline period only**. If the assessed
year set its own threshold, every year would look normal by construction.

The daily completeness gate is 90 %. A count from a half-missing year is not an
extreme statistic, so the index is omitted rather than published with a caveat
buried in metadata.

A rainfall extreme is **not** a flood indicator, and no index here is described
as statistically unusual: that would need a defensible reference distribution and
a coverage argument that this stage does not make.

## 4. Anomalies

For each month, and for the annual series:

```
absolute anomaly      A = P_obs − P_base
percentage departure  D = (P_obs − P_base) / P_base × 100
standardised anomaly  z = (P_obs − P_base) / sd_base
```

- `P_base` and `sd_base` are the mean and sample standard deviation of the same
  calendar month (or the annual totals) over the baseline period.
- The percentage departure is **suppressed** when the baseline mean is below
  1.0 mm, or below 5 % of its own standard deviation, or when fewer than 20
  baseline years exist. Dividing by a near-zero denominator produces a number,
  not information.
- The standardised anomaly requires a non-zero baseline spread and at least 20
  baseline years.
- `z` bands (`|z| < 0.5` near normal, up to 1.5 above/below normal, beyond that
  much above/below) are **descriptive classes**, not SPI categories and not a
  drought classification.

Every anomaly result carries its baseline identity, the baseline mean, the
observed value, completeness and the reasons any component was suppressed.

## 5. Spatial rainfall comparison

The comparison is between **point extractions of a coarse reanalysis grid**
(nominally 0.5° × 0.625°, MERRA-2). Two coordinates inside one cell receive
identical series. `nci_analytics.spatial` therefore groups sites by an exact
signature of their daily series and reports `distinct_series` alongside the
comparison.

Measured on the six Nyeri points: **2 distinct series** (Kieni, and one shared by
Mathira, Mukurweni, Nyeri Town, Othaya and Tetu). Any comparison that treats the
six as independent observations overstates the evidence, so the result says so
explicitly.

No interpolation, kriging or contouring is performed. Ward-level rainfall
summaries are **not** produced: they would require a zonal statistic over a
raster that has not been built or validated.

## 6. Measured values (1991–2025)

Kieni: annual mean 1 137.0 mm over the 1991–2020 baseline period; mean across all
six points 1 257.9 mm, min 42.0 mm (a year at the shared cell), max 2 127.5 mm
(2024). Seasonal variability in the baseline: MAM mean 407.9 mm, CV 0.417; OND
mean 341.7 mm, CV 0.419.

These are reanalysis estimates at grid points, not gauge measurements, and have
not been validated against a rain gauge in Nyeri.
