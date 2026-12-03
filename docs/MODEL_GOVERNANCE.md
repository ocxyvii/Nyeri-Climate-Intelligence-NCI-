# Model governance

Stage 06 provides a model registry, a versioned lifecycle and a controlled
retraining path. The registry is real; no model has been approved.

## Registry contents

Code registry (`nci_risk/models.py`) and database (`model_versions`,
`model_evaluations`, `model_predictions`):

| Field | Stored where |
| --- | --- |
| Model ID (`model_key`) and version | `model_versions` |
| Name, purpose, framework | `model_versions` |
| Model type and target | code registry |
| Training data note | `model_versions.training_data_note` |
| Feature definitions | code registry |
| Hyperparameters | `model_versions.hyperparameters` |
| Training / validation / test periods | evaluation rows + `training_data_note` |
| Code reference | code registry and engine version |
| Evaluation metrics and baselines | `model_evaluations` |
| Uncertainty | evaluation notes and prediction interval columns |
| Limitations | code registry, served by the API |
| Approval status and approver | `model_versions.status`, `approved_by`, `approved_at` |
| Deployment status | `model_versions.status`, `deployed_at` |
| Creation and last evaluation | `created_at`, `updated_at`, `model_evaluations.computed_at` |

## Lifecycle

```
draft → training → evaluating → approved → deployed → retired
                        └──────► rejected
```

* New candidates are written as `evaluating`. Training completion never advances
  a model.
* `approved` and `deployed` require `approved_by` and `approved_at`; the database
  constraint `model_versions_approval_complete` rejects the row otherwise.
* A retired model remains in the registry with its evaluation history. Nothing is
  deleted.
* Each stored prediction references the exact `model_version_id` that produced it.

### Current registry state

| Model | Version | Status | Deployed |
| --- | --- | --- | --- |
| `nci_monthly_rainfall_ridge` | 2026.11.1 | evaluating | no |
| `nci_monthly_temperature_ridge` | 2026.11.1 | evaluating | no |
| `nci_drought_flag_logistic` | 2026.11.1 | evaluating | no |

## Approval

A model may be promoted only when all of the following are recorded:

1. A named evaluation report with out-of-sample metrics and baselines.
2. A stated purpose and decision the model informs.
3. Documented uncertainty and failure modes.
4. Independent review by a qualified technical reviewer.
5. A named human approver in `model_versions.approved_by`.
6. For public-facing use, county or institutional acceptance of the wording.

The API exposes `governance.deployment_status` and refuses to present predictions
as official forecasts regardless of model status.

## Retraining and change control

New data does **not** retrain or replace a production model automatically. The
controlled path is:

1. Acquire new data and register its dataset version.
2. Run Stage 04 validation; a failed product stops the process.
3. Train a candidate in a new version.
4. Evaluate on the same protocol and, where possible, an independent period.
5. Compare with the current approved model on identical folds.
6. Record the comparison in `model_evaluations`.
7. Obtain human approval.
8. Deploy the new version and retain the previous one for rollback.

A version bump is required for any change to features, hyperparameters, training
window or preprocessing. Silent in-place replacement is not permitted.

## Monitoring

The following are defined; live monitoring awaits an operational feed:

| Signal | Metric | Action threshold (proposed, not approved) |
| --- | --- | --- |
| Input completeness | % of expected months present | below 95%: block prediction |
| Missing variables | count of required series absent | any: block prediction |
| Distribution shift | change in 12-month mean vs training | review, do not auto-retrain |
| Forecast error | rolling 12-month MAE vs backtest MAE | > 1.5×: suspend and review |
| Prediction drift | shift in predicted distribution | review |
| Execution failure | run status | alert the operator |

No threshold above is operational. They are proposals for institutional review.

## Reproducibility

* Deterministic solvers, fixed hyperparameters, fixed bootstrap seed.
* The input product digest is stored in `risk_runs.input_digest`; the config hash
  covers engine version, methodology, product digests, hazard registry and model
  versions.
* Predictions store `features_asof` and `valid_at`, with a database constraint
  enforcing `features_asof < valid_at`.
* A repeated run over unchanged inputs reuses the same run and produces identical
  metrics (tested).

## Roles

| Action | Role |
| --- | --- |
| Train and evaluate a candidate | technical analyst (CLI, service role) |
| Review evaluation | technical reviewer |
| Approve a model | institutional manager / system administrator |
| Deploy | system administrator, after approval |
| Retire | system administrator, with a recorded reason |
| Change a methodology or threshold | institutional review, then a versioned code change |

The database grants no model write policy to `anon` or `authenticated`. The Stage
03 RLS policy for `model_versions` requires the `model.train` permission for
insert/update, and `model.approve` for approval states.

## What is missing

* No model has been independently reviewed or approved.
* No operational error monitoring exists, because no live forecast feed exists.
* No reliability calibration for the probabilistic model.
* No cost–loss analysis with the county.
* No named model owner or service-level agreement.
