# Cloud deployment

**Nothing is deployed.** No Supabase project, hosting project, domain or secret
store exists. This document defines the target topology, the environment model
and the operational requirements so that provisioning is a deliberate,
reversible set of steps rather than an improvisation.

## 1. Environments

| Environment | Purpose | Data | Access |
| --- | --- | --- | --- |
| Local | Development | Local Supabase stack, empty | Developer machine |
| Preview | Review of a change | Separate Supabase project or branch, non-production data | Authenticated reviewers, `noindex` |
| Production | Public and institutional service | Production Supabase project | Public read, authenticated write |

Rules:

- Preview never shares a database or bucket with production.
- Production credentials never appear in preview configuration.
- Destructive migrations are tested on a restored copy, not on production.
- Preview deployments are `noindex` and must not be presented as public service.

## 2. Target topology

| Component | Target | Notes |
| --- | --- | --- |
| Next.js application | Vercel (or equivalent Node host) | Server components, route handlers, CDN for static assets |
| Database, Auth, Storage | Supabase (managed) | PostgreSQL 15+, PostGIS, RLS, private buckets |
| Scientific service | Container host (Fly.io, Render, Cloud Run or equivalent) | Python 3.11+, no public write endpoints without auth |
| Background workers | Same container host, separate process | Queue-driven; no long jobs in web requests |
| Scheduler | `pg_cron` in Supabase or platform cron | Triggers idempotent acquisition jobs |
| Large scientific files | Supabase Storage for source files; S3-compatible object store for large archives | Referenced by `dataset_assets.storage_bucket` |
| DNS and TLS | Registrar + host-managed certificates | HSTS enabled at launch |
| Monitoring | Error tracking, uptime checks, log aggregation | Evaluate providers at Stage 12 |
| Backups | Supabase automated backups + PITR; bucket versioning | Restore drill each quarter |

The `dataset_assets.storage_bucket` column exists precisely so that large files
can move to S3-compatible storage without a schema change.

## 3. Why this split

- **Supabase** provides PostgreSQL, PostGIS, Auth, Storage and RLS in one
  managed platform, matching the project's mandated backend choice and removing
  the need to operate an auth service.
- **Next.js on a Node host** keeps server rendering, route handlers and
  middleware together, with minimal operational surface.
- **Separate Python service** isolates heavy geospatial dependencies (GDAL,
  rasterio, xarray) from the web runtime, where they would be slow to build and
  risky to expose.
- **PostgreSQL-backed queue first**: job volume in the first year is small
  (daily to weekly acquisitions). A broker (Redis/SQS) is added only when
  measured contention justifies it.

## 4. Configuration and secrets

| Variable | Where | Exposure |
| --- | --- | --- |
| `NEXT_PUBLIC_SUPABASE_URL` | Web host | Public |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Web host | Public (RLS-protected) |
| `SUPABASE_SERVICE_ROLE_KEY` | Web host (server), worker host | Secret |
| `NCI_DATABASE_URL` | Worker host | Secret |
| `EARTHDATA_*`, `CDSAPI_TOKEN`, `COPERNICUS_*` | Worker host only | Secret |
| `NCI_ENVIRONMENT` | All | Non-secret |

- No secret is committed, logged or embedded in a client bundle.
- Rotation procedure: create new credential, deploy, verify, revoke old.
- The service-role key is used only in modules that have already authorised the
  caller.

## 5. Provisioning runbook (when credentials are available)

1. Create the Supabase project in the chosen region (closest to Kenya; evaluate
   latency and data-residency requirements).
2. Enable PostGIS. Apply migrations in order via `supabase db push` and verify
   the object counts and RLS behaviour.
3. Create the storage buckets through the migration, then confirm policies were
   created (some plans restrict `storage.objects` policy creation from
   migrations; see `SECURITY_REQUIREMENTS.md`).
4. Configure Auth: site URL, redirect URLs, email templates, email verification,
   MFA for administrators.
5. Create the first `system_admin` account through a controlled server-side
   bootstrap, never through a public sign-up path.
6. Deploy the web app; set public and server secrets; verify `/api/health`.
7. Deploy the computation service and workers; verify health and queue
   connectivity with a dry-run job.
8. Configure scheduled jobs and alerting; confirm a failed job produces a visible
   failure state.
9. Enable backups, PITR and bucket versioning; record the retention settings.
10. Run the post-deployment verification checklist (below).

## 6. Post-deployment verification checklist

- [ ] Public page renders with correct status counters.
- [ ] `/api/health` reports configuration without secrets.
- [ ] `anon` cannot read profiles, assets, jobs or audit records.
- [ ] A `member` sees only their own profile and published products.
- [ ] Role escalation is rejected through the API, not only the UI.
- [ ] Sign-up, verification, sign-in, refresh and sign-out all complete.
- [ ] Private file download requires an authorised signed URL.
- [ ] A failed ingestion job is visible with a reason.
- [ ] Backups exist and a restore has been rehearsed.
- [ ] No secret appears in the client bundle or build logs.

## 7. Cost and scaling notes

Expected early costs are dominated by Supabase plan tier and the Python host.
Raster processing is the main compute cost; it is scheduled, not continuous.
Scaling levers, in order: aggregate caching, worker concurrency, object storage
tiering, then vector tiles and read replicas. None is needed before measurement.

## 8. Not provisioned — explicit

- No Supabase project or database.
- No hosting project, domain or TLS certificate.
- No object storage bucket outside the local migration definition.
- No worker deployment, scheduler or queue.
- No monitoring, alerting or backup configuration.

Stage 02 begins with Supabase provisioning because several later stages depend
on real RLS and PostGIS behaviour.
