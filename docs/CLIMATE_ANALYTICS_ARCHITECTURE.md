# Climate analytics architecture

Stage 05 adds the analytical intelligence layer to NCI. It reads the validated
Stage 04 products and produces indicators with documented methods, explicit
baselines, provenance and quality metadata.

## 1. Layer boundaries

```
acquired files                    Stage 02 ingestion + validation
        │
        ▼
analysis-ready products           Stage 04 (nci_process)  →  data/derived/nci-process/**
        │                                                  →  climate_aggregates
        ▼
analytics engine                  Stage 05 (nci_analytics) — command line only
        │
        ├──→ data/derived/nci-analytics/<dataset>/<site>.json   (full analysis payload)
        └──→ analytics_runs + indicator_results                 (PostgreSQL)
                     │
                     ▼
read services                     FastAPI /analytics/*  →  Next.js proxy → public page
```

Four rules hold the design together:

1. **The engine never reads raw provider files.** Every input is a Stage 04
   product whose units, flags and temporal harmonisation have already been
   validated. There is no second, divergent processing path.
2. **Analytics never runs in a request.** `nci-analytics run` executes on the
   command line. The API reads stored rows with bounded queries; nothing can
   trigger a gamma fit or a 35-year trend from HTTP.
3. **Results are versioned, not overwritten into ambiguity.** A run is keyed by
   `(pipeline, config_hash)` where the hash covers the input product digest, the
   baseline key and version, the engine version and the indicator registry. A new
   input creates a new run and leaves earlier results in place; reads target the
   most recent successful run per site.
4. **A value that cannot be defended is `NULL`, never zero, never "estimated".**
   The period appears with its quality status and the reason.

## 2. Modules

| Module | Responsibility |
| --- | --- |
| `nci_analytics.registry` | 33 indicator definitions: id, definition, formula, inputs, units, resolutions, baseline requirement, completeness requirement, reference, limitations, version, lifecycle status. |
| `nci_analytics.baselines` | Named, versioned reference periods; monthly and annual climatology; coverage checks against a normal period. |
| `nci_analytics.anomaly` | Absolute, percentage and standardised departures, with explicit suppression rules. |
| `nci_analytics.extremes` | Daily precipitation and temperature indices with documented thresholds and completeness gates. |
| `nci_analytics.spi` | Standardised Precipitation Index: per-calendar-month gamma MLE, mixed distribution for zero rainfall, standard normal quantile. |
| `nci_analytics.trends` | OLS, Mann-Kendall (tie- and continuity-corrected), Sen's slope with a rank-based interval, lag-1 autocorrelation. |
| `nci_analytics.confidence` | Rule-based confidence class with the reasons that produced it. No invented numeric score. |
| `nci_analytics.spatial` | Cross-site comparison plus an independence check that groups identical series. |
| `nci_analytics.engine` | Orchestrates the above over one product and emits long-format rows. |
| `nci_analytics.store` | Registry/baseline synchronisation, run register, idempotent result persistence. |
| `nci_analytics.cli` | `nci-analytics registry / run / compare / inspect / freshness`. |
| `nci_analytics.api` | `/analytics/*` read endpoints. |

## 3. Processing flow for one product

1. Load the Stage 04 payload; reject anything missing `site`, `daily`,
   `aggregates`, `location` or `quality`.
2. Split aggregates into monthly / seasonal / annual series per variable,
   treating any non-`complete` period as missing (`None`), never as a partial
   value.
3. Compute climatology for the declared baseline (monthly rainfall, monthly
   temperature, annual rainfall).
4. Compute anomalies per month and per year against those climatologies.
5. Compute trends on annual series (rainfall, mean/min/max temperature).
6. Compute daily extreme indices per year, only for years with at least 90 %
   daily coverage.
7. Compute SPI at 3, 6 and 12 months.
8. Compute seasonal rainfall variability (coefficient of variation) over the
   baseline period.
9. Classify confidence from source type, completeness, record length,
   spatial representation and baseline sufficiency.
10. Emit a deterministic payload: rows sorted by indicator and period, plus the
    full method blocks needed to audit any number.

Measured on the real Kieni product: 4 676 rows across 26 indicators in 2.4 s.

## 4. Database changes (migrations 0010 and 0011)

| Object | Purpose |
| --- | --- |
| `climate_indicators` | Registry mirror, `indicator_status` enum, so status is queryable and joinable. |
| `climate_baselines` | Named reference periods, unique on `(baseline_key, version)`; referenced by every run. |
| `analytics_runs` | Run register: site, engine version, baseline identity, input product digest, config hash, parameters, summary, confidence, timings. |
| `indicator_results` | One row per run, indicator, period. `value` nullable; `quality_status` and `completeness_pct` mandatory context; `detail` holds anomaly companions, SPI category, trend p-value and interval, suppression reasons. |
| `indicator_coverage` (view) | Per-indicator coverage over the current run per site, including indicators with zero results. |
| `analytics_freshness` (view) | Last successful run, failed and running counts, and the latest data period — kept separate facts. |

Indexes: `(site, indicator_id, period_start desc)`, `(indicator_id, period_start desc)`,
`run_id`, plus `unique (run_id, indicator_id, period_label)` for idempotency.

RLS: registry, baselines, runs and results are readable by `anon` and
`authenticated` (published analytical products carry no personal data). No
insert/update/delete policy exists for API roles: only the service role writes,
so a client cannot fabricate an indicator value.

## 5. Service boundaries

- **Write path**: `nci-analytics` with the service-role connection string
  (`NCI_DATABASE_URL`). Runs outside the web process.
- **Read path**: FastAPI `/analytics/*` with a read connection; bounded `limit`,
  validated patterns, newest-first ordering. Registry and baselines are served
  from code, so they answer even without a database.
- **Frontend**: `app/api/analytics/[...path]` proxies a fixed allowlist of read
  paths to `NCI_CLIMATE_API_URL` (default `http://127.0.0.1:8787`). The browser
  never holds a database credential. Charts render stored values only; when the
  service is unreachable the page renders an explicit unavailable state.

## 6. What is deliberately absent

- No raster analytics service: no vegetation or soil-moisture product exists to
  analyse.
- No forecasting, nowcasting or seasonal prediction path. Stage 05 is historical
  analysis only; nothing in the analytics layer claims to predict the future.
- No administrative-area aggregation of climate indicators. The Stage 03
  hierarchy is loaded and validated, but the climate input is six point
  extractions, so area summaries would be a zonal statistic that has not been
  computed or validated. See `STAGE_05_REPORT.md` section F.
