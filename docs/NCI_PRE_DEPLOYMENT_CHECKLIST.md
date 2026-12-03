# NCI Pre-Deployment Checklist — Stage 9

Date: 2026-11-29. Status values: **Done**, **Open**, **Blocked**, **Not applicable**.

## 1. Build and code

| Item | Status | Evidence |
| --- | --- | --- |
| Production build | Done | `next build` clean, 62 s, all routes emitted |
| TypeScript | Done | `tsc --noEmit` clean |
| Python tests | Done | 435 passed |
| Application checks | Done | 30/30 with the climate service running |
| Dependency audit (npm) | Done | 0 vulnerabilities, 137 packages |
| Dependency audit (pip) | Open | 27 advisories, Python 3.9 end-of-life |

## 2. Database

| Item | Status | Evidence |
| --- | --- | --- |
| Local schema | Done | 19 migrations, 61 tables, 98 policies |
| Hosted schema | Done | 19 migrations applied, PostGIS 3.3 |
| Migration ledger and checksums | Done | `nci_schema_migrations`, 19 rows, tamper-refusing runner |
| Hosted boundary load | Done | 36 areas, 3 boundary versions, 1 county; `/api/geo/areas` returns real features |
| Hosted climate products | Done | 19,950 aggregates (6 sites), 28,056 indicator results (26 indicators), 6 processing + 6 analytics runs; values match the local database |
| Connection topology | Done | Session pooler URI used; direct host is IPv6-only and not used |
| Backup / PITR confirmation | **Blocked** | Plan-level setting not verified |
| Restore drill (local) | Done | Stage 8 drill; 61 tables restored |

## 3. Storage

| Item | Status | Evidence |
| --- | --- | --- |
| Buckets private | Done | `nci-datasets`, `nci-reports` both `public=false` |
| Report bucket limits | Done | 50 MiB, `application/pdf` only |
| Storage policies | Done | 3 `storage.objects` policies |
| Upload/download exercised | **Open** | Requires a signed-in user |
| Malware scanning | **Open** | Not implemented |

## 4. Authentication and authorisation

| Item | Status | Evidence |
| --- | --- | --- |
| Auth clients and middleware | Done | `@supabase/ssr`, session refresh on pages |
| Profile bootstrap | Done | Trigger 0018–0019, verified by rolled-back inserts on both databases |
| First `system_admin` | **Open** | 0 auth users on hosted |
| Site URL / redirect URLs | **Open** | Dashboard-only change |
| SMTP for invitations/resets | **Open** | Default mailer is rate-limited |
| MFA | **Open** | Not configured |
| Sign-in / callback / sign-out test | **Open** | Depends on the account above |

## 5. Services and configuration

| Item | Status | Evidence |
| --- | --- | --- |
| Next.js env separation | Done | `.env.example` documents names; `.env.local` untracked |
| Climate API base URL | Done | `NCI_CLIMATE_API_URL`, default `http://127.0.0.1:8787` |
| CORS | Done | Browser never calls FastAPI directly; server-side proxy only |
| Health checks | Done | `/api/health`, `/api/health/database`, FastAPI `/health` |
| Structured errors on outage | Done | Verified `503` matrix with a dead upstream |
| Python worker deployment | **Open** | No managed host chosen; FastAPI runs as a local process |
| Background jobs | **Open** | CLI-driven, no scheduler in production |
| Domain and TLS | **Open** | Not configured for this project |
| Rate limiting / WAF | **Open** | None |

## 6. Operations

| Item | Status | Evidence |
| --- | --- | --- |
| Logging | Partial | Request logs and structured API logs; no aggregation |
| Error monitoring | **Open** | No provider connected |
| Metrics | Partial | `/api/health` counters; no dashboard |
| Rollback plan (code) | Done | Redeploy previous build; no database rollback needed for additive migrations |
| Rollback plan (model) | Done | `promote_model_version` supports `retireCurrent`; unused because nothing is deployed |
| Staging environment | **Open** | No separate staging project |

## 7. Pre-flight sequence for a controlled deployment

1. Load validated boundaries and required products into the hosted project, or
   point the deployment at a populated database.
2. Create the first administrator (Auth user + `profiles.role = system_admin`).
3. Set Auth Site URL and redirect URLs to the deployment origin
   (`/auth/callback`), configure SMTP, enable MFA.
4. Run `scripts/apply-geo-migrations.sh --check` against the deployment database
   and confirm 19 applied.
5. Deploy the Next.js build and the FastAPI service; confirm both health probes
   return `200`.
6. Complete a real sign-in → admin → sign-out cycle and an upload/download cycle.
7. Confirm hosted backup/PITR and record the retention setting.
8. Enable rate limiting/WAF and error monitoring before announcing the URL.

Steps 1–3 and 7 are outside what this repository alone can complete; they need
either dashboard access or institutional input.
