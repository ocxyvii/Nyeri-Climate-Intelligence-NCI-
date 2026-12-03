# NCI Administration Guide

**Stage 13 — Administration, data operations and platform control centre**

This guide describes the administration workspace that ships with the NCI
platform. It covers how to enter the console, what each section controls, which
actions change stored state, and the safeguards that cannot be configured away.

The console is an extension of the Stage 08 administration foundation
(`app/admin`, `/api/admin/*`, `lib/admin/*`). It is not a parallel management
system: it reads the same PostgreSQL tables, calls the same Python acquisition
services, and writes to the existing append-only audit log.

---

## 1. Who may use the console

Access requires all of the following:

1. A Supabase Auth session on the NCI project.
2. A row in `public.profiles` for that user.
3. `profiles.is_active = true`.
4. `profiles.role = 'system_admin'`.

Authentication is established by Supabase Auth. Authorisation is read from the
profile on every request by `getAdminIdentity()`; the browser never supplies a
role. A signed-out request is refused with `401`; a signed-in non-administrator
is refused with `403`. The page shell shows the same decision as a restricted
workspace gate rather than rendering console navigation.

The route group `app/admin/(console)` applies the guard to every section.
`/admin/login` sits outside that group so it remains reachable while signed out.

---

## 2. Entering the workspace

Open `/admin/login` and sign in with an administrator account. The console is at
`/admin`; the public site remains at `/`.

For local development the Next.js app normally runs on `127.0.0.1:3000`, while a
second instance may be started on another port. The console links to the public
site with a relative path, so it follows whichever origin served it.

The header shows the signed-in identity, the verified role, and the time the
session was checked. `Sign out` posts to `/auth/signout`; it does not merely hide
the page.

---

## 3. Sections

The navigation contains twelve sections.

| Section | Route | What it answers |
| --- | --- | --- |
| Overview | `/admin` | Current users, providers, sync result, datasets, alerts, forecasts, assets, review queues and recent administrative changes. |
| Data providers | `/admin/providers` | Which provider products exist, their state, schedule, health, licence, variables, coverage, stored volume and manual sync control. |
| Synchronisation | `/admin/synchronisation` | Job history, attempts, errors, records, coverage, quality summaries, retry and cancel controls. |
| Datasets | `/admin/datasets` | Dataset metadata, provenance, coverage, licence review and submission lifecycle. |
| Climate insights | `/admin/insights` | Analytical output, evidence, methodology, review state and public-feed eligibility. |
| Forecasts | `/admin/forecasts` | Forecast runs, issue/retrieval times, freshness, comparison and verification status. |
| Models | `/admin/models` | Model registry, versions, validation evidence, deployment state and promotion controls. |
| Alerts | `/admin/alerts` | Review queue, evidence, lifecycle actions, published history, notification outcomes and official warnings. |
| Users and roles | `/admin/users` | Account search, invitations, role assignment, suspension/reactivation, permission catalogue and access history. |
| System health | `/admin/health` | Live probes of this app, PostgreSQL, Storage, the Python API, provider state, the worker and recent failures. |
| Audit logs | `/admin/audit` | Administrative and authentication events with actor, action, entity, result and request id. |
| Settings | `/admin/settings` | Editable operational settings, provider schedules, safety invariants and change history. |

Every page is server-rendered with `dynamic = "force-dynamic"` and
`revalidate = 0`. The counts shown are query results from the request that
rendered the page, not static targets.

---

## 4. How an action travels

Administrative controls use one of three server paths:

1. **Operational provider actions** — `POST /api/admin/operations` validates the
   session, validates the payload and calls the Python climate service with the
   server-held `NCI_CLIMATE_ADMIN_KEY`. The browser never holds that key.
2. **Database-backed review actions** — the same route validates the transition
   against stored state, performs the update with the service-role client and
   appends an audit row.
3. **Account and settings actions** — `/api/admin/users` and
   `/api/admin/settings` apply the same session guard, validate input and audit
   the result.

A successful action refreshes the page. A refused action reports the server's
reason; the console does not show a success state when the server refused.

If the audit write fails after a change, the route returns `audit_failed` and
the operator must treat the change as an incident. The audit log is part of the
operation, not an optional side effect.

---

## 5. Overview

The overview is a read model over stored tables. It reports:

- registered auth users, active profiles, recent sign-ins and users without a
  profile;
- provider products, enabled count and recorded health;
- latest successful and latest attempted synchronisation;
- failed synchronisation jobs in the last 24 hours;
- dataset count, published count and submissions awaiting review;
- active alerts, alerts awaiting review and preserved official warnings;
- forecast runs and latest issue time;
- referenced storage assets (object counts and bytes) and private buckets;
- review queues for datasets, insights and alerts;
- recent administrative audit rows;
- the stored safety settings.

Provider reachability and the Python service are probed on **System health**,
not inferred from this page. A green badge means the query on this request
succeeded; it is not an uptime guarantee.

---

## 6. Common tasks

### Trigger one provider synchronisation

1. Open **Data providers**.
2. Find the provider product.
3. Select **Synchronise now**.
4. Confirm.

The request runs the real acquisition path. Duplicate protection is applied on
the server: a PostgreSQL advisory lock plus a recent running-job check prevents
two conflicting runs. The resulting job records `trigger_source = manual` and the
requesting administrator. See `NCI_DATA_OPERATIONS_GUIDE.md`.

### Retry a failed job

Open **Synchronisation** (or the provider card's failed-job detail) and choose
**Retry failed job**. A retry uses the same job window and records
`trigger_source = retry`; it does not erase the earlier failure.

### Disable a provider

Use **Disable provider** on its card. New acquisitions stop. Stored observations,
forecast runs, health history and audit rows are retained. Re-enabling permits
future acquisitions but does not backfill history.

### Review an alert

Open **Alerts**. A draft can be submitted for review, approved or rejected with a
written reason, then published by an approver. Review uses the reviewer
credential; publication uses the separate approver credential. The creator of an
NCI alert cannot approve or publish it. Publication does not make an NCI alert an
official government warning.

### Suspend an account

Open **Users and roles**, choose the account, set the role and active state, and
record a suspension reason. An administrator cannot change their own role or
active state, and the last active administrator cannot be demoted or suspended.

### Change a setting

Open **Settings**, edit the value and save. Validation happens on the server.
Safety invariants reject unsafe values regardless of what the browser sends.
Every accepted change is audited with its previous and new value.

---

## 7. Safety invariants

These are enforced in code or the database, not only in the interface:

- NCI alerts require human approval; `alerts.require_human_approval` cannot be
  set to `false`.
- A reviewer may not publish; `reviewer_may_publish` must remain `false`.
- Experimental signals are published only after review.
- Automatic model promotion is refused; `models.allow_automatic_promotion`
  cannot be set to `true`.
- Datasets are not public by default; `datasets.allow_public_by_default` must
  remain `false`.
- An NCI alert without a recorded approval cannot be published.
- Emergency severity is reserved for official evidence.
- Important source data is archived, restricted or quarantined; the console has
  no automatic delete control.
- Audit rows are append-only for API roles.

---

## 8. Health and limitations

**System health** performs live checks and labels each one `ok`, `degraded`,
`down` or `unknown`:

- frontend render;
- PostgreSQL through PostgREST;
- Supabase Storage and the private `nci-datasets` bucket;
- Python `/health` and `/health/database`;
- administration operations API;
- recorded provider health;
- background worker (overdue scheduled products);
- synchronisation error rate;
- recent ingestion and analytics failures.

The page does not expose credentials, connection strings, tokens or raw provider
payloads. Failure text is bounded to a safe summary.

Known limits:

- Storage utilisation is the size of assets referenced by stored records, not a
  provider quota or bucket-wide billing measurement.
- "Active users" means accounts with a profile; recent activity is based on
  Supabase `last_sign_in_at` where available.
- Provider health is the latest recorded attempt, not a continuous external
  monitor.
- Rate limiting is per process; a multi-instance deployment needs a shared edge
  limiter.

---

## 9. Running locally

From the repository root:

```bash
bun install
bun run dev
```

The Python climate service must also be running for operational actions and
analytics:

```bash
cd services/climate-api
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8787
```

Server-side variables used by the console (never prefix these with
`NEXT_PUBLIC_`):

| Variable | Purpose |
| --- | --- |
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase project URL (public). |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Supabase anon key (public). |
| `SUPABASE_SERVICE_ROLE_KEY` | Server-only identity and data administration. |
| `NCI_CLIMATE_API_URL` | Python service origin, default `http://127.0.0.1:8787`. |
| `NCI_CLIMATE_ADMIN_KEY` | Server-only operator key for `/admin/*` Python routes. |
| `NCI_RISK_REVIEWER_KEY` | Review transitions for alerts. |
| `NCI_RISK_APPROVER_KEY` | Publication, expiry and cancellation. |

`NCI_DATABASE_URL` belongs to the Python service and server-side scripts; it is
never sent to the browser and must never be printed in logs or documentation.

Checks:

```bash
bun run typecheck
bun run build
cd services/climate-api && .venv/bin/python -m pytest tests/test_admin_api.py -q
```

---

## 10. Related documents

- `NCI_DATA_OPERATIONS_GUIDE.md` — synchronisation, datasets, insights, forecasts,
  models and alerts.
- `NCI_PROVIDER_MANAGEMENT.md` — provider products, credentials, licences and
  coverage.
- `NCI_ADMIN_ACCESS_CONTROL.md` — roles, RLS, suspension and access review.
- `NCI_ADMIN_AUDIT_REPORT.md` — what was implemented and verified in Stage 13.
- `NCI_ADMINISTRATION_GUIDE.md` — the Stage 08 administration foundation.
- `NCI_OPERATIONAL_RUNBOOKS.md` — incident and recovery procedures.
