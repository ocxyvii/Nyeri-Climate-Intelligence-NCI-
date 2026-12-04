# NCI Water and Flood Intelligence

**Stage 18 · `/flood`, `/risk`, heavy-rainfall report**
**Status:** rainfall monitoring only; no flood model, depth or inundation product

## 1. Scientific position

Rainfall accumulation is not a flood forecast. A flood statement requires a chain from rainfall through catchment runoff, channel or drainage capacity, exposure and, where relevant, a hydraulic model. NCI does not hold that chain.

The application therefore publishes:

- rainfall accumulation and intensity from a short-range model;
- historical rainfall extremes from the stored record;
- the registered hydrological hazards and their status; and
- an explicit register of missing catchment, terrain, soil, land-cover and water-level evidence.

It does **not** publish a flood class, depth, extent, return period or evacuation instruction.

## 2. Implemented water-evidence register

`/flood` shows the following states:

| Evidence | State | Consequence |
|---|---|---|
| Catchments | Not delineated | No conditioned DEM flow direction, pour points or catchment boundaries |
| River network | Not held | No centreline, stream order, channel width or drainage density |
| Terrain and slope | DEM acquired, not served | No slope, flow accumulation or terrain-wetness product |
| Soil | SoilGrids acquired, not interpreted | Soil properties are not current soil water; no infiltration product |
| Land cover | Not acquired | No runoff coefficient or impervious-surface layer |
| Rainfall accumulation and intensity | Available | 24-hour, 72-hour, seven-day and peak-hour monitoring |
| Historical flood information | Not held | No inventory, observed extent, depth or impact record |
| Water-level observations | Not held | No river gauge, dam level, borehole or streamflow feed |

## 3. What the rainfall workspace displays

- Rain next 24 hours, next 72 hours and seven days.
- Peak hourly rainfall and its time.
- Historical maximum one-day and five-day rainfall.
- Wet days and longest dry spell from stored indicators.
- Recent reanalysis rainfall where the provider has published it (currently no daily observation series is stored).
- Seven-day daily forecast with probability and maximum gust.
- Registered hydrological hazards and their limitations.

These are meteorological values. They are not converted into a flood threshold.

## 4. Why no flood map

A DEM and rainfall alone cannot determine flood depth or extent. A defensible product would need:

1. a conditioned DEM with depressions and flow paths handled;
2. catchment delineation and a river network;
3. soil, land-cover and drainage information;
4. rainfall–runoff calibration against observed events;
5. river-gauge or water-level observations;
6. a hydraulic model with channel and floodplain geometry;
7. validation against independent flood observations; and
8. an uncertainty and fitness-for-purpose statement.

None of steps 1–8 is complete. No flood surface is drawn.

## 5. Historical flood information

No flood inventory is held. The risk registry records hydrological hazards as definitions and statuses, not as current flood events. Detected historical rainfall events are not flood observations.

## 6. Water-level observations

No river gauge, dam level, borehole or streamflow feed is integrated. The workspace says so rather than inferring water levels from rainfall.

## 7. Reporting

`/reports/heavy-rainfall` includes:

- reporting period;
- data sources;
- geographic coverage (one monitoring point / grid cell);
- generation time;
- methods;
- limitations;
- completeness statement;
- 24-hour, 72-hour and seven-day rainfall;
- peak hourly rain; and
- a clear statement that no flood forecast is produced.

## 8. Development gate for any future flood product

A future flood capability must pass these gates before publication:

- **Data gate:** catchment, river network, terrain, soil, land cover, rainfall and gauge data are documented and licensed.
- **Method gate:** hydrologic and hydraulic methods are peer-reviewed and parameterised for Nyeri.
- **Calibration gate:** models are calibrated and validated on independent observed events.
- **Uncertainty gate:** depth/extent uncertainty is quantified and communicated.
- **Governance gate:** the issuing authority, review process and liability are agreed with the county and mandated agencies.
- **Operational gate:** a run schedule, monitoring, failure handling and version control exist.

Until then, NCI remains a rainfall-monitoring service for this domain.

## 9. Public wording standard

Use:

- “heavy rainfall monitoring”, not “flood warning”;
- “rainfall accumulation”, not “flood depth”;
- “no flood model is held”, not “flood risk is low”;
- “follow KMD and county disaster authorities”, not an NCI evacuation instruction.
