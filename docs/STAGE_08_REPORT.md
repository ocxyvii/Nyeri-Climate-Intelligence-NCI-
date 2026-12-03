# Stage 08 Report — Governance, Institutional Integration and Operations

Date: 2026-11-29. This report distinguishes executed evidence from proposals.

## 1. Initial findings (Stages 1–7)

| Capability | Initial state | Classification |
| --- | --- | --- |
| Next.js public application | 18 pages, exports, map, status register | Implemented and verified |
| Local PostgreSQL + PostGIS | 55 domain tables, 87 policies, real data | Implemented and verified |
| Hosted Supabase schema | Absent; direct DB endpoint unreliable | Blocked |
| Supabase Auth | Clients/middleware present; no profiles/redirect configuration | Partially implemented |
| RLS/roles | 4 roles, permission codes, self-escalation guard | Implemented and verified locally |
| Ingestion/catalogue | 16 sources, 11 connectors, checksums/jobs | Implemented; partial acquisition |
| Provenance | Dataset versions/assets/runs/input digests | Implemented and verified |
| Object storage | Local + Supabase backends; private buckets | Local verified; hosted read-only verified |
| Analytics/risk | 33 indicators, 14 hazards, 3 models | Implemented; experimental |
| Alert workflow | Human review/approval keys and append-only audit | Implemented; no published alert |
| Model governance | Evaluation rows and lifecycle status | Partially implemented; promotion guard missing |
| Admin interface | None | Missing |
| Monitoring | Health/config only | Partially implemented |
| Backup/DR | Not tested | Missing |
| Security/Dependency review | Baseline headers only; advisories unknown | Missing |

## 2. Implemented in Stage 8

### Data governance
- Migration 0014 adds classification, licence review, attribution,
  redistribution/commercial flags, custodian, retention, format, coverage,
  processing status and limitations.
- Publication CHECK and visibility functions prevent restricted data exposure.
- `nci-governance` records explicit decisions for all 16 sources; 3 remain
  restricted/requires-review. Existing geoboundaries dataset metadata updated.
- Provenance remains version/run based.

### Onboarding
- `dataset_submissions` with 11 states, transition trigger, approval/publication
  constraints and audit trigger.
- Admin API and CLI for intake/transitions.
- Quarantine/restricted states exist; no public upload route.

### Access control
- Existing 4-role model retained; permission mapping documented.
- Server-side `getAdminIdentity` guard and protected admin APIs.
- Magic-link login/callback/sign-out.
- User invitation/role/active-state API with self-change protection and audit.
- Access-review table (empty).

### Admin centre
- `/admin` operational sections: data, ingestion, models, alerts, users, storage,
  integrations, settings, audit.
- Live unauthenticated gate verified: page marker present; API **401**.
- Authorised view not verified end-to-end.

### Institutional integration
- Empty registry with type/status/agreement/health fields and active-agreement
  constraint; protected API. No partnerships or connections invented.

### Alert governance
- Existing lifecycle retained; documentation clarifies evidence classes,
  official/NCI distinction, emergency constraint and disclaimers.
- No feed/notification delivery; no official thresholds.

### Model governance
- Migration 0015 guards deployed/retired transitions.
- Migration 0016 adds an RPC and CLI promotion with evaluation/approval
  evidence, history and audit.
- Migration 0017 makes the database trigger use one transition matrix, forbids
  an approved-to-evaluating regression, enforces one deployed version per model
  key and requires `retireCurrent` before replacing a deployment. The Python
  CLI now calls the transactional RPC instead of duplicating the rules.
- Stage 6 sync no longer resets an approved/deployed model to evaluating.

### Monitoring/security
- Python JSON request logs, request ids, `/metrics`, DB pool gauges.
- Next request ids, admin request logs, security headers, report-only CSP.
- Per-process admin rate limit.
- Dependency audit: 5 Node advisories → **0** after MapLibre 6.20.0 and
  PostCSS 8.5.34 override. MapLibre 6's separate worker required an explicit
  `setWorkerUrl`; `/map` now loads its hashed worker with no console errors.
- Python `pip-audit`: 27 advisories; 8 runtime, including 5 Starlette findings
  that FastAPI 0.128.8 cannot accept fixes for (Starlette 1.x). Root cause is the
  end-of-life Python 3.9 runtime; recorded as open, not suppressed.
- Backup script + successful isolated restore.

## 3. Tests executed

| Check | Result |
| --- | --- |
| Python full suite (`NCI_TEST_DATABASE_URL` local) | **435 passed**, 0 failed |
| Governance tests | 8 passed (licences, state machine, model guard, anon tables) |
| `bun run typecheck` | Passed |
| `bun run build` | Passed (admin/auth routes listed) |
| `bun run verify:app` | **30/30** passed |
| Service-role key bundle scan | 87 client files, none |
| `bun audit` | 0 vulnerabilities (137 packages) |
| `pip-audit --local` | 27 advisories: 8 runtime, 1 test, 18 tooling/pip; Python 3.9 blocks fixes |
| MapLibre 6 runtime | `/map` canvas rendered, hashed worker loaded, no console errors |
| Migration apply | 17 recorded at audit time; 19 now (0018–0019 add the profile bootstrap trigger) |
| Backup + restore | 3,379,378-byte dump; 61 tables, 16 migrations at drill time (ledger now 19), PostGIS 3.5 restored; temp DB dropped |
| Database health | PostgreSQL 16.10, PostGIS 3.5.0, pool 1/5 |
| Admin unauth API | 401 |
| Metrics | 200 with counters and request id |

Hosted migrations were applied on 2026-11-29 through the Session pooler: 17
recorded, 61 tables, 98 policies, PostGIS 3.3, both buckets private, and
`/api/health/database` returned `200` with `status: ok`. Hosted RLS was then
exercised through PostgREST with the anon key: `public.datasets` returned `200`
with `[]` and `public.nci_schema_migrations` returned `401` (`42501`).

Not executed: hosted Auth sign-in, Storage upload/download, penetration test,
production backup/PITR. No hosted administrator account exists, so the
authorised dashboard is still unverified. The MapLibre 6 worker was
browser-checked after the fix; pointer interactions were not.

## 4. Deployment readiness

| Area | Status |
| --- | --- |
| Application build | Ready |
| Local database/governance | Ready |
| Hosted database/schema | Ready (19 migrations applied, health 200) |
| Auth/admin | Blocked (no administrator account; Auth URLs/SMTP unset; MFA absent) |
| Storage | Bucket private; uploads unverified |
| Monitoring | Local metrics/logs only; no provider/alerts |
| Backup | Local restore proven; hosted/PITR unverified |
| Legal/privacy | Review required; no compliance claim |
| Institutional agreements | None |

## 5. Outstanding blockers and credentials

1. ~~Apply `NCI_DATABASE_URL` Session pooler URI and migrations~~ — done
   2026-11-29; hosted data is still empty.
2. Configure Auth site/redirect URLs, SMTP, MFA, and create the first admin.
3. Verify hosted RLS, storage policies, sign-in/callback/sign-out.
4. Supabase plan/backup/PITR confirmation and off-site storage backup.
5. Legal/licence review for KMD/KAOP and commercial-use decisions.
6. Data-sharing agreements and retention/privacy notice.
7. Malware scanning/quarantine before external uploads.
8. Shared rate limiting/WAF and a real monitoring provider.

## 6. Recommended next steps

1. Complete hosted schema/Auth provisioning and acceptance tests.
2. Add an authenticated staging demo with one synthetic admin account.
3. Establish licence/legal review and retention decisions.
4. Add upload scanning and institution-facing intake if required.
5. Deploy observability and backup schedules before any public launch.

## 7. Final statement

Stage 8 materially improves governance, access control, model safety, audit and
operational evidence. It does **not** constitute production readiness,
institutional approval, legal compliance, certification or an operational
warning service. No partnership or approval has been fabricated.
