# User roles and permissions

## 1. Roles

Defined by the `public.app_role` enum. There is no self-service role selection.

| Role | Audience | Intent |
| --- | --- | --- |
| `member` | Public users with an account | Personal notifications, saved preferences later; read published products |
| `institutional_analyst` | County technical officers, researchers | Read the full approved catalogue, use analytical tools, but not publish or approve |
| `institutional_manager` | Department leads, authorised officers | All analyst capability plus dataset upload, ingestion operation, model training and risk publication |
| `system_admin` | OmniTrust Africa staff, authorised county system administrators | User management, audit access, approval, deployment, configuration |

Anonymous visitors (`anon`) are not a row in `profiles`; they receive only the
public read paths granted by RLS.

## 2. Permission catalogue

Seeded in `20261127000100_extensions_identity.sql`:

| Permission | Category | Meaning |
| --- | --- | --- |
| `dataset.read` | data | Read dataset metadata and approved products |
| `dataset.upload` | data | Register datasets and upload files |
| `dataset.approve` | data | Approve or reject dataset versions |
| `ingestion.manage` | data | Operate and retry ingestion jobs |
| `analysis.advanced` | analysis | Use institutional analysis and comparison tools |
| `model.read` | models | Read model versions and evaluations |
| `model.train` | models | Run training and evaluation experiments |
| `model.approve` | models | Approve, deploy and roll back model versions |
| `risk.publish` | reporting | Publish or withdraw risk assessments |
| `user.manage` | administration | Manage users, roles and account status |
| `system.audit` | administration | Read audit records and system configuration |

## 3. Default grants

| Permission | member | institutional_analyst | institutional_manager | system_admin |
| --- | --- | --- | --- | --- |
| `dataset.read` | ✓ | ✓ | ✓ | ✓ |
| `model.read` | ✓ | ✓ | ✓ | ✓ |
| `analysis.advanced` | — | ✓ | ✓ | ✓ |
| `dataset.upload` | — | — | ✓ | ✓ |
| `ingestion.manage` | — | — | ✓ | ✓ |
| `model.train` | — | — | ✓ | ✓ |
| `risk.publish` | — | — | ✓ | ✓ |
| `dataset.approve` | — | — | — | ✓ |
| `model.approve` | — | — | — | ✓ |
| `user.manage` | — | — | — | ✓ |
| `system.audit` | — | — | — | ✓ |

Rationale: the person who uploads or trains is not automatically the person who
approves. Separation of duties is deliberate, and is why `dataset.approve` and
`model.approve` sit with `system_admin` at this stage. If a county institution
requires an internal approver, that is an explicit grant change with an audit
trail — not a default.

## 4. Route access model

Planned routes and their required access (to be implemented in Stages 02–11):

| Route | Access |
| --- | --- |
| `/`, `/climate/*`, `/map`, `/reports` | Public |
| `/account/*` | Authenticated (`member` or above) |
| `/workspace/*` | `institutional_analyst` or above |
| `/workspace/datasets`, `/workspace/ingestion` | `dataset.upload` / `ingestion.manage` |
| `/workspace/models` | `model.read`; mutations require `model.train` |
| `/admin/*` | `system_admin` |
| `/admin/users`, `/admin/audit`, `/admin/sources` | `user.manage` / `system.audit` |

These checks are implemented in server components/route handlers **and** in RLS.
A user who guesses an admin URL receives a 404 or a 403, and a direct PostgREST
call still returns only permitted rows.

## 5. How enforcement works

Three layers, each independently sufficient to prevent an unauthorised write:

1. **PostgreSQL privileges** — API roles have only the table/sequence privileges
   they need; `audit_logs` has no write grant for API roles.
2. **Row Level Security** — every row operation is filtered by policies that
   call `is_staff()`, `is_admin()`, `has_permission()` or a visibility helper.
3. **Application checks** — server actions and route handlers verify the session
   and permission before doing privileged work, and write audit entries.

Client-side visibility (hiding a button) is a usability measure only.

## 6. Role lifecycle

- Accounts are created through Supabase Auth; the profile row is created
  server-side (Stage 02) and defaults to `member`.
- Institutional roles are granted by a `system_admin` after verification of the
  person's institutional affiliation.
- Deactivation sets `is_active = false`; authorisation helpers then return false
  and the user retains only anonymous-level access.
- Role changes are audited with actor, before and after state.
- Leaving an institution triggers deactivation, not deletion, to preserve audit
  history.

## 7. Verified behaviour (Stage 01)

Executed against a scratch PostgreSQL instance with simulated JWT claims:

- `member` sees only their own profile (1 of 2 rows) and only published datasets.
- `member` can update their own display name.
- `member` attempting `role = 'system_admin'` raises
  `Only a system administrator may change a profile role`.
- `anon` receives `permission denied for table profiles`.
- `system_admin` sees both profiles and audit rows.

Not yet verified: the same behaviour through PostgREST/JWT on a real Supabase
project, and every institutional-role path, because those roles require
authenticated accounts that do not exist yet.
