# NCI Operational Runbooks

Practical procedures for operators. No credentials or secret values appear here.
Commands use placeholders; supply secrets through the environment/secret store.

## 1. Database connection failure

**Symptoms:** `/health/database` 503; APIs 503; log `connection failed`.
**Diagnose:** check target host/port/database from health; DNS resolution; pooler
URI; Supabase status; `select 1`; PostGIS installed; credentials not expired.
**Recover:** correct `NCI_DATABASE_URL`, restart API; if provider outage, use
read-only cached/public pages and communicate degraded service.
**Verify:** health 200, PostGIS version, one approved read.
**Escalate:** platform administrator; Supabase support if provider-side.

## 2. Failed dataset ingestion

**Symptoms:** job status `failed`, error summary; admin failure count.
**Diagnose:** job parameters, attempts, provider status, checksum/format error,
disk/object-store access, licence review state.
**Recover:** fix cause; retry idempotent job; quarantine on integrity/security
failure. Do not publish around a failed validation.
**Verify:** job succeeded, assets/checksums recorded, quality report not failed.
**Escalate:** data steward; provider contact if source changed.

## 3. Stale climate data

**Symptoms:** latest period older than expected cadence; freshness warning.
**Diagnose:** scheduler, last successful run, provider latency, job failures.
**Recover:** run acquisition/process job; do not fabricate or forward-fill values.
**Verify:** new period stored, completeness/quality labels correct.
**Escalate:** climate analyst and data steward.

## 4. External data-provider outage

**Symptoms:** repeated timeouts/5xx; provider status page.
**Diagnose:** provider status, retry logs, credentials, quota.
**Recover:** pause source, back off, use last validated data with freshness label;
do not substitute an unapproved source.
**Verify:** successful next run and provenance.
**Escalate:** data steward; provider support.

## 5. Background worker failure

**Symptoms:** queued jobs not progressing; worker logs absent/crashing.
**Diagnose:** process status, memory, DB connectivity, job locks, disk.
**Recover:** restart worker; requeue idempotent jobs; preserve failed job rows.
**Verify:** queue drains, no duplicate outputs.
**Escalate:** platform administrator.

## 6. Storage failure

**Symptoms:** upload/HEAD failure; missing asset; health reports public bucket.
**Diagnose:** service key, bucket existence/privacy, quota, network, path.
**Recover:** restore credential/bucket; re-upload from retained source; never make
bucket public.
**Verify:** private HEAD/read and checksum; health `storage=private`.
**Escalate:** platform administrator; Supabase support.

## 7. API outage

**Symptoms:** 5xx/timeouts on public or admin routes.
**Diagnose:** platform health, process logs, DB, upstream Python service.
**Recover:** restart failed component; roll back last deploy; keep static/public
pages available; communicate degraded state.
**Verify:** health endpoints, representative reads, admin 401/authorised access.
**Escalate:** on-call/platform administrator.

## 8. Model inference failure

**Symptoms:** prediction job error; missing predictions; API error.
**Diagnose:** model version/status, input availability, feature ranges, artefact.
**Recover:** stop using the version; retrain/evaluate or roll back to an approved
version; never auto-promote.
**Verify:** promotion history, predictions name version, evaluations present.
**Escalate:** climate analyst/model maintainer.

## 9. Model degradation

**Symptoms:** drift/error increase (monitor not yet implemented), expert report.
**Diagnose:** compare recent evaluation with baseline; inspect input distribution.
**Recover:** mark version retired or suspend predictions; promote prior approved
version; record rationale.
**Verify:** lifecycle/history and user-facing limitations updated.
**Escalate:** model maintainer and scientific reviewer.

## 10. Incorrect or disputed alert

**Symptoms:** error report, authority correction, internal review.
**Diagnose:** alert evidence, reviewer/approver, audit trail, validity.
**Recover:** cancel/expire with reason; issue corrected revision; do not delete
history; notify through approved channels if one exists.
**Verify:** public list shows corrected state, audit intact.
**Escalate:** alert approver, platform administrator, responsible authority.

## 11. Security incident

**Symptoms:** leaked credential, unauthorised admin action, anomalous auth,
suspicious upload.
**Diagnose:** audit logs, Auth logs, access logs; preserve evidence.
**Recover:** revoke/rotate credentials, disable accounts, isolate storage, patch.
**Verify:** old credentials fail, audit clean, service healthy.
**Escalate:** security lead/DPO; legal notification assessment if personal data
breached. Do not claim breach notification compliance without review.

## 12. Database restoration

Follow `NCI_BACKUP_AND_DISASTER_RECOVERY.md`. Restore to isolated DB, verify
counts/migrations/PostGIS/RLS, then promote only with approval. Record RPO/RTO
actuals.

## 13. Application rollback

Redeploy prior build; verify health/pages/admin gate; do not reverse DB migrations
destructively. If schema changed, deploy a forward-compatible fix.

## 14. User access and account recovery

Admin uses `/api/admin/users` to invite/reactivate or deactivate. A locked-out
admin must be restored by another `system_admin` through Supabase Auth. If no
admin remains, use a controlled Supabase dashboard recovery with two-person
approval and audit the action. Never share an admin password/key.
