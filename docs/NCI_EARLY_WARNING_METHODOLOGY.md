# NCI early-warning methodology

Stage 12 · written 2026-12-01.

## 1. Principle

A detection rule decides when evidence is strong enough to draft an alert for
human review. It never publishes. Thresholds are fixed constants with a stated
basis, separate rules per hazard, and a stored ledger that includes signals that
were suppressed so a missing alert is explainable.

**NCI thresholds are detection triggers, not official warning criteria.** No KMD
warning threshold is held, and none is invented.

## 2. Implemented rules

| Rule | Hazard | Trigger | Severity mapping |
| --- | --- | --- | --- |
| `heavy_rain_24h` | `extreme_daily_rainfall` | 24 h forecast total ≥ 50 mm at a point | 1 model: information · ≥2 models: advisory · ≥2 models and ≥100 mm: watch |
| `flood_rainfall_concern_72h` | `heavy_5day_rainfall` | 72 h total ≥ 100 mm | 1 model: information · ≥2 models: advisory · ≥150 mm with agreement: watch |
| `strong_wind_24h` | `strong_wind` | 24 h maximum gust ≥ 17.2 m/s | 1 model: advisory · ≥2 models and ≥24.5 m/s: watch |
| `dry_week_forecast` | `agricultural_dry_spell` | 7-day total < 1.0 mm | information, or advisory when stored SPI-3 ≤ −0.5 |
| `spi3_meteorological_drought` | `prolonged_rainfall_deficit` | stored SPI-3 ≤ −1.0 | advisory at −1.0, watch at −1.5 |

### Threshold basis

- **50 mm / 24 h** and **100 mm / 24 h** are the WMO conventional heavy and
  very-heavy rainfall classes, applied to a *forecast total*. The class is
  therefore a forecast class, never an observed one.
- **17.2 m/s** and **24.5 m/s** are Beaufort force 8 (gale) and force 10 (storm)
  from the WMO Beaufort scale. The hazard definition in `climate_hazards`
  records these numbers and their source.
- **100 mm / 72 h** for flood-related concern is an NCI trigger chosen as a
  round multiple of the 24-hour heavy class; it is labelled as NCI's own and is
  not presented as an operational flood threshold.
- **SPI-3 −1.0 / −1.5** follow McKee et al. (1993), the same bands used by the
  Stage 11 insight engine.
- **1.0 mm / 7 days** for a dry week matches the ETCCDI wet-day threshold already
  used across NCI's rainfall indicators.

## 3. Multi-model requirement

Detection uses only `ecmwf_ifs`, `ecmwf_aifs` and `noaa_gfs`. `best_match` is
excluded because the provider can switch its underlying model between runs; a
threshold crossing would then not be attributable to a stable model.

A single model crossing a threshold produces `information`, which requires review
before it can be published. Agreement between two or more models raises the
level, but is explicitly **not** treated as proof of occurrence: the alert text
and evidence record how many models crossed and the confidence.

## 4. Persistence, duration and coverage

- Each rule evaluates each area separately and records the horizon, the values
  per model and the thresholds.
- A `dry_week_forecast` looks at a seven-day window; `heavy_rain_24h` at 24
  hours; the flood-concern rule at 72 hours. Duration is therefore a property of
  the rule, not a free parameter.
- Spatial coverage is the six constituency centroids. The evidence states that
  values are grid-cell samples, and five of the six points share one MERRA-2 cell.

## 5. Rules that cannot run

| Rule | Missing input | Why not approximated |
| --- | --- | --- |
| `extreme_heat_forecast` | daily Tmax climatology | Only monthly temperature aggregates are stored; a percentile heat threshold cannot be built from them |
| `riverine_flood_forecast` | catchment model, rivers, streamflow or inundation observations | Rainfall cannot establish river flooding, depth or extent |
| `agricultural_drought_alert` | soil moisture, crop calendar, vegetation | No dataset held; a rainfall deficit is not an agricultural drought |
| `hydrological_drought_alert` | streamflow, groundwater, reservoir levels | No hydrological observations |
| `landslide_forecast` | slope, soil, land cover and locally validated rainfall thresholds | No terrain layer or local threshold study |

These appear in `/warnings/evaluation` as data with the missing input named.

## 6. Flood-related monitoring, stated precisely

NCI combines forecast rainfall and historical rainfall and nothing else. It does
**not** hold catchment boundaries, river networks, terrain, land cover, soil
data or verified flood observations for this stage, and it publishes no flood
depth, extent or return-period estimate.

The 72-hour rule therefore produces "rainfall-triggered flood concern", with:

- an explicit `hydrological_inputs_held: []` field in the evidence;
- text stating it is not a flood forecast or inundation prediction;
- `confidence: low`.

When hydrological data is onboarded, this rule must be replaced by a validated
hydrological model, not extended by guesswork.

## 7. Drought and agricultural signals

- Meteorological: SPI-3 from stored indicator results, plus forecast dry weeks.
- Agricultural: **not detected**. No soil-moisture or vegetation series exists;
  the dry-week rule is labelled meteorological and states it is not a crop
  advisory.
- Hydrological: **not detected**. No streamflow or groundwater data.

The composite rainfall-deficit rule from Stage 11 remains an insight, not an
alert; Stage 12 does not promote it.

## 8. Current evaluation (2026-12-01)

The detection run evaluated six rules across the six points and produced six
`strong_wind_24h` detections (gusts up to 38.5 m/s at the IFS cell,
28.4 m/s at GFS): two points reached `watch`, four `advisory`. No rainfall rule
fired: the highest 24-hour total was 9.4 mm and the highest 72-hour total 37.6 mm,
both far below their thresholds. SPI-3 was −0.20 to −0.25, above −0.5.

The six drafts are stored in `alerts` with status `draft`; each must pass review
and approval before publication. Five remain drafts after the lifecycle test
published and expired one.

## 9. Limitations

1. Forecast thresholds are checked against a single deterministic run per model,
   not an ensemble.
2. Grid-cell values at six points; no ward-level or slope-level detail.
3. No issue-time metadata from the provider, so lead-time precision is limited to
   the retrieval hour.
4. No verification sample yet, so no measured hit rate for these thresholds.
5. Wind hazard definition added in this stage is marked experimental.
