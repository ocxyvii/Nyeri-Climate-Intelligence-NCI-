# NCI Data Quality Framework

**Status:** Implemented and exercised against the stored production dataset  
**Verification run:** `2d7765e7-1853-43cb-8dca-ea3dfdec8245` (full, engine 1.0.0, 2 December 2026)  
**Result:** 24 pass · 5 warning · 9 missing · 0 fail  
**Scientific claim:** None. This framework measures data quality; it does not establish that NCI values are scientifically validated for Nyeri.

## 1. Purpose and relationship to earlier stages

Stage 14 adds continuous, stored quality assessment across datasets that have already
passed through the Stage 10–13 acquisition, processing, forecasting and alerting paths.
It does not replace those layers:

| Layer | Existing control | Stage 14 addition |
|---|---|---|
| Ingestion | `nci_ingest.validation` rejects malformed provider payloads before write | Re-examines delivered rows for unit, range, duplicate and coverage defects |
| Processing | `nci_process.quality` records per-product completeness and warnings | Reports dataset-version quality reports, or records their absence |
| Forecast | `nci_forecast.verify` evaluates forecasts where observations overlap | Reports whether evaluation evidence exists at all |
| Alerts | `nci_risk.alerts` enforces lifecycle and audit | Verifies published alerts against later independent evidence |
| Monitoring | `nci_risk.monitor` records provider and job health | Records freshness findings and critical administrator notifications |

The framework is implemented in `services/climate-api/nci_verify/` and persists to the
additive tables created by `supabase/migrations/20261202000200_stage14_verification.sql`.

## 2. What is checked

| Check | What it inspects | Result in this run |
|---|---|---|
| `values.missing` | Null values in stored observations | Pass — 0 nulls of 5,184 rows |
| `records.duplicate` | Repeated provider/product/location/variable/time keys | Pass — 0 duplicates |
| `timestamps.valid` | Null, future-dated or implausible observation times | Pass — no examples |
| `coordinates.valid` | Missing or out-of-range latitude/longitude | Pass — no examples |
| `units.canonical` | Stored unit against the canonical variable dictionary | **Warning** — 2 wind variables stored in km/h |
| `ranges.physical` | Values outside documented physical bounds | Pass — no invalid values |
| `ranges.suspect` | Values inside physical bounds but outside normal operating ranges | Pass — no suspect values in this window |
| `coverage.areas` | Expected constituency areas with stored rows | Pass — 6 of 6 expected areas |
| `coverage.temporal` | First and last stored observation | Pass — 2026-12-02 00:00Z to 2026-12-04 23:00Z |
| `flags.source` | Provider quality flags carried on rows | Pass — all 5,184 rows report a flag |
| `geometry.valid` | PostGIS validity of stored administrative geometry | Pass — no invalid geometry found |
| `dataset.quality_reports` | File-level quality reports for dataset versions | **Missing** — 0 reports stored |

The quality result is not a claim that 5,184 rows are correct. It states that the checks
above ran, on these rows, and what they found.

## 3. Unit handling and the wind defect

The canonical dictionary stores wind speed and gust in **m/s**. The current observation
rows were written by an earlier provider request that accepted Open-Meteo's default
**km/h**. The run records:

```json
[
  {"variable": "wind_speed_10m", "stored_unit": "km/h", "canonical_unit": "m/s"},
  {"variable": "wind_gusts_10m", "stored_unit": "km/h", "canonical_unit": "m/s"}
]
```

The framework does **not** silently rewrite stored values. Two actions were taken:

1. The provider request in `nci_live/providers/open_meteo.py` now asks for
   `wind_speed_unit=ms`, `precipitation_unit=mm` and `temperature_unit=celsius`, so the
   next successful synchronisation stores canonical units.
2. Existing rows remain flagged and are converted only where a documented conversion
   exists for a range decision. A stored km/h value is not relabelled as m/s.

This matters operationally: NCI warning thresholds are written in m/s. A gust value of
36.4 km/h is 10.1 m/s, below a 15 m/s threshold; read as m/s it would falsely trigger.
The verification finding is therefore a real scientific-integrity finding, not cosmetics.

## 4. Extreme values are retained

The framework separates **invalid** from **suspect**:

- Outside the physical bound: `invalid`, retained and reported.
- Inside the physical bound but outside the normal range: `suspect`, retained and reported.
- No value is deleted because it is unusual.

Example: 220 mm in a day exceeds the normal range for Nyeri but is physically possible,
so it is `suspect`, not removed. 600 mm in a day exceeds the documented physical bound
and is `invalid`, still retained. This prevents a genuine extreme-weather event from being
silently deleted as an outlier.

## 5. Stored results and reproducibility

Each execution writes:

- one `verification_runs` row with kind, status, engine version, times and summary;
- one `verification_findings` row per check, with domain, status, severity, entity and
  machine-readable details;
- linked `coverage_reports`, `cross_validation_reports`, `analytical_validation_results`
  and `model_monitoring_reports` where that step ran.

Reproduce the run:

```bash
cd services/climate-api
set -a; . ../../.env.local; set +a
.venv/bin/python -m nci_verify.cli run --kind full
```

Run one domain only:

```bash
.venv/bin/python -m nci_verify.cli run --kind quality
```

The administration console exposes the same evidence at `/admin/verification`. Public
status is available at `GET /verification/summary`; run execution and findings require
the server-side `x-nci-admin-key`.

## 6. Thresholds and decisions

| Parameter | Value | Reason |
|---|---|---|
| Precipitation physical maximum | 500 mm/day | Beyond this the value is treated as a data defect, not an extreme |
| Precipitation normal maximum | 150 mm/day | Above this the value is retained as suspect |
| Wind physical maximum | 75 m/s | Well above credible surface wind |
| Wind normal maximum | 35 m/s sustained / 40 m/s gust | Flags exceptional but possible values |
| Temperature physical range | −30 °C to 50 °C | Instrument/representativeness bound for the county |
| Duplicate key | provider, product, location, variable, observed time | Prevents double-counting a provider retry |
| Improvement proposal threshold | Severity high or critical, status fail or warning | Keeps the register focused; medium findings remain in the run record |

These are engineering and plausibility bounds, not climatological normal definitions.
They are intentionally permissive enough to keep real extremes.

## 7. Known limitations

- **One live source.** The stored observations are Open-Meteo forecast rows. There are
  no NASA POWER reanalysis rows in `data_observations`, no station observations, and no
  independent quality reference for the same period.
- **No file-level quality reports.** `quality_reports` is empty, so checksum, schema and
  file-integrity evidence for historical dataset versions is absent from this run.
- **No invalid-geometry example exists.** The pass means the query found none, not that
  every possible geometry defect was exercised.
- **Range checks are variable-level.** They cannot detect a plausible but wrongly placed
  value, a unit error that stays inside the normal range, or a provider bias.
- **The quality status is a measurement of the checks performed.** It is not a
  certification, an accuracy score, or evidence that NCI is scientifically validated.

## 8. Next controls

The improvement register holds the actions arising from this run. The immediate quality
priorities are to confirm the next synchronisation stores m/s, generate dataset-version
quality reports for the historical archive, and add a second independent observation
source so quality and cross-source checks are not measuring a single provider against
itself.
