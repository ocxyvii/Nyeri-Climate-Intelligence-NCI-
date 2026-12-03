# NCI Data Governance Framework

**Status:** framework and metadata implemented on the project-local database.
Institutional agreements, retention periods and legal determinations remain
outstanding. This document does not assert legal compliance.

## 1. Purpose and scope

NCI holds climate observations, reanalysis, forecast products, administrative
geometry, derived indicators, model evaluations and risk records. This framework
defines who may add data, how its rights are recorded, how it is published, and
how an analytical result is traced to its source.

It applies to every dataset in `public.datasets`, every version and asset, the
ingestion catalogue, derived products and model training inputs.

## 2. Core rules

1. A file being downloadable does not make it redistributable.
2. Every dataset has an owner, provider, licence and explicit classification.
3. Unknown or unreviewed rights are treated as restricted.
4. A dataset is not public because it exists; publication requires an approved
   version and a confirmed licence review.
5. Derived results retain the source version, processing run, method version and
   creation time.
6. No dataset is deleted to resolve a rights dispute; it is withdrawn from
   publication and the decision is recorded.
7. Personal data is collected only for a documented account or institutional
   contact purpose and is not placed in public maps, reports or exports.

## 3. Dataset classifications

The classification enum is `public.dataset_classification`:

| Value | Meaning | Public exposure |
| --- | --- | --- |
| `public` | Public-domain or government-open material with no restriction | Only after publication and licence review |
| `open_licensed` | Open licence with attribution/notice obligations | Yes, with attribution |
| `restricted` | Access limited by the owner or unresolved terms | No |
| `commercial` | Licensed commercial product | No, unless a specific agreement says otherwise |
| `institutional` | Supplied by an institution under agreed terms | No; institutional access only |
| `sensitive` | Confidential, personal or security-sensitive | No |

`license_review_status` is one of `unreviewed`, `confirmed`,
`requires_review`, `restricted`. A published row must be classified
`public`/`open_licensed` and carry `confirmed`/`restricted`. This is enforced by
the `datasets_public_requires_licence_review` CHECK constraint and by the
dataset visibility functions.

## 4. Catalogue metadata

The following are recorded on `public.datasets` (migration 0014):

- identity: `slug`, `name`, `external_identifier`, `summary`;
- provider: `provider_id`, `data_custodian`;
- rights: `licence`, `attribution`, `classification`,
  `redistribution_allowed`, `commercial_use_allowed`,
  `license_review_status`, `license_review_note`, reviewer and timestamp;
- coverage: temporal start/end, `coverage_bbox`, `geographic_coverage`,
  spatial/temporal resolution, CRS;
- delivery: `access_url`, `data_format`, `update_frequency`;
- lifecycle: `status`, `processing_status`, `retention_policy`, timestamps;
- limitations: `known_limitations`, provider access notes;
- variables and units: `public.dataset_variables`.

`redistribution_allowed` and `commercial_use_allowed` are nullable. `NULL` means
**not reviewed**, not "yes".

### Source review register

`nci-governance catalogue` records a decision for all 16 investigated sources.
Current summary:

- 16 sources total;
- 12 `open_licensed`, 1 `public`, 2 `institutional`, 1 `restricted`;
- 13 permit redistribution and commercial use under their recorded terms;
- 3 require review: `kmd-county-products`, `kmd-enacts`, `kaop`.

The three restricted sources are not public and no agreement with KMD or KAOP is
claimed. `kaop` has an unreviewed licence and is treated as restricted.

## 5. Provenance and lineage

A derived value is traceable through:

```
dataset asset (bucket, path, SHA-256)
  -> dataset version (label, coverage, validation summary)
  -> processing/analytics/risk run (engine version, config hash, input digest)
  -> stored indicator, assessment, prediction or alert
```

The database stores metadata and checksums, not scientific file bytes. The file
remains in the private object store or local data root.

## 6. Roles and decision rights

NCI uses the existing Stage 1 role model plus permission codes, rather than
inventing a parallel role system:

| Function | Existing role/permission |
| --- | --- |
| Public reader | `anon` |
| Registered member / researcher | `member` with `dataset.read`, `model.read` |
| Institutional analysis | `institutional_analyst` with `analysis.advanced` |
| Data submission / ingestion | `institutional_manager` with `dataset.upload`, `ingestion.manage` |
| Licence/version approval | `dataset.approve` (currently `system_admin`) |
| Model approval/deployment | `model.approve` (currently `system_admin`) |
| Alert publication | `risk.publish` plus reviewer/approver keys |
| User and audit administration | `system_admin` with `user.manage`, `system.audit` |

A future data-steward role can be added to `app_role` with the same permissions;
it has not been added merely to match a proposed org chart.

## 7. Lifecycle

```
draft -> submitted -> under_review -> approved -> ingestion_pending
      -> processing -> published | restricted -> archived
                  \-> rejected / quarantined
```

Only an authorised reviewer can approve or publish. A submission never becomes
public because a file was uploaded. See `NCI_DATASET_ONBOARDING.md`.

## 8. Retention

`retention.policy` is seeded as `stakeholder_decision`, not a promise. No
retention period is enforced because source licences, institutional terms and
Kenyan legal requirements have not been reviewed by the data owners. Until that
decision:

- raw source files remain in the private store and are not deleted;
- withdrawn datasets are marked withdrawn/archived;
- audit rows are append-only;
- a deletion request is escalated to the data custodian and legal reviewer.

## 9. Audit

`public.audit_logs` records actor, role, action, entity, before/after state and
request identifier. Submission transitions and model promotions have dedicated
triggers/functions that write audit rows. The table rejects UPDATE and DELETE.

## 10. Current gaps and required approvals

- Written KMD/KAOP terms and redistribution permission: **not obtained**.
- Legal review of each licence and commercial-use decision: **not performed**.
- Data-sharing agreements and named custodians: **not established**.
- Retention and deletion schedule: **stakeholder/legal decision**.
- A data-protection impact assessment: **not performed**.
- Hosted schema: **not applied** (see `NCI_DATABASE_SETUP.md`).

No government partnership, endorsement or data-supply agreement is claimed.
