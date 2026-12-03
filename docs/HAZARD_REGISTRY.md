# Hazard registry

Fourteen hazards are registered. Every entry carries an ID, definition, required
data, detection method, temporal scale, spatial resolution, threshold method,
thresholds with sources, validation requirements, limitations and status.

**No hazard is operational.** Two are computed and monitored from validated
indicators, six are experimental, two are planned and four are unavailable
because a required dataset is absent.

The registry is served from code at `GET /risk/hazards` and synchronised into
`public.climate_hazards` on each run.

| ID | Hazard | Group | Status |
| --- | --- | --- | --- |
| `extreme_daily_rainfall` | Extreme daily rainfall | meteorological | monitoring |
| `heavy_5day_rainfall` | Heavy five-day rainfall | meteorological | monitoring |
| `prolonged_rainfall_deficit` | Prolonged rainfall deficit (meteorological drought) | meteorological | experimental |
| `meteorological_drought_12m` | Twelve-month meteorological drought | meteorological | experimental |
| `extreme_heat_event` | Extreme heat event | meteorological | experimental |
| `cold_extreme` | Cold extreme | meteorological | experimental |
| `agricultural_dry_spell` | Dry spell in a rainfall season | agricultural | experimental |
| `agricultural_heat_stress` | Heat stress during a rainfall season | agricultural | experimental |
| `soil_moisture_deficit` | Soil moisture deficit | agricultural | unavailable |
| `vegetation_stress` | Vegetation stress | environmental | unavailable |
| `flood_terrain_susceptibility` | Flood terrain susceptibility (screening) | hydrological | planned |
| `riverine_flood` | Riverine flood | hydrological | unavailable |
| `landslide_susceptibility` | Landslide susceptibility | environmental | planned |
| `water_scarcity` | Water scarcity | hydrological | unavailable |

## Meteorological hazards

### Extreme daily rainfall (`monitoring`)

**Definition.** Rx1day exceeds the 95th percentile of wet-day rainfall (days
≥ 1.0 mm) in the site's own 1991–2020 baseline.

**Detection.** Count and date days above the threshold; report the peak value.

**Threshold source.** ETCCDI percentile indices (Zhang et al. 2011). The threshold
is empirical, from the site's own baseline, not a fixed millimetre value copied
from another region.

**Scale.** Daily, at a MERRA-2 grid-cell point extraction (nominally 0.5 × 0.625°).

**Validation required.** Compare with gauge daily maxima; test whether the
reanalysis systematically under-represents convective peaks.

**Limitations.** Daily accumulation cannot resolve sub-daily intensity. An
extreme rainfall day is not a flood and no flood claim is made.

### Heavy five-day rainfall (`monitoring`)

Rx5day exceeds the 95th percentile of complete five-day totals in the baseline.
A wet five-day window does not establish saturation, runoff or inundation. No
soil-moisture or catchment state is included.

### Prolonged rainfall deficit (`experimental`)

SPI-3 at or below −1.00, classified with McKee, Doesken & Kleist (1993) bands:
moderately dry ≤ −1.00, severely dry ≤ −1.50, extremely dry ≤ −2.00.

SPI is fitted per calendar month on the 1991–2020 baseline, with a mixed
distribution for zero rainfall. It is **meteorological only**. It is not
agricultural, hydrological or socioeconomic drought, and it is not validated
against an operational SPI product.

### Twelve-month meteorological drought (`experimental`)

SPI-12 with the same bands. Relevant to recharge and surface water, but a
12-month precipitation deficit is not evidence of hydrological drought. No
evapotranspiration term is included; SPEI is unavailable.

### Extreme heat event (`experimental`)

Three or more consecutive days with TX above the calendar-month 90th percentile
of the baseline. A missing day breaks the run. Not a KMD heatwave warning and not
a health-risk assessment; humidity, acclimatisation and exposure are absent.

### Cold extreme (`experimental`)

Three or more consecutive nights with TN below the calendar-month 10th
percentile. A cold-night run is not a frost diagnosis: surface temperature and
humidity are not modelled, and no crop frost threshold is applied.

## Agricultural hazards

### Dry spell in a rainfall season (`experimental`)

At least 14 consecutive days below 1.0 mm inside MAM or OND. The 14-day length is
an FAO agrometeorological convention, **not a county-approved operational
trigger**; it must be calibrated against crop stress and extension reports before
any operational use.

Season boundaries are calendar months, not actual onset and cessation. No crop
window, soil water balance or cultivar is modelled, and a dry spell is not a
crop-loss estimate.

### Heat stress during a rainfall season (`experimental`)

Three or more consecutive days above the calendar-month P90 inside MAM or OND.
No crop-specific cardinal temperatures are applied; air temperature at 2 m is not
canopy temperature.

## Unavailable hazards

* **Soil moisture deficit** — ERA5-Land is not acquired (CDS token missing). No
  substitute series is derived from rainfall.
* **Vegetation stress** — only Sentinel-2 scene inventories exist; no pixels,
  cloud masking or NDVI/EVI composites.
* **Riverine flood** — no streamflow, stage, rating curve or hydraulic model.
* **Water scarcity** — no reservoir, groundwater, abstraction or demand data.

Each registry entry states its missing input and why no value is inferred.

## Planned hazards

* **Flood terrain susceptibility** — the 30 m DEM is held and slope could be
  derived, but there is no conditioned hydrology, river network or flood
  inventory for calibration. Nothing is published.
* **Landslide susceptibility** — DEM and SoilGrids rasters are held, but there is
  no landslide inventory and no validated rainfall threshold.

## Status rules

1. A registry entry is never evidence of an operational capability.
2. `monitoring` means computed and reproducible, **not** institutionally
   validated.
3. `experimental` means the method is documented and the output is computed, but
   no validation exists.
4. `unavailable` requires that the missing dataset be named, not just implied.
5. Thresholds must carry a source. An application convention is labelled as one.

## Current results (2026-11 risk run)

At Kieni, seven hazards have a computed level: extreme daily rainfall (minor),
heavy five-day rainfall (minor), prolonged rainfall deficit (none),
12-month drought (none), extreme heat (minor), cold extreme (minor) and
agricultural dry spell (minor). All other hazards have no computed level because
their inputs are absent.

These levels are screening values. Exposure and vulnerability are unavailable, so
every stored assessment records `risk_status = hazard_only` and no risk class.
