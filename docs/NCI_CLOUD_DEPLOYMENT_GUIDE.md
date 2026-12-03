# NCI Cloud Deployment and Environment Guide

**Status:** deployment is **not implemented**. This guide describes the real
architecture and the steps required; it is not evidence of a live environment.

## 1. Existing architecture

- Next.js 15 App Router on a Node host.
- Supabase PostgreSQL/PostGIS, Auth and private Storage.
- Separate FastAPI scientific service with psycopg pool.
- Ingestion/analytics/risk CLIs run as controlled workers, not in web requests.
- No queue broker; ingestion jobs are registered in PostgreSQL.

## 2. Environments

| Environment | Data | Access |
| --- | --- | --- |
| Local | project-local PostgreSQL/PostGIS, local object store | developer |
| Staging/preview | separate Supabase project/branch, non-production data | authenticated reviewers, noindex |
| Production | production Supabase project and buckets | public read, authenticated/admin write |

Never share a database, bucket or service-role key between environments. No
staging environment currently exists.

## 3. Required configuration

Public (web): `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`.

Server-only:

- `SUPABASE_SERVICE_ROLE_KEY`
- `NCI_DATABASE_URL` (Session pooler URI preferred)
- `NCI_SUPABASE_URL`, `NCI_SUPABASE_SERVICE_ROLE_KEY`, `NCI_STORAGE_BUCKET`
- `NCI_OBJECT_STORE` (`local` or `supabase`)
- `NCI_DATA_ROOT` (worker)
- `NCI_RISK_REVIEWER_KEY`, `NCI_RISK_APPROVER_KEY`
- `NCI_DB_POOL_*`, timeouts
- provider credentials only where used (`EARTHDATA_*`, `CDSAPI_TOKEN`, etc.)

`NCI_ENVIRONMENT` selects production behaviour. `OPENAI_API_KEY` is not used by
this project.

## 4. Deployment sequence (proposed)

1. Provision Supabase project; enable PostGIS; configure region/data residency.
2. Set Session pooler URI and run `scripts/apply-geo-migrations.sh --check` then
   apply. Confirm `nci_schema_migrations` and RLS.
3. Configure Auth site URL, exact redirect URLs, email templates, SMTP and MFA.
4. Create the first `system_admin` through a controlled invite; never public
   sign-up.
5. Deploy Next.js with public + server secrets; verify `/api/health` and
   `/api/health/database`.
6. Deploy FastAPI with `NCI_DATABASE_URL`, reviewer/approver keys only if the
   alert workflow is authorised; verify `/health/database` and `/metrics`.
7. Deploy workers/scheduler as separate processes; no long ingestion in API.
8. Configure private bucket policies and a signed-download route if needed.
9. Configure log collection, uptime checks, rate limiting/WAF and backup.
10. Run the acceptance checklist in `STAGE_08_REPORT.md`.

## 5. Health and rollback

Health:

- Next `/api/health` (config), `/api/health/database` (live readiness).
- Python `/health`, `/health/database`, `/metrics`.

Rollback:

- Redeploy the previous application build/artifact.
- Revert via a forward migration; never edit/delete an applied migration.
- Restore DB/storage only with the backup runbook and incident approval.
- Disable a worker or alert route by removing its keys/config, not by deleting
  audit data.

## 6. Resource and cost drivers

- Supabase plan/backups/PITR and database size.
- Storage volume dominated by rasters/satellite products, not metadata.
- Python compute for raster/GDAL jobs; schedule, do not keep always-on if idle.
- Egress from public downloads/signed URLs.
- Provider quotas/rate limits (NASA, Copernicus, AWS open data).
- Logging/metrics retention.
- Domain/TLS and WAF/CDN.

No cost estimate is asserted; collect provider quotes and usage measurements.
Do not add paid infrastructure without owner approval.

## 7. Current blockers

- Hosted schema absent; hosted database endpoint not reliably reachable.
- Auth profiles/redirect URLs/MFA not configured.
- No hosting project, domain, secret store or log drain.
- No backup/PITR/versioning confirmation.
- No approved institutional deployment or data-sharing agreement.
