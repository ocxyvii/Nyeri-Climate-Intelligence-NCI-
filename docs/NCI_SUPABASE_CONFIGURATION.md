# NCI Supabase Configuration

How the Next.js application and the Python worker use the Supabase project, and
which parts are verified. No key, password or credential-bearing URL belongs in
this file.

## Project and keys

The project ref is public configuration (it appears in the project URL). Keys
are secrets and are stored only in `.env.local` or the deployment secret store.

| Key | Visibility | Used for |
| --- | --- | --- |
| Project URL (`NEXT_PUBLIC_SUPABASE_URL`) | public | Auth, REST, Storage endpoints |
| Anon/publishable key (`NEXT_PUBLIC_SUPABASE_ANON_KEY`) | public | browser and user-scoped server clients; RLS enforced |
| Service-role key (`SUPABASE_SERVICE_ROLE_KEY`, `NCI_SUPABASE_SERVICE_ROLE_KEY`) | **server only** | privileged health/storage checks and administration; bypasses RLS |

Get the URL and keys from **Project Settings → API**. Get the database URI from
**Project Settings → Database → Connection string → Session pooler**.

`.env.example` documents every variable. `lib/env.server.ts` reads server-only
values; `lib/env.ts` reads only `NEXT_PUBLIC_*` values and is safe for the
browser. The service-role key is never placed in a `NEXT_PUBLIC_` variable.

## Next.js client topology

| Module | Key | Purpose |
| --- | --- | --- |
| `lib/supabase/client.ts` | anon | browser client |
| `lib/supabase/server.ts` | anon + cookies | Server Components, route handlers acting as the signed-in user |
| `lib/supabase/admin.ts` | service role | privileged server-only operations; throws if imported in a browser |
| `lib/supabase/middleware.ts` + `middleware.ts` | anon | refreshes the auth cookie on page navigation |
| `instrumentation.ts` | none (reads env) | startup validation; logs variable names, never values |
| `app/api/health/database/route.ts` | anon + service role | live Supabase readiness probe |

The middleware calls `supabase.auth.getUser()`, not `getSession()`, so the JWT is
validated with the Auth server. If Supabase is unreachable the public site still
renders anonymously; protected routes must enforce access themselves.

The health route probes:

1. `/auth/v1/health` with the anon key — is the project reachable?
2. `public.datasets` through the service-role client — has the schema been
   applied and exposed by PostgREST?
3. Storage bucket list — does `nci-datasets` exist, and is it private?

It returns `200` only when all three pass. It returns `503` with a reason
otherwise. It never returns a key.

## Python storage configuration

`nci_ingest` supports two backends:

```bash
NCI_OBJECT_STORE=local      # default; files under NCI_DATA_ROOT/objects/<bucket>
NCI_OBJECT_STORE=supabase   # requires URL + service-role key
NCI_SUPABASE_URL=https://<project-ref>.supabase.co
NCI_SUPABASE_SERVICE_ROLE_KEY=<server-only key>
NCI_STORAGE_BUCKET=nci-datasets
```

`NCI_SUPABASE_URL` falls back to `NEXT_PUBLIC_SUPABASE_URL` and the service key
falls back to `SUPABASE_SERVICE_ROLE_KEY` for compatibility. The worker validates
the combination before starting and refuses `supabase` storage when a credential
is absent. The API service itself does not upload files.

## Storage buckets

Migration `20261127000500_storage.sql` creates two private buckets:

| Bucket | Public | Size limit | MIME types | Access |
| --- | --- | --- | --- | --- |
| `nci-datasets` | no | default | any | staff read/write; admin manage |
| `nci-reports` | no | 50 MiB | `application/pdf` | staff read |

Downloads for the public must use short-lived signed URLs issued server-side
after an authorisation check. Raw scientific files are never public by default.

Verified on the hosted project: both `nci-datasets` and `nci-reports` exist with
`public=false`; `nci-reports` carries the 50 MiB limit and the three
`storage.objects` policies from migration 0005.

## Auth redirect configuration

Authentication screens are not implemented yet. When they are, add these exact
URLs in **Authentication → URL Configuration**:

- Site URL: the deployed application origin.
- Redirect URLs: `http://localhost:3000/auth/callback` for local development and
  `https://<application-domain>/auth/callback` for each deployment.

Use `@supabase/ssr`'s cookie exchange in a route handler; do not store tokens in
`localStorage`. Without configured redirect URLs, sign-in links will fail even
if the keys are correct.

## Verified hosted state (2026-11-29)

| Check | Result |
| --- | --- |
| Auth health endpoint | `200` |
| Service-role REST root | `200` (OpenAPI document) |
| Anon table request | `200 []` for `public.datasets`; `401 42501` for `public.nci_schema_migrations` (RLS/privileges enforced) |
| Storage buckets | `nci-datasets` and `nci-reports` present, both `public=false` |
| Hosted schema | applied: 19 migrations recorded, 61 tables, 98 policies, PostGIS 3.3 |
| Profile bootstrap | `on_auth_user_created` trigger on `auth.users` creates a default `member` profile (0018–0019) |
| App health probe | `/api/health/database` `200`, `status: ok` |
| Database endpoint | Session pooler works; direct host is IPv6-only on this network |
| Auth users / profiles | 0 / 0 — no administrator account yet |

The hosted database is ready and empty. Remaining before the admin centre works:
set Auth site/redirect URLs and SMTP, then create the first `system_admin` (an
Auth user plus its `public.profiles` row with `role = 'system_admin'`); see
`NCI_ADMINISTRATION_GUIDE.md`. Load boundaries and products separately — the
hosted project has no rows.

## Key rotation

1. Create the replacement key in the Supabase dashboard.
2. Update the deployment secret store and `.env.local`.
3. Restart the Next.js and Python processes.
4. Confirm `/api/health/database` still reports `schema: applied` and
   `storage: private`.
5. Revoke the old key.
6. Check logs for leaked keys; never paste a key into an issue, chat or commit.

## Rules

- The service-role key is server-only and bypasses RLS. Treat it as an
  administrator password.
- The anon key is public, not a security boundary; RLS is the boundary.
- Storage buckets stay private even when the anon key is public.
- Do not add analytics, debug endpoints or client code that echoes configuration
  values.
