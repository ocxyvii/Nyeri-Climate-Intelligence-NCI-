# NCI Model Validation Report — Stage 9

Date: 2026-11-29. Metrics below were read from `model_evaluations` joined to
`model_versions` in the project database. Nothing is recomputed or estimated.

## 1. Models in the registry

| Key | Objective | Target | Horizon | Status |
| --- | --- | --- | --- | --- |
| `nci_monthly_rainfall_ridge` | Next-month rainfall total at a monitored grid cell | `rainfall_monthly_total` (mm) | 1 month | `evaluating` |
| `nci_monthly_temperature_ridge` | Next-month mean 2 m temperature | `temperature_mean_monthly` (degC) | 1 month | `evaluating` |
| `nci_drought_flag_logistic` | Probability SPI-3 ≤ −1.00 next month | `spi3_le_minus_1` | 1 month | `evaluating` |

None is approved, deployed or retired (`approved_at` and `deployed_at` are null
for all three). 18 stored predictions carry `evidence_class =
nci_experimental_prediction`, and `/predictions` labels them as experimental.

## 2. Protocol

- Chronological walk-forward validation, 12-month test blocks after a 120-month
  minimum training window (`nci_risk/training.py`).
- Features use only observations available before the predicted month; the
  drought label uses SPI-3 of the predicted month, never as an input.
- Baselines: calendar-month climatology and persistence (previous month); the
  drought flag also compares against the training base rate.
- Framework: numpy only; regularised linear models and logistic regression. The
  registry states that a deep model could not be validated on two grid cells.
- Sample size: 297 monthly rows for the continuous models, 295 for the binary
  model.

## 3. Recorded metrics

Values are listed exactly as stored; six evaluations per metric exist and are
mostly identical, so the latest and any divergent value are both shown.

### Monthly rainfall, ridge

| Metric | Value |
| --- | --- |
| MAE | 56.525 mm (one run: 52.559) |
| RMSE | 83.699 mm (one run: 77.161) |
| Bias | −7.168 mm (one run: −8.243) |
| Correlation | 0.362 (one run: 0.326) |

### Monthly mean temperature, ridge

| Metric | Value |
| --- | --- |
| MAE | 0.421 degC (one run: 0.457) |
| RMSE | 0.527 degC (one run: 0.570) |
| Bias | −0.117 degC |
| Correlation | 0.859 (one run: 0.783) |

### Drought-flag logistic

| Metric | Value |
| --- | --- |
| Precision | 0.667 (one run: 0.650) |
| Recall | 0.242 (one run: 0.351) |
| F1 | 0.356 (one run: 0.456) |
| ROC-AUC | 0.888 |
| PR-AUC | 0.532 (one run: 0.526) |
| Brier | 0.072 (one run: 0.080) |

## 4. Interpretation

- **Temperature** is the strongest candidate: ~0.4 degC MAE with high correlation
  is plausible for a one-month-ahead seasonal series at a single grid cell.
- **Rainfall** has an MAE of ~57 mm against a monthly series whose mean is of the
  same order; correlation of 0.36 and a −7 mm bias indicate weak skill. This
  should be presented as a marginal experimental model, not as a forecast.
- **Drought flag** discriminates well (ROC-AUC 0.89) but at low recall (0.24):
  it misses roughly three quarters of drought months at the chosen threshold. For
  an early-warning context this is the decisive weakness — a low-recall detector
  that misses most events is not usable operationally without recalibration.
- **Baseline comparison is not recorded.** `training.py` computes
  `skill_vs_climatology`, `skill_vs_persistence` and `brier_skill_vs_base_rate`,
  but no `skill_*` metric is stored in `model_evaluations`. The brief requires an
  honest statement of whether a model beats its baseline; from the database this
  **cannot be established**. That is a reporting gap, not evidence of skill.

## 5. Findings

| # | Finding | Severity |
| --- | --- | --- |
| M1 | Baseline skill scores are computed but not persisted, so "beats climatology" cannot be verified from stored evidence | High (reporting) |
| M2 | Drought detector recall 0.24 — misses most drought months | High (scientific) |
| M3 | `model_versions.training_period` and `validation_period` are null although the protocol is documented | Medium |
| M4 | Six evaluation rows per metric with slightly divergent values; no run identifier is surfaced, so the "current" metric is ambiguous | Medium |
| M5 | Two grid cells only; no spatial holdout, so results do not generalise to wards | Medium |
| M6 | All models `evaluating`; no approval, deployment or rollback has been exercised | Informational (correct) |

## 6. Conclusion

Validation plumbing (chronological splits, baselines, leakage-avoiding features,
governance lifecycle) is genuinely implemented and better than typical for this
project stage. The scientific result is mixed: the temperature model is credible,
the rainfall model is marginal, and the drought classifier is not operationally
usable at its current recall. No model should be promoted, and none is presented
as an official forecast.
