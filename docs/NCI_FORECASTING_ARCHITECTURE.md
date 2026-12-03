# NCI forecasting architecture

Stage 12 · written 2026-12-01. Extends Stage 10 (live data) and Stage 11
(insights) rather than replacing them.

## 1. What existed before this stage

| Component | Stage | Reused for |
| --- | --- | --- |
| `forecast_products`, `forecast_runs`, `forecast_values` | 04 | Every model run, its values, lead hours |
| `data_observations` | 10 | Retrieval provenance, provider health |
| `source_health`, `data_sync_jobs` | 10 | Freshness and failure reporting |
| `alerts`, `alert_audit`, `alert_verifications` | 06 | Alert lifecycle, review, publication, outcome |
| `climate_hazards` | 06 | Hazard definitions that an alert must reference |
| `climate_insights` | 11 | Analytical statements that a detection may consume |

No second forecast store was created. A run from any model is a `forecast_runs`
row with a `model_key`, linked to `forecast_values`. An alert from Stage 12 is a
row in the same `alerts` table as a Stage 06 alert, using the same review,
approval and audit workflow.

## 2. Model registry

`nci_forecast/specs.py` registers four models, all retrieved through Open-Meteo:

| Key | Model | Resolution | Cadence |
| --- | --- | --- | --- |
| `ecmwf_ifs` | ECMWF IFS 0.25° | ≈28 km | 00/06/12/18 UTC cycles |
| `ecmwf_aifs` | ECMWF AIFS 0.25° (machine learning) | ≈28 km | 00/06/12/18 UTC cycles |
| `noaa_gfs` | NOAA GFS 0.25° seamless | ≈28 km | every 6 h |
| `open_meteo_best_match` | Open-Meteo provider-selected blend | model-dependent | hourly |

Open-Meteo is the access route, not the model author. Each product row records
the provider, the model name and version, the native resolution, the licence and
the attribution.

**KMD is not registered.** NCI holds no feed, credential or data-sharing
agreement, so no KMD forecast is ingested and none is imitated. `/forecast/models`
returns that gap as data:

```json
{ "registered": false, "reason": "NCI holds no KMD feed, API credential or formal data-sharing agreement..." }
```

## 3. A run, and what is preserved

Each ingestion creates or updates one row per (product, retrieval hour). A later
run never overwrites an earlier one: the uniqueness key is the retrieval window,
not the model name.

| Requirement | Where it is stored |
| --- | --- |
| Provider | `forecast_products.provider_id` → `data_providers` |
| Model name | `forecast_products.model_name`, `forecast_runs.model_key` |
| Model version | `forecast_runs.model_version` |
| Run issue time | `forecast_runs.run_issue_at` — **NULL** where the provider does not expose it, with a note in `metadata` |
| Valid time | `forecast_values.valid_at` |
| Lead time | `forecast_values.lead_hours`, computed from retrieval time |
| Geographic resolution | `forecast_products.spatial_resolution` |
| Variables | `forecast_values.variable` |
| Units | `forecast_values.unit`, from the provider response |
| Ensemble member | Not applicable: these are deterministic runs, not ensembles |
| Probability | `forecast_values.probability`, populated only from the provider's `precipitation_probability` |
| Retrieval timestamp | `forecast_runs.retrieval_at` and each observation's `retrieved_at` |

### The issue-time limitation, stated plainly

Open-Meteo serves model output but does not expose the underlying cycle's issue
time. The architecture stores `run_issue_at = NULL` and a
`run_issue_time_available: false` flag in run metadata rather than
back-filling the retrieval time as if it were an issue time. Every comparison
response repeats this flag, so a consumer cannot mistake a retrieval time for an
issue time.

## 4. Ingestion path

```
nci-forecast ingest
   └─ for each model spec
        build Open-Meteo request (6 constituency centroids, hourly 72 h, daily 7 d)
        fetch → checksum → parse (units from the response)
        save_run(product, retrieval-hour label, model identity, metadata)
        replace_values(run) with lead_hours and probability
```

`replace_values` deletes only that run's rows, so re-running an ingestion within
the same hour is idempotent; later runs are separate rows.

## 5. Observed state (2026-12-01)

| Product | Runs | Stored values |
| --- | --- | --- |
| `open-meteo-ecmwf-ifs` | 1 | 5,088 |
| `open-meteo-noaa-gfs` | 1 | 5,520 |
| `open-meteo-forecast` (best_match) | 2 | 5,856 |
| `open-meteo-ecmwf-aifs` | 1 | **0** |

AIFS returned a well-formed payload with every value `null` for the six points.
The run is retained with its warning and no values, and every consumer treats it
as unavailable rather than as a dry forecast. This is the intended behaviour: a
provider answering with nulls is not a forecast of zero.

## 6. Horizon service

`compare.summarise` builds, per run and area:

- 24, 48 and 72-hour sums of hourly precipitation, maximum hourly probability,
  maximum/minimum temperature, maximum gust and mean humidity;
- a seven-day outlook from the daily product (rain sum, probability maximum,
  temperature extremes, maximum gust).

The seven-day view uses daily values rather than 168 summed hours because mixing
two aggregation methods in one number would be indefensible.

## 7. Deliberate gaps

1. No ensemble product, so no ensemble probabilities. The only probability is the
   provider's precipitation probability, which is model-derived.
2. No KMD product.
3. No hydrological or terrain data, so no flood model (see
   `NCI_EARLY_WARNING_METHODOLOGY.md`).
4. No daily temperature climatology, so no heat threshold (see the same file).
5. Issue time unknown for all four models.

## 8. Commands

```bash
nci-forecast ingest            # all registered models
nci-forecast ingest --model noaa_gfs
nci-forecast detect            # rules → draft alerts → signals ledger
nci-forecast verify            # match forecasts to later observations
nci-forecast status            # last evaluation
```

Ingestion, detection and verification are commands only. No HTTP request can
create a run, draft an alert or write a verification row.
