# NCI Forecast Verification Report

**Status:** Forecast inventory exists; verification evidence does not  
**Verification run:** `2d7765e7-1853-43cb-8dca-ea3dfdec8245` (2 December 2026)  
**Result:** 1 run, 336 daily forecast values, 0 verification rows, 0 warning evaluations  
**Scientific claim:** None. NCI does not claim forecast accuracy for Nyeri.

## 1. What is stored

| Item | Stored evidence |
|---|---|
| Forecast product | `open-meteo-forecast` |
| Run label | `2026-12-02T00:00Z` |
| Retrieval/generation time | 2026-12-02 00:33:24Z |
| Validity window | 2026-12-02 00:00Z to 2026-12-08 00:00Z |
| Horizon | 168 hours |
| Areas | 6 constituency centroids |
| Daily values | 336 rows across 8 variables |
| Hourly observations | 5,184 rows across 12 variables, 2026-12-02 to 2026-12-04 |

Daily forecast variables are `precipitation_sum`, `temperature_2m_max`,
`temperature_2m_min`, `wind_speed_10m_max`, `wind_gusts_10m_max`,
`precipitation_probability_max`, `et0_fao_evapotranspiration_sum` and `weather_code`.

This is a provider model forecast on a grid, retrieved at constituency centroids. It is
not a station observation and not an official Kenya Meteorological Department product.

## 2. Verification result

`forecast.verification.present` is **missing** (severity medium). No row exists in
`forecast_verifications`. The run did not invent an accuracy score.

The existing verification path (`nci_forecast/verify.py`) requires at least **10 paired
forecast–observation values** before it computes a metric. It evaluates a forecast only
where an observation exists for the same area, variable and valid day. The current
database has:

- forecast values from 2 to 8 December 2026;
- forecast-source hourly rows from 2 to 4 December 2026;
- no independent reanalysis or station observations.

Joining the forecast to the same provider's forecast rows would not be independent
verification, so it is not performed.

`forecast.warnings.evaluated` is also **missing**. No warning-evaluation row exists, so
the conversion of forecast thresholds into alert candidates is unmeasured.

## 3. Provenance finding

`forecast.runs.provenance` is a **warning**: 1 of 1 run lacks a provider issue time.
Open-Meteo does not expose the underlying model cycle issue time, and NCI correctly
refuses to relabel retrieval time as issue time. The run metadata records this explicitly:

```json
{
  "run_issue_time_available": false,
  "run_issue_time_note": "Open-Meteo does not expose the underlying model cycle issue time. generated_at is the retrieval time and is never relabelled as an issue time."
}
```

The stored `forecast_runs` row also has null `run_issue_at` and null `retrieval_at`,
although the metadata contains a retrieval timestamp. This is a provenance gap to correct
in the ingestion write path; it does not create a false accuracy claim, but it weakens
lead-time auditability.

## 4. Metrics that are deliberately absent

| Metric | Why absent |
|---|---|
| MAE / RMSE / bias | No paired independent observations |
| Correlation | No paired independent observations |
| Probability of detection | No event catalogue and no verified alerts |
| False-alarm ratio | A silence-based ratio would be invalid |
| Brier score | No probability–observation pairs |
| Lead-time skill | Provider issue time unavailable; observation pairs absent |

A metric is not published with a sample below 10 pairs. A single forecast run is not a
verification period, and one dry or wet day is not evidence of model skill.

## 5. What would make verification possible

1. Acquire a validated independent daily series (NASA POWER or station data) for the same
   constituency areas and dates.
2. Ensure units match the canonical dictionary before pairing (notably wind in m/s).
3. Accumulate a defined evaluation period with at least 10 pairs per variable and area.
4. Store `run_issue_at` where the provider supplies it, and `retrieval_at` on every run.
5. Run `nci-forecast verify` and record the result with its sample size and period.
6. Publish metrics with the period, sample, spatial support and comparison source.

## 6. Reproduce the evidence

```bash
cd services/climate-api
set -a; . ../../.env.local; set +a
.venv/bin/python -m nci_verify.cli run --kind forecast
```

```sql
select r.run_label, r.valid_from, r.valid_to, r.horizon_hours,
       r.run_issue_at, r.retrieval_at, count(v.*) as values
from public.forecast_runs r
left join public.forecast_values v on v.run_id = r.id
group by r.id
order by r.generated_at desc;

select count(*) from public.forecast_verifications;
```

## 7. Limitations

- The run is a single provider run covering six days, not a climatological evaluation.
- Forecast values are grid-cell values at centroids, not measurements of wards or farms.
- No independent observation is stored, so no skill statement is possible.
- The short forecast window would be inadequate even if a few pairs existed.
- A future metric would still describe model-to-reanalysis agreement, not farm-level
  outcomes or user benefit.

**Conclusion:** Forecasts are stored and inspectable, and the verification machinery is
present, but NCI has not verified forecast performance. Any statement that the forecast
is “accurate” for Nyeri would be unsupported by the current evidence.
