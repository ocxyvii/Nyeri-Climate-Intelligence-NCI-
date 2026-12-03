# Stage 06 report — climate risk, early warning and predictive intelligence

Date: 2026-11-29. Engine version 0.6.0. All results below were produced on the
project-local PostgreSQL 16 + PostGIS 3.5 cluster at `127.0.0.1:55435`, from the
validated Stage 04 products. The hosted Supabase project still has no schema.

---

## A. Previous-stage verification

Inspected directly rather than assumed:

| Stage | Verified | Result |
| --- | --- | --- |
| 01 | Schema, migrations, RLS, identity | 12 migrations; 55 base tables in `public` after Stage 06 |
| 02 | Acquired objects and manifests | 7 datasets, 27 files, SHA-256 per file |
| 03 | Boundaries, PostGIS, spatial functions | 1 county, 6 constituencies, 30 wards, validated; 98.89% ward coverage |
| 04 | Products and quality control | 6 POWER daily products + 1 DEM ward product; 19,950 processed period products |
| 05 | Indicators and baselines | 6 analysis payloads × 4,676 indicators = 28,056 current-run `indicator_results`; SPI-3/6/12 present |

Environment: numpy, pandas, rasterio, shapely, psycopg available; **scipy and
scikit-learn are not installed**. Models were therefore implemented in explicit
numpy rather than adding a dependency.

### Missing prerequisites (all confirmed, none invented)

| Missing input | Consequence |
| --- | --- |
| Population / settlements / roads / facilities / cropland | No exposure quantification |
| Socioeconomic indicators at ward level | No vulnerability score, no composite risk class |
| Gauges, CHIRPS, IMERG | No validation of the reanalysis series |
| ERA5-Land, PET | No soil moisture, no SPEI |
| NDVI / EVI pixels | No vegetation-condition indicator |
| Crop calendar, crop area | No crop-specific assessment |
| Streamflow, flood inventory, hydraulics | No flood assessment |
| CMIP6 / CORDEX | No projections |
| KMD feed | No official forecast or warning integration |

### Defect found in Stage 04 metadata

The product `location` block has latitude and longitude swapped
(`latitude: 37.13, longitude: -0.221` for Kieni). Stage 04 outputs were **not**
rewritten: the Stage 05 digests depend on them, and silently rewriting history
would invalidate stored provenance. Stage 06 validates and corrects coordinates
at use in `nci_risk/location.py`, rejects out-of-Kenya values, and reports the
defect. It should be fixed at source in a future re-processing run, with the
affected digests re-issued.

---

## B. Risk assessment

### Hazards

14 registered: **2 monitoring, 6 experimental, 2 planned, 4 unavailable, 0
operational**. Full definitions, thresholds and validation requirements are in
`docs/HAZARD_REGISTRY.md`.

Computed and persisted: 42 hazard assessments (7 per point × 6 points) for
2025-12 conditions, covering extreme daily rainfall, heavy five-day rainfall,
SPI-3 deficit, SPI-12 deficit, extreme heat, cold extreme and agricultural dry
spell. Nine thousand and fifty-nine extreme events were detected across the six
points over 1991–2025.

### Exposure

Nine datasets registered (population, settlements, roads, public facilities,
agricultural land, crop area, water infrastructure, administrative reference),
with provider, product, reference year, resolution, licence and acquisition
status. **One acquired** — the administrative boundary — which carries no
exposure attribute.

Exposure is therefore **not quantified**: no population count, no hectares, no
asset count. The aggregation contract is implemented and unit-tested with
synthetic fixtures that are never persisted.

### Vulnerability

Eight indicators registered; **none acquired**. The composite function requires
four required indicators, checks per-indicator coverage, reports missing inputs,
and returns `available: false` and `composite_score: null` until an approved
weighting exists.

### Method

IPCC AR6 hazard–exposure–vulnerability framing; categorical matrix; **no
weights**; fixed published thresholds; missing data yields `hazard_only` with
`risk_level = null`, never zero. Versioned in `risk_methodologies` and served at
`/risk/methodology`.

### Geographic coverage and independence

Six requested Nyeri points resolve to **two distinct daily rainfall series**
(Kieni; and Mathira = Mukurweni = Nyeri Town = Othaya = Tetu). The API and page
state this, so six rows are not presented as six independent locations.

### Limitations

* Hazard input is a coarse reanalysis grid cell (nominally 0.5° × 0.625°), not a
  ward observation.
* No risk class, risk map or population exposure figure exists.
* SPI is experimental and unvalidated against gauges.
* No spatial zonal statistics were performed because no compatible hazard raster
  and exposure layer pair exists.

---

## C. Predictive modelling

Three one-month candidates, all `evaluating`, none approved or deployed.

Training data: 420 complete months per point, 1991-01 to 2025-12, from the
validated NASA POWER product. Validation: chronological walk-forward, first 120
months as the initial training window, 12-month test blocks, no shuffling, lags
only from earlier months. Baselines: calendar-month climatology and persistence.
Skill interval: paired bootstrap, 1,000 draws, fixed seed.

### Measured out-of-sample performance (Kieni, n = 295–297 months)

| Model | Metric | Candidate | Climatology |
| --- | --- | --- | --- |
| Rainfall ridge | MAE | 52.56 mm | 43.39 mm |
| | RMSE | 77.16 mm | 66.56 mm |
| | correlation | 0.326 | 0.593 |
| Temperature ridge | MAE | 0.457 °C | 0.494 °C |
| | RMSE | 0.570 °C | 0.621 °C |
| | correlation | 0.783 | 0.765 |

| Drought logistic | Value | Baseline |
| --- | --- | --- |
| PR-AUC | 0.526 | 0.106 base rate |
| ROC-AUC | 0.888 | — |
| Brier | 0.0796 | 0.1108 |
| Precision / recall / F1 | 0.650 / 0.351 / 0.456 | — |

**Interpretation.** Rainfall does **not** beat climatology (MAE skill −0.21) and
is not usable. Temperature improves MAE by **7.5%**, a modest result on one grid
cell. The drought classifier is better than chance but misses about two-thirds of
moderate-dry months at a 0.5 threshold, on few events. No model is reliable enough
for operational use, and none is presented as a forecast.

Stored predictions for 2026-01 (experimental, undeployed): rainfall 102.09 mm
(80% interval 34.5–188.85) against a 59.25 mm climatology; mean temperature
18.25 °C (17.51–18.95) against 17.50 °C; drought probability 0.647 against a 0.13
base rate. These are stored backtest-model outputs, not forecasts.

Uncertainty: empirical 80% intervals from in-sample residuals for continuous
targets; no calibrated probability for the classifier; no ensemble spread.

---

## D. Early warning

Implemented: threshold evaluation, persistence, deduplication by `alert_key`,
escalation/de-escalation by revision, review and approval workflow, publication,
expiry, cancellation, append-only audit, and an alert-verification record.

Rules: SPI-3 ≤ −1.00 → watch; ≤ −1.50 or ≥ 3 months persistence → warning;
SPI-12 ≤ −2.00 → warning. `information` and `advisory` exist; `emergency` is
blocked by code and by the `alerts_emergency_reserved` constraint (official
evidence only). Rainfall extremes are capped at advisory.

Approval: `X-NCI-Operator-Key` checked against `NCI_RISK_REVIEWER_KEY` (review) and
`NCI_RISK_APPROVER_KEY` (publish, expire, cancel). Creator cannot approve.
Unconfigured keys → refusal, not an open write. Audit rows are immutable; the FK
is `ON DELETE RESTRICT` so history outlives an alert.

**Alert gate: closed.** Latest observation 2025-12-31, 333 days before the
2026-11-29 run, against a 35-day limit. Zero alert candidates were created. The
page and API state that no current warning can be issued from stale data. No
alert has ever been issued, so there is no false-alarm rate or lead-time
statistic — and none is fabricated.

Notification delivery is **not** implemented. No KMD warning feed exists, so the
official-warning panel states that none is integrated.

---

## E. Real-data demonstrations

| Output | Value |
| --- | --- |
| Hazard assessments | 42 rows, 6 points, 2025-12 |
| Extreme events | 9,059 across 6 points, 1991–2025 |
| Drought records | SPI-3/6/12 per point-month, persistence and change |
| Agricultural records | 12 seasonal rows (MAM/OND 2025) |
| Model versions / evaluations | 3 versions, 14 metric rows |
| Predictions | 18 rows (3 targets × 6 points) |
| Forecast cycles | 1 GFS cycle, 4 fields, f000 |

Selected measured values:

* **Kieni SPI-3 −0.198 (near normal)**, SPI-6 +2.071 (extremely wet), SPI-12
  +1.469 (moderately wet); persistence 0 months; 3-month change −4.527.
* **Kieni MAM 2025 rainfall 523.2 mm**, +28.3% vs the 1991–2020 mean, 86.7th
  percentile, longest dry spell 0 days.
* **Kieni OND 2025 rainfall 301.49 mm**, −11.8%, 50th percentile, longest dry
  spell 8 days.
* **GFS 2026-11-27 00Z f000**, 0.25°, 3 × 4 grid, bounds
  [36.375, −0.625, 37.375, 0.125]: 2 m temperature 8.77 °C, RH 93.9%, surface
  pressure 72,864 Pa, `is_forecast = false` (analysis, not a forecast),
  `sha256 2716122a…`.

Every value is traceable to a `risk_runs` row, an input digest and a source
product.

---

## F. Test results

```
NCI_TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55435/nci \
  .venv/bin/python -m pytest -q
416 passed, 257 warnings in 112.83s
```

77 of these are Stage 06 tests across framework, drought/extremes, alerts,
models, forecast/location, API, schema and store integration. They cover:
threshold triggering, persistence breaking on gaps, dedup and escalation,
separation of duties, unconfigured-key refusal, emergency rejection, audit
immutability, chronological split integrity, leakage constraint, reproducibility,
hazard-only behaviour under missing exposure/vulnerability, and API authentication
and labelling.

Two earlier failures were genuine regressions from the version bump and new
capabilities (`test_health` expected the exact Stage 05 capability list;
`test_process_api` expected 0.5.0). Both tests were updated to the implemented
Stage 06 reality, not loosened, and the full suite was rerun.

**Scientific validation performed: none against independent observations.** The
backtests are software-honest but use one reanalysis series. A model that fits a
synthetic or single-source history has not demonstrated real-world skill.

---

## G. Security and governance

* Public reads: registries, methodology, stored assessments, drought, extremes,
  agriculture, forecast metadata, models, predictions, reviewed alerts.
* Writes: one route, operator-key gated, with role separation and append-only
  audit. Keys live in the service environment only; no browser proxy exists.
* RLS enabled on every Stage 06 table; public select limited to reviewed alerts,
  the public feed and freshness views; no insert/update/delete policy for `anon`
  or `authenticated`.
* Model approval requires `approved_by`/`approved_at` via a database constraint;
  deployment is a separate status. Nothing auto-deploys.
* Constraints: `model_predictions_no_lookahead` (`features_asof < valid_at`),
  `alerts_emergency_reserved`, `alerts_publication_complete`.
* No credentials, model binaries or privileged processing endpoints are exposed.

Governance documents: `MODEL_GOVERNANCE.md`, `EARLY_WARNING_GOVERNANCE.md`.
Unresolved: no institutional threshold approval, no named approver, no mapped
national alert protocol, no notification channel.

---

## H. Next steps

**Data (highest value first)**

1. Gauge daily rainfall for Nyeri, to validate the reanalysis and SPI.
2. ERA5-Land via a CDS token: soil moisture and PET → SPEI and soil-moisture
   deficit hazards.
3. Ward population and settlement layers with reference year → exposure.
4. Four socioeconomic indicators at ward level + approved weighting →
   vulnerability and, only then, a documented risk class.
5. Sentinel-2 processing to NDVI composites → vegetation condition.
6. Crop calendar and crop area from KALRO/county → crop-specific analysis.
7. Flood inventory and streamflow → calibration, then a screening layer.
8. CMIP6/CORDEX ensemble → projections.

**Scientific**

* Independent validation of SPI and of the temperature model on held-out years.
* Reliability diagram and cost–loss analysis for the drought classifier.
* Spatial holdout once a compatible gridded hazard product exists.
* Fix the Stage 04 coordinate defect at source and re-issue digests.

**Institutional**

* County and KMD review of alert thresholds and severity mapping.
* Named alert reviewers and approvers; notification channel.
* Agreement on public wording for hazard-only assessments.
* Hosted schema: set `NCI_DATABASE_URL`, apply all 12 migrations, load boundaries
  and Stage 06 results.

**Stage 07 priority**

Operational data currency first: a scheduled acquisition and validation path that
keeps the latest observation within the 35-day gate, with monitoring and failure
alerts. Without current data, no early-warning capability can be exercised,
however good the method.
