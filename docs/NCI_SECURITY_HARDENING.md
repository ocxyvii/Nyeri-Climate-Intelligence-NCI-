# NCI Security Hardening and Findings

**Status:** controls implemented and tested to the extent stated. No penetration
test, certification or compliance audit has been performed.

## 1. Executive summary

Stage 8 added a server-side administrator guard, protected admin APIs, audit
logging, dataset/model governance constraints, security headers, a per-process
rate limit, structured logs and dependency remediation. The hosted deployment
remains unverified because the schema and Auth environment are unavailable.

`bun audit` initially reported 5 advisories (1 critical, 2 high, 2 moderate).
After remediation it reports **0 vulnerabilities across 137 packages**. A Python
`pip-audit` then reported 27 advisories; 8 affect runtime packages, and 5 of
those (Starlette) cannot be fixed while FastAPI's latest release still pins
Starlette < 0.50. The blocking cause is the Python 3.9 runtime (end-of-life).

## 2. Findings

| ID | Severity | Finding | Evidence | Remediation | Status |
| --- | --- | --- | --- | --- | --- |
| S8-01 | Critical | MapLibre GL JS XSS sanitizer bypass (GHSA-jrc7-96c5-q579) | `bun audit`, maplibre-gl 5.24.1 | Upgraded to 6.20.0; added the v6 `setWorkerUrl` call | Fixed; `/map` checked in the browser: worker asset loaded, canvas rendered, no console errors |
| S8-02 | High | PostCSS arbitrary file read via sourceMappingURL (multiple advisories) | `bun audit`, transitives 8.5.33/8.4.31 | Root `overrides` to postcss 8.5.34; install/build pass | Fixed |
| S8-03 | High | Admin routes could be reachable without an explicit role check | Code review | `getAdminIdentity`, typed 401/403/503; live 401 verified | Fixed |
| S8-04 | Medium | Client role/button hiding could be mistaken for authorisation | Code review | Server guard before service-role use; RLS remains boundary | Mitigated |
| S8-05 | Medium | No shared rate limiter | Code review | Per-process fixed window on admin APIs | Partial; edge limiter still required |
| S8-06 | Medium | CSP not enforced | `next.config.ts` | Report-only CSP with MapLibre-compatible directives | Partial |
| S8-07 | High | Upload malware/archive scanning absent in web layer | Code review | No public upload route; ingestion validates formats only | Open; block external uploads |
| S8-08 | High | MFA not configured | Auth review | Documented requirement | Open |
| S8-09 | Medium | Legacy `NEXT_PUBLIC_*` values are build-time | Code review | Server-only key module and bundle scan | Mitigated |
| S8-10 | Medium | Audit write failure after a successful mutation | API review | API returns 500 `audit_failed`; no transactional outbox | Partial |
| S8-11 | Medium | Hosted RLS not exercised through PostgREST | DB status | Local role tests; hosted schema absent | Blocked |
| S8-12 | Low | No security contact/incident channel published | Documentation | Runbook defines escalation roles | Partial |
| S8-13 | High | Python runtime advisories: Starlette Host/URL parsing and unbounded urlencoded forms; AnyIO TLS/process-pool | `pip-audit` | Inputs are JSON/GET and the API is not public; upgrade runtime. FastAPI 0.128.8 (latest) still requires Starlette < 0.50, so the Starlette fixes (1.x) cannot be installed | **Open**; requires Python 3.12 runtime |
| S8-14 | Low | Dev/tooling advisories in pip, setuptools, pytest and the temporary pip-audit dependencies (requests, urllib3, filelock, msgpack) | `pip-audit` | Not shipped in the application image; remove audit tool from production, upgrade where Python version permits | Accepted temporarily |

## 3. Controls implemented

### Authentication and sessions
- Supabase Auth email magic link; HTTP-only cookies via `@supabase/ssr`.
- Server validates with `auth.getUser()`.
- Middleware refreshes session cookies on page navigation.
- Sign-out route clears the session.
- No token in `localStorage`.
- MFA/SSO: **not implemented**.

### Authorisation
- Server guard requires active `system_admin` profile.
- RLS on all application tables; new governance tables deny anon.
- Service-role client server-only and used after the guard.
- Self role/active-state changes blocked in the users API.
- Database trigger/policy prevents profile self-escalation.
- Model promotion function executable only by `service_role`.
- Admin mutation payloads validated; unknown fields ignored by allowlists.

### Secrets
- `.env*` ignored; `.env.example` contains no values.
- Service-role key never in `NEXT_PUBLIC_*`.
- `bun run verify:app` scans 87 built client files for the configured
  service-role key; none found.
- Health endpoints name configuration variables, not values.
- Logs exclude DSNs, tokens and request bodies.

### Database
- Parameterised queries throughout psycopg and PostgREST filters.
- Statement timeouts and bounded pool.
- Append-only audit with UPDATE/DELETE trigger.
- Publication/approval CHECK constraints.
- Model guard and submission transition guard.
- Private storage buckets; health reports public buckets as failure.

### HTTP
- `X-Content-Type-Options`, `X-Frame-Options: DENY`, Referrer-Policy,
  Permissions-Policy, HSTS, COOP, DNS-prefetch off.
- CSP is **Report-Only** pending a deployed MapLibre test.
- Admin/API responses `no-store`; request size limit 16 KiB.

### Rate limiting
- 10–60 requests/minute per IP per admin bucket; returns 429.
- In-memory per instance; not a distributed control. A CDN/WAF/shared store is
  required before production.

### Dependency and build
- Production build passes; no secrets in bundles.
- MapLibre 6.20.0 and PostCSS 8.5.34 resolve the Node advisories.
- Python audit executed: 27 advisories, of which 8 are runtime (AnyIO 2,
  Starlette 5, python-dotenv 1), 1 is test-only (pytest), and the rest are pip,
  setuptools or pip-audit's own dependencies. The project's Python 3.9 runtime
  is end-of-life; its newest compatible package versions are already installed.
  Move to Python 3.12, reinstall, and re-run `pip-audit` in CI.

## 4. Residual risks

1. No production Auth/MFA and no hosted RLS verification.
2. No malware scanning or public upload quarantine service.
3. CSP not enforced; XSS risk reduced but not eliminated.
4. Single-process rate limiting.
5. Audit is not transactionally coupled to REST mutations.
6. No security monitoring/SIEM or intrusion detection.
7. No independent penetration test or vulnerability disclosure process.
8. Hosted direct database endpoint is IPv6-only/unreliable; pooler not configured.

## 5. Verification commands

```bash
bun audit
bun run typecheck
bun run build
bun run verify:app
NCI_TEST_DATABASE_URL=... .venv/bin/python -m pytest -q
```

Do not describe this project as "certified", "penetration-tested" or "compliant"
on the basis of these checks.
