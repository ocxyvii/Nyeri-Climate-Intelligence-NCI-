# NCI Backup and Disaster Recovery

**Status:** local database backup + restore verification implemented and
executed. Hosted Supabase backup/PITR and object-storage backup are unverified.

## 1. Evidence: controlled restore test

Command run on 2026-11-29:

```bash
NCI_DATABASE_URL='postgresql://postgres@127.0.0.1:55435/nci' scripts/backup-local.sh
```

Result:

```text
backup bytes = 3,379,378
restore into nci_restore_verify_20261129t052059z = ok
tables=61
datasets=1
dataset_versions=1
migrations=16
alerts=0
postgis=3.5 USE_GEOS=1 USE_PROJ=1 USE_STATS=1
restore verification passed; verification database dropped
```

The ledger now records 19 migrations (0017–0019 were applied after this drill). The
evidence above remains a valid restore of the 16-migration state and should be
repeated after significant schema changes.

This proves a custom-format `pg_dump` restored into a **new isolated database**
with schema, data, migration ledger and PostGIS intact. It does **not** prove
off-site retention, hosted PITR or object-storage recovery.

## 2. What is covered

| Asset | Local | Hosted |
| --- | --- | --- |
| PostgreSQL schema/data | `pg_dump` + restore drill | Supabase automated backup: plan/settings not inspected |
| Migration ledger | In dump | Same |
| Object files | Local `data/objects` copied only if separately backed up | Bucket backup/versioning not verified |
| Model artefacts | Local files; no artefact directory guaranteed | Not backed up by this project |
| Application config | `.env.example` + docs; secrets in secret store | No secret backup |
| Audit records | In database | In database backup |

The backup script refuses non-loopback hosts unless
`ALLOW_REMOTE_RESTORE_TEST=1`, to prevent accidentally creating/dropping a
verification database on production.

## 3. Proposed objectives — stakeholder decisions

These are **not commitments**:

- RPO: 24 hours for metadata, 7 days for raw scientific files.
- RTO: 8 hours for the public read path; 24 hours for ingestion.
- Retention: 30 daily, 12 monthly database backups, subject to legal review.
- Restore test: quarterly into an isolated project.

The data owner and operators must approve them after Supabase plan review.

## 4. Procedures

### Back up

```bash
NCI_DATABASE_URL='postgresql://...' scripts/backup-local.sh --backup-only
```

Store the dump off the application host, encrypted at rest, access-controlled.
Never commit dumps; `.local/` is ignored.

### Restore to an isolated database

```bash
createdb nci_restore
pg_restore --dbname=nci_restore --no-owner --exit-on-error backup.dump
psql nci_restore -c 'select count(*) from public.nci_schema_migrations;'
```

Point a staging application at it, verify health, RLS role checks and a read
query, then destroy it. Do not restore over production.

### Accidental deletion

1. Stop writes/workers.
2. Identify the table/time window from audit and job logs.
3. Restore a copy to an isolated database.
4. Recover only the required rows with a reviewed script.
5. Verify counts/foreign keys and record the incident.

### Failed migration

1. Do not rerun a partially applied migration blindly.
2. Inspect `nci_schema_migrations` and object state.
3. Restore the pre-migration backup into staging and reproduce.
4. Apply a forward fix migration; use PITR only with provider support/approval.

### Compromised credentials

Rotate Supabase service/anon keys, DB password and provider credentials; revoke
old values; restart services; inspect audit/Auth logs; follow the security
incident runbook.

## 5. Gaps

- Supabase plan, backup retention and PITR are **not inspected**.
- No off-site/object-storage backup is configured.
- No encrypted backup storage or key-management procedure is provisioned.
- No scheduled job runs the backup; the script is manual.
- Model artefacts and scientific files need an explicit backup decision.
- Hosted restore has not been tested.
