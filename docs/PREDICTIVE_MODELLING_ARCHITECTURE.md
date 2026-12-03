# Predictive modelling architecture

NCI has a working predictive framework with three evaluated candidates. None is
approved or deployed. The results are reported as backtests, including the
candidate that fails.

## Design rules

1. **One model, one problem.** No model claims to predict "climate risk".
2. **A baseline is mandatory.** Climatology and persistence are computed on the
   same out-of-sample months.
3. **Chronological validation.** No random shuffle of a monthly series. Test
   blocks move forward in time; features use only months before the target.
4. **Complexity must earn its place.** A model that does not beat its baseline is
   reported as failing and is not promoted.
5. **Training is not deployment.** A completed training run leaves the model at
   `evaluating`.
6. **Uncertainty is stated.** An 80% empirical interval is reported where it can
   be computed, with its limitations; it is not a calibrated predictive
   distribution.

## Candidate models

| Key | Type | Target | Horizon | Baselines |
| --- | --- | --- | --- | --- |
| `nci_monthly_rainfall_ridge` | ridge regression | monthly rainfall total (mm) | 1 month | calendar-month climatology, persistence |
| `nci_monthly_temperature_ridge` | ridge regression | monthly mean temperature (°C) | 1 month | calendar-month climatology, persistence |
| `nci_drought_flag_logistic` | L2 logistic regression | P(SPI-3 ≤ −1.00) | 1 month | training base rate, persistence |

Implementation: numpy only. scikit-learn is not installed in this environment and
is not part of the validated stack. The ridge and logistic solvers are explicit
and auditable; ridge uses a closed-form normal equation with standardised
features, logistic uses Newton–Raphson with L2 regularisation.

### Features

* Rainfall: lag 1, lag 2, lag 3, 3-month mean, annual sine/cosine harmonics.
* Temperature: the same structure on monthly mean temperature.
* Drought flag: SPI-3 lag 1–3, previous-month rainfall, annual harmonics.

Every feature for month *t* uses data from months before *t*. The label for the
drought model is SPI-3 at month *t*; predicting it from earlier months is a
legitimate one-step-ahead task, and it does not add independent information beyond
the SPI history.

### Hyperparameters

Fixed, not tuned on the test folds: ridge α = 1.0, logistic L2 = 1.0 with 25
Newton iterations, minimum training window 120 months, 12-month test blocks.
Fixing them avoids selecting a configuration on the evaluation period.

## Training data

Stage 04 validated NASA POWER daily products for six Nyeri points, 1991-01-01 to
2025-12-31, aggregated to 420 complete months per point. Six points resolve to two
distinct daily rainfall series, so the effective spatial sample is two, not six.

This is a short record for climate prediction. It supports one-month statistical
persistence and seasonality; it does not support seasonal forecasting, spatial
generalisation or deep learning.

## Validation protocol

```
prepared rows:  1991-04 … 2025-12   (3 lags consumed)
training start: first 120 rows
for each fold:  train on all rows before the block
                predict the 12-month block, one step ahead
                compare with climatology and persistence on those months
pooled metrics: all out-of-sample months
```

No future month enters training for an earlier prediction. A missing month breaks
the contiguous series rather than being interpolated.

## Metrics

* Continuous: MAE, RMSE, bias, correlation, and MAE skill against climatology and
  persistence.
* Binary: precision, recall, F1, PR-AUC, ROC-AUC, Brier score, confusion matrix
  and the base rate.
* Skill interval: paired bootstrap over out-of-sample absolute errors, 1,000
  draws, fixed seed, 95% interval.

Accuracy is not reported as a headline. With rare drought months, accuracy would
reward predicting "no drought" every time.

## Measured results (Kieni, 295–297 out-of-sample months)

### Monthly rainfall

| Metric | Ridge | Climatology |
| --- | --- | --- |
| MAE | 52.56 mm | 43.39 mm |
| RMSE | 77.16 mm | 66.56 mm |
| Bias | −8.24 mm | −9.06 mm |
| Correlation | 0.33 | 0.59 |

**Conclusion: no improvement.** MAE skill is −0.21; the candidate is worse than
climatology and does not earn operational use. It does beat persistence (MAE
skill +0.21), which mostly reflects that rainfall has little month-to-month memory
and that climatology is a strong baseline. This is a genuine negative result and
is retained as such.

### Monthly mean temperature

| Metric | Ridge | Climatology |
| --- | --- | --- |
| MAE | 0.457 °C | 0.494 °C |
| RMSE | 0.570 °C | 0.621 °C |
| Bias | −0.116 °C | −0.216 °C |
| Correlation | 0.783 | 0.765 |

**Conclusion:** out-of-sample MAE is 7.5% better than climatology at this point.
That is a modest, plausible result given temperature's seasonal persistence. It is
still a backtest on one grid cell and does not justify operational use.

### Drought flag (SPI-3 ≤ −1.00)

| Metric | Logistic | Base rate |
| --- | --- | --- |
| Base rate / PR-AUC | 0.526 PR-AUC | 0.106 |
| ROC-AUC | 0.888 | — |
| Brier | 0.0796 | 0.1108 |
| Precision | 0.650 | — |
| Recall | 0.351 | — |
| F1 | 0.456 | — |

**Conclusion:** better than chance in this backtest, but recall is low: the model
misses about two-thirds of moderate-dry months at the 0.5 threshold. PR-AUC 0.526
against a 0.106 base rate is encouraging but based on a small number of events in
a single grid cell. Not approved for operational use, and not a drought warning.

## Uncertainty

* **Continuous predictions:** an 80% empirical interval from in-sample residuals
  is stored. It is not calibrated and it is symmetric in construction; rainfall is
  skewed, so the interval is indicative only.
* **Drought probability:** a probability is reported without an interval. Its
  reliability has not been assessed with a reliability diagram because there are
  too few events for stable binning.
* **Model spread:** only one model family is evaluated per target. No ensemble
  spread is claimed.
* **Spatial uncertainty:** six points, two series. Cross-site generalisation is
  untested.

## Reproducibility

* Fixed hyperparameters and fixed bootstrap seed.
* Deterministic numpy solvers; a second run returns identical pooled metrics
  (tested).
* Every prediction stores model key, version, feature cutoff, valid month and the
  run that produced it.
* `model_predictions` has a database constraint `features_asof < valid_at`, so a
  look-ahead row cannot be inserted.

## What is not implemented

* Seasonal or sub-monthly forecasting.
* Random forests, gradient boosting or neural networks. With 420 monthly rows and
  two effective series, they could not be validated; adding them would be
  complexity without evidence.
* Spatial holdout validation across catchments or wards (no compatible hazard
  grid).
* Probabilistic calibration, reliability diagrams and sharpness scores.
* Operational monitoring of live forecast errors (no live feed).

## Requirements before operational use

1. Gauge observations and a longer, quality-controlled record.
2. A multi-source rainfall product for cross-validation.
3. Independent evaluation on a period not used in model development.
4. Reliability assessment for the probabilistic model.
5. A documented cost–loss analysis with the county, because the value of a warning
   depends on the decision it informs.
6. Institutional approval and a named model owner.
