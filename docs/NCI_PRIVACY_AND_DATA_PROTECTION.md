# NCI Privacy and Data Protection Review

**Status:** privacy-by-design controls are documented and partially implemented.
This is **not** a legal opinion and does not assert compliance with the Kenya Data
Protection Act, 2019 or any other law. Qualified Kenyan data-protection counsel
must review before institutional deployment.

## 1. Personal data inventory

| Data | Where | Purpose | Visibility |
| --- | --- | --- | --- |
| Admin/user email | Supabase Auth | authentication, invitations | Auth admin + the user |
| Display name, organisation | `profiles` | account identity/role context | own profile; admins |
| Role, active state | `profiles` | authorisation | own profile; admins |
| IP address, user agent | `audit_logs` (if supplied) | security audit | admins |
| Institutional technical contact | `institutional_integrations` | integration coordination | admins only |
| Names/emails in reviewer fields | submissions/promotions | accountability | staff/admins |

Climate datasets, maps, reports and public exports contain **no account personal
data**. Location data is administrative geography, not individual tracking.

## 2. Minimisation

- No public sign-up form; accounts are invited.
- No marketing/analytics trackers are installed.
- Technical contact is optional and admin-only.
- Audit records identifiers needed for accountability, not request bodies.
- Dataset submissions reference an auth user id, not a free-text address.
- Do not add personal data to dataset metadata, map popups or report exports.

## 3. Lawful basis and notices (not established)

Before live accounts, NCI needs:

- a documented lawful basis for account administration and security logging;
- a privacy notice covering controller identity, purposes, retention, recipients,
  cross-border transfers and rights;
- a data protection impact assessment for admin/institutional processing;
- processor agreements with Supabase/hosting providers;
- a breach notification procedure and contact.

None of these is asserted as complete.

## 4. Retention and deletion

- `retention.policy` is `stakeholder_decision`; no period is promised.
- Audit rows are append-only and may need a legally defined retention period.
- Account deletion requires a documented process: Auth user deletion cascades
  profile linkage where configured; audit rows retain actor ids for integrity.
- Dataset deletion is not the mechanism for rights disputes; withdraw/restrict.
- Backups may retain deleted records for the backup retention window; document
  this in the notice.

## 5. Data subject rights

Requests (access, correction, deletion, objection) need an owner and verified
identity process. Current code has no self-service rights portal. Admin can
correct profile fields and deactivate accounts; deletion/export of all personal
data requires a reviewed manual procedure.

## 6. Security and incidents

- Access to personal data is limited to authenticated admins by RLS/API guard.
- No personal data in public pages or client bundles.
- Credentials are server-only; service-role usage is audited.
- Suspected personal-data breach: follow runbook 11, preserve evidence, assess
  risk, and take legal notification advice. No notification capability is
  claimed.

## 7. Third parties and transfers

Supabase (database/Auth/Storage) and the chosen hosting/logging providers are
processors or joint controllers depending on configuration. Region selection,
cross-border transfer safeguards, subprocessors and retention must be reviewed.
No processor agreement has been executed in this repository.

## 8. Public disclosure

- Public maps/reports must not expose institutional confidential data.
- Restricted dataset assets are not downloadable.
- Exports carry source/unit/status metadata.
- Official warnings remain distinguishable from NCI analysis.

## 9. Legal/governance issues requiring review

1. Lawful basis and privacy notice for accounts and audit logs.
2. DPA 2019 registration/notification obligations, if applicable.
3. Cross-border storage/transfer and data residency.
4. Retention schedule for accounts, audit and backups.
5. Data-sharing agreements for KMD/KAOP/county data.
6. Licence compliance and commercial-use decisions.
7. Breach response and notification duties.
8. Whether any derived product constitutes official advice.
9. Access/request handling and deletion in backups.
10. Processor contracts and security assurances.

Until these are resolved, treat Stage 8 as a **technical governance foundation**,
not a legally cleared service.
