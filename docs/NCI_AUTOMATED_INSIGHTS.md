# NCI automated insights

Stage 11 · written 2026-12-01.

An NCI insight is a **stored, reproducible statement about an analytical result**.
It is not a narrative generated from a chart, and no language model is involved
anywhere in the pipeline.

## 1. Pipeline

```
indicator_results (stored, Stage 05)
data_observations (stored forecast, Stage 10)
        │
        ▼
nci_insights.engine.load_evidence()        ← reads only; no provider call
        │
        ▼
nci_insights.rules.evaluate_rules()        ← 5 deterministic rules, fixed thresholds
        │
        ▼
climate_insights + insight_runs            ← upsert, expire, ledger
        │
        ▼
GET /insights, /insights/summary, /insights/coverage   ← read-only API
        │
        ▼
/insights page + category strips on rainfall, temperature, drought,
agriculture, environment and the overview
```

Generation is a command (`nci-insights generate`), never a request. The API has
no write endpoint, so a dashboard visit cannot manufacture or refresh an insight.

## 2. Rules and thresholds

Thresholds are constants in `nci_insights/rules.py`, repeated in the deliverables
so a reviewer can classify any value by hand.

| Rule | Category | Fires when | Severity |
| --- | --- | --- | --- |
| `rainfall_month_anomaly` | rainfall | Monthly departure ≤ −15 % or ≥ +15 % | low → severe (deficit), low → high (surplus) |
| `spi3_status` | drought | SPI-3 ≤ −0.5 | low at −0.5, severe at −2.0 |
| `temperature_month_anomaly` | temperature | Monthly mean anomaly ≥ +0.5 °C or ≤ −1.0 °C | low → severe (warm), low (cool) |
| `forecast_rain_72h` | forecast | 72-hour total ≥ 20 mm, or < 1 mm | low; moderate at ≥ 50 mm |
| `agricultural_rainfall_deficit` | agricultural | Departure ≤ −25 % **and** SPI-3 ≤ −1.0 | moderate, confidence low |

Near-normal values are **not** published as insights. They remain visible on the
dashboard, and the skip is recorded with its reason.

Severity is a property of the indicator's departure band. NCI holds no exposure,
vulnerability, crop or infrastructure data at this resolution, so severity never
claims harm, loss or official warning status. The feed says this in a footer.

## 3. Declared unavailable

Four rules cannot run because an input dataset is absent. They are served as
data, with the missing input named, so the UI shows a reason instead of an empty
panel:

| Rule | Requires |
| --- | --- |
| `soil_moisture_trend` | A measured or modelled soil-moisture series |
| `vegetation_anomaly` | NDVI/EVI time series with cloud masking |
| `spei_status` | Precipitation plus reference evapotranspiration series |
| `hydrological_drought` | Streamflow or groundwater observations |

## 4. Insight record

Each row in `climate_insights` carries every field the brief requires:

| Field | Column |
| --- | --- |
| Title | `title` |
| Plain-language explanation | `summary` |
| Technical explanation | `explanation` |
| Geographic coverage | `geographic_scope`, `area_names`, `site` |
| Time period | `period_start`, `period_end` |
| Supporting data | `evidence` (JSONB: values, baseline, thresholds, inputs) |
| Source | `sources` (text array) |
| Methodology | `methodology`, `method_ref` (anchor into these documents) |
| Severity | `severity` |
| Confidence / uncertainty | `confidence`, `confidence_note` |
| Generation time | `generated_at` |
| Expiry / reassessment | `valid_until` |
| Rule identity | `rule_id` |
| Stable key | `insight_key` = `rule:site_or_county:period_end` |

`evidence` is the audit trail. For the rainfall rule it contains the month
total, the baseline mean, the percent departure, the standardised anomaly, the
month's completeness and the threshold table used. A reviewer can recompute the
classification from that JSON without trusting the prose.

## 5. Lifecycle

1. `nci-insights generate` inserts an `insight_runs` row (`running`).
2. Rules produce drafts; each draft is upserted on `insight_key`.
3. Two expiry paths run:
   - `valid_until < now` — the statement is stale;
   - `generated_at < run_started` — **this run did not regenerate it**, so its
     condition no longer holds or its evidence changed.
4. The run row is closed with counts and the JSON list of skipped conditions.

Path 3 is what keeps the feed honest. Without it, a rule that stops firing would
leave its last statement active indefinitely. During development this actually
happened: a severity-threshold bug wrote six wrong insights, and after the fix the
superseded rows were expired rather than left to look current.

Historical insights expire 30 days after generation; the forecast insight expires
with the forecast's own validity window.

## 6. No AI text

The brief allows an AI model to explain validated results if its claims are
verified. Stage 11 does not use one:

- All prose is generated from the evidence structure by fixed templates, so a
  number in a sentence always comes from a stored value.
- There is no model call, no API key and no prompt anywhere in `nci_insights`.
- Every sentence in `summary` can be checked against `evidence`, and the tests
  do check that the arithmetic survives into the text (e.g. −40 % of a 100 mm
  normal must read "60.0 mm").

This removes the class of failure the brief warns about — an explanation that
invents a measurement or assigns an unsupported severity — rather than trying to
detect it after the fact.

## 7. API

| Endpoint | Purpose |
| --- | --- |
| `GET /insights` | Feed. Filters: `category`, `severity`, `area`, `source`, `confidence`, `status` (active/expired/all), `since`, `limit`. Applied in SQL. |
| `GET /insights/summary` | Counts by category and severity, latest period, last run. |
| `GET /insights/coverage` | Rule register with active counts; unavailable rules with reasons; skip list from the last run. |
| `GET /insights/{id}` | One insight, including evidence. |

Feed ordering is severity, then period end, then generation time. The response
echoes the filters it applied so a client can display them.

## 8. Current output (2026-12-01)

| Rule | Active insights | Severity |
| --- | --- | --- |
| `rainfall_month_anomaly` | 5 | low |
| `temperature_month_anomaly` | 1 | low |
| `forecast_rain_72h` | 1 | low |
| `spi3_status` | 0 | — |
| `agricultural_rainfall_deficit` | 0 | — |

Last run: 25 rule conditions evaluated, 7 insights written, 18 conditions not
met, status `succeeded`.

The feed is deliberately quiet. December 2025 was near normal in SPI-3, mildly
warm at one cell and above the (small) December rainfall normal; the next 72
hours carry up to 37.6 mm at Mathira. None of that justifies a high-severity
statement, and the engine says so.

## 9. Limits of the engine

1. It can only restate indicators that exist (26 of 33 registered).
2. It inherits the reanalysis resolution: six points, two grid cells.
3. It has no exposure or vulnerability layer, so severity is never impact.
4. It does not detect anomalies in real time: it evaluates what the last
   analytics run stored, and `generated_at`/`valid_until` make the lag visible.
5. It cannot state a trend or an onset date; no rule exists for those.
