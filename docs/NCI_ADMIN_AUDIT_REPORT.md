# NCI Administration Audit Report

**Stage 13 — Implementation and verification report**

Date: 2 December 2026
Scope: administration, data operations and platform control centre
Status: implemented; verification recorded below, with explicit limitations

---

## 1. Objective and approach

The objective was a unified centre from which an authorised administrator can
monitor and manage the actual NCI system: providers, synchronisation, datasets,
insights, forecasts, models, alerts, users, health, configuration and audit.

The existing Stage 08 administration foundation was inspected first. It already
provided a `/admin` page, guarded `/api/admin/*` routes and `lib/admin/*` data
helpers. Stage 13 extends that foundation rather than creating a second
management system. Existing Stage 10–12 services remain the systems of record:

- `nci_live` owns provider acquisition, jobs and source health;
- `nci_forecast` owns forecast runs, verification and notification delivery;
- `nci_risk` owns alert detection and lifecycle transitions;
- Supabase PostgreSQL owns datasets, submissions, insights, models, profiles,
  settings and audit rows.

No metric on the console is synthetic. Counts are SQL/PostgREST query results;
provider state is the latest stored attempt; review queues are stored statuses.

---

## 2. What was implemented

### 2.1 Database migration

`supabase/migrations/20261202000100_stage13_admin_operations.sql` is additive:

- adds `review_status`, `reviewed_by`, `reviewed_at` and `review_note` to
  `climate_insights`;
- narrows the public insight policy to
  `status = 'active' AND review_status = 'approved'`;
- adds suspension metadata to `profiles`;
- adds `trigger_source` and `requested_by` to `data_sync_jobs`, plus a
  `cancelled` status;
- inserts conservative platform settings;
- adds `admin_auth_events()` as a bounded, service-role-only reader over
  `auth.audit_log_entries`.

The migration was applied to the remote test project. The ledger records 24
migrations, 112 policies and 74 tables.

### 2.2 Python operations service

`services/climate-api/nci_admin/api.py` adds guarded routes:

| Route | Purpose |
| --- | --- |
| `GET /admin/ping` | Credential and service check. |
| `GET /admin/providers` | Register, schedule, health and exact stored counts. |
| `PATCH /admin/providers/{slug}` | Enable/disable with note. |
| `GET /admin/sync/jobs` | Job history. |
| `GET /admin/sync/jobs/{id}` | One job with logs. |
| `POST /admin/sync/jobs/{id}/retry` | Real retry. |
| `POST /admin/sync/jobs/{id}/cancel` | Cancel a queued job. |
| `POST /admin/sync/{provider}` | Real manual synchronisation. |
| `GET /admin/health` | Provider/worker summary. |
| `GET /admin/overview` | Operational counts. |

The service uses a PostgreSQL advisory lock and a 20-minute running-job check to
prevent duplicate ingestion. Every route requires `X-NCI-Admin-Key`; the browser
never holds it.

### 2.3 Next.js server layer

New or extended server modules:

- `lib/admin/backend.ts` — bounded Python calls with the server key;
- `lib/admin/console.ts` — providers, sync, datasets, insights, forecasts,
  models, alerts, users and audit read models;
- `lib/admin/health.ts` — live probes with safe failure text;
- `lib/admin/settings.ts` — server-side setting validation and safety invariants;
- `lib/admin/operations.ts` — validated actions and audit writes;
- `lib/admin/data.ts` — overview statistics.

Guarded routes:

- `POST /api/admin/operations`
- `GET /api/admin/audit`
- `PATCH /api/admin/settings`
- `GET/POST /api/admin/users`

### 2.4 Console

The console route group `app/admin/(console)` contains twelve pages: Overview,
Data providers, Synchronisation, Datasets, Climate insights, Forecasts, Models,
Alerts, Users and roles, System health, Audit logs and Settings. The guard lives
in the group layout; `/admin/login` remains outside it.

The existing NCI visual identity is preserved: light mode by default, the
existing dark theme, responsive layout, shared `Panel`, `Stat`, `Badge`,
`EmptyState`, `KeyValue` and `SourceLine` components. Navigation is a grouped
list of the twelve sections with an active state.

### 2.5 Actions

| Action | Backend effect |
| --- | --- |
| Provider enable/disable | `live_sync_schedule.enabled` update; audit. |
| Manual sync | Real provider acquisition under advisory lock; job provenance. |
| Retry | New real attempt from the same provider; original failure retained. |
| Cancel | Only a queued job; `cancelled`; audit. |
| Schedule interval | Validated 5–10,080 minutes; audit. |
| Submission review | Valid transition, note rule, reviewer/time; audit. |
| Dataset licence review | Classification and review state; note required; audit. |
| Insight review | `review_status` change; public-feed policy applies. |
| Alert transition | `nci_risk` lifecycle with reviewer/approver keys; audit. |
| Model promotion | `promote_model_version` RPC; rationale and evidence required. |
| User invite/update | Supabase Auth plus profile; self-change and last-admin guards. |
| Setting change | Server validation; safety invariants; audit. |

---

## 3. Verification environment

- Next.js 15.5.29, React 19, TypeScript.
- Python climate service on `127.0.0.1:8787`.
- Next.js dev server on `127.0.0.1:61280`.
- Remote Supabase test project with the Stage 13 migration applied.
- Real test administrator `stage13-admin@nci.test` with `system_admin`.
- Real ordinary member `stage13-member@nci.test` with `member`.
- Session established through a Supabase magic link, then verified with the
  `@supabase/ssr` browser client so the server received a real cookie.

No database credential, service-role key or operator key was printed during
testing.

---

## 4. Results

### 4.1 Static checks

| Check | Result |
| --- | --- |
| `bun run typecheck` | Pass |
| `bun run build` | Pass (`BUILD_EXIT=0`) |
| Python admin boundary tests | 14 passed (admin + provider suites) |
| Python health tests | 9 passed |

### 4.2 Access control

| Test | Result |
| --- | --- |
| `/admin` signed out | Restricted gate, no console data |
| `/api/admin/overview` signed out | `401` |
| `/admin` as `member` | “Administration is a restricted workspace” gate |
| `/api/admin/overview` as `member` | `403` with `forbidden` |
| `/admin` as active `system_admin` | Rendered real console state |
| Admin changes own role | `400 self_change` |
| Disable human approval | `400 invalid_value` |

### 4.3 Console pages

All twelve sections were opened with a real administrator session. Each returned
content without an application error:

- Overview: real user, provider, sync, dataset, alert, forecast, storage, queue
  and audit data.
- Data providers: two products, licence, variables, coverage, stored counts,
  controls.
- Synchronisation: job history, trigger source, logs/error fields.
- Datasets: one stored dataset, zero submissions, one outstanding licence review.
- Insights: honest empty state.
- Forecasts: one run, verification withheld for insufficient sample.
- Models: honest empty state.
- Alerts: review queue and official-warning empty state before the lifecycle test.
- Users and roles: both test accounts, invitations, permission catalogue.
- System health: nine live checks, all `ok` at the time of inspection.
- Audit logs: administrative rows plus authentication events.
- Settings: six editable JSON values, schedules and safety notices.

### 4.4 Real synchronisation

A manual Open-Meteo synchronisation was executed through the operations API.

- First attempt: failed with a transient remote PostgreSQL SSL/connection error.
- Retry: succeeded, storing 5,184 observations and 336 forecast values.
- Job provenance: `succeeded`, `trigger_source = retry`,
  `requested_by = test-admin@nci.test`, attempt 3.
- `source_health` for Open-Meteo: `healthy`.

This demonstrates the real acquisition path and the retained failure history.
It does not demonstrate provider reliability beyond that attempt.

### 4.5 Administrative change and audit

NASA POWER was disabled and re-enabled through the console API.

- Schedule state changed to disabled, then restored to enabled.
- `audit_logs` contains `provider.disabled` and `provider.enabled` with
  `actor_role = system_admin`, the administrator label, before/after state and
  the verification note.
- The provider page reflected the state and retained stored history.

### 4.6 Alert lifecycle

Because no alert existed in the test database, a clearly labelled verification
alert was inserted as a draft. It was then driven through the real transition
API:

1. `submit`: draft → under_review, reviewer role.
2. `approve`: under_review → approved, reviewer role, reason recorded.
3. `publish`: approved → published, approver role, notification fan-out returned
   zero dispatches with in-app available and external channels unconfigured.
4. `expire`: published → expired, approver role.

Observed results:

- `alert_audit` recorded all four transitions with actor, role, from/to status
  and note.
- The public alert page displayed the published alert with its issuing authority
  and the “not an official warning” statement.
- After expiry, the public page displayed `EXPIRED` and the expiry timestamp
  immediately.
- The alert remains in history; no audit row was deleted.

### 4.7 Defects found and fixed during verification

1. **Observation count truncated at 1,000.** The provider read model fetched
   observation rows through PostgREST's default page limit. Replaced with exact
   `HEAD` counts per provider product. Open-Meteo then showed 5,184 rather than
   1,000.
2. **Provider identity missing before first run.** A product with no
   `source_health` row fell back to its schedule description and blank licence.
   The Python service now falls back to the service register for display name,
   website, licence, attribution and access class.
3. **Stale public alert state.** The public alert loader used the shared
   60-second fetch cache, so an expired alert still showed `PUBLISHED`. Alert
   centre and detail reads now use `revalidate: 0`. Verified: the page showed
   `EXPIRED` immediately after the transition.

These were real-data presentation/consistency defects, not test-only changes.

---

## 5. Security posture

Implemented:

- server-side session verification and role lookup;
- independent API guards on every privileged route;
- service-role client created only after the guard passes;
- server-only provider and operator keys;
- RLS on profiles, audit and insights;
- self-update policy that cannot change role;
- self-change and last-administrator guards;
- required notes for destructive review transitions;
- append-only audit rows for API roles;
- bounded error messages with no credential, DSN, token or raw payload;
- `no-store` on privileged responses;
- per-process rate limits on mutations.

Residual risks:

- Rate limiting is per process; multi-instance deployment needs a shared edge
  limiter.
- The service-role key is powerful by design. Its blast radius depends on
  server-side handling and deployment secret storage.
- Test identities remain in the remote test project. They must be removed or
  rotated before a production handover.
- The audit log is protected from API roles, but a database superuser can still
  modify it. Database access must be restricted and monitored.

---

## 6. Limitations of this verification

- No existing alert, insight, model version or dataset submission was available
  to review. The alert path was tested with a labelled verification record; the
  other review paths were verified by code inspection, type checking and the
  Python boundary tests, not by exercising populated queues.
- Storage utilisation is referenced-asset bytes, not a bucket quota or provider
  billing figure.
- "Active users" is profile-based; recent activity depends on Supabase
  `last_sign_in_at`.
- Provider health is the latest recorded attempt, not continuous external
  monitoring.
- No browser automation suite was added. Page checks were performed through a
  real signed-in browser session; every control was not clicked individually.
- The first manual sync hit a transient remote-database SSL failure. The retry
  succeeded; this is recorded rather than hidden.

---

## 7. Definition of done

An authorised `system_admin` can sign in, see stored platform state, inspect
providers and jobs, trigger and retry real synchronisation, review datasets,
insights, models and alerts, manage users, inspect health and configuration, and
read the audit trail. Ordinary members cannot reach the console or its API.
Unsafe configuration and self-elevation are refused.

The five Stage 13 documents are:

- `NCI_ADMIN_GUIDE.md`
- `NCI_DATA_OPERATIONS_GUIDE.md`
- `NCI_PROVIDER_MANAGEMENT.md`
- `NCI_ADMIN_ACCESS_CONTROL.md`
- `NCI_ADMIN_AUDIT_REPORT.md`

---

## 8. Recommended next actions

1. Remove or rotate the two test identities before production.
2. Populate a staging dataset submission, insight and model version and exercise
   those review queues end to end.
3. Add a shared rate limiter at the deployment edge.
4. Schedule the existing Python tests and a production build in CI.
5. Review the first real alert lifecycle with the intended reviewer and approver
   staff, not a system administrator acting in both roles.
