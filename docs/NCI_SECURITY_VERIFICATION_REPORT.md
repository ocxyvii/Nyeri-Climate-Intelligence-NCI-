# NCI Security Verification Report — Stage 9

Date: 2026-11-29. Checks were executed against the local application, the
project database and the hosted Supabase project. No credentials are reproduced
here.

## 1. Row Level Security (hosted, through PostgREST with the anon key)

| Probe | Result | Reading |
| --- | --- | --- |
| `GET /rest/v1/datasets?select=id` | `200 []` | public read policy active, table empty |
| `GET /rest/v1/nci_schema_migrations?select=filename` | `401 42501 permission denied` | migration ledger not exposed to anon |
| `GET /rest/v1/profiles?select=role` (anon) | not exercised with a body | policy set is `select_own`, `update_own`, `admin_manage` |

Local database: 60 of 61 tables have RLS enabled, 98 policies, and the role
escalation guard (`guard_profile_role`) raises for any non-admin self-promotion
— covered by `test_governance.py`.

## 2. Administrative surface

- Unauthenticated `/api/admin/*` → `401` (verified by `verify:app`).
- `/admin` renders a restricted-workspace gate for anonymous visitors (`200`,
  gate only) and does not query operational data before the guard.
- Authorisation is read from `profiles` server-side; no role is accepted from the
  client. The guard requires `role = system_admin` **and** `is_active = true`.
- The alert transition route is intentionally **not** proxied through Next.js;
  approval writes must reach the FastAPI service with an operator credential.

## 3. Secrets

- Service-role key absent from all **149** client files scanned by the build
  verification.
- `.env.local` is untracked; `.env.example` documents variable names only.
- No credential was printed during this audit; database URLs were referenced as
  environment variables.
- Hosted project keys are public anon + server-only service role; no new secrets
  were added to the repository.

## 4. Storage

- `nci-datasets`: private. `nci-reports`: private, 50 MiB limit, PDF only.
- 3 `storage.objects` policies (admin manage on datasets, staff read on datasets
  and reports) created by migration 0005 and confirmed present.
- Public access is only through short-lived signed URLs issued server-side, by
  design; no public bucket exists.

## 5. Application hardening

- Baseline security headers present (verified by `verify:app`).
- Only allowlisted analytics/risk paths and parameters are proxied.
- Input validation on geo (`level` enum, three-digit county), exports
  (indicator/site regex), and admin routes.
- `bun audit`: **0 vulnerabilities in 137 packages**.
- Python: `pip-audit --local` reported **27 advisories** in the Stage 8 audit
  (8 runtime, 1 test, 18 tooling); most fixes require a Python newer than the
  end-of-life 3.9 runtime. Not re-run in this stage.

## 6. Findings

| # | Finding | Severity |
| --- | --- | --- |
| SEC1 | No MFA configured on the hosted Auth project | High (institutional) |
| SEC2 | No rate limiting or WAF on public proxy routes | Medium |
| SEC3 | Hosted sign-in, session refresh and sign-out were never exercised, so the auth flow is unproven in the deployed topology | High |
| SEC4 | Python 3.9 is end-of-life with 27 known advisories in the environment | Medium |
| SEC5 | No penetration test or independent security review | Medium (external) |
| SEC6 | Upload malware scanning does not exist; uploads are admin-only and not yet enabled in the hosted project | Medium |
| SEC7 | Six `governance_probe_*` rows remain in the local database; they are test artefacts and must not be carried into a hosted load | Low |

## 7. Conclusion

Access control, RLS and secret handling are implemented and behave correctly in
everything that could be tested. The unproven areas are those requiring an
account (sign-in, storage upload/download) and those requiring external work
(MFA, WAF, penetration test, dependency upgrades). None of the executed checks
found a broken authorisation boundary.
