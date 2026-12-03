# Security requirements

Security is an architectural constraint, not a later hardening phase. This
document records the threat model, the controls that exist, and the controls
still owed by later stages.

## 1. Assets

1. Supabase service-role key and database connection strings.
2. Provider credentials (Earthdata, CDS, Copernicus).
3. User accounts, institutional roles and sessions.
4. Dataset files, including any restricted KMD data.
5. Model artefacts and evaluation results.
6. Audit records.
7. Governance state: approval and publication identities.

## 2. Threat model (abbreviated)

| Threat | Vector | Control |
| --- | --- | --- |
| Privilege escalation | User edits own `profiles.role` | RLS `WITH CHECK` on `current_app_role()` plus `profiles_guard_role` trigger |
| Data exfiltration via API | Direct PostgREST query with anon key | RLS on every table; no anon read of profiles, assets, jobs, audit |
| Service-key leakage | Imported into a client bundle | Server-only module boundary; key never in `NEXT_PUBLIC_*`; review of build output |
| Malicious upload | Crafted file or oversized archive | Format validation, size limits, private bucket, processing in isolated worker |
| PDF/CSV injection | Exported reports | Escape formula-leading characters; fixed column types |
| SSRF via source URL | Admin-supplied fetch URL | Allowlist of provider hosts; no arbitrary URL fetching |
| Supply-chain compromise | Malicious dependency | Lockfile, minimal dependency set, audit step in CI (Stage 02) |
| Session theft | XSS or insecure cookies | `@supabase/ssr` HTTP-only cookies via Supabase Auth; no tokens in `localStorage` |
| Brute force | Credential stuffing | Supabase Auth rate limits, MFA for administrator accounts |
| Audit tampering | UPDATE/DELETE on audit rows | No privileges; trigger raises; server-only inserts |
| Denial of service | Expensive query or raster job | Aggregates instead of rasters in queries; async jobs; statement timeouts |
| Misinformation | Unlabelled experimental forecast | Schema flags, publication constraints, review checklist |

## 3. Controls in place (Stage 01)

- RLS enabled on all 23 application tables with 48 policies.
- Authorisation helpers are `SECURITY DEFINER` with a pinned `search_path` and
  restricted `EXECUTE` grants.
- Role escalation blocked at policy and trigger level.
- Append-only audit table with mutation trigger.
- Approval/publication states require an accountable actor and timestamp
  (CHECK constraints).
- Private storage buckets; no public bucket exists.
- Baseline HTTP headers: `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, `Permissions-Policy`; `poweredByHeader` disabled.
- Environment template separates public and server-only values.
- `.gitignore` excludes all `.env*` files except `.env.example`, plus data
  artefacts.
- Health endpoint exposes configuration presence only, never values.

## 4. Controls required by later stages

| Stage | Control |
| --- | --- |
| 02 | Supabase Auth with email verification; middleware session refresh; MFA available for admins; CI dependency audit |
| 02 | Rate limiting on authentication and privileged endpoints |
| 03 | Boundary ingestion validates geometry (validity, topology, extent) before insert |
| 04 | Upload validation: MIME sniffing, extension allowlist, archive inspection, size limits, quarantine bucket |
| 04 | Content-Security-Policy designed against MapLibre, then enforced with reporting |
| 09 | Model artefact signing/hash verification before deployment |
| 11 | Export escaping and signed-URL expiry |
| 12 | Penetration test, backup restore drill, secret rotation rehearsal |

## 5. Secrets management

- Local: `.env.local`, never committed.
- Deployed: platform secret stores (hosting provider env vars, Supabase secrets).
- Rotation: each provider credential has a named owner and a rotation note in the
  deployment runbook.
- No secret is logged. Error handlers log identifiers and status codes, not
  connection strings or request headers.
- The service-role key is used only in server modules that already performed an
  explicit authorisation check; it is never passed into a component, a client
  bundle or an edge cache key.

## 6. Authentication and session rules

- Supabase Auth is the only identity provider. No custom password storage.
- Email verification required before institutional access is granted.
- Administrator accounts require MFA once available.
- Sessions use HTTP-only cookies managed by `@supabase/ssr`.
- Sign-out invalidates the session server-side; token refresh happens in
  middleware (Stage 02).
- Role changes take effect on the next request because authorisation helpers read
  the profile row, not a token claim.

## 7. Authorisation rules

1. Server-side authorisation is mandatory for every mutation; UI hiding is not a
   control.
2. Every privileged operation maps to a permission code in `permissions` and is
   checked with `has_permission()` or `is_admin()` in SQL, not only in
   TypeScript.
3. Row visibility is decided by RLS, never by client-supplied filters alone.
4. Public reads return only published/approved rows by policy.
5. Administrative actions write an `audit_logs` row with actor, action, entity,
   before/after state and request identifier.

## 8. Input validation and file handling

- All request bodies validated with a schema before use; unknown fields rejected.
- Uploaded files: declared format must match detected content; archives
  inspected for path traversal and expansion size; checksums computed on receipt.
- Scientific files are parsed in the worker, not in the web process.
- File names are never used as storage paths; paths are generated.
- Maximum sizes are enforced at bucket and application level.

## 9. Error handling and logging

- User-facing errors are generic with a correlation identifier.
- Server logs include the identifier, operation and outcome, never secrets or
  full request bodies containing personal data.
- Database errors are not surfaced verbatim to clients.
- Failed authorisation attempts are logged at a level that supports detection.

## 10. Backup and recovery

- Supabase automated backups enabled on project creation; point-in-time recovery
  selected according to plan.
- Object storage versioning enabled for the dataset bucket.
- Quarterly restore drill into a non-production project, with the result
  recorded.
- RPO target: 24 hours for metadata; source files retained independently.
- RTO target: 8 hours for the public read path.

## 11. Dependency and supply-chain policy

- Dependencies are added only with a stated requirement, at a pinned range, with
  the lockfile committed.
- `bun audit`/`npm audit` and Python advisory checks run in CI (Stage 02).
- Major upgrades are deliberate, with a build and functional check.
- No dependency may receive the service-role key or provider credentials.

## 12. Known gaps at the end of Stage 01

- No authentication UI or middleware exists yet, so no session is issued.
- No Content-Security-Policy is set; MapLibre requires a tested policy.
- No rate limiting is configured.
- No Supabase project exists, so RLS policies have not been exercised through
  PostgREST, only through direct SQL role simulation.
- PostGIS-dependent DDL has not been executed.
- Storage policies were created against a stubbed storage schema; their
  behaviour on a real Supabase project must be verified (some plans restrict
  policy creation on `storage.objects` by migrations).
