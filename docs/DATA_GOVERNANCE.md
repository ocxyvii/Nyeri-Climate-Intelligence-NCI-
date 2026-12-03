# Data governance

Governance here means the rules that stop NCI from publishing something it
cannot defend. They are implemented partly in the schema, partly in review
process, and partly in the interface contract.

## 1. Provenance requirements

Every dataset version must record, before approval:

| Field | Where | Requirement |
| --- | --- | --- |
| Provider | `data_providers` | Named organisation, not a personal contact |
| Dataset identity | `datasets.slug`, `name` | Stable and unique |
| Product type | `datasets.product_type` | Station, satellite, reanalysis, NWP, climatology, derived, boundary, other |
| Licence and attribution | `datasets.licence`, `data_providers.licence_url` | Exact terms and required credit text |
| Access route | `datasets.access_url` | The documented endpoint used |
| Temporal extent | `dataset_versions.temporal_start/end` | Actual, not nominal |
| Spatial extent | `dataset_versions.spatial_extent` | Actual, validated against the intended coverage |
| Units and variables | `dataset_variables` | One row per variable, with unit |
| CRS | `datasets.crs` | Source CRS; transformed CRS recorded in processing notes |
| Checksum | `dataset_assets.checksum_sha256` | SHA-256 of the exact file |
| Processing history | `dataset_versions.provenance` (JSONB) | Ordered steps, tool versions, parameters |
| Approver | `approved_by`, `approved_at` | Enforced by CHECK constraint |

A derived aggregate additionally records the source version, the method
(`mean`, `sum`, anomaly, percentile, …), the period and the sample count. A
number without these cannot be inserted into `climate_aggregates`.

### 1.1 Storage layers

`dataset_asset_layer` distinguishes what a file is, and the pipeline never
promotes a file between layers implicitly:

| Layer | Meaning | Rule |
| --- | --- | --- |
| `raw` | Exactly what the provider served, byte for byte | Never edited; retained for reproducibility |
| `validated` | Raw file accepted by the checks | Same bytes as raw; the verdict lives in `quality_reports` |
| `processed` | Converted or standardised (units, CRS, de-accumulation) | Conversion parameters recorded in the version's `processing` |
| `derived` | A new product computed from one or more versions | Must reference its source version(s) and method |

A derived file never overwrites a raw file, and a raw file is never replaced by
a cleaned version under the same name. Stage 02 wrote `raw` and `derived` layers
(SHA-256 per file) and no `processed` layer, because no unit conversion has been
applied yet.

## 2. Distinct data types are not interchangeable

Forbidden in product code, queries and copy:

- Labelling reanalysis or satellite estimates as observations.
- Combining station and satellite rainfall in one series without separate
  series identities.
- Presenting a climatological average as a measurement of a specific event.
- Describing a forecast from a global NWP model as an NCI prediction, or an NCI
  prediction as an official KMD product.

A comparison product (for example, satellite rainfall against station rainfall)
is allowed and valuable, but it must be presented as a comparison with a stated
method and it must show both product identities.

## 3. Dataset lifecycle

```
draft → validating → validated → approved → published → deprecated → withdrawn
                    ↘ rejected
```

| Transition | Requires | Evidence |
| --- | --- | --- |
| draft → validating | Dataset registered, file uploaded | `dataset_assets` row with checksum |
| validating → validated | Automated and manual checks | `validation_summary` populated |
| validated → approved | `dataset.approve` permission | `approved_by`, `approved_at` |
| approved → published | Scientific review sign-off | Public product rendered with attribution |
| published → deprecated | Superseded version exists | Successor version reference |
| any → withdrawn | Reason recorded | Existing products remain traceable but are no longer offered |

New data never automatically enters production models. Approval for publication
and eligibility for training are separate decisions, recorded separately.

## 4. Validation checks (minimum)

Structural: file opens, declared format matches content, parseable schema.
Semantic: expected variables present; units present and plausible; CRS declared.
Temporal: coverage matches the stated period; no impossible timestamps;
duplicate timestamps rejected by the uniqueness constraint.
Spatial: extent intersects the intended area; geometry valid and non-empty;
coordinates in range for the declared CRS.
Quality: missing-value encoding understood; outliers flagged, not silently
dropped; station identifiers matched against the station registry, never
fuzzy-matched and silently merged.
Provenance: checksum stored; source URL and retrieval timestamp recorded.

Checks produce a machine-readable `validation_summary`, which is retained with
the version and shown to administrators. A failed check does not produce a
"partial" dataset row: the version stays `rejected` with its reason.

### 4.1 Quality records and their statuses

Every check is written to `quality_reports` with one of four statuses:

| Status | Meaning | Effect on the version |
| --- | --- | --- |
| `pass` | Check ran and succeeded | None |
| `warning` | Check ran and found a documented limitation | Version `validated`, job `completed_with_warnings` |
| `fail` | Check ran and found a defect | Version `rejected`, job `failed` |
| `missing` | Check could not run | Never counted as a pass; surfaced to administrators |

`missing` exists so that "we did not check" cannot be mistaken for "we checked
and it was fine". Stage 02 produced 97 reports: 89 pass, 8 warning, 0 fail, 0
missing. The eight warnings are listed verbatim in
`docs/DATA_ACQUISITION_REPORT.md`.

### 4.2 Job states and interruption

`ingestion_jobs.status` moves through `queued → running → downloading →
validating → processing → completed | completed_with_warnings | failed`.
`completed_with_warnings` is deliberately distinct from `completed`: a version
with a scientific caveat must not look clean.

A worker killed mid-run leaves a job in a running state. `nci-ingest recover
--older-than <minutes>` marks abandoned jobs `failed` with an explicit reason,
so an interrupted download is never displayed as in progress forever, and never
as successful. Stage 02 exercised this after an interrupted re-run.

Re-running a source is idempotent at dataset, version and asset level: the
upserts key on slug, version label and storage path, and a fresh job row records
the attempt without duplicating data.

## 5. Model lifecycle and evidence

```
draft → training → evaluating → approved → deployed → retired
                            ↘ rejected
```

Rules:

1. A model version may only train on **approved** dataset versions, recorded in
   the training record.
2. Evaluation must include a baseline. For climatological targets the baseline
   is a stated climatology; for persistence targets it is the last observation.
3. Temporal validation uses held-out periods, not random splits of consecutive
   data.
4. Spatial validation is required for any claim of spatial generalisation.
5. Metrics are stored per evaluation with sample size and period. A metric
   without a sample size is treated as unverified.
6. Approval requires model approval permission and an accountable approver.
7. Deployment records timestamps; rollback re-points to a previously approved
   version and does not delete the newer one.
8. Post-deployment monitoring compares live performance with the evaluation
   baseline; degradation is a review trigger, not an automatic retrain.

NCI will not claim a model "works" because it produces plausible output.

## 6. Corrections and withdrawals

Providers revise data. NCI handles this by versioning:

- A revised source becomes a new `dataset_versions` row.
- Aggregates are recomputed against the new version; the old version and its
  aggregates remain for audit.
- A product depending on a withdrawn version is withdrawn or recomputed, and the
  change is recorded in `audit_logs`.
- Public pages show the dataset version and generation time so a published
  figure can be reconciled with a later correction.

## 7. Retention

| Object | Retention |
| --- | --- |
| Source files | Retained while the version is referenced by a published product |
| Approved aggregates | Indefinite |
| Validation summaries | Indefinite |
| Audit records | Indefinite, append-only |
| Ingestion job logs and quality reports | 24 months, then summarised |
| Model artefacts | Retained for the deployed version and its predecessor |

## 8. Access to data

- Public: published products, approved aggregates, approved model evaluations.
- Institutional: same plus full catalogue metadata, longer series, exports.
- Administrators: raw files, job logs, validation details, audit records.
- No role receives credentials or unrestricted file URLs; downloads are issued
  as short-lived signed URLs after an authorisation check.

## 9. Honesty rules for the interface

1. A blank or unavailable product says so; it never shows a placeholder value.
2. Sample, synthetic or example data is never used in a production surface.
3. Forecast surfaces carry: product identity, experimental status, model
   version, generation time, validity window, coverage, horizon, limitations.
4. An "official warning" style is never used for NCI output.
5. Counters and status panels are derived from code (`lib/platform-status.ts`),
   not typed into copy.
