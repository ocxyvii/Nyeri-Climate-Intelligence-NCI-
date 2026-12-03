# NCI Data Operations Guide

**Stage 13 — Synchronisation, datasets, insights, forecasts, models and alerts**

This guide is for administrators and data stewards who operate the NCI data
pipeline. It describes the actual job lifecycle, the transitions the console can
perform, what is retained, and what the console deliberately refuses to do.

All actions described here read or write stored PostgreSQL rows or call the
Python climate service. There is no simulated progress, no fabricated record
count and no automatic deletion of source data.

---

## 1. Operational model

```
provider request
   ↓
data_sync_jobs  (queued → running → succeeded / failed / cancelled)
   ↓
stored observations or forecast_runs
   ↓
source_health, data_sync_logs, coverage and quality records
   ↓
datasets / insights / alerts / models
   ↓
administration console + public surfaces
```

The Next.js console owns database-backed review actions. The Python
`nci_admin` service owns actions that must run next to the provider clients:
manual sync, retry/cancel, enable/disable, schedules and provider health.

The browser never receives `NCI_DATABASE_URL`, `NCI_CLIMATE_ADMIN_KEY`,
`NCI_RISK_REVIEWER_KEY` or `NCI_RISK_APPROVER_KEY`.

---

## 2. Synchronisation jobs

### States

| State | Meaning |
| --- | --- |
| `queued` | Recorded but not started. A queued job can be cancelled. |
| `running` | The provider request is in progress. |
| `succeeded` | The request completed and data was written. |
| `failed` | The request or validation failed; the error is retained. |
| `skipped` | The worker deliberately did not run the product. |
| `cancelled` | An administrator cancelled a queued job. |

`trigger_source` records `scheduled`, `manual` or `retry`. `requested_by`
records the administrator label for manual and retry runs.

A job state describes one attempt. It is not a data-quality statement.

### Manual synchronisation

The **Synchronise now** control calls
`POST /admin/sync/{provider}` on the Python service with a server-held key.

The service applies two independent duplicate protections:

1. a PostgreSQL session advisory lock per provider;
2. a check for a running job for the same provider within the last 20 minutes.

If either check fails, the request is refused. The console reports the refusal;
it does not create a second ingestion.

A manual run records `trigger_source = manual` and the actor. It obeys the same
provider licence, validation and idempotency rules as the scheduled worker.

### Retry

**Retry failed job** calls `POST /admin/sync/jobs/{id}/retry`.

- A running job cannot be retried; wait for it to finish.
- The retry starts a new attempt for the same provider through the real
  acquisition path.
- The new row records `trigger_source = retry`; the failed row remains.
- The response names `retried_from` so the chain is traceable.

### Cancel

**Cancel** calls `POST /admin/sync/jobs/{id}/cancel`.

Only a `queued` job can be cancelled. A running provider request is allowed to
finish so a partial download is not left unrecorded. The cancellation writes
`cancelled`, a finish time and `cancelled by administrator`, then appends an
audit row.

### Job detail

Each job exposes:

- provider and product;
- status, attempt number and trigger source;
- queued, started and finished times;
- records acquired;
- coverage and quality summary where stored;
- bounded error text;
- logs from `data_sync_logs` with level, message, detail and time;
- next scheduled run from the provider schedule.

If a field is not stored, the console says so. It does not estimate progress.

---

## 3. Data quality and coverage

The synchronisation page reports stored quality results and coverage. A missing
quality result is displayed as missing, not as a pass.

The acquisition service validates values before writing. A job may succeed while
individual quality checks fail; those are separate records. A failed quality
check does not silently delete source data.

For provider-specific resolution and coverage caveats, see
`NCI_PROVIDER_MANAGEMENT.md`.

---

## 4. Dataset review

Datasets are governed through `dataset_submissions` and `datasets`. A submission
is not a published dataset.

### Submission transitions

The server accepts only these transitions:

| From | To |
| --- | --- |
| `draft` | `submitted`, `archived` |
| `submitted` | `under_review`, `quarantined`, `rejected`, `archived` |
| `under_review` | `approved`, `rejected`, `quarantined`, `archived` |
| `quarantined` | `under_review`, `rejected`, `archived` |
| `approved` | `ingestion_pending`, `restricted`, `archived` |
| `ingestion_pending` | `processing`, `quarantined`, `rejected`, `archived` |
| `processing` | `published`, `restricted`, `quarantined`, `rejected`, `archived` |
| `restricted` | `published`, `archived` |
| `published` | `archived` |
| `rejected` | `archived`, `draft` |
| `archived` | none |

Rejection, quarantine and archive require a written note. The reviewer and time
are recorded for reviewed states. The database rejects an illegal transition
even if a client sends one.

### Licence review

A dataset carries a classification and a licence-review state:

- classifications: `public`, `open_licensed`, `restricted`, `commercial`,
  `institutional`, `sensitive`;
- licence states: `unreviewed`, `confirmed`, `requires_review`, `restricted`.

A licence decision requires a note and is audited. Publication is refused when
the licence review is incomplete. The console never marks a dataset public
merely because it was ingested.

### Retention

There is no automatic delete control. Outdated versions are archived. Important
source data, provenance and processing history are retained. A quarantine
removes a dataset from publication, not from storage.

---

## 5. Climate insight review

Stage 11 generates deterministic insights. Stage 13 separates raw analytical
output from approved public communication.

`climate_insights.review_status` is one of:

- `draft` — analytical output, not cleared for public view;
- `approved` — cleared for the public feed;
- `rejected` — unsupported or withdrawn; retained for history;
- `obsolete` — superseded; retained for history.

The public feed reads rows where `status = 'active' AND review_status =
'approved'`. Review changes are written by the guarded server route with the
service role; API roles cannot update the table directly.

The reviewer sees the supporting evidence, methodology/calculation references
and period before deciding. A rejection requires a note. The difference between
the stored analytical result and the approved statement is preserved: approving
an insight does not rewrite its numbers.

---

## 6. Forecast runs and verification

The **Forecasts** page reads stored `forecast_runs` and values. It shows:

- product and model identity;
- run label, issue time and retrieval time;
- whether the issue time was available;
- validity window and horizon;
- freshness state from stored thresholds;
- comparison across models where a comparable run exists;
- verification rows, or `withheld` when the sample is insufficient.

A forecast run is retained independently; a new run does not overwrite an older
one. A missing issue time is shown as unavailable, not guessed. Verification is
computed only when enough paired observations exist; otherwise the row says the
sample is insufficient. No skill score is invented.

---

## 7. Model governance

The **Models** page reads `model_versions` and promotion history.

A model version moves through stored lifecycle states, including `approved`,
`deployed`, `retired` and `rejected`. Promotion calls the database function
`promote_model_version`, which validates the transition, stored evaluations and
approval evidence.

Rules:

- A model cannot become operational automatically.
- `models.allow_automatic_promotion` must remain `false`.
- A promotion requires a written rationale.
- Validation evidence must exist; the database refuses promotion otherwise.
- Deployment is a separate recorded state, and rollback is a recorded promotion
  to an earlier approved version where the schema supports it.
- A rejected model remains in the registry for history.

If the registry is empty, the page says so. It does not show a demo model.

---

## 8. Alert lifecycle

Alerts are created by detection or by an authorised integration. They are never
published on generation.

### Lifecycle

```
draft → under_review → approved → published → expired
   ↓          ↓            ↓          ↓
cancelled  rejected     cancelled   cancelled
```

The exact transitions enforced by `nci_risk.alerts` are:

| From | Allowed |
| --- | --- |
| `draft` | `submit`, `cancel` |
| `under_review` | `approve`, `reject`, `cancel` |
| `approved` | `publish`, `revise`, `cancel` |
| `published` | `expire`, `cancel`, `revise` |
| `expired`, `cancelled`, `rejected` | none |

### Separation of duties

- Review actions use the reviewer credential.
- Publication, expiry and cancellation use the separate approver credential.
- A system administrator may perform both roles through the console, but the
  service still checks the role and the actor.
- The actor that created an NCI alert cannot approve or publish it when
  `requires_review` is true.
- An NCI alert without a recorded approval cannot be published.
- Emergency severity is reserved for official evidence and is refused for NCI
  analytical alerts.

Publication writes `published_at` and `issued_at`, then attempts notification
fan-out. A channel with no configured provider is recorded as blocked, never as
sent. The alert remains attributed to its issuing authority. An NCI alert is
never labelled an official government warning.

Expiry records `expired_at` and removes the alert from the active public view;
the record and its audit history remain. The public alert detail is intentionally
uncached so an expiry or publication is visible immediately.

### Notifications

Notification history is read from `notification_deliveries`. It shows channel,
status, reason and attempt time. In-app delivery is available without a
provider; email, SMS and WhatsApp are recorded as blocked until a provider is
configured.

Official warnings are stored separately and remain attributed to the issuer.
NCI does not generate them.

---

## 9. Failure handling

When an operation fails:

1. Read the bounded error on the job or provider card.
2. Check **System health** for database, Python API, provider and worker state.
3. Confirm no conflicting job is running.
4. Retry only after the cause is understood.
5. If an audit write failed after a change, treat it as an incident and inspect
   the audit log and affected record.

A transient remote-database SSL timeout occurred during Stage 13 verification;
the retry completed and recorded provenance correctly. Do not generalise one
recovery into a claim that the dependency is reliable.

---

## 10. What the console does not do

- It does not delete source data automatically.
- It does not fabricate a record count, progress percentage or quality score.
- It does not publish an alert, insight or dataset because it was generated.
- It does not promote an unvalidated model.
- It does not display provider credentials, DSNs, tokens or raw payloads.
- It does not let a reviewer publish an alert.
- It does not let an administrator change their own role or active state.

---

## 11. Verification checklist

For a release, confirm:

- [ ] a manual sync reaches the provider and records `trigger_source = manual`;
- [ ] a second immediate sync is refused as a duplicate;
- [ ] a failed job retains its error and retry records `retry`;
- [ ] a queued job can be cancelled and a running job cannot;
- [ ] provider counts match exact database counts;
- [ ] a dataset transition outside the table above is refused;
- [ ] a licence decision without a note is refused;
- [ ] an unapproved insight is absent from the public feed;
- [ ] an alert cannot be published before approval;
- [ ] an expired alert leaves the active public view but remains in history;
- [ ] every accepted action has an audit row.

---

## 12. Related documents

- `NCI_ADMIN_GUIDE.md` — console navigation and common tasks.
- `NCI_PROVIDER_MANAGEMENT.md` — provider identity, licences and credentials.
- `NCI_DATASET_ONBOARDING.md` — dataset intake procedure.
- `NCI_ALERT_GOVERNANCE.md` — alert governance.
- `NCI_MODEL_GOVERNANCE.md` — model lifecycle.
- `NCI_AUTOMATED_INSIGHTS.md` — insight generation.
- `NCI_OPERATIONAL_RUNBOOKS.md` — incident procedures.
