# NCI Access Control and Roles

**Status:** database RLS, server-side admin guard and the protected admin API are
implemented. Hosted Auth sign-in and an authorised admin session are not verified
because the hosted schema is absent. MFA and SSO are not implemented.

## 1. Identity and authorisation are separate

- **Authentication:** Supabase Auth, email magic link, HTTP-only cookies via
  `@supabase/ssr`.
- **Authorisation:** `public.profiles.role`, permission rows and RLS policies.
- The browser never supplies a trusted role. The admin guard reads the profile
  with the user's own session, then uses the service-role client only after the
  check passes.

## 2. Roles in the actual implementation

`public.app_role` currently has four values. Proposed personas are mapped to
permissions rather than adding roles that no workflow uses.

| Role | Capabilities |
| --- | --- |
| `member` | Read published datasets and model metadata; own profile; own notifications |
| `institutional_analyst` | Member capabilities + advanced institutional analysis |
| `institutional_manager` | Analyst capabilities + dataset upload, ingestion management, model training, risk publication |
| `system_admin` | All permissions, user administration, audit access, admin centre |

Permission codes: `dataset.read`, `dataset.upload`, `dataset.approve`,
`ingestion.manage`, `analysis.advanced`, `model.read`, `model.train`,
`model.approve`, `risk.publish`, `user.manage`, `system.audit`.

### Persona mapping

| Proposed persona | Current mapping |
| --- | --- |
| Public user | `anon` |
| Registered user / researcher | `member` (institutional tools require `analysis.advanced`) |
| Institutional user | `institutional_analyst` |
| Data steward | `dataset.upload` + `dataset.approve` holder (currently `system_admin`) |
| Climate analyst | `institutional_analyst` / `dataset.read`, `analysis.advanced` |
| Alert reviewer | `risk.publish` + server-only reviewer key |
| Platform administrator | `system_admin` |
| Super administrator | Not separately implemented; `system_admin` is the highest role |

A distinct super-administrator separation is **not** claimed. Adding it requires
a role migration and a second-person approval workflow.

## 3. Database enforcement

- RLS is enabled on all application tables (98 public policies after Stage 8).
- Helper functions: `current_app_role()`, `is_staff()`, `is_admin()`,
  `has_permission(text)`.
- `guard_profile_role` and the profile update policy prevent self-escalation.
- New governance tables:
  - `dataset_submissions`: staff/submitter read; authenticated submit; review by
    `dataset.approve`/admin.
  - `institutional_integrations`: admin only.
  - `access_reviews`: admin only.
  - `platform_settings`: public flags readable; admin manages.
  - `model_promotions`: staff read; written by the promotion function.
- `anon` has no SELECT on submissions, integrations, access reviews or model
  promotions.
- `service_role` has `BYPASSRLS` and explicit grants (migration 0013). It is
  server-only.

### Verified RLS evidence (local)

`tests/test_governance.py` asserts anon has no access to the four protected
tables and that restricted catalogue sources are not public. Existing
`test_database_integration.py` asserts anon sees zero alerts and cannot read
assets, jobs, audit or profiles.

## 4. Admin centre guard

`lib/admin/guard.ts`:

1. Rejects if Supabase is unconfigured.
2. Calls `auth.getUser()` (not `getSession()`).
3. Reads the caller's `profiles` row with the user-scoped client.
4. Requires `is_active = true` and `role = system_admin`.
5. Returns a typed failure without querying operational data.

The admin page renders a gate, not hidden content. `/api/admin/overview` returns
`401` unauthenticated, `403` non-admin and `503` configuration unavailable. Live
evidence: unauthenticated request returned **401**; page rendered the restricted
workspace.

## 5. Account administration

`/api/admin/users` (system_admin only):

- `GET`: lists Auth users with NCI profile role and active state.
- `POST {action:"invite"}`: Supabase Auth invitation plus a profile row.
- `POST {action:"update"}`: role/active-state change, audited.

Safeguards:

- an administrator cannot change their own role or deactivate themselves;
- role must be one of the four known roles;
- profile must exist;
- every change writes `audit_logs`; failure to audit is reported.

These mutations are implemented but not end-to-end verified against a configured
hosted Auth project.

## 6. Sessions and cookies

- Magic link: `/admin/login` → `/auth/callback` → HTTP-only cookie session.
- Middleware refreshes on page navigation; API routes construct their own client.
- Sign-out: POST `/auth/signout`.
- Cookies are Supabase-managed; no token is stored in `localStorage`.
- CSP is report-only and HSTS is set. MFA configuration is not implemented.

## 7. Access reviews

`public.access_reviews` records period, status, reviewer, findings and completion.
The admin overview reports the latest review. No review has been performed; the
table is empty. A quarterly review is proposed, not an operational commitment.

## 8. Gaps

- Hosted Auth sign-in/callback/session/sign-out: **unverified** (no schema).
- MFA: **not implemented/configured**.
- SSO: **not implemented**; no institutional IdP integration exists.
- Invitation email delivery depends on Supabase Auth SMTP configuration.
- Distributed rate limiting: only a per-process throttle exists.
- Super-admin separation and dual approval: **not implemented**.
- Admin role changes are not tested against a live hosted user.
