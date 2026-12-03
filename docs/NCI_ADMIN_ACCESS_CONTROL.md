# NCI Administration Access Control

**Stage 13 — Roles, authorisation, RLS and account administration**

This document states how the administration workspace decides who may enter,
what each role can do, how account changes are protected, and what was verified.
It describes controls in the application and in PostgreSQL; a hidden button is
never treated as a security control.

---

## 1. Authentication and authorisation

Authentication is Supabase Auth. The session cookie is read on the server by
`createSupabaseServerClient()`.

Authorisation is read from `public.profiles` by `getAdminIdentity()`:

```text
session user
  → profiles row exists?
  → profiles.is_active = true?
  → profiles.role = 'system_admin'?
  → allow
```

Failure mapping:

| Condition | Result |
| --- | --- |
| Supabase not configured | `503` / unconfigured gate |
| No valid session | `401` |
| No profile, inactive profile, or non-admin role | `403` |
| Profile read error | `503` |
| Verified active `system_admin` | allow |

The browser cannot supply a role. The guard uses the verified auth user id and
reads the role from the database on every request.

---

## 2. Route protection

The console is a route group:

```text
app/admin/(console)/layout.tsx   ← guard and navigation
app/admin/(console)/page.tsx     ← /admin
app/admin/(console)/providers    ← /admin/providers
...
app/admin/login/page.tsx         ← public sign-in, outside the group
```

Because the guard is in the group layout, every section is protected together.
A signed-out visitor sees the sign-in gate; a signed-in ordinary member sees a
restricted-workspace message and no console data.

Every privileged API route calls `adminApiGuard()` independently:

- `/api/admin/overview`
- `/api/admin/operations`
- `/api/admin/users`
- `/api/admin/settings`
- `/api/admin/audit`

The page guard is not reused as an API authorisation decision. A direct request
to an API route with no session receives `401`; a member session receives `403`.
The service-role database client is not created until the guard passes.

---

## 3. Roles and permissions

The stored role catalogue is:

| Role | Stored permissions |
| --- | --- |
| `member` | `dataset.read`, `model.read` |
| `institutional_analyst` | `dataset.read`, `model.read`, `analysis.advanced` |
| `institutional_manager` | `dataset.read`, `dataset.upload`, `ingestion.manage`, `model.read`, `model.train`, `analysis.advanced`, `risk.publish` |
| `system_admin` | all manager permissions plus `dataset.approve`, `model.approve`, `system.audit`, `user.manage` |

Only `system_admin` may open the Stage 13 console. The other roles remain valid
platform roles, but they do not gain administrative access through this
workspace.

The permission catalogue is shown on **Users and roles** so an administrator can
review what a role means before assigning it.

---

## 4. Row-level security

RLS is enabled on the operational tables. Relevant policies include:

### `profiles`

| Policy | Command | Rule |
| --- | --- | --- |
| `profiles_select_own` | SELECT | `id = auth.uid()` or `is_admin()` |
| `profiles_update_own` | UPDATE | row is the caller **and** `role = current_app_role()` |
| `profiles_admin_manage` | ALL | `is_admin()` |

The self-update policy allows a user to change their own display details but
requires the stored role to equal the caller's current role. A user cannot
promote themselves by sending `role = 'system_admin'` to PostgREST.

### `audit_logs`

`audit_logs_admin_read` permits SELECT only to `is_admin()`. Administrative
writes use the server-side service role. There is no public update or delete
policy for audit rows.

### `climate_insights`

`climate_insights_public_read` permits SELECT to anon/authenticated only when
`status = 'active' AND review_status = 'approved'`. Update is revoked from API
roles; review changes happen through the guarded server route.

RLS is the backstop. The application guard and server-side validation remain the
first line of defence.

---

## 5. Account administration

**Users and roles** supports:

- listing auth users joined to their NCI profiles;
- search by email, name, role or organisation;
- invitation by email with a role and profile;
- role assignment;
- suspension with a required reason;
- reactivation;
- permission catalogue review;
- access history from Supabase Auth events;
- administrative audit history.

### Invitations

`POST /api/admin/users` with `action = "invite"`:

1. validates the email;
2. calls `auth.admin.inviteUserByEmail` with a callback to `/admin`;
3. creates or updates the profile with the selected role;
4. audits `user.invite`.

If the invitation succeeds but the profile cannot be created, the route reports
`profile_failed` rather than pretending the account is ready. If the audit write
fails, it reports `audit_failed`.

### Suspension and reactivation

An update requires `isActive` and a role. Suspension requires a reason of at
least three characters. The route writes `suspended_at`, `suspended_by` and
`suspension_reason`, keeps `is_active` as the authoritative flag read by RLS,
and audits `user.suspend` or `user.reactivate` with before/after values.

### Self-change protection

An administrator cannot change their own role or active state:

```json
{"error":"self_change","message":"Administrators cannot change their own role or active state."}
```

This prevents an accidental self-lockout and blocks a compromised session from
silently elevating itself through the user endpoint.

### Last-administrator protection

Before demoting or suspending a `system_admin`, the route counts active
administrators. If only one remains, it refuses with `last_administrator` and
asks for another administrator to be assigned first.

### No self-assigned administrator privileges

Three layers apply:

1. the console has no self-service role control;
2. the user endpoint refuses `userId === guard.identity.id`;
3. the `profiles_update_own` RLS policy requires the submitted role to equal the
   caller's current role.

A member cannot promote themselves by calling the API directly.

---

## 6. Access history and review

Supabase Auth keeps sign-in and token events in `auth.audit_log_entries`.
PostgREST does not expose that schema. Stage 13 adds a security-definer function:

```sql
public.admin_auth_events(p_limit integer default 100)
```

It returns a bounded summary: event id, time, action, actor and IP address. It
returns no token, password or session value. Execute is revoked from `public`,
`anon` and `authenticated` and granted only to `service_role`.

The **Audit logs** page calls this function only after the administrator guard
passes. The **Users and roles** page also shows access history for the selected
account.

Access review should check:

- unexpected sign-ins or repeated failures;
- role changes without a matching invitation or approval;
- suspensions and reactivations;
- administrative actions outside an expected window;
- the last active administrator count before staff changes.

---

## 7. Administrative audit

Every accepted administrative action writes to `audit_logs` with:

- actor id and role;
- action name;
- entity type and id;
- before and after values (bounded);
- request id;
- timestamp.

Actions covered include user invitation, role change, suspension, reactivation,
dataset submission transitions, dataset licence review, insight review, alert
transition, provider enable/disable, schedule change, manual sync, retry, cancel
and model promotion.

If the audit write fails, the route reports `audit_failed`. The operation may
already have been applied, so the operator must investigate rather than retry
blindly.

Audit rows are append-only for API roles and writable by the service role. They
are not editable from the console.

---

## 8. Session and browser protections

- Session cookies are handled by `@supabase/ssr`; the server verifies the user
  with `auth.getUser()` rather than trusting a client-side session object.
- Privileged responses use `cache-control: no-store`.
- The service-role key is server-only and never included in a client bundle.
- Provider and operator keys are server-only.
- The console does not render a credential, DSN or token.
- Mutation routes use per-process fixed-window throttles as defence in depth.
  A multi-instance deployment must add a shared edge limiter.
- Sign-out is a POST to `/auth/signout`, not a client-side state change.

---

## 9. Verified behaviour

During Stage 13 verification:

| Test | Result |
| --- | --- |
| `/api/admin/overview` with no session | `401` |
| `/api/admin/overview` as an ordinary member | `403` |
| `/admin` as an ordinary member | Restricted-workspace gate; no console data |
| `/admin` as an active `system_admin` | Console rendered with real stored state |
| Admin changes own role | `400 self_change` |
| Admin disables human approval | `400 invalid_value` |
| Provider disable/enable | Applied; both changes audited |
| Audit actor and before/after | Recorded with administrator label and role |

The ordinary-member test used a real Supabase Auth user with a `member` profile,
not a mocked cookie.

---

## 10. Deployment notes

- Apply the Stage 13 migration before enabling the console. It adds insight
  review columns, suspension metadata, sync provenance, settings and
  `admin_auth_events`.
- Set `NCI_CLIMATE_ADMIN_KEY`, `NCI_RISK_REVIEWER_KEY` and
  `NCI_RISK_APPROVER_KEY` in the server environment. If a key is missing, the
  corresponding operation is refused with `503` rather than left
  unauthenticated.
- Keep `SUPABASE_SERVICE_ROLE_KEY` and `NCI_DATABASE_URL` out of client
  variables, logs, screenshots and source maps.
- Create the first administrator through a controlled database/Auth procedure.
  Do not add a public “make me admin” route.
- Review the administrator list and access history after any staff change.

---

## 11. Related documents

- `NCI_ADMIN_GUIDE.md` — console use.
- `NCI_ADMIN_AUDIT_REPORT.md` — implementation and verification report.
- `NCI_ACCESS_CONTROL_AND_ROLES.md` — wider platform role model.
- `USER_ROLES_AND_PERMISSIONS.md` — role catalogue.
- `NCI_DATABASE_SECURITY.md` — database security controls.
- `NCI_SECURITY_HARDENING.md` — deployment hardening.
