# NCI forecast comparison

Stage 12 · written 2026-12-01.

## 1. Method

For each model's latest run, NCI computes the same quantities:

- 24, 48 and 72-hour precipitation totals from hourly values inside the window;
- maximum hourly precipitation probability;
- maximum and minimum temperature;
- maximum wind gust;
- mean relative humidity;
- a seven-day outlook from daily values.

Comparison is performed **per area and per horizon**. The service reports each
model's value, its difference from ECMWF IFS, and the spread across models.

## 2. What is compared, and what is not

| Compared | Not done |
| --- | --- |
| Same variable (`precipitation`, mm) at the same area and horizon | No averaging of models into a "consensus" number |
| Run identity, retrieval time, valid window per model | No comparison across different valid windows |
| Spread and difference-from-reference | No claim that agreement means correctness |
| Models with stored values | No substitution of one model's value for a missing one |

A comparison row is produced only where at least two models have values for that
area and horizon. With one model, the response says a comparison is unavailable;
a single forecast is not a comparison.

## 3. Disagreement

`RAIN_SPREAD_DISAGREEMENT_MM = 10.0` for a 72-hour total. A spread above it is
reported as `disagree`, not smoothed away. The threshold is a reporting
convention for a 72-hour accumulation at a grid cell; it is not a warning level.

## 4. Observed comparison (2026-12-01, 72-hour rain)

The latest runs (retrieval 01Z) give, at the six constituency points:

| Model | 24 h max | 72 h max | 7-day max |
| --- | --- | --- | --- |
| ECMWF IFS | 3.4 mm | 16.7 mm | 32.8 mm |
| NOAA GFS | 9.4 mm | 34.7 mm | 42.1 mm |
| Open-Meteo best_match | 9.3 mm | 37.6 mm | 58.7 mm |
| ECMWF AIFS | — | — | — (all values null) |

At Mathira the 72-hour totals are 8.9 mm (IFS), 27.9 mm (GFS) and 37.6 mm
(best_match): a spread of 28.7 mm across the three, reported as disagreement
rather than averaged. Only Othaya is inside the 10 mm threshold (spread 8.8 mm);
the other five points are reported as disagreeing. The models agree that some
rain is coming and disagree by a factor of four on how much — exactly the
situation a comparison exists to expose.

Best_match is included in the table for context but is **excluded from detection**:
its underlying model can change between runs, so a threshold crossing could not
be attributed to a stable model.

## 5. AIFS as an independent model

AIFS is a machine-learning forecast, not a rerun of the physical IFS. It is
registered separately, compared separately and never merged with IFS. On this
date it returned no values, so it contributes no comparison row and is listed
under `excluded` with the reason. It is not treated as agreeing with anything.

## 6. Agreement is not accuracy

Two models can share a bias — same reanalysis training period, same coarse
orography, same parametrisation heritage. The comparison response contains that
statement verbatim. Accuracy is a separate question, answered only by
`NCI_FORECAST_VERIFICATION.md` against later observations; at present the sample
is too small for any metric.

## 7. API

```http
GET /forecast/compare?hours=24|48|72
```

Response shape:

```json
{
  "horizon_hours": 72,
  "variable": "precipitation",
  "unit": "mm",
  "models": [{"model_key": "ecmwf_ifs", "resolution": "...", "run_label": "2026-12-01T01Z"}],
  "excluded": [{"model_key": "ecmwf_aifs", "reason": "provider returned no values for this run"}],
  "rows": [{
    "area": "Mathira",
    "rain_mm": {"ecmwf_ifs": 15.7, "noaa_gfs": 34.7},
    "difference_from_reference_mm": {"noaa_gfs": 19.0},
    "spread_mm": 19.0,
    "agreement": "disagree"
  }],
  "disagreement_threshold_mm": 10.0
}
```

## 8. Limitations

1. Deterministic runs only: no ensemble spread, no probability of exceedance.
2. Point samples at six centroids, two grid cells; five names share a cell.
3. Run issue times are unknown, so "same cycle" cannot be guaranteed; runs are
   matched by retrieval hour instead.
4. No interpolation between grids: values are compared at the requested points,
   not remapped to a common grid.
5. Comparison says nothing about which model is right.
