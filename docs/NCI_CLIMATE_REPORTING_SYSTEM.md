# NCI Climate Reporting System

**Stage 18 · eight public report types**
**Status:** implemented server-rendered reports; print / save as PDF

## 1. Report catalogue

| Report | Route | Primary evidence |
|---|---|---|
| Daily county weather summary | `/reports/daily-weather` | Short-range model forecast, today and next 24 hours |
| Weekly climate summary | `/reports/weekly-climate` | Seven-day forecast plus latest stored month; observation gap stated |
| Monthly rainfall report | `/reports/rainfall` | Monthly, seasonal, annual and extreme rainfall indicators |
| Agricultural climate bulletin | `/reports/agricultural-bulletin` | Field guidance, seasonal rainfall, SPI-3 |
| Drought monitoring report | `/reports/drought` | SPI-3/6/12, persistence, class and limits |
| Heavy rainfall monitoring report | `/reports/heavy-rainfall` | 24/72-hour and seven-day forecast rain, peak hour |
| Seasonal climate summary | `/reports/seasonal-climate` | MAM/OND totals, 12-season mean, rainfall trend |
| Environmental monitoring report | `/reports/environmental-monitoring` | Temperature anomaly, dataset state, unavailable indices |

Additional briefs retained for analysts:

- `/reports/climate-overview`
- `/reports/data-quality`

## 2. Required metadata on every report

Each generated report header contains:

- **Area:** Nyeri County and the selected monitoring point.
- **Reporting period:** forecast window or stored indicator period.
- **Data through:** forecast valid-to date for forecast reports; stored period end for historical reports.
- **Generated:** Africa/Nairobi timestamp.
- **Completeness:** annual completeness for historical reports; forecast horizon present but no daily observations for forecast reports.
- **Authority:** “Analytical brief · not an official warning”.

Each report footer contains:

- method and provenance;
- source dataset and model;
- data-through and analysis-run time;
- geographic coverage;
- limitations specific to the report; and
- NCI attribution and non-official status.

## 3. Methods by report

### Daily weather summary

- Uses the stored Open-Meteo run for the selected constituency centroid.
- Shows today and tomorrow daily values, plus next-24-hour rainfall.
- Does not claim station observations or an official KMD forecast.

### Weekly climate summary

- Sums the seven daily forecast values and counts wet days.
- Shows the latest stored monthly context.
- Explicitly states that no stored daily observation series exists, so it does not report “last week's observed rainfall”.

### Monthly rainfall report

- Uses stored monthly, seasonal and annual totals.
- Reports anomaly against the point's 1991–2020 baseline.
- Includes extreme and intensity indicators and the rainfall trend with method agreement.
- Partial months are labelled partial and are not scaled.

### Agricultural climate bulletin

- Runs the deterministic farmer guidance module.
- Shows recent-month context, expected rain, dry run, field-work signal, modelled soil moisture and unusual dry/wet signal.
- Does not issue crop-specific advice.
- Includes seasonal rainfall evidence and SPI-3.

### Drought monitoring report

- Uses SPI-3/6/12, persistence and the stored drought class.
- States that SPI is precipitation-only, experimental and not an agricultural or hydrological drought declaration.
- Reports detected historical events only as analysis.

### Heavy rainfall monitoring report

- Sums 24-hour, 72-hour and seven-day forecast rain; reports peak hourly intensity.
- Includes a seven-day daily table with gust.
- Contains no flood depth, extent, class or warning.
- States the missing catchment, gauge and hydraulic evidence.

### Seasonal climate summary

- Sorts MAM/OND seasons chronologically.
- Shows the last 12 stored seasons, their mean and the annual rainfall trend.
- States that this is a historical record, not a seasonal outlook.

### Environmental monitoring report

- Reports temperature anomaly and dataset acquisition state.
- Lists vegetation and soil-water indicators as unavailable.
- Does not derive a vegetation index from a scene inventory or a DEM.

## 4. Completeness and missing data

- A stored monthly value with incomplete daily coverage is reported as partial; it is not scaled to a complete month.
- A missing forecast run results in an explicit unavailable state, not a placeholder.
- A missing daily observation series is not replaced by a forecast value in a historical report.
- A dataset being “acquired” does not mean it has been processed into an indicator.
- A report may be generated with unavailable sections; those sections say so.

## 5. Generation and reproducibility

- Reports are server-rendered from the same stored values used by the workspaces.
- The generation timestamp is recorded in the header.
- Forecast reports include the model run issue and valid-to time.
- Historical reports include the latest stored period and the last successful analysis run.
- The report identifier includes the report slug, site and generation date.
- Print / save as PDF uses the browser print dialog; no separate PDF service is claimed.

## 6. Quality checks

Before a report is considered usable:

1. the route returns HTTP 200;
2. the report header has area, period, data-through, generation, completeness and authority;
3. no value is shown as zero merely because it is missing;
4. forecast reports carry the model grid and stale-state caveat;
5. agricultural reports contain the no-crop-advice statement;
6. heavy-rainfall reports contain the no-flood-forecast statement;
7. environmental reports contain the unavailable-index statement; and
8. the report's method and limitations match the data source.

These are implementation checks, not an independent audit.

## 7. Known gaps

- No report is digitally signed or versioned as an official record.
- No automated distribution or subscription delivery is configured.
- No PDF renderer is bundled; the browser print dialog is the export path.
- No KMD warning or extension advisory is integrated.
- No verified forecast skill score for Nyeri is reported.
- No impact, exposure or crop-loss section exists.

## 8. Report governance

- Do not add “official” language to a report.
- Do not add a flood class to a rainfall report.
- Do not add a crop recommendation to the agricultural bulletin without the evidence gate in `NCI_CROP_CLIMATE_REQUIREMENTS.md`.
- Keep the data-through date and generation time visible even when printing in black and white.
