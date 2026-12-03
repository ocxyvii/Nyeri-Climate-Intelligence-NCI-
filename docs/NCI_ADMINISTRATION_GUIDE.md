# NCI Administration Guide

**Status:** admin page, magic-link sign-in, server-side role guard and protected
APIs are implemented. The authorised dashboard has not been viewed because the
hosted schema/Auth profile is unavailable.

## 1. Access

- URL: `/admin`
- Sign-in: `/admin/login` (Supabase email magic link)
- Required: authenticated Supabase user + active `profiles` row with
  `system_admin`.
- Unauthorised visitors see a gate; the page does not query operational data.
- Live check: unauthenticated page shows the restricted-workspace gate;
  `/api/admin/overview` returns `401`.

No default administrator exists. Invite the first administrator through Supabase
Auth, never through public sign-up. Migrations 0018–0019 create a default
`member` profile for every new auth user (and backfilled existing ones), so the
invitation produces the profile row; promote that one account to `system_admin`
with a controlled update. The trigger never grants a role above `member`.

## 2. Sections

The page reads live state through the service-role client **after** the guard:

| Section | Content |
| --- | --- |
| Platform overview | Dataset/asset counts, failures, pending alerts, generation time |
| Data management | Classification/status, licence reviews outstanding, submissions, freshness, failed quality checks |
| Ingestion | Recent jobs with error summaries |
| Climate operations | Model versions/evaluation counts, alert states |
| Users/access | Access-review counts (user actions via API) |
| Integrations | Registry count; empty by default |
| Storage | Bucket names and private/public state |
| Configuration | Governance flags from `platform_settings` |
| Audit | Latest 12 append-only events |

Empty sections mean no stored record exists, not that an approval or connection
exists.

## 3. APIs

All require the admin guard; JSON bodies are limited to 16 KiB, validated and
audited. Responses are `cache-control: no-store`.

| Route | Methods | Notes |
| --- | --- | --- |
| `/api/admin/overview` | GET | Aggregated counts/states |
| `/api/admin/users` | GET/POST | List/invite/update users and roles |
| `/api/admin/submissions` | GET/POST/PATCH | Intake and state transitions |
| `/api/admin/integrations` | GET/POST/PATCH | Integration registry |
| `/api/admin/models` | GET/POST | Model registry and promotion RPC |
| `/api/admin/settings` | GET/PATCH | Governance flags only |

Status codes: `400` invalid input/transition, `401` unauthenticated, `403`
non-admin, `404` missing entity, `429` throttled, `500` audit failure, `502`
downstream write failure, `503` configuration/service unavailable.

## 4. User management

- Invite by email; the profile is created with the chosen NCI role.
- Update role or active state.
- An administrator cannot change their own role or deactivate themselves.
- Every invitation/change is audited. Audit failure is reported.
- Deactivation is `profiles.is_active=false`; RLS helpers reject inactive
  profiles.

## 5. Dataset submissions

Create a submitted intake, review it, then transition. Valid transitions are
enforced in PostgreSQL, not just the API. Publishing requires a linked approved
dataset. See `NCI_DATASET_ONBOARDING.md`.

## 6. Integrations

Create only a `proposed` entry. An active status requires a signed/not-required
agreement. No partnership is implied by a registry row. See
`NCI_INSTITUTIONAL_INTEGRATION.md`.

## 7. Models

The admin API can promote/retire a model version with a written rationale. The
database rejects promotion without evaluations/approval and rejects backward
transitions from deployed/retired. Prefer the CLI for planned releases and keep
the rationale with the change record.

## 8. Safety invariants

The settings API refuses to disable:

- human approval of alerts;
- the prohibition on automatic model promotion;
- the prohibition on public-by-default datasets.

These are seeded public flags and an API restriction, not merely UI choices.

## 9. Local limitations

The local stack has no Supabase Auth/GoTrue or hosted schema, so an authorised
admin session cannot be completed here. The gate and 401 path are verified; the
authorised dashboard and mutations are **implemented but unverified end-to-end**.
This distinction must remain in any demonstration.
