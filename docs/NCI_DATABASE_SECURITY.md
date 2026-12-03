# NCI Database Security

Security is enforced in PostgreSQL by grants and Row Level Security (RLS), and in
the application by keeping the service-role key server-side. Tests never disable
RLS.

## Roles

| Role | Bypasses RLS | Intended use |
| --- | --- | --- |
| `anon` | no | public browser requests |
| `authenticated` | no | signed-in users; policies consult their profile and permissions |
| `service_role` | yes | server-only administration, migrations and privileged health checks |

Helper functions in `public`: `current_app_role()`, `is_staff()`, `is_admin()`,
`has_permission(permission)`, plus dataset/forecast/model visibility predicates.
Policies call these functions instead of duplicating role logic.

## What anonymous users can read

Migration 0004 grants `SELECT` only to explicitly public relations. Most
institutional relations have no `anon` grant at all, so the query fails with
`permission denied` before RLS is consulted. Where a grant exists, RLS still
limits rows.

Verified locally on 2026-11-29:

| Relation | anon table privilege | anon rows visible |
| --- | --- | --- |
| `public.climate_hazards` | yes | 14 (published hazard registry) |
| `public.exposure_datasets` | yes | 9 (published exposure registry) |
| `public.alerts` | yes | 0 (no approved alert) |
| `public.dataset_assets` | **no** | permission denied |
| `public.ingestion_jobs` | **no** | permission denied |
| `public.audit_logs` | **no** | permission denied |
| `public.profiles` | **no** | permission denied |
| `public.model_experiments` | **no** | permission denied |
| `public.alert_audit` | **no** | permission denied |

Automated coverage: `services/climate-api/tests/test_database_integration.py`
asserts the privilege matrix and that `SET LOCAL ROLE anon` sees zero alerts.

## What authenticated users can read

Authenticated policies are role- and permission-aware:

- users read and update only their own profile; administrators manage profiles;
- staff reads are limited to institutional relations granted by role;
- publication/approval actions require the manager/admin permissions;
- alert review and approval are separate workflows with an append-only audit
  trail; the API additionally requires the server-only reviewer/approver keys.

Client-supplied role values are never trusted. The profile role is read from the
database, and a trigger blocks role escalation.

## Service-role isolation

- `lib/supabase/admin.ts` is server-only and throws if constructed in a browser.
- The key is read from `SUPABASE_SERVICE_ROLE_KEY` or
  `NCI_SUPABASE_SERVICE_ROLE_KEY`; it is never a `NEXT_PUBLIC_` variable.
- The browser client and the user-scoped server client use only the anon key.
- Migration 0013 grants `service_role` SQL privileges on public tables and
  sequences. It does not alter `anon` or `authenticated` and does not disable
  RLS. `service_role` already has `BYPASSRLS` in Supabase and the local
  bootstrap.
- Privileged endpoints must still authenticate and authorise the caller in
  application code. Service-role access is not a substitute for user
  authorisation.

Verification that no privileged key reaches the browser bundle is part of
`bun run verify:app` (it scans built client chunks for the configured
service-role value without printing it).

## Storage

Both buckets are private (`public=false`). Policies in migration 0005 grant:

- `nci-datasets`: staff `SELECT`/writes; admin manage;
- `nci-reports`: staff `SELECT`.

Where the migration role cannot create policies on `storage.objects`, the
migration raises a notice and skips them; the same policies must then be created
through the Supabase dashboard. A bucket existing with `public=true` is a
security failure and the health route reports it.

## Row Level Security rules

- Every domain table in `public` has RLS enabled. The only additions to the
  schema are the migration ledger, which is operational.
- Do not add `using (true)` policies for convenience.
- Do not use `SECURITY DEFINER` functions that bypass RLS without a fixed
  `search_path` and an explicit authorisation check.
- Do not run tests as a superuser and conclude that RLS passed; use `SET LOCAL
  ROLE anon` or `has_table_privilege`.
- Do not disable RLS to fix a 401/403; fix the grant or the policy.

## Checks to run before release

```bash
# Python integration (local/test DB only)
cd services/climate-api
NCI_TEST_DATABASE_URL="$NCI_TEST_DATABASE_URL" .venv/bin/python -m pytest -q \
  tests/test_database_integration.py

# Application
bun run typecheck
bun run build
bun run verify:app
```

Additional manual checks after a hosted migration:

```sql
select tablename, count(*) from pg_policies where schemaname='public' group by 1 order by 2 desc;
select id, public from storage.buckets;
select grantee, table_name, privilege_type from information_schema.role_table_grants
 where grantee='anon' and table_schema='public' order by table_name;
```

## Incident response

1. Rotate the service-role and anon keys in the dashboard.
2. Update deployment secrets and restart both services.
3. Revoke the old keys.
4. Inspect access logs and `audit_logs` for unexpected privileged actions.
5. If a bucket was made public, set `public=false`, rotate signed URLs and review
   object access logs.
6. Record the incident and the remediation; never paste the leaked key into the
   report.
