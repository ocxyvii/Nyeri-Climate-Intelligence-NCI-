# NCI Database Setup

How the Next.js application and the Python climate service obtain a working
PostgreSQL/PostGIS database, and how to verify it without exposing credentials.

Related documents: `NCI_SUPABASE_CONFIGURATION.md`, `NCI_DATABASE_SCHEMA.md`,
`NCI_DATABASE_SECURITY.md`, `DATABASE_ARCHITECTURE.md`, `POSTGIS_SCHEMA.md`.

## Current state (2026-11-29)

| Component | State | Evidence |
| --- | --- | --- |
| Project-local PostgreSQL 16 + PostGIS 3.5 | **Working** | 56 public tables, 13 recorded migrations, 87 RLS policies, 9 GiST spatial indexes; integration tests pass |
| Python service against local PostgreSQL | **Working** | pooled connection, SELECT, insert+rollback, PostGIS buffer, RLS grants all tested |
| Supabase project REST API | **Reachable** | auth health `200`; service-role REST root `200` |
| Supabase Storage | **Working, private** | bucket `nci-datasets` exists with `public=false` |
| Supabase PostgreSQL schema | **Missing** | PostgREST returns `PGRST205` for `public.datasets` |
| Supabase direct database endpoint | **Not reliably resolvable here** | `db.<project-ref>.supabase.co` is IPv6-only and DNS failed repeatedly from this machine; use the Session pooler URI |
| Supabase anon key | **Valid for table requests** | `/rest/v1/datasets` returns `404 PGRST205` (key accepted, schema absent). `/rest/v1/` root returns `401` by design and is service-role-only |

No hosted migration has been applied. The hosted project therefore cannot serve
application data yet, even though its API and Storage are reachable.

## Required environment variables

All values are server-side unless marked public. `.env.local` is never committed.

| Variable | Used by | Required | Notes |
| --- | --- | --- | --- |
| `NEXT_PUBLIC_SUPABASE_URL` | Next.js browser + server | yes | Supabase project URL, `https://...` |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Next.js browser + server | yes | public anon/publishable key; RLS applies |
| `SUPABASE_SERVICE_ROLE_KEY` | Next.js server only | for admin/storage checks | bypasses RLS; never import into client code |
| `NCI_ENVIRONMENT` | both services | recommended | `development`, `staging`, `production` |
| `NCI_DATABASE_URL` | Python, migration script | yes | PostgreSQL URI, preferably the Session pooler |
| `NCI_TEST_DATABASE_URL` | Python integration tests | tests only | disposable/local database; never production |
| `NCI_DATA_ROOT` | ingestion worker | local storage | staging and local object-store root |
| `NCI_OBJECT_STORE` | ingestion worker | no | `local` (default) or `supabase` |
| `NCI_SUPABASE_URL` | Python storage | when `NCI_OBJECT_STORE=supabase` | falls back to `NEXT_PUBLIC_SUPABASE_URL` in `nci_ingest` |
| `NCI_SUPABASE_SERVICE_ROLE_KEY` | Python storage | when `NCI_OBJECT_STORE=supabase` | falls back to `SUPABASE_SERVICE_ROLE_KEY` |
| `NCI_STORAGE_BUCKET` | Python storage | no | default `nci-datasets`; falls back to legacy `NCI_BUCKET` |
| `NCI_DB_POOL_MIN` / `NCI_DB_POOL_MAX` | Python pool | no | defaults `1` / `5` |
| `NCI_DB_TIMEOUT` | Python pool acquire | no | seconds, default `5` |
| `NCI_DB_CONNECT_TIMEOUT` | Python connect | no | seconds, default `5` |
| `NCI_DB_STATEMENT_TIMEOUT_MS` | Python queries | no | milliseconds, default `15000` |

Validation happens in two places:

- **Next.js:** `instrumentation.ts` calls `validateServerEnv()` once at boot and
  logs problems by variable name. `app/api/health/database/route.ts` is the live
  readiness probe.
- **Python:** `nci_db.DatabaseConfig` refuses a missing/malformed DSN with a
  message naming `NCI_DATABASE_URL`. FastAPI startup opens the pool and logs the
  host/database/PostGIS version, never the DSN or password.

## Local development

The repository includes a project-local PostgreSQL/PostGIS cluster under
`.local/`. Start it with the documented command:

```bash
.local/pgis/bin/pg_ctl -D .local/pgdata -l .local/pg.log -w \
  -o "-p 55435 -k $PWD/.local/pgsock -c listen_addresses=127.0.0.1" start
```

Then:

```bash
export NCI_DATABASE_URL='postgresql://postgres@127.0.0.1:55435/nci'
scripts/apply-geo-migrations.sh --check
scripts/apply-geo-migrations.sh
cd services/climate-api
NCI_TEST_DATABASE_URL="$NCI_DATABASE_URL" .venv/bin/python -m pytest -q \
  tests/test_database_integration.py
```

The migration script keeps its ledger in `public.nci_schema_migrations`.
Re-running it skips recorded files with matching SHA-256 checksums and refuses a
changed file. An existing NCI schema created before the ledger can be recorded
once with:

```bash
scripts/apply-geo-migrations.sh --baseline
```

Use `--baseline` only after verifying the schema is the expected NCI schema. It
does not execute DDL and must never be used to make a fresh database look
migrated.

## Supabase setup

1. Open the Supabase dashboard for the project and go to **Project Settings →
   Database → Connection string**.
2. Choose **Session pooler** (port `5432`) and copy the URI. It looks like:

   ```text
   postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
   ```

   The direct host `db.<project-ref>.supabase.co` is IPv6-only on many projects.
   If it does not resolve, the Session pooler is the supported path.
3. Put the URI in `.env.local` as `NCI_DATABASE_URL`. Do not commit it or paste it
   into chat/logs.
4. Confirm the target before writing:

   ```bash
   set -a; . ./.env.local; set +a
   scripts/apply-geo-migrations.sh --check
   ```

5. Apply migrations only to the intended empty NCI project:

   ```bash
   scripts/apply-geo-migrations.sh
   ```

   Migration 0001 creates the `extensions` schema and enables PostGIS there.
   Migration 0005 creates the private buckets `nci-datasets` and `nci-reports`;
   if the migration role cannot create policies on `storage.objects`, the
   migration reports a notice and the policies must be created in the dashboard
   (see `CLOUD_DEPLOYMENT.md`).
6. Reload the PostgREST schema cache if the REST API still reports `PGRST205`
   after a successful migration:

   ```sql
   notify pgrst, 'reload schema';
   ```

7. Probe the application:

   ```bash
   curl -s http://127.0.0.1:3000/api/health/database | jq
   ```

   A healthy hosted project reports `"status": "ok"`, `"schema": "applied"` and
   `"storage": "private"`.

## Connection methods

- **Next.js browser:** `@supabase/ssr` with the public URL and anon key. Every
  query is constrained by RLS.
- **Next.js server (user context):** `createSupabaseServerClient()` with cookies
  and the anon key. Middleware refreshes the session.
- **Next.js server (privileged):** `createSupabaseAdminClient()` with the
  service-role key, guarded to server-only. Used only by the database health
  probe and future administrative routes.
- **Python:** psycopg 3 + `psycopg_pool`, shared by the FastAPI handlers and the
  store classes. The service connects as the database user in
  `NCI_DATABASE_URL`; it does not use PostgREST.
- **Migrations:** `psql` via `scripts/apply-geo-migrations.sh`.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `failed to resolve host 'db.<ref>.supabase.co'` | Direct connections are IPv6-only or disabled. Use the Session pooler URI from the dashboard. |
| `PGRST205 Could not find the table 'public.datasets'` | Schema not applied to this project, or PostgREST cache stale. Apply migrations, then `notify pgrst, 'reload schema';`. |
| `/rest/v1/` returns `401 UNAUTHORIZED_INVALID_API_KEY_TYPE` | The REST root OpenAPI document is service-role-only. Table requests with the anon key are the correct check. |
| Python `/health/database` returns `503` with `not_configured` | `NCI_DATABASE_URL` is unset in the API process environment. |
| Python pool errors mention `psycopg_pool` | Install the pool extra: `.venv/bin/pip install "psycopg[pool]"` (declared in `pyproject.toml` for ingestion/geo extras). |
| Migration script says the target has tables but no ledger | Inspect the schema. If it is the NCI schema, run `--baseline` once; otherwise do not apply. |
| Migration checksum mismatch | An applied migration was edited. Restore it and add a new migration instead. |
| Storage bucket is missing | Apply migration 0005 or create a private `nci-datasets` bucket in the dashboard. Never make it public. |

## Rules

- Never print a DSN, password, JWT or service-role key in logs, tests or docs.
- Never point integration tests at production; they require
  `NCI_TEST_DATABASE_URL`.
- Never disable RLS to make a connection test pass.
- Never use the service-role key in browser code or a `NEXT_PUBLIC_` variable.
- Do not run migrations against a database whose contents you have not inspected.
