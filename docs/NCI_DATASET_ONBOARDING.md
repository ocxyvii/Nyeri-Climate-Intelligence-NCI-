# NCI Dataset Onboarding and Approval

**Status:** state machine, audit and admin API implemented and tested on the
local database. Automatic malware scanning and a public upload portal are not
implemented.

## 1. Principle

Onboarding is a sequence of recorded decisions, not a file drop. A submitted
file is quarantined from public access until metadata, rights, format, coverage
and quality have been reviewed. Approval and publication are separate.

## 2. Workflow states

`public.dataset_submission_status`:

| State | Meaning |
| --- | --- |
| `draft` | Intake prepared; not submitted |
| `submitted` | Submitted for triage; file/source not public |
| `under_review` | Metadata, licence, format, coverage and quality review |
| `approved` | Permitted to proceed to ingestion; not published |
| `rejected` | Declined, with a decision note |
| `quarantined` | Held after a failed validation or security check |
| `ingestion_pending` | Waiting for a controlled ingestion job |
| `processing` | Ingestion/validation running |
| `published` | Linked to an approved, published dataset |
| `restricted` | Retained but available only under an access decision |
| `archived` | Terminal; retained for audit |

Permitted transitions are enforced by
`public.guard_dataset_submission_transition()`; an invalid transition raises a
database exception. A submission starting anywhere except `draft`/`submitted`
is rejected.

## 3. Review checklist

1. **Identity:** name, slug, provider, version, external identifier, source URL.
2. **Rights:** licence text, attribution, redistribution, commercial use,
   classification, review note.
3. **Content:** variables, units, geographic coverage, temporal coverage,
   resolution, CRS, format, size, SHA-256.
4. **Scientific quality:** method, known limitations, validation summary,
   completeness, suspicious ranges.
5. **Security:** content-type/signature agreement, archive inspection, size
   limit, checksum, storage path generated server-side.
6. **Access decision:** public/open, institutional, restricted, commercial or
   sensitive.
7. **Publication:** only after an approved dataset version exists.

## 4. Interfaces

### Administration API

All routes require an authenticated `system_admin` profile and are no-store,
validated and audited. See `NCI_ADMINISTRATION_GUIDE.md`.

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/api/admin/submissions` | List up to 200 submissions |
| `POST` | `/api/admin/submissions` | Create a `submitted` intake record |
| `PATCH` | `/api/admin/submissions` | Apply a state transition with reviewer/note |

Example transition:

```json
{
  "id": "<uuid>",
  "status": "under_review",
  "note": "Metadata and licence under review"
}
```

Publishing additionally needs `datasetId` pointing at the approved dataset.

### CLI

```bash
cd services/climate-api
export NCI_DATABASE_URL='postgresql://...'
.venv/bin/python -m nci_governance.cli submit \
  --name "Example dataset" --slug example-dataset --provider "Example provider" \
  --classification restricted --licence "under review"
.venv/bin/python -m nci_governance.cli transition <uuid> submitted
```

The CLI does not bypass the database state machine.

## 5. Publication gate

Publication is permitted only when:

- the transition sequence is valid;
- `reviewed_by` and `reviewed_at` are set for reviewed states;
- a `dataset_id` is linked for `published`;
- the linked dataset satisfies the publication CHECK constraint
  (`classification` public/open, licence review complete);
- the dataset version is approved;
- the object remains in a private bucket.

RLS denies `anon` access to `dataset_submissions`. `service_role` access is
server-side only.

## 6. Failures and quarantine

- The database rejects an invalid transition with a useful constraint message;
  the API returns `transition_rejected`.
- A file that fails format/size/checksum/security review moves to `quarantined`,
  not `published`.
- `audit_logs` records every state change and the admin API records the
  administrative action with its request identifier.
- Rejection requires a decision note and remains visible to the submitter/staff.

## 7. Versioning

`dataset_versions` is the unit of provenance. A new version creates a new row
with its own validation summary and assets; existing approved versions are not
overwritten. Superseded versions remain retained. Updating a dataset's metadata
does not silently replace a version.

## 8. Not implemented

- Browser file upload and malware scanning service.
- Archive bomb/zip-slip scanning in the web layer (the ingestion worker performs
  format validation, but no antivirus integration exists).
- A submitter-facing UI; intake currently uses the admin API/CLI.
- Automated licence text extraction; decisions are explicit human/policy
  records.
- Notification to submitters on rejection.

These gaps must be closed before accepting uploads from external institutions.
