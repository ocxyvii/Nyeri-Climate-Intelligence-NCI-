# Reporting and exports

## Report types

| Slug | Content | Data |
| --- | --- | --- |
| `climate-overview` | Key indicators, 24-month rainfall, anomaly statement | summary, series, freshness |
| `rainfall` | 60-month and seasonal charts, extremes table, trend | summary, monthly/seasonal series, trends |
| `drought` | SPI-3 48-month chart, persistence, classes, non-assessed types | risk drought, SPI series |
| `data-quality` | Dataset acquisition state, indicator coverage, freshness | static register, coverage |

Each report is server-rendered from the same stored results as the workspaces.
A report cannot contain a value that is not in the database, because it has no
other source.

## Report structure

1. Header: NCI / OmniTrust Africa, title, purpose.
2. Area, period, generation time (Africa/Nairobi), status ("analytical brief,
   not an official warning").
3. Four key figures with units.
4. Report-specific body: chart and/or table.
5. Method and provenance: engine version, baseline, source, data end date,
   analysis run, indicator status.
6. Limitations: grid-cell resolution, shared series, missing datasets, no live
   feed.
7. Attribution and non-official statement.
8. Deterministic reference `NCI-<TYPE>-<SITE>-<DATE>`.

Printing uses `@media print`: navigation, controls and buttons are hidden;
surfaces become white with black text; panels avoid page breaks. The result is
the PDF path (browser print → save as PDF). There is no server-side PDF
generator, so no PDF file is stored or emailed.

## Exports

| Export | Route | Format | Metadata |
| --- | --- | --- | --- |
| Indicator series | `/api/export/series?indicator=&site=&limit=` | CSV | Comment header with indicator, site, unit, status, spatial and temporal resolution, baseline and version, engine version, reference, limitations, generation time, order; then one row per period |
| Administrative boundaries | `/api/export/areas?level=&county=` | GeoJSON | FeatureCollection with attribution, area, overlap share, boundary version |

CSV values are escaped and nulls are empty, not zero. The export reads the same
series endpoint as the page, so a downloaded row matches the chart.

## Permissions

* All current exports are public data: computed indicators and validated
  boundaries. There is no restricted file behind these routes.
* No raw acquired file, GeoTIFF, NetCDF, model binary, credential or database
  dump is downloadable.
* GeoTIFF, NetCDF and Parquet are **not implemented**. They require a raster
  time-series service and an authorised export pipeline; offering a button
  without that would be non-functional.
* When restricted datasets are added, export routes must check a server-side
  session and scope the query to the authenticated subject before writing a
  file.

## Integrity rules

1. No report without a real data read.
2. No chart from synthetic values.
3. No finding beyond the stored indicators.
4. Period and completeness are always stated.
5. A partial period is labelled partial; it is never compared silently with a
   complete one.
6. The report states the engine version that produced the results.
