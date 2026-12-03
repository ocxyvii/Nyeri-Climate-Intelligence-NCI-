# Stage 05 report — Climate analytics, monitoring and indicator engine

Date: 28 November 2026. Engine version 0.5.0. Migrations 0010 and 0011 applied to
the project-local PostgreSQL 16.10 / PostGIS 3.5 cluster (port 55435).

---

## A. Previous-stage verification

**Inspected, not assumed:** the repository tree, all nine earlier migrations, the
Stage 04 product files and their manifests, the `climate_aggregates`,
`processing_runs`, `climate_variables` and `data_availability` objects in the live
cluster, the Stage 04 API and tests, `lib/platform-status.ts`, the FastAPI app and
the Next.js routes.

**Verified as present and usable:**

| Prerequisite | Evidence |
| --- | --- |
| Analysis-ready products | 6 NASA POWER products, 12 784 daily records per variable, 7 variables, 100 % completeness, `quality.status = "passed"` |
| Period products | 19 950 rows in `climate_aggregates`, 6 processing runs |
| Daily series with flags | `daily[variable] = [{date, value, flag, reasons}]`, flags `valid`/`suspect`/`missing` |
| Variable dictionary | 11 canonical variables with units and valid ranges |
| Validated geography | 36 admin areas, 37 map rows, county 3 335.59 km², 0 invalid, 0 overlaps |
| Local database | 44 relations after migration 0011, RLS enabled, PostGIS 3.5 |

**Missing, and therefore not used:**

| Missing prerequisite | Consequence |
| --- | --- |
| Rain-gauge observations | No validation of any reanalysis value against a measurement; no gauge-based indicator. |
| CHIRPS / GPM IMERG | No second rainfall source, no cross-check, no multi-source comparison. |
| ERA5-Land | No soil moisture, no second temperature source, no potential evapotranspiration. |
| Sentinel-2 pixels / MODIS NDVI | No vegetation index, no vegetation anomaly, no agricultural drought. |
| Nyeri crop calendar | No crop-season window, no crop-specific dry-spell indicator. |
| Streamflow / groundwater | No hydrological drought indicator. |
| Hosted Supabase schema | Hosted project still has no schema; all Stage 05 work is on the local cluster. `NCI_DATABASE_URL` in `.env.local` remains empty. |

One finding shaped the design: **the six requested sample points resolve to only
two distinct MERRA-2 grid-cell series** (rainfall, mean, minimum and maximum
temperature all identical within each group; Kieni alone in one cell, the other
five sharing the second). Any "spatial comparison of six locations" would
therefore have been an overstatement, so the engine measures and reports the
number of distinct series.

---

## B. Analytics architecture

Implemented as `services/climate-api/nci_analytics/` (12 modules, ~3 000 lines
including tests). The engine reads only Stage 04 products; it never re-processes
raw provider files.

| Layer | Implementation |
| --- | --- |
| Input | `engine.load_product` validates the Stage 04 payload; monthly/seasonal/annual series come from its aggregates, extremes from its flagged daily series |
| Processing | `baselines`, `anomaly`, `extremes`, `spi`, `trends`, `confidence`, `spatial`, orchestrated by `engine.analyse_product` |
| Output | Deterministic JSON per site in `data/derived/nci-analytics/` **and** rows in `indicator_results` keyed to an `analytics_runs` row |
| Read services | FastAPI `/analytics/*` (11 endpoints), Next.js `/api/analytics/[...path]` allowlisted proxy |
| Presentation | `app/analytics/page.tsx` — server-rendered from stored results only |

Database changes (extension, not duplication):

- `climate_indicators` — registry mirror with `indicator_status` enum.
- `climate_baselines` — named, versioned periods; referenced by every run.
- `analytics_runs` — site, engine version, baseline identity, input product SHA-256,
  config hash, parameters, summary, confidence, timings; unique on
  `(pipeline, config_hash)`.
- `indicator_results` — one row per run/indicator/period; nullable `value`,
  mandatory `quality_status`, `completeness_pct`, `detail` JSON.
- `indicator_coverage` view (redefined in 0011 to the current run per site) and
  `analytics_freshness` view.
- Indexes on `(site, indicator_id, period_start desc)`, `(indicator_id,
  period_start desc)`, `run_id`; unique `(run_id, indicator_id, period_label)`.
- RLS: public read for registry, baselines, runs and results; no write policy for
  `anon`/`authenticated`, so only the service role can write.

Measured: one product → 4 676 rows, 26 indicators, 2.4 s.

---

## C. Indicators implemented

33 registered: 22 `implemented_with_limitations`, 4 `experimental`, 2 `planned`,
5 `unavailable`. Full definitions in `docs/CLIMATE_INDICATOR_REGISTRY.md`.

All implemented indicators share: input = NASA POWER daily products 1991–2025;
spatial resolution = point extraction of a ~0.5° × 0.625° grid cell; temporal
resolution as listed; validation = unit tests with independently computable
expected values; limitation = reanalysis, not a measurement, not a ward value.

| Indicator | Definition | Temporal | Validation | Status |
| --- | --- | --- | --- | --- |
| `rainfall_monthly_total` | Sum of daily depths in a month | monthly | recomputed from daily series (1991 = 1 147.91 mm) | implemented_with_limitations |
| `rainfall_seasonal_total` | Sum over MAM / OND | seasonal | recomputed (MAM 1991 = 427.29 mm) | implemented_with_limitations |
| `rainfall_annual_total` | Sum over the year | annual | recomputed | implemented_with_limitations |
| `rainfall_wet_days` / `dry_days` | Count ≥ / < 1.0 mm | annual from daily | synthetic series with hand-counted days | implemented_with_limitations |
| `rainfall_max_1day` | Rx1day | annual from daily | synthetic series with known maximum | implemented_with_limitations |
| `rainfall_max_5day` | Rx5day over consecutive days | annual from daily | constructed 5-day run, gap case | implemented_with_limitations |
| `rainfall_consecutive_dry_days` / `wet_days` | CDD / CWD | annual from daily | run-length tests incl. missing day | implemented_with_limitations |
| `rainfall_sdii` | Annual total ÷ wet days | annual from daily | arithmetic check | implemented_with_limitations |
| `rainfall_very_wet_day_total` | R95p using baseline P95 | annual from daily | synthetic baseline + assessed year | implemented_with_limitations |
| `rainfall_anomaly` | Absolute + standardised departure | monthly, annual | hand-computed anomaly and z | implemented_with_limitations |
| `rainfall_percent_departure` | Percentage of baseline mean | monthly | suppression cases tested | implemented_with_limitations |
| `temperature_mean_monthly` / `min` / `max` | Mean of daily values in a month | monthly | arithmetic check | implemented_with_limitations |
| `temperature_anomaly` | Absolute + standardised departure | monthly | hand-computed | implemented_with_limitations |
| `temperature_warm_days` | Days above baseline monthly P90 of Tmax | annual from daily | synthetic percentile construction | implemented_with_limitations |
| `temperature_cold_nights` | Days below baseline monthly P10 of Tmin | annual from daily | synthetic | implemented_with_limitations |
| `temperature_heat_events` | Runs ≥ 3 days above monthly P90 | annual from daily | 2-day vs 3-day construction | experimental |
| `rainfall_trend` | Mann-Kendall + Sen + OLS | annual 1991–2025 | hand-calculated S, Var, z | implemented_with_limitations |
| `temperature_trend` | Same | annual 1991–2025 | same | implemented_with_limitations |
| `seasonal_rainfall_variability` | CV of MAM/OND totals in baseline | seasonal | arithmetic | implemented_with_limitations |
| `spi_3` / `spi_6` / `spi_12` | SPI, gamma MLE per calendar month | monthly | closed form, Poisson identity, numerical integration, independent inversion | experimental |
| `spei` | P − PET standardised | — | — | unavailable (no PET) |
| `hydrological_drought` | Streamflow/groundwater deficit | — | — | unavailable (no data) |
| `ndvi_anomaly` | NDVI departure | — | — | unavailable (no pixels) |
| `soil_moisture_anomaly` | Soil moisture departure | — | — | unavailable (no ERA5-Land) |
| `agricultural_drought` | Soil moisture + vegetation deficit | — | — | unavailable (no inputs, no calendar) |
| `dry_spell_duration` | Dry spell in a crop window | — | — | planned (no verified calendar) |
| `flood_indicator` | Flood exposure/event | — | — | planned (no observations or model) |

---

## D. Real data results

**Analysed:** 6 NASA POWER point products (Kieni, Mathira, Mukurweni, Nyeri Town,
Othaya, Tetu), 1991-01-01 → 2025-12-31, 100 % daily completeness.
**Stored:** 6 analytics runs; 28 056 indicator rows in the current run
(48 552 including the previous run retained after the registry changed).

Rainfall, 1991–2020 baseline, mm: Kieni mean 1 137.0 (annual values 1991–2025 mean
1 257.9, min 42.0, max 2 127.5 in 2024). Latest complete year 2025: Kieni 1 534.3,
the shared cell 1 526.6. Seasonal variability in the baseline, Kieni: MAM mean
407.9 mm (CV 0.417), OND mean 341.7 mm (CV 0.419).

Trends, 35 annual values (≥ 30 required):
- Rainfall, Kieni: Sen slope +12.688 mm/year, Mann-Kendall p = 0.050019, Sen 95 %
  CI includes zero → stored conclusion **"methods disagree; treat as
  inconclusive"**.
- Rainfall, shared cell: +11.510 mm/year, p = 0.04679, CI 0.13 to 23.08 →
  "increasing" (reported with the interval; more than half the CI is below
  12 mm/year and the whole record is 35 years).
- Mean temperature: Kieni +0.0134 °C/year (p = 0.125), shared cell +0.0124 °C/year
  (p = 0.118) → **no statistically significant trend** at 5 %.

SPI at 2025-12, Kieni: SPI-3 −0.198 ("near normal", 301.49 mm accumulated),
SPI-6 +2.071 ("extremely wet", 887.73 mm), SPI-12 +1.469 ("moderately wet",
1 534.27 mm). Shared cell: SPI-6 +1.70 ("very wet"). All `experimental`.

Extremes, Kieni 2024 (366/366 days): 256 wet days, 110 dry days, Rx1day 66.85 mm,
Rx5day 225.37 mm, CDD 8, CWD 31, SDII 8.31 mm/wet day, 3 warm days, 16 cold
nights, 0 heat events.

Confidence: `limited` for every site — source type "reanalysis, not a direct
measurement" plus "a coarse grid cell sampled at a point is not an area
measurement"; completeness 100 % and record 35 years incurred no penalty.

**Quality concerns.** Five of six points share one grid cell; no gauge exists to
check any value; 2024 (2 127.5 mm at a point whose 1991–2020 mean is ~1 137 mm) is
a large departure that has not been verified against an independent source.

---

## E. Testing

Executed in `services/climate-api` with `NCI_TEST_DATABASE_URL` pointing at the
local cluster:

- **339 tests passed, 0 failed** (full suite, including 127 new analytics tests).
- `bun run typecheck` clean.
- FastAPI `/analytics/*` endpoints return 200 against the local database;
  `503` with an explanatory body when no database is configured; `404` for
  unknown indicators; `422` for invalid parameters.
- Next.js `/api/analytics/indicators` and `/analytics` page return 200 and render
  stored values.

Scientific checks performed (details in `docs/DROUGHT_MONITORING_METHODOLOGY.md`
and `docs/STATISTICAL_TREND_METHODS.md`):

| Check | Result |
| --- | --- |
| Gamma CDF vs closed form (integer shape) | agreement to 1e-10 |
| Gamma CDF vs exact Poisson identity | agreement to 1e-12 |
| Gamma CDF vs numerical density integration | within 2e-6 |
| SPI vs independent numerical inversion | within 5e-4 |
| Mann-Kendall vs hand calculation (S = 45, Var = 125, z = 3.9355) | exact |
| Sen's slope vs hand-computed median of pairwise slopes | exact |
| OLS on a perfect line | slope, intercept, R² exact |
| Annual/monthly totals vs recomputation from the real daily series | exact to 0.011 mm |

**Not executed:** validation against gauge observations; comparison of SPI with an
operational SPI product; distribution-sensitivity analysis for SPI; zonal or
areal statistics over the Stage 03 hierarchy (no raster rainfall product exists);
any test against the hosted Supabase project. The trend suite has no
multiple-testing correction (documented limitation).

A note on scope: 337 of the pre-existing tests were re-run, and two Stage 04
assertions that hard-coded the capability list and version 0.4.0 were updated to
include the new analytics capabilities and version 0.5.0. No assertion was
weakened to make a failing behaviour pass.

---

## F. Data gaps

| Gap | Effect on Stage 05 |
| --- | --- |
| No ground observations | Every indicator is reanalysis-derived; nothing is validated against measurement. |
| No second rainfall source | Cross-checking and blending are impossible; a single-provider error would be invisible. |
| No ERA5-Land | No soil moisture, no PET, so no SPEI; one temperature source only. |
| No NDVI/EVI pixels | Vegetation indicators unavailable; agricultural drought unavailable. |
| No crop calendar | Crop-window dry spells remain planned; no planting-date advice is possible. |
| Coarse grid | Six points → two series; ward-level climate values cannot be produced without a validated zonal product. |
| No hydrological data | Hydrological drought unavailable; rainfall deficit is not a substitute. |
| Hosted schema absent | Nothing is publicly deployed; the analytics page reads the local service. |

---

## G. Operational instructions

```bash
# 1. Start the local database (project-local PostGIS cluster)
scripts/local-pgis-cluster.sh start
scripts/local-pgis-cluster.sh apply          # includes 0010 and 0011

# 2. Calculate and persist indicators
cd services/climate-api
export NCI_DATABASE_URL=postgresql://postgres@127.0.0.1:55435/nci
.venv/bin/python -m nci_analytics.cli run \
  --product ../../data/derived/nci-process/nasa-power/nasa-power-daily-*.json \
  --persist --compare

# 3. Inspect
.venv/bin/python -m nci_analytics.cli registry
.venv/bin/python -m nci_analytics.cli inspect --analysis ../../data/derived/nci-analytics/nasa-power-daily/Kieni.json
.venv/bin/python -m nci_analytics.cli freshness

# 4. Serve reads and the page
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8787
# in the repository root, with the dev server running:
#   /analytics            page (reacts to stored results)
#   /api/analytics/...    allowlisted proxy, base from NCI_CLIMATE_API_URL
```

Adding an indicator: define it in `registry.py`, implement the method in its
module, emit rows in `engine.analyse_product`, add a test with an independently
verifiable expected value, re-run with `--persist`. The registry changes
`config_hash`, so a new run is created and earlier results are preserved.

Updating a baseline: add a `Baseline` to `baselines.BASELINES` (key, period,
method, completeness, version, note), then re-run. Select it with `--baseline`.
Every stored result records the baseline key and version it used.

Monitoring freshness: `analytics_freshness` reports `last_successful_run`,
`failed_runs`, `running_runs` and `latest_period_end` per site. Calculation time
is not data freshness; both are exposed separately.

Recalculation policy: identical input + baseline + registry reuses the same run
(`config_hash`), so a scheduled re-run costs a hash comparison, not a duplicate
history. A changed product digest creates a new run.

---

## H. Recommendations for Stage 6

1. **Acquire a gauge record.** One verified daily series from a Nyeri station
   would convert "unvalidated reanalysis" into a measured comparison and is the
   single highest-value dataset for credibility.
2. **Acquire CHIRPS or IMERG.** Multi-source rainfall enables cross-validation,
   provider-error estimation and a defensible merged product — none of which is
   possible with one source.
3. **Build the raster rainfall product, then ward statistics.** Zonal aggregation
   over the validated Stage 03 hierarchy needs a gridded product with documented
   no-data handling; only then can ward-level indicators exist.
4. **Enable ERA5-Land and compute PET** (Penman-Monteith with documented inputs)
   to unlock SPEI and soil-moisture context. Do not substitute another variable.
5. **Sentinel-2 NDVI processing with masks and compositing**, per
   `docs/VEGETATION_MONITORING_METHODS.md`, before any vegetation claim.
6. **Apply the schema to the hosted database** and deploy the analytics reads, so
   the public page serves real results rather than relying on a local service.
7. **Add multiple-testing control and an area-level trend map** once spatial
   series exist.
8. **Establish a county monitoring agreement** for threshold interpretation: an
   indicator class is not a drought declaration, and deciding when a class becomes
   an official statement is a governance step, not a software one.
