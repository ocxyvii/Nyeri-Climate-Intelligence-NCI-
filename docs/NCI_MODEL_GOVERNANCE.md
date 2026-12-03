# NCI Scientific Model Governance

**Status:** lifecycle metadata, evaluation records, promotion guards and
transactional promotion are implemented and tested. No model is operational.

## 1. Current models

Three candidates (`nci_monthly_rainfall_ridge`,
`nci_monthly_temperature_ridge`, `nci_drought_flag_logistic`) are stored with
status `evaluating`. Each has walk-forward evaluations against persistence and
climatology. None is approved or deployed. Their limitations include coarse
reanalysis points, short monthly records and no operational validation.

## 2. Required metadata

`model_versions` now carries: model key, version, name, objective, framework,
status, training-data note, hyperparameters, maintainer, validation summary,
limitations, uncertainty note, training/validation periods, last evaluation,
approval/deployment/retirement timestamps and rollback-of reference.

`model_evaluations` stores metric, value, baseline, sample size, evaluation
period, spatial scope and notes. `model_promotions` is append-only history with
actor, rationale, before/after status and an evaluation snapshot.

## 3. Lifecycle

`draft → training → evaluating → approved → deployed → retired`
with `rejected` and rollback via retiring the current deployment and promoting an
already-approved prior version.

Rules enforced by `guard_model_promotion` and
`promote_model_version`, using one shared transition matrix
(`model_transition_is_allowed`, migration 0017):

1. Training/evaluation never deploys automatically.
2. `approved`/`deployed` require stored evaluation rows.
3. `approved`/`deployed` require a named accountable auth user and timestamp.
4. `deployed` must previously be `approved`.
5. A deployed model can only be retired; a retired model is terminal.
6. `approved` cannot move back to `evaluating`; the database trigger now rejects
   the regression that the RPC and Python path already refused.
7. Only one version of a model key can be `deployed` at a time. Deploying over
   an existing deployment requires `retireCurrent=true`, which retires the prior
   version and records both changes in one transaction.
8. Every promotion writes history and an audit row in the same transaction.
9. A new evaluation no longer resets an existing model to `evaluating` (the
   Stage 6 sync bug is fixed).

## 4. Promotion interfaces

Administration API (system_admin only):

```
POST /api/admin/models
{
  "modelVersionId": "<uuid>",
  "toStatus": "approved",
  "rationale": "Walk-forward evaluation reviewed; limitations recorded",
  "retireCurrent": false
}
```

The route calls the database function through the service-role client. The
function is not executable by `anon`/`authenticated`.

CLI (the Python `promote_model` wrapper calls the same RPC, so CLI and API
share the transition matrix, evidence checks and `retireCurrent` behaviour):

```bash
cd services/climate-api
.venv/bin/python -m nci_governance.cli promote-model \
  nci_monthly_rainfall_ridge 2026.11.1 approved \
  --actor-id <auth-user-uuid> --actor-label "Name, role" \
  --rationale "Evaluation and limitations reviewed"
```

## 5. Validation and leakage controls

- Chronological walk-forward blocks, with features available before the target.
- Baselines on identical folds; no random split for time series.
- Per-site spatial scope recorded; results do not transfer to wards/farms.
- `model_predictions` enforces `features_asof < valid_at`.
- Predictions are labelled experimental and are never official forecasts.
- No automatic retraining on upload; retraining is an explicit job.

## 6. Rollback

1. Approve the prior version with its evaluation evidence.
2. Deploy it with `retireCurrent=true`.
3. The currently deployed version is retired and both changes are recorded.
4. Run the read API and confirm predictions name the selected version.

The database function and tests exercise promotion/retirement; a production
rollback drill has not been performed because no model is deployed.

## 7. Monitoring (proposed)

Not implemented: prediction drift, calibration monitoring, input-distribution
drift, automatic degradation alerts. Model inference failures would currently be
visible only through API/job failures and admin counts.

## 8. Gaps

- No model is institutionally approved or operational.
- No model artefact hash/signature verification at deployment.
- No independent validation dataset or external scientific review.
- No drift/degradation monitor.
- No model review board or approval minutes; the technical approval record exists
  but institutional governance does not.
