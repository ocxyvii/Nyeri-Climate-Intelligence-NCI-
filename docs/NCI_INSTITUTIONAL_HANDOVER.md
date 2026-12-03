# NCI Institutional Demonstration and Handover Guide

This guide supports a responsible demonstration. It does not assert that any
institution has adopted, endorsed or approved NCI.

## 1. What NCI does

NCI is a decision-support platform for Nyeri County. It stores validated
reanalysis-derived climate indicators, administrative geography, risk evidence,
model evaluations and human-reviewed alerts. It presents their provenance,
coverage, uncertainty and limitations.

It does **not** issue official weather forecasts or warnings, does not replace
KMD/emergency instructions, and does not compute a composite risk score without
exposure and vulnerability evidence.

## 2. Who it serves

Residents, farmers, county officers, researchers, environmental organisations,
analysts and authorised administrators. Access is role-based; public pages show
only published, non-restricted material.

## 3. Current data and scientific state

- NASA POWER reanalysis-derived daily/monthly indicators, not station data.
- 30 wards / 6 constituencies / 1 county boundary validated locally.
- Record ends 2025-12-31; alert gate closed.
- Three experimental models evaluated; none approved or deployed.
- No approved NCI alert; no live official warning feed.
- Local database fully migrated; hosted schema not applied.

## 4. Demonstration path

1. Public overview and data register: evidence, freshness, limitations.
2. Map: validated boundaries only; no climate raster claimed.
3. Rainfall/temperature/drought/agriculture: stored values and confidence.
4. Risk/predictions: hazard-only framing, model limitations.
5. Warnings: empty reviewed-alert state + official-feed disclaimer.
6. Reports: printable products and CSV/GeoJSON exports.
7. Administration: restricted gate; explain that authorised state requires
   Supabase Auth/schema. Do not bypass the gate for a demo.

## 5. Governance and access

- Dataset classifications and licence decisions: 16 sources; 3 restricted.
- Controlled dataset onboarding and audit.
- Human-gated alert workflow.
- Model lifecycle with evaluation/approval/deployment guards.
- Admin centre with server-side `system_admin` check.
- Public data has no account personal data.

## 6. Security controls

RLS, server-side role guard, server-only service key, private buckets, audit log,
validated/size-limited admin payloads, rate limiting, security headers, dependency
audit clean, backup restore tested. Not claimed: penetration test, certification,
MFA/SSO, malware scanning.

## 7. Operational requirements

Hosted Supabase project with schema/Auth/Storage; Session pooler URI; secrets;
admin account; backup/PITR confirmation; monitoring/log drain; worker hosting;
legal/privacy review. See `NCI_CLOUD_DEPLOYMENT_GUIDE.md` and
`NCI_BACKUP_AND_DISASTER_RECOVERY.md`.

## 8. What institutional support would be needed

- Written data-sharing/licence terms for any county/KMD/KAOP data.
- Agreement on alert thresholds, review roles and escalation.
- Approval of retention, privacy notice and data-protection arrangements.
- Named institutional contacts and acceptance testing.
- Decision on hosting region/data residency and operational ownership.

None of these is currently in place. NCI is technically prepared for discussion,
not institutionally deployed.

## 9. Honest demonstration statements

- "The database is fully migrated and tested locally; the hosted schema is not yet
  applied."
- "Administration is implemented but cannot be demonstrated with a real login
  until Supabase Auth profiles are provisioned."
- "No institution has endorsed or supplied restricted data."
- "Model outputs are experimental, not forecasts."
