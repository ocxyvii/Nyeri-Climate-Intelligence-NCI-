# Climate analytics API

Base: `http://127.0.0.1:8787` in development. Prefix `/analytics`. All endpoints
are `GET`, read-only, and bounded. Nothing here computes an indicator: results are
produced by `nci-analytics run` and read back.

The Next.js app exposes the same reads under `/api/analytics/<path>` through a
fixed allowlist, so the browser never holds a database credential.

## Conventions

- Values are stored as floating point; a value that could not be computed is
  `null`, never `0`.
- Every result row carries `period_label`, `period_start`, `period_end`, `unit`,
  `quality_status`, `completeness_pct`, `detail`, `baseline_key` and
  `baseline_version`.
- Reads return the **most recent successful run per site**. Earlier runs are kept
  in the database for provenance but are not counted or served as current.
- `503` means the database is not configured; the registry and baseline endpoints
  still answer, because they are served from code.

## Endpoints

### `GET /analytics/indicators`

Query: `category` (rainfall, temperature, variability, drought, vegetation,
agricultural, environmental, risk), `status` (implemented,
implemented_with_limitations, experimental, planned, unavailable).

Returns `{items: [indicator definitions], total, summary: {total, by_status, categories}}`.
Each item includes definition, formula, inputs, datasets, unit, both resolutions,
baseline requirement, minimum completeness, reference, limitations, version and
status. Includes planned and unavailable indicators.

### `GET /analytics/indicators/{id}`

One definition, or `404`.

### `GET /analytics/baselines`

`{items: [{key, label, start_year, end_year, years, method, minimum_completeness_pct, version, note}], total}`.

### `GET /analytics/sites`

Sites with at least one successful run: `site`, `runs`, `last_successful_run`,
`latest_period_end`, `confidence`, `baseline`.

### `GET /analytics/series`

Query: `indicator` (required), `site`, `start`, `end` (`YYYY`, `YYYY-MM` or
`YYYY-MM-DD`), `limit` (1–2000, default 600).

Newest first. Response:

```json
{
  "indicator": {"id": "rainfall_annual_total", "unit": "mm", "status": "...", "...": "..."},
  "items": [{"site": "Kieni", "period_label": "2025", "period_start": "2025-01-01",
             "value": 1534.27, "unit": "mm", "quality_status": "complete",
             "completeness_pct": 100, "detail": {}, "baseline_key": "wmo-1991-2020",
             "run_id": "…", "computed_at": "…"}],
  "total": 35, "limit": 600, "order": "newest first"
}
```

Unknown indicator → `404` (checked before any database access). Malformed period
→ `422`.

### `GET /analytics/summary`

Query: `site`. Latest stored value of each indicator for the site, with name,
status, category, period, unit and baseline. Intended for a status card view.

### `GET /analytics/anomalies`

Query: `variable` (`rainfall` | `temperature`), `site`, `limit` (1–200). Most
recent anomalies with `detail.percent_departure`, `detail.standardised_anomaly`,
`detail.category`, `detail.baseline_mean` and `detail.reasons`.

### `GET /analytics/trends`

Query: `site`. Stored `rainfall_trend` and `temperature_trend` rows with
`detail.mann_kendall_p`, `detail.significant`, `detail.confidence_interval`,
`detail.conclusion`, `detail.n`. Non-significant and inconclusive results are
returned too; the response note restates that significance is not importance and
that no trend is attributed to a cause.

### `GET /analytics/spi`

Query: `scale` (1–24, default 3; only 3, 6 and 12 are registered), `site`,
`limit` (1–200).

Returns `scale`, `indicator`, `status` (always `experimental` here), items with
`spi`, `category`, `accumulated_mm`, and a note that SPI is precipitation-only,
experimental and not a drought declaration.

### `GET /analytics/completeness`

`indicator_coverage` view: per indicator, `result_count`, `sites`,
`first_period_start`, `last_period_end`, `last_computed_at`,
`mean_completeness_pct`, over the current run per site. Indicators with zero
results are included.

### `GET /analytics/freshness`

`analytics_freshness` view per site: `runs`, `last_successful_run`,
`first_run`, `failed_runs`, `running_runs`, `last_failure`, `latest_period_end`.
The note explains that calculation time and data period are different facts.

### `GET /analytics/runs/{run_id}`

Provenance: engine version, baseline, input product digest, config hash,
parameters, summary, confidence, plus result counts (`results`, `null_results`,
`indicators`). `404` for an unknown run.

## Errors

| Code | Meaning |
| --- | --- |
| 404 | Unknown indicator, unregistered SPI scale, or unknown run |
| 422 | Invalid query parameter (status, period format, limit, scale) |
| 503 | No database configured, or the analytics service is unreachable |

## The CLI behind the API

```bash
nci-analytics registry [--json] [--status S]
nci-analytics run --product <path> [...] [--baseline KEY] [--scales 3,6,12] [--persist] [--compare]
nci-analytics compare --product <path> [...] [--indicator ID]
nci-analytics inspect --analysis <path>
nci-analytics freshness
```

`run` writes `data/derived/nci-analytics/<dataset>/<site>.json` per product and,
with `--persist`, synchronises the registry and baselines and writes one run plus
its indicator rows. Re-running identical inputs updates the same run instead of
duplicating it; a changed product, baseline or registry creates a new run and
retains the old one.
