# Dashboard data contracts

Every panel has one upstream field set and one defined empty state. No component
computes a climate value.

## Analytics service

| Endpoint | Parameters | Fields used |
| --- | --- | --- |
| `/analytics/sites` | — | `site`, `latest_period_end`, `last_successful_run`, `confidence`, `baseline` |
| `/analytics/summary` | `site` | `indicator_id`, `name`, `period_label`, `value`, `unit`, `quality_status`, `completeness_pct`, `detail`, `baseline_key` |
| `/analytics/series` | `indicator`, `site`, `limit` | indicator metadata; items with `period_label`, `period_start`, `period_end`, `value`, `unit`, `quality_status`, `completeness_pct`, `baseline_key`, `baseline_version`, `engine_version`, `run_id`, `computed_at` |
| `/analytics/spi` | `scale` (3/6/12), `site`, `limit` | `spi`, `category`, `accumulated_mm`, `baseline_key`, `note` |
| `/analytics/trends` | `site` | `indicator_id`, `value`, `unit`, `detail.conclusion`, `detail.mann_kendall_p`, `detail.n`, `detail.confidence_interval` |
| `/analytics/indicators` | — | registry definitions, `status`, `limitations`, `reference`, summary counts |
| `/analytics/completeness` | — | `indicator_id`, `status`, `result_count`, `sites`, `last_period_end`, `mean_completeness_pct` |
| `/analytics/freshness` | — | `site`, `runs`, `failed_runs`, `last_successful_run`, `latest_period_end` |

## Risk service

| Endpoint | Parameters | Fields used |
| --- | --- | --- |
| `/risk/drought` | `site` | SPI-3/6/12, `drought_class`, persistence, change, `agricultural_status`, `hydrological_status`, `review_required`, evidence classes and reasons |
| `/risk/agriculture` | `site` | season, year, totals, baseline mean, departure, percentile, comparison, dry spell, wet days, `crop_specific` |
| `/risk/coverage` | — | sites, counts, latest run summary (alert gate, distinct series) |
| `/risk/alerts` | `site` optional | reviewed alert fields, total, note |
| `/risk/models` | — | definitions, status, governance rules |
| `/risk/models/{key}` | key | versions, evaluations with metric/value/baseline/n/scope |
| `/risk/predictions` | `site` | target, value, bounds, baseline, cutoff, evidence class, model key/version/status |
| `/risk/forecasts` | — | sources, cycles, capability, classification |
| `/risk/projections` | — | registered sources and limitations |

Only read paths are proxied to the browser, with a fixed path and parameter
allowlist. Model detail, audit and transitions are server-only or
operator-gated.

## Metadata requirements

Wherever a value is shown, the panel also shows, at minimum:

1. Variable name and unit.
2. Period label.
3. Monitoring point and spatial resolution.
4. Source dataset and indicator status.
5. Baseline where an anomaly is involved.
6. Completeness where a period could be partial.
7. Missing-data behaviour.

Charts add the range and missing-period count. Tables use `—` or "missing", never
zero, for a null.

## Empty-state matrix

| Condition | UI |
| --- | --- |
| Service unreachable | Unavailable panel naming the service; no values |
| No sites | Unavailable panel, site picker disabled |
| No series | Unavailable panel; no chart frame |
| Null value in a series | Gap in line; "missing" row in table; counted below chart |
| No drought record | "No drought record stored" with the calculation that produces it |
| No reviewed alert | Explicit empty state plus gate reason; "not evidence of safety" |
| Official feed absent | Badge "not integrated" and a statement that NCI does not substitute |
| No model evaluation | "No evaluation rows returned" |
| Geography failure | Map error with retry and upstream code |
| Export source failure | HTTP 503 JSON; no empty file |
| No contact configured | Placeholder address deliberately not shown |

## Units and time

* Canonical units are converted once in `lib/format.ts` (`degC` → °C,
  `m3 m-3` → m³/m³, `mm/year` → mm/yr).
* All displayed timestamps use Africa/Nairobi with an explicit zone label.
* Month labels remain the stored `YYYY-MM`; season labels are rendered
  `MAM 2025` from the stored `2025-MAM`.
* Source timestamps are not rewritten in the database; only display is localised.
