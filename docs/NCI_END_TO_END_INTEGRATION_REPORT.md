# NCI End-to-End Integration Report

Date: 2026-11-29. Stage 9. Scope: end-to-end integration, scientific validation,
performance and pre-deployment readiness.

Every statement below rests on executed commands, live HTTP probes, SQL against the
project-local cluster, or the hosted Supabase project. Where something was not
executed it says so. No figure in this report is estimated.

## 1. State before Stage 9

| Area | State found |
| --- | --- |
| Next.js application | 18 public pages, 15 API route handlers, builds and typechecks |
| Python services | 7 packages; 435 tests passing |
| Local database | PostgreSQL 16.10 + PostGIS 3.5, 61 tables, 98 policies, real Nyeri data |
| Hosted Supabase | Schema applied (19 migrations); boundaries and climate products loaded later in Stage 9; no auth users |
| Auth | Clients and middleware present; no administrator account on either database |
| Object storage | Local `data/objects` (27 files, 121 MB); hosted buckets private and empty |
| Admin centre | Code complete; unreachable in practice because no `system_admin` exists |

## 2. Integration problems discovered

| # | Finding | Severity | Status |
| --- | --- | --- | --- |
| 1 | No profile bootstrap existed on `auth.users`, so every invited user signed in with no profile and the admin guard rejected them | High | **Fixed** in migrations 0018–0019 |
| 2 | Hosted database was empty: `map_admin_areas` returned 0 rows, so a deployment against it showed no boundaries even though the map layer is wired | High | **Fixed**: 36 validated areas loaded (1 county, 6 constituencies, 30 wards); `/api/geo/areas` returns real features |
| 3 | No `system_admin` exists on the hosted project; `/admin` cannot be exercised | High | Open (needs an email) |
| 4 | `next build` and `next dev` shared `.next`; building while the dev server ran corrupted it (`Cannot find module './887.js'`, 500 on every route until restart) | Medium | **Fixed**: `distDir` is `.next-dev` for dev and `.next` for build/start; a build now runs with dev serving normally |
| 5 | `dataset_assets` was empty although the acquired files exist on disk with SHA-256 manifests, so file-level provenance was not queryable | Medium | **Fixed**: 6 boundary assets registered on both databases (25,398,130 bytes; derived digests match `dataset_versions.provenance`) |
| 6 | `quality_reports` is empty although 6 processing runs succeeded; QC results are computed but not persisted as records | Medium | Open |
| 7 | `/api/geo/areas` falls back to the hosted view and returns `200` with `count: 0` when the climate service is down and the hosted store is empty; the map cannot distinguish "no data loaded" from "service down" beyond `boundaryVersion: null` | Low | Open |
| 8 | Analytics reads are cached 300 s, so after an upstream outage the proxy can serve a cached payload for up to five minutes | Low | Accepted (documented) |
| 9 | `scripts/verify-app.ts` assumes the Python service is already running; with it stopped the suite reports 28/30 with two connection failures that look like product defects | Low | Open (harness) |
| 10 | Six `governance_probe_*` model rows remain in the local database | Informational | Open (local only) |

## 3. Components successfully integrated

- **Browser → Next.js → FastAPI**: `/api/analytics/*` and `/api/risk/*` proxy only
  allowlisted read paths with fixed parameter allowlists; the browser never holds
  a database credential. Verified live: `200` with stored series, `503` with
  `analytics_service_unreachable` / `risk_service_unreachable` when the service
  is stopped.
- **Next.js → Supabase**: service-role health probe returns `200`
  (`status: ok`, `schema: applied`, `storage: private`) against the hosted project.
- **Python → PostgreSQL**: 435 tests, including integration tests that read and
  write `indicator_results`, `risk_runs`, `model_versions` and `auth.users`.
- **Ingestion → database**: 14 ingestion jobs `completed`, 1 dataset version,
  checksums recorded.
- **Processing → analytics → API**: 6 processing runs `succeeded`, 19,950
  `climate_aggregates`, 48,552 `indicator_results` across 33 registered indicators,
  served through the proxy with units, quality status and completeness.
- **Exports**: CSV via `/api/export/series` (metadata header block, verified 20
  lines including indicator, unit, baseline key, engine version, reference,
  limitations); GeoJSON via `/api/export/areas` (validated ward features).
- **Auth surface**: `/auth/callback`, `/auth/signout`, `/admin/login`; admin API
  returns `401` unauthenticated.

## 4. Components that remain disconnected or unexercised

| Component | Why |
| --- | --- |
| Admin centre end-to-end | No `system_admin` account; guard logic is unit-verified but the authorised screen was never rendered |
| Hosted Storage upload/download | No signed-in user; buckets verified private, not exercised |
| Live provider acquisition in this stage | Connectors exist and earlier acquisition is recorded (14 completed jobs), but no new download was performed during Stage 9 |
| Model inference endpoint | Models are `evaluating`; nothing is approved or deployed, and `/predictions` correctly labels the experiments |
| PDF report export | Not implemented; reports are printable HTML by design |
| GeoTIFF / NetCDF / Parquet export | Not offered; `/reports` states this explicitly rather than pretending |

## 5. Database and storage verification

Local: 61 tables, 166 indexes (9 GiST), 95 foreign keys, 0 invalid geometries,
19 migrations, 60 RLS-enabled tables, 98 policies.

Hosted data, loaded during Stage 9 from the same validated inputs: 36
administrative areas (1 county, 6 constituencies, 30 wards) with 0 invalid
geometries; 19,950 climate aggregates across 6 sites; 28,056 indicator results
across 26 indicators; 6 processing runs and 6 analytics runs, all succeeded.
`rainfall_annual_total` for Kieni 2025 is 1534.27 mm on both databases.

Hosted: same schema (19 migrations), 61 tables, 98 policies, PostGIS 3.3,
`nci-datasets` and `nci-reports` private (reports capped at 50 MiB, PDF only),
3 `storage.objects` policies. Anon `GET public.datasets` → `200 []`;
anon `GET public.nci_schema_migrations` → `401 42501`.

## 6. Data-provider integration status

The registry holds one provider, one dataset and one dataset version, with three
forecast sources and one forecast cycle registered. Files on disk cover
NASA POWER daily, Sentinel-1 GRD, Sentinel-2 L2A, SoilGrids v2 and Copernicus
DEM GLO-30 products. Credential-gated providers (KMD, Sentinel via Copernicus
OAuth) are not configured, so they are **blocked**, not working. See
`NCI_API_INTEGRATION_REPORT.md` §6.

## 7. Scientific validation results

Units, temporal completeness, anomaly guards and SPI methodology were reviewed
against the code, not the documentation. Results in
`NCI_SCIENTIFIC_VALIDATION_REPORT.md`. Summary: conversions are explicit and
refuse rate→depth without an interval; incomplete periods are labelled, never
filled; percentage departures and standardised anomalies are suppressed when
the baseline is too short or too close to zero; SPI needs 20 complete years per
calendar month and a converged gamma fit. SPI is **not** validated against an
operational product, and nothing here is a drought declaration.

## 8. Geospatial validation results

36 administrative areas (1 county row, 36 sub-units), 0 invalid geometries,
9 GiST indexes, point-in-polygon and bbox queries use the spatial index
(13.9 ms for a bounding-box intersect over 36 rows, index scan). See
`NCI_GEODATA_VALIDATION_REPORT.md`.

## 9. Predictive-model validation results

Three models (`nci_monthly_rainfall_ridge`, `nci_monthly_temperature_ridge`,
`nci_drought_flag_logistic`), all `evaluating`, none approved or deployed.
Walk-forward validation with 12-month test blocks, 120-month minimum training
window, climatology and persistence baselines. Recorded metrics include MAE,
RMSE, bias, correlation, ROC-AUC, PR-AUC, F1 and Brier. Details and the honest
reading of them are in `NCI_MODEL_VALIDATION_REPORT.md`.

## 10. API and frontend integration results

See `NCI_API_INTEGRATION_REPORT.md`. Public pages render stored values (for
example `/rainfall` carries 72 unit-bearing values in the live HTML), and with
the climate service stopped `/rainfall` renders "Monitoring point — Not
available / No rainfall series returned" rather than an empty chart. Every
proxy returns a structured `503` when its upstream is down; the one exception
was a corrupted dev build, not the handler.

## 11. Automated testing results

`pytest`: 435 passed. `bun run verify:app`: 30/30. `tsc --noEmit`: clean.
`next build`: clean. `bun audit`: 0 vulnerabilities in 137 packages. Full detail
in `NCI_TEST_RESULTS.md`.

## 12. Performance measurements

Clean production build, 5 runs per route, warm cache: pages 34–182 ms, API
16–125 ms. 20 requests at concurrency 10 to the indicator proxy: all `200`,
mean 222 ms. Spatial bbox query: 13.9 ms execution, index scan. Bundle: 103 kB
shared first-load JS. Dev-mode figures (0.4–2.0 s) are excluded because they
include on-demand compilation. See `NCI_PERFORMANCE_REPORT.md`.

## 13. Security findings

RLS enforced through PostgREST, admin APIs `401` without a session, service-role
key absent from the 149 client files scanned, private buckets confirmed, security
headers present, no vulnerable npm packages. Missing: MFA, rate limiting/WAF,
penetration test, and any hosted sign-in test (no account). See
`NCI_SECURITY_VERIFICATION_REPORT.md`.

## 14. Failure-recovery results

Seven controlled failure scenarios were exercised, including upstream outage and
session expiry. Failures produce structured errors, job records are idempotent on
their natural keys, and no false warnings can be produced because the alert gate
is closed and `alerts` is empty. See `NCI_FAILURE_RECOVERY_REPORT.md`.

## 15. Deployment readiness

Build, typecheck, migrations, health checks and secrets handling are ready.
Blocking items for a public deployment: hosted data load, first administrator,
Auth site/redirect URLs and SMTP, MFA, monitoring/alerting, backup/PITR
confirmation. Checklist: `NCI_PRE_DEPLOYMENT_CHECKLIST.md`.

## 16. Remaining external dependencies

- KMD and other credential-gated providers: agreements and credentials.
- Custom SMTP for transactional email (rate-limited default).
- Licence decisions for KMD/KAOP and commercial use; institutional data-sharing.
- Supabase plan confirmation for backup/PITR and storage quotas.

## 17. Known limitations

- "County" coverage is a point extraction at coarse reanalysis resolution; it is
  not a ward-level measurement. This is disclosed in the UI.
- No flood-inundation model; terrain susceptibility screening only.
- No crop-yield model; agricultural content is hazard and dry-spell based.
- No live weather feed; the record ends 2025-12-31 and the UI says so.
- 33 indicators exist, but not all are populated for every site.

## 18. Recommended remediation priorities

1. Create the first hosted `system_admin` (email + controlled profile promotion).
2. Load validated boundaries and products into the hosted project, or point local
   development back at the local cluster.
3. Persist `dataset_assets` and `quality_reports` so file and QC provenance is
   queryable.
4. Configure Auth URLs, SMTP and MFA; then run the hosted sign-in/callback/sign-out
   acceptance test that this stage could not execute.
5. Separate build and dev artifacts (or document "stop dev before build") to stop
   the `.next` collision from being mistaken for an application bug.
6. Add monitoring/alerting and confirm hosted backup/PITR.

## Release recommendation

**DEVELOPMENT READY.** Core functionality works end to end on the local stack and
the hosted database is provisioned and secured, but required validation and
operational work remains: hosted data, an administrator account, exercises of
auth and storage, monitoring and backup verification. This is not a production
candidate, and it is not staging-ready until at least items 1, 2 and 4 above are
complete.
