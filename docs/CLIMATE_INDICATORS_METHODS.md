# Climate indicators and methods

This document separates what is computed today from what is prepared and what is
deliberately not published.

## 1. Computed today

| Indicator | Definition | Method | Source |
| --- | --- | --- | --- |
| Monthly rainfall total | sum of daily depths in a calendar month | `sum`, completeness reported | NASA POWER `PRECTOTCORR` |
| Seasonal rainfall total | sum over MAM or OND | `sum`, expected 92 days | same |
| Annual rainfall total | sum over a calendar year | `sum`, expected 365/366 | same |
| Monthly mean temperature | mean of daily means | `mean` | `T2M` |
| Monthly minimum temperature | minimum of daily minima | `min` | `T2M_MIN` |
| Monthly maximum temperature | maximum of daily maxima | `max` | `T2M_MAX` |
| Monthly mean humidity | mean of daily means | `mean` | `RH2M` |
| Monthly mean wind speed | mean of daily means at 2 m | `mean` | `WS2M` |
| Monthly solar energy | sum of daily energy totals | `sum` | `ALLSKY_SFC_SW_DWN` |
| Ward elevation statistics | mean/min/max/std of 30 m pixels per ward | pixel-centre zonal | Copernicus DEM GLO-30 |

Every value carries `contributing`, `expected`, `completeness_pct`,
`quality_status`, its unit and its processing run.

These are **descriptive period statistics**, not indicators of anomaly, drought
or risk.

## 2. Baselines and anomalies: framework only

The tables and fields exist; no anomaly is computed or published.

A baseline must record, before it is used:

| Field | Meaning |
| --- | --- |
| `baseline_start`, `baseline_end` | the exact years |
| `variable` | canonical name and unit |
| `dataset_slug`, `source_version` | which product, which edition |
| `temporal_aggregation` | month, season or year |
| `spatial_unit` | point, ward, county |
| `statistical_method` | mean, median, percentile |
| `completeness_requirement` | minimum share of valid years |
| `reference_period_note` | why this period, and whether WMO 1991–2020 applies |

Standard climate normals are 30-year periods under WMO guidance (1991–2020 is
the current normal). The acquired POWER series covers 1991–2025, so a 1991–2020
normal is available and complete — but it is **not** declared here, because
choosing it is a documented scientific decision that belongs with the product
specification, not with this pipeline.

An anomaly, when implemented, must be:

```
anomaly = period_value − baseline_value            (temperature, °C)
departure_pct = (period_value − baseline_value) / baseline_value × 100   (rainfall)
```

with the baseline stored on the product and a refusal to compute the percentage
when the baseline is zero.

## 3. SPI and drought indices: not implemented

Rainfall anomalies are not a drought index and are not presented as one.

Before an SPI can be published, all of the following must be true:

1. **Length** — at least 30 years of complete monthly totals at the target
   accumulation period, so the fitted distribution is estimable. The POWER
   series is 35 years, which is enough to *begin* evaluation, not to certify.
2. **Missingness** — the accumulation window must be complete for every month
   entering the fit; a gap invalidates the month.
3. **Distribution** — a two-parameter gamma (or an explicitly justified
   alternative) fitted per calendar month, with the zero-rainfall mass handled by
   a mixed distribution and documented.
4. **Fitting procedure** — maximum likelihood or probability-weighted moments,
   stated, with parameter estimates stored.
5. **Validation** — sensitivity of the resulting index to the fitting method, the
   baseline window and the accumulation period; comparison against an independent
   implementation on the same series.
6. **Uncertainty** — reported for short records and for the tails.

None of these is satisfied by "we have rainfall data". The framework records the
inputs a future SPI must carry; no SPI value is written to
`climate_aggregates`.

Equally absent: SPEI, drought declarations, crop-yield statements, flood risk
statements, and any anomaly map.

## 4. Agricultural interpretation

Dekadal periods exist precisely because agricultural decisions are made in
10-day steps. The aggregator supports them with correct month-end lengths. No
agronomic threshold (onset of rains, dry-spell length, planting window) is
implemented: each requires an agreed definition and validation against local
practice, which is not in this stage's scope.

## 5. Known scientific limitations

| Limitation | Consequence |
| --- | --- |
| POWER is reanalysis-derived, not a gauge | county statements from it are model statements |
| Six point samples, 0.5 × 0.625° cells | no spatial pattern at ward scale |
| No CHIRPS/IMERG acquired | no satellite rainfall cross-check |
| No station data | no bias assessment, no validation against observations |
| 30 m DEM mean per ward | terrain variability hidden |
| 98.89 % ward coverage (Stage 3) | aggregates are not county-complete |
| No cloud-masked NDVI | vegetation condition cannot be stated |
