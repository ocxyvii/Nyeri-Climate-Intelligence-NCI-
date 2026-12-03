# NCI Source Cross-Validation

**Status:** Implemented; no comparable independent pair is currently stored  
**Verification run:** `2d7765e7-1853-43cb-8dca-ea3dfdec8245` (2 December 2026)  
**Result:** 3 checks — all `missing` / `not_comparable`; 0 statistics published  
**Scientific claim:** None. No cross-source agreement or disagreement can be quantified from the current database.

## 1. Why cross-validation exists

A forecast, a reanalysis and a gauge answer different questions at different scales. NCI
does not assume that two sources should produce identical values, and it does not declare
one source wrong when they differ. The cross-check records:

- whether the two products cover a common period;
- how many paired area-days exist;
- difference statistics only where the sample is adequate;
- an explicit explanation when no comparison is possible.

The implementation is `nci_verify/crosscheck.py`; results persist to
`cross_validation_reports` and to findings in the verification run.

## 2. Variables and intended pairs

| Comparison | Forecast variable | Independent observation | Unit |
|---|---|---|---|
| Daily rainfall | `precipitation_sum` | `PRECTOTCORR` (NASA POWER) | mm |
| Daily maximum temperature | `temperature_2m_max` | `T2M_MAX` (NASA POWER) | °C |
| Daily minimum temperature | `temperature_2m_min` | `T2M_MIN` (NASA POWER) | °C |

The comparison deliberately names a NASA POWER reanalysis variable as the independent
side. It never joins a forecast product to itself, and it does not treat another
Open-Meteo variable as independent evidence.

Soil moisture and vegetation indicators are not yet cross-checked. The database holds
Open-Meteo soil moisture but no independent soil-moisture product, and no vegetation
index series is stored. Reporting a comparison for them would require an invented second
source.

## 3. Method

1. Determine the forecast date range and the independent-observation date range.
2. Join on area slug and calendar day, averaging multiple values within a day.
3. Require at least **10 paired area-days** before computing metrics.
4. Compute mean error (bias), mean absolute error, root-mean-square error and Pearson
   correlation from the paired differences.
5. Withhold all metrics below the minimum sample and state why.
6. Record `no_overlap` when both sources exist but share no day; record
   `not_comparable` when an independent source is absent.

A `no_overlap` result is an availability result, not a model failure. A `not_comparable`
result is evidence that the comparison could not be performed.

## 4. Actual result

The run found a stored forecast range of **2026-12-02 to 2026-12-08** for all three
forecast variables. It found **no stored NASA POWER observations** for `PRECTOTCORR`,
`T2M_MAX` or `T2M_MIN`.

| Variable | Pairs | Status | Explanation recorded |
|---|---:|---|---|
| `precipitation_daily` | 0 | `not_comparable` | No independent reanalysis observation for `PRECTOTCORR` |
| `temperature_max` | 0 | `not_comparable` | No independent reanalysis observation for `T2M_MAX` |
| `temperature_min` | 0 | `not_comparable` | No independent reanalysis observation for `T2M_MIN` |

No bias, MAE, RMSE or correlation is shown, because none can be computed. The database
contains **one** forecast source and **no** qualifying independent observation series.

## 5. Differences the framework is designed to explain

When comparable pairs exist, the report must accompany statistics with:

- **Spatial resolution.** A model grid cell, a reanalysis grid cell and a station are not
  the same sample. A 0.5° × 0.625° MERRA-2 cell is far larger than a constituency.
- **Temporal resolution.** Hourly forecast values aggregated to daily totals do not
  necessarily match a daily reanalysis accumulation boundary.
- **Measurement methodology.** A numerical model simulates; a reanalysis assimilates;
  a gauge measures. Each has a different error structure.
- **Forecast lead time.** Error normally grows with lead time; pooling all leads into one
  metric hides that.
- **Processing version.** A change in provider model version or NCI aggregation code can
  create a step change that is not a climate signal.

A disagreement is investigated, not automatically attributed to one source. An agreement
on a small sample is not evidence of accuracy.

## 6. Interpretation rules

- Zero pairs → no statement about source agreement.
- Fewer than 10 pairs → metrics withheld, even if the arithmetic is easy.
- `no_overlap` → state the two ranges; do not call the forecast wrong.
- A high correlation with a large bias is not agreement.
- A low correlation on a short, low-variability window is not necessarily poor skill.
- A reanalysis comparison validates the forecast against a modelled product, not against
  what happened at a farm.

## 7. Reproduce

```bash
cd services/climate-api
set -a; . ../../.env.local; set +a
.venv/bin/python -m nci_verify.cli run --kind crosscheck
```

Inspect the stored report:

```sql
select variable, source_a, source_b, overlap_start, overlap_end, pairs, status,
       statistics, explanation
from public.cross_validation_reports
where run_id = '2d7765e7-1853-43cb-8dca-ea3dfdec8245'
order by variable;
```

## 8. Limitations and next steps

- The current result says nothing about whether Open-Meteo rainfall or temperature is
  accurate for Nyeri. It says the independent side is absent.
- NASA POWER is configured and enabled but has never reported an acquisition attempt;
  the freshness run records `provider.attempted` as missing.
- Reanalysis is not ground truth. Even after acquisition, the comparison will be
  model-to-model at coarse resolution, not station validation.
- The improvement register contains an action to acquire and validate an independent
  daily series before any forecast skill metric is published.

**Conclusion:** Cross-validation is implemented and refuses to produce a statistic from a
single source. No cross-source accuracy claim is supported by the current evidence.
