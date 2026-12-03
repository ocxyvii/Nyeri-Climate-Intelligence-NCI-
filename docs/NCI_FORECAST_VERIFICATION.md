# NCI forecast verification

Stage 12 · written 2026-12-01.

## 1. Purpose

Verification answers whether a stored forecast matched what later happened. It is
the only route by which NCI may claim forecast skill, and it deliberately refuses
to produce a metric from a thin sample.

## 2. Pairing rules

A forecast value and an observation are paired only when all of these hold:

| Rule | Implementation |
| --- | --- |
| Same location | `location_slug` matched (constituency centroid) |
| Same calendar day | UTC date of `valid_at` equals UTC date of `observed_at` |
| Forecast came first | forecast `retrieval_at` precedes the end of the observed day |
| Lead time bounded | `0 ≤ lead_hours ≤ 48` |
| One value per model/day | latest run inside the lead window; a day is never counted twice |

Verification data is NASA POWER MERRA-2 daily reanalysis (`nasa-power-daily`),
the same reanalysis used to build the indicators. This is a **reference dataset,
not a station observation**, and it shares the model's grid scale. It can detect
gross forecast bias but cannot substitute for gauge verification.

## 3. Metrics

| Metric | Definition |
| --- | --- |
| MAE | mean absolute error, forecast − observed |
| RMSE | root mean squared error, same pairs |
| Bias | mean signed error; positive means the forecast ran high |
| Event detection | 2×2 table at a 1.0 mm/day threshold: hits, misses, false alarms, correct negatives |
| Probability | Brier score where a probability was stored |

A metric is written only when the pair count reaches `MIN_PAIRS = 10`. Below that
the row carries `status = insufficient_sample`, the pair count and a note — never
a zero error and never a "perfect" score from one lucky day.

## 4. Current state (2026-12-01)

`nci-forecast verify` wrote **54 rows**, all `insufficient_sample`:

- 3 models with values × 6 areas × 3 variables (precipitation, Tmax, Tmin);
- 0 matched days, because the stored forecasts cover 2026-12-01 → 2026-12-07 and
  the stored NASA POWER reanalysis covers 2026-11-21 → 2026-11-26. There is no
  overlap, so there is nothing to pair.

The API reports `computed: 0` and says so. This is the intended behaviour of a
new verification service: it has no skill claim to make yet.

## 5. How a sample accumulates

1. The live worker continues ingesting NASA POWER daily values; each day adds a
   day of reference data.
2. Forecast runs are already stored per retrieval hour. Once reference days cover
   days the forecasts predicted, pairs appear automatically on the next
   `nci-forecast verify`.
3. After 10 matched days per model and location, the same command writes MAE,
   RMSE, bias and, for precipitation, the event table and Brier score.

No code change is needed: the rule is sample size, not configuration.

## 6. Interpretation rules

- A model may be verified against reanalysis and still be wrong about a
  convective cell: reanalysis is an interpolated product with its own error.
- Lead time matters. The current pairing window is 0–48 hours; skill at 72 hours
  and 7 days must be reported separately once samples exist.
- Brier score requires a probability. NCI stores only the provider's
  `precipitation_probability`, which is model-derived and not calibrated against
  Kenya observations; the score will describe that product, not a calibrated
  ensemble.
- A low RMSE at one point does not transfer to another; results are stored per
  location.
- Verification of an alert (did the event occur?) is a different record:
  `alert_verifications`, described in `NCI_ALERT_GOVERNANCE.md`.

## 7. API

```http
GET /warnings/verifications
```

Returns each row with model, area, variable, lead time, pair count, status and
the metrics that are legitimate for its sample. `computed` counts rows with a
usable sample; `total` counts all rows, including the ones withholding metrics.

## 8. Limitations

1. No overlapping sample yet, so **zero verification metrics exist**.
2. Reference data is reanalysis, not gauges.
3. Only 0–48 hour leads are paired.
4. Probability calibration cannot be assessed until a probability sample of at
   least 10 days exists.
5. The six points resolve to two grid cells, so verification is effectively
   testing two locations.
