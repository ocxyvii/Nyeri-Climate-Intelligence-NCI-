# NCI County Decision Support

**Stage 18 · `/institutional`**
**Status:** public-data decision workspace; role-based access not implemented

## 1. Intended users

- County Department of Agriculture, Livestock and Fisheries.
- Water, Environment and Climate Change.
- Disaster risk management.
- County planning and budgeting.
- Research institutions and analysts supporting the county.

## 2. Implemented workspace

`/institutional` now combines:

1. **County briefing inputs** — monitoring points, stored indicators, latest period, alert gate and forecast coverage.
2. **Rainfall briefing** — wettest and driest latest monthly departures across points, with the caveat that points are not independent.
3. **Short-range rainfall signal** — the highest 72-hour forecast accumulation across points.
4. **Coverage limits** — the gaps that should stop a stronger conclusion.
5. **Heavy-rain monitoring table** — 24-hour, 72-hour and seven-day forecast rain, peak hourly rain and forecast state for each point.
6. **Annual rainfall and anomaly charts** — cross-site comparison from stored results.
7. **Comparison table** — annual rainfall, latest anomaly, mean temperature, SPI-3, rainfall trend and trend conclusion.
8. **Indicator coverage and freshness** — rows with results, last computed time, latest period and failed runs.
9. **Report links** — weekly climate, agricultural bulletin, heavy-rainfall report and crop evidence.

## 3. Decisions this workspace can support

- Which monitoring point has the largest positive or negative stored monthly rainfall departure?
- Which point has the highest short-range rainfall accumulation in the current forecast?
- Is the underlying stored record current, delayed or incomplete?
- Which indicators have results, and which are registered but empty?
- What is the direction and method agreement of the stored rainfall trend?
- Which report should be taken into a departmental briefing?

## 4. Decisions it cannot support

- Population, settlement, road, facility or crop exposure.
- Vulnerability scoring or composite risk classification.
- A flood forecast, flood depth, inundation extent or evacuation instruction.
- A crop-specific planting, input or harvest recommendation.
- A vegetation-condition or soil-water assessment.
- A seasonal outlook or projection.
- An official warning; no KMD feed is integrated.
- A ward-level climate value: the six points resolve to two reanalysis grid cells.

## 5. Access and roles

Authentication and role claims are not configured in this deployment. The workspace therefore:

- shows only the same public analytical results served elsewhere;
- does not present itself as a restricted county system;
- keeps alert approval and model approval behind operator credentials that the browser never holds; and
- does not expose a restricted dataset, because none is held.

Role-based access must be implemented before any restricted dataset or individual-level record is added.

## 6. Data and methods

| Item | Source | Method / limit |
|---|---|---|
| Monthly and annual rainfall | NASA POWER / MERRA-2 via NCI analytics | Point extraction, reanalysis, 1991–2020 baseline |
| Anomaly | NCI indicator engine | Departure from each point's calendar-month baseline |
| SPI-3/6/12 | NCI indicator engine | Experimental, precipitation-only |
| Temperature | NASA POWER / MERRA-2 | Monthly mean, minimum and maximum |
| Rainfall trend | NCI trend engine | OLS, Mann–Kendall and Sen's slope; method agreement reported |
| Short-range rain | Open-Meteo forecast | Model grid cell, not station; stale runs are labelled |
| Coverage | NCI analytics registry | Rows with results, not rows registered |

## 7. Briefing use

A county officer can print:

- `/reports/weekly-climate`
- `/reports/agricultural-bulletin`
- `/reports/heavy-rainfall`
- `/reports/drought`
- `/reports/monthly rainfall` (`/reports/rainfall`)
- `/reports/seasonal-climate`
- `/reports/environmental-monitoring`

Each report carries its area, reporting period, data-through date, generation time, completeness statement, methods and limitations.

## 8. What would strengthen the workspace

1. A KMD observation and warning feed with a formal data-sharing agreement.
2. Ward-level crop area and livestock feed data from the county.
3. A population, settlement and infrastructure exposure register.
4. A validated vulnerability indicator set.
5. River-gauge and water-level observations.
6. A calibrated rainfall–runoff and hydraulic model before any flood product.
7. A seasonal forecast with documented skill and an official interpretation.
8. Role-based access and an audit trail for restricted briefings.

These are requirements, not current capabilities.

## 9. Status statement

The workspace is a **public analytical briefing tool**. It supports a conversation with accountable county officers; it does not make a county decision, issue a warning or certify an impact.
