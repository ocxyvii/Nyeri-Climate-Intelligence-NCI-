# Implementation roadmap

Each stage is independently executable, ends in a verifiable state, and does not
depend on work from a later stage. A stage is complete only when its acceptance
criteria are met **and its tests have actually run**.

External dependencies are marked ⛔ when they can block a stage.

> **Delivery status, 27 November 2026.** The foundation stage is complete and
> the programme's data-acquisition stage has run: seven datasets were acquired,
> checksummed and validated against a scratch PostgreSQL registry, with four
> failures/blocks recorded honestly. See `docs/DATA_ACQUISITION_REPORT.md`. The
> stage list below is the engineering sequence and is unchanged; the stages that
> still say "no dataset exists" refer to the product layer, not to acquisition.

---

## Stage 02 — Supabase provisioning, authentication and CI

**Objective:** turn the written schema and identity model into a working,
authenticated application foundation.

**Dependencies:** Supabase account and project credentials (⛔); a PostGIS-enabled
database (local Docker or the hosted project).

**Outputs**
- Supabase project (preview + production), PostGIS enabled, migrations applied
  unmodified and verified.
- `profiles` bootstrap trigger on `auth.users`, profile creation on first sign-in.
- Sign-up, email verification, sign-in, sign-out, session refresh middleware.
- `/account` page, protected institutional route stub with server-side role check.
- Role management screen for `system_admin` (list, change role, deactivate).
- Audit writes for role and account changes.
- CI: install, typecheck, build, Python tests, dependency audit, migration apply
  against a PostGIS service container.
- RLS test suite (pgTAP or a Node test runner) covering the Stage 01 policies.

**Acceptance**
- `supabase db reset` applies all migrations with PostGIS active; 23 tables exist
  with the expected geometry types and GiST indexes.
- A new user gets exactly one profile with role `member`.
- An `institutional_analyst` can read approved catalogue data and cannot publish.
- A `member` receives 403/404 on `/admin`, and a direct PostgREST query returns no
  rows outside their policy.
- Session survives a page reload; sign-out invalidates it.
- CI is green on a clean clone.

**Testing:** authentication end-to-end, RLS matrix per role, migration
idempotence on reset, audit entry presence.

**Risks:** storage policy creation permissions; email deliverability for
verification; Supabase region latency from Kenya.

---

## Stage 03 — Authoritative geography and map layers

**Objective:** replace the empty map with validated, traceable administrative
geometry.

**Dependencies:** Stage 02; an authoritative boundary dataset with a usable
licence (⛔).

**Outputs**
- Boundary dataset registered, checksummed, validated and approved.
- `counties` row for Nyeri (code 019) and `admin_areas` for sub-counties/wards,
  each referencing the boundary version.
- Validation report: geometry validity, hierarchy reconciliation, area checks in
  a metric CRS.
- Published map layers: county outline, sub-counties, wards, with legend and
  attribution; boundary version visible.
- Simplification derivative for display, versioned separately.

**Acceptance**
- Every ward has one parent sub-county; counts reconcile with the source.
- No invalid geometry remains; any repair is documented in provenance.
- Areas computed in a metric CRS are within tolerance of the source's published
  areas.
- Map shows only the approved layers; a withdrawn version disappears.
- A test asserts that no geometry is inserted without
  `boundary_dataset_version_id`.

**Testing:** spatial validity, hierarchy, API response size, map layer render,
licence attribution presence.

**Risks:** licence ambiguity, boundary version discontinuity, contested ward
names. Escalate rather than invent.

> **Delivered 2026-11-27 (Stage 03), with two deviations from the plan above.**
>
> - The selected source has **no sub-county geometry**. ADM2 is the six
>   constituencies, so `administrative_level` gained `constituency`; sub-counties
>   are reported as a gap rather than synthesised or relabelled. Ward codes are
>   likewise absent, so `admin_areas.code` is `NULL` for wards.
> - The 37 features are **validated but not yet in PostGIS**: no
>   `NCI_DATABASE_URL` was supplied and the hosted project has no schema. The
>   migration (`20261127000700_geospatial_foundation.sql`), spatial functions,
>   API, map component and 68 tests exist; the loader has not run.
>
> Measured: `valid_with_warnings`; 0 invalid geometries, 0 overlaps, 0
> duplicates, 0 repairs; 98.89% county coverage by wards (37.16 km² uncovered);
> 7 of 30 ward→constituency assignments below 95% area agreement. See
> `docs/STAGE_03_REPORT.md`.

---

## Stage 04 — Data platform core and ingestion worker

**Objective:** make dataset registration, storage and job execution real.

**Dependencies:** Stage 02; Stage 03 for spatial validation targets.

**Outputs**
- Storage-backed upload with format sniffing, size limits, checksum, quarantine.
- Ingestion worker with PostgreSQL queue (`SKIP LOCKED`), retries, terminal
  failure states, structured logs.
- Dataset registration and version detail screens (administrator).
- Validation runner writing `validation_summary`.
- Scheduler for recurring acquisitions (dry-run first).
- Signed-URL download path with authorisation check.

**Acceptance**
- A CSV and a GeoTIFF can be uploaded, stored privately, validated and approved.
- A deliberately corrupt file fails validation with a specific reason and cannot
  be approved.
- A worker crash mid-job leaves a resumable or retryable state, not a stuck
  `running` row.
- No file content is stored in PostgreSQL.
- Audit entries exist for upload, validation and approval.

**Testing:** job retry after induced failure, duplicate detection, checksum
mismatch, oversized upload rejection, archive path-traversal attempt.

**Risks:** large-file memory use (stream, never buffer whole files), GDAL
availability in the worker image.

---

## Stage 05 — Rainfall, temperature and historical baseline

**Objective:** deliver the first genuine public climate products.

**Dependencies:** Stage 04; provider accounts (CDS ⛔, CHIRPS open).

**Outputs**
- Acquisition and processing pipelines for ERA5-Land and CHIRPS.
- De-accumulation and unit conversion documented and tested.
- Zonal aggregates per sub-county/ward into `climate_aggregates`.
- Public pages: current rainfall anomaly, dekadal/monthly rainfall, temperature
  trend, with product type, version, period and attribution.
- Method notes page explaining baselines and limitations.

**Acceptance**
- Totals reconcile with an independent reference implementation on a sample
  period within a documented tolerance.
- Missing data is displayed as missing, never as zero.
- Every figure links to its dataset version and method.
- Reanalysis and satellite products are labelled distinctly wherever shown.

**Testing:** unit conversion tests, de-accumulation tests, aggregate
reconciliation, missing-data rendering, attribution presence.

**Risks:** ERA5-Land unit traps (metres of water), CHIRPS latency, elevation
bias in county means.

---

## Stage 06 — Satellite Earth observation indicators

**Objective:** add vegetation and land-surface condition with honest gaps.

**Dependencies:** Stage 04; Copernicus/NASA accounts; cloud masking method.

**Outputs**
- Sentinel-2 L2A (and/or MODIS) acquisition for the county footprint.
- NDVI/NDMI computation with cloud and shadow masking, per-area statistics.
- Observation date and masked-pixel fraction published with each value.
- Layer and chart views comparing current condition with a stated baseline.

**Acceptance**
- Cloud-masked fraction is reported and never hidden by averaging.
- A pixel-level spot check matches an independent calculation.
- No value is displayed without its observation date.

**Testing:** masking correctness on a known cloudy scene, reprojection accuracy,
aggregate reconciliation.

**Risks:** data volume, tile strategy, seasonal cloud cover in the long-rains
period.

---

## Stage 07 — Hazard intelligence

**Objective:** produce defensible drought and flood exposure indicators.

**Dependencies:** Stages 03, 05, 06; agreed indicator definitions.

**Outputs**
- Documented drought indicator (for example SPI/SPEI with named parameters) and
  flood exposure method (DEM + SAR + boundaries).
- `risk_assessments` drafts with method, evidence, validity window.
- Publication workflow requiring `risk.publish`, with withdrawal support.
- Public hazard pages that explicitly are not official warnings.

**Acceptance**
- Indicator parameters and thresholds are published and versioned.
- A reviewer can trace every assessment to its method, data versions and area.
- No assessment uses official warning language or KMD branding.
- Withdrawal removes public visibility but preserves audit history.

**Testing:** indicator calculation against a reference implementation, expiry
handling, withdrawal behaviour, permission enforcement.

**Risks:** threshold choices becoming de facto policy; flood mapping accuracy
without local calibration.

---

## Stage 08 — Agricultural climate intelligence

**Objective:** translate monitored conditions into reviewed agricultural context.

**Dependencies:** Stages 05–07; agronomic review capacity (⛔).

**Outputs**
- Crop/season calendar per agro-ecological zone from a documented source.
- Advisory content linked to observed conditions, with review attribution.
- Public and institutional views with clear separation of observation and advice.

**Acceptance**
- Every advisory states its trigger condition and its reviewer.
- Advice is never generated by a model without review.
- No yield predictions without validated models.

**Testing:** content review checklist, condition-to-advisory mapping tests.

**Risks:** over-generalised advice across elevations; liability of agricultural
recommendations.

---

## Stage 09 — Forecasting and model lifecycle

**Objective:** introduce forecasting with evaluation, or not at all.

**Dependencies:** Stages 05–07; ingestion of an NWP product; evaluation harness.

**Outputs**
- NWP product ingestion (for example GFS or an equivalent documented source),
  stored as `forecast_products`/`forecast_runs`.
- Experimental NCI model with temporal and spatial validation, baseline
  comparison and stored metrics.
- Model registry screens, evaluation view, approval and rollback.
- Forecast display with model version, generation time, validity, horizon,
  coverage, limitations.

**Acceptance**
- No model is `approved` without stored evaluation rows and an approver.
- Forecast pages never present output as official KMD guidance.
- Rollback to a previous version is exercised and audited.
- A degraded monitored model triggers a review flag rather than silent
  continuation.

**Testing:** leakage checks (no future data in training), baseline comparison,
rollback, withdrawn forecast visibility.

**Risks:** forecast skill misrepresentation; NWP licensing; compute cost.

---

## Stage 10 — Data Intelligence Centre

**Objective:** let authorised administrators bring their own datasets safely.

**Dependencies:** Stage 04.

**Outputs**
- Upload UI for CSV, Excel, JSON, GeoJSON, Shapefile ZIP, GeoTIFF, NetCDF, GRIB,
  Zarr, Parquet.
- Structure inspection, variable/unit detection, coverage verification, duplicate
  and missing-value reporting.
- Variable mapping to the NCI data model, review, approve/reject.
- Version management, original-file preservation, job monitoring.
- Explicit rule: new data does not retrain production models automatically.

**Acceptance**
- Each supported format has an end-to-end fixture test.
- A rejected dataset cannot be used in analysis or training.
- Approved versions remain immutable; corrections create new versions.
- Job failure modes are visible with actionable reasons.

**Testing:** fixture per format, malicious archive, unit mismatch, CRS mismatch,
duplicate timestamps.

**Risks:** format diversity, extremely large files, unclear ownership of
owner-supplied data.

---

## Stage 11 — Institutional workspace, reports and notifications

**Objective:** complete the institutional experience.

**Dependencies:** Stages 05–10.

**Outputs**
- Institution dashboard with area selection, comparison periods and exports.
- CSV/PDF report generation with provenance footer and generation timestamp.
- Notifications for newly published products relevant to assigned areas.
- Saved views and watchlists.
- Audit review screen for administrators.

**Acceptance**
- Exports contain the dataset version, period and attribution.
- A user only receives notifications for areas they are entitled to see.
- Audit review is read-only and paginated.

**Testing:** export content assertions, notification entitlement matrix, CSV
formula-injection escaping.

**Risks:** report performance over long series; entitlement drift.

---

## Stage 12 — Hardening and launch readiness

**Objective:** prove the platform is safe and operable before public launch.

**Dependencies:** all previous stages.

**Outputs**
- CSP and security headers finalised and tested with MapLibre.
- Rate limiting, WAF/bot policy, MFA enforcement for administrators.
- Backup restore drill, secret rotation rehearsal, incident runbook.
- Accessibility audit to WCAG 2.2 AA with fixes.
- Performance budgets and monitoring dashboards.
- Penetration test and remediation.
- Launch checklist signed off.

**Acceptance**
- Restore from backup into a clean project reproduces the catalogue.
- No high-severity finding remains open.
- Lighthouse/axe checks meet agreed thresholds on public pages.
- On-call runbook covers database, worker, provider and certificate failures.

**Testing:** restore drill, load test on public read paths, security scan,
accessibility audit, failover of a provider.

**Risks:** scope creep, unowned operational responsibility, unresolved external
data agreements.

---

## Cross-cutting definition of done

A stage is done when: code is reviewed, types and builds pass, relevant tests
exist and pass, RLS is exercised for new tables, documentation is updated in the
same change, no secret is introduced, and the stage's acceptance criteria are
demonstrated. Documentation that describes unimplemented behaviour must be
marked as specified, not done.
