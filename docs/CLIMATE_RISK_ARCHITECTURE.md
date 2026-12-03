# Climate risk architecture

Stage 06 adds a climate risk and early-warning layer to NCI. It consumes the
validated Stage 04 analysis-ready products and the Stage 05 indicator results; it
does not re-download data or recompute indicators.

The central design decision is that **hazard, exposure and vulnerability are
reported separately**. A risk classification exists only when all three are
available at a comparable resolution. In the current dataset one of them (exposure
and vulnerability) is absent, so NCI reports hazard screening and states that a
risk class cannot be produced. No weighted composite index is calculated.

## Components

| Component | Module | Runs in |
| --- | --- | --- |
| Hazard registry | `nci_risk/hazards.py` | API read / CLI |
| Exposure registry and aggregation | `nci_risk/exposure.py` | API read / CLI |
| Vulnerability registry and refusal logic | `nci_risk/vulnerability.py` | API read / CLI |
| Risk framework and combination | `nci_risk/risk.py` | API read / CLI |
| Extreme-event detection | `nci_risk/extremes.py` | CLI |
| Drought monitoring | `nci_risk/drought.py` | CLI |
| Agricultural seasonal monitoring | `nci_risk/agriculture.py` | CLI |
| Forecast source registry and GFS reader | `nci_risk/forecast.py` | CLI / API read |
| Projection source registry | `nci_risk/projections.py` | API read |
| Model registry | `nci_risk/models.py` | API read / CLI |
| Training and validation | `nci_risk/training.py` | CLI |
| Alert rules | `nci_risk/alerts.py` | CLI / API |
| Orchestration | `nci_risk/monitor.py` | CLI |
| Persistence | `nci_risk/store.py` | CLI / approval route |
| Coordinate validation | `nci_risk/location.py` | CLI / orchestration |

Like Stage 05, computation runs only on the command line. The API serves stored
rows and applies one reviewed alert transition; it never detects an event,
trains a model or computes a risk level.

## Data flow

```
Stage 04 product (validated daily + monthly aggregates)
        │
        ├── baseline thresholds (wet-day P95, five-day P95, monthly TX P90 / TN P10)
        ├── extreme-event detection  ──────────────► extreme_events
        ├── Stage 05 SPI-3/6/12      ──────────────► drought_monitoring
        ├── seasonal aggregation     ──────────────► agriculture_monitoring
        └── one-month model backtests ─────────────► model_versions,
                                                     model_evaluations,
                                                     model_predictions
                        │
                        ▼
             hazard_assessments (level + basis + evidence)
                        │
                        ▼
        alert gate (data age) ──► alerts (draft) ──► human review ──► published
```

Every output row references a `risk_runs` row. `config_hash` covers the engine
version, methodology version, input product digests, hazard registry and model
versions, so re-running unchanged inputs reuses the same run instead of creating
duplicate history.

## The risk method

`risk.methodology_record()` returns the documented method:

* **Framework:** IPCC AR6 WGII — risk as the interaction of hazard, exposure and
  vulnerability.
* **Hazard levels:** `none`, `minor`, `moderate`, `severe`, `extreme`, mapped from
  fixed published thresholds (McKee SPI bands; the site's own baseline
  percentiles). No cross-area min–max scaling.
* **Combination:** a categorical matrix. A hazard level and an exposure level
  select a potential-impact level; extreme vulnerability raises it one class.
* **Weighting:** none. A weight cannot be calibrated without exposure and
  vulnerability data, and an arbitrary weight would imply precision the inputs do
  not have.
* **Missing data:** if exposure or vulnerability is absent, the result is
  `status = hazard_only`, `risk_level = null`, and the reason names the missing
  component. Missing is never replaced by zero or by a regional average.
* **Resolution:** the source grid cell or point for hazards; the source dataset's
  own resolution for exposure and vulnerability. A coarse grid is never resampled
  to a ward and labelled a ward assessment.

## Database

Migration `20261127001200_climate_risk.sql` creates:

| Table | Purpose |
| --- | --- |
| `risk_runs` | Run provenance and idempotency |
| `climate_hazards` | Hazard registry with thresholds, validation and status |
| `exposure_datasets` | Exposure dataset registry and licence/status |
| `vulnerability_indicators` | Vulnerability indicator registry |
| `risk_methodologies` | Versioned methodology record |
| `hazard_assessments` | Per point, hazard and period: level, basis, evidence |
| `drought_monitoring` | SPI values, class, persistence, review flag |
| `agriculture_monitoring` | Seasonal rainfall and dry-spell summaries |
| `extreme_events` | Detected events with start/end, peak and threshold |
| `forecast_sources` / `forecast_cycles` | NWP sources and held cycles |
| `climate_projection_sources` | Projection source registry (no data held) |
| `model_predictions` | Stored predictions tied to a model version |
| `alerts` / `alert_audit` | Lifecycle and append-only audit |

`public_alert_feed` exposes only the latest reviewed revision of each alert.
`risk_freshness` reports when the risk layer was last calculated, which is not the
same fact as how recent the underlying climate data is.

Existing Stage 03 tables are reused where they fit: `admin_areas` for optional
area references, `model_versions` / `model_evaluations` for model governance.
The Stage 03 `risk_assessments` table requires an `admin_area_id`; Stage 06
hazard assessments are point-based, so they use `hazard_assessments` instead and
no fabricated ward assignment is made.

## Status vocabulary

`hazard_status` has four values and no `operational`:

* `monitoring` — computed from validated indicators, not validated against ground
  observations or institutionally approved.
* `experimental` — computed, method documented, not validated.
* `planned` — designed, inputs insufficient to compute.
* `unavailable` — a required dataset does not exist in the platform.

The API reports `operational: 0` explicitly. A registry entry is a definition,
not a capability.

## Access model

Public reads: hazard, exposure and vulnerability registries, methodology, stored
assessments, drought, extremes, agriculture, forecast metadata, model metadata,
predictions and **reviewed** alerts.

Alert transitions require an operator credential in the service environment:
`NCI_RISK_REVIEWER_KEY` may approve or reject; `NCI_RISK_APPROVER_KEY` may
publish, expire or cancel. If neither is set, writes return 503 rather than
falling back to an unauthenticated write. The public web app has no proxy route
for transitions, so a browser session cannot approve an alert.

RLS grants public `select` on reviewed alerts only. There is no insert, update or
delete policy for `anon` or `authenticated` on any Stage 06 table.

## What is not implemented

* No exposure or vulnerability dataset, therefore no risk classification, risk
  map or population exposure estimate.
* No flood observation, streamflow record or hydraulic model, therefore no flood
  map, depth or class.
* No crop calendar or crop distribution, therefore no crop-specific assessment.
* No soil moisture, vegetation index or SPEI.
* No live forecast feed or official KMD warning integration.
* No CMIP6 or CORDEX projection data.
* No institutional approval of any threshold, hazard status or model.

These are data and governance dependencies, not missing code paths. Each returns
a specific, referenced explanation rather than a placeholder value.
