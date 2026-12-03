# Data strategy

## 1. Principle

NCI acquires data through documented, legitimate access routes only. A dataset
appears in this document as a **candidate** until a real file has been acquired,
checksummed, validated and approved. Provider specifications below are recorded
as published by the provider and must be re-verified at acquisition time; they
are not claims that NCI holds the data.

Stage 02 changed this document's status column for the first time: seven
datasets were actually acquired and validated (see
`docs/DATA_ACQUISITION_REPORT.md`). They are **validated, not approved or
published**, and no product is computed from them yet. The authoritative
machine-readable register is
`services/climate-api/nci_ingest/catalogue/sources.yaml`; the prose table below
is a summary and must agree with it.

`lib/platform-status.ts` derives the public "Sources acquired" counter from the
same facts, so the site cannot claim more than the registry holds.

## 2. Source register

| Dataset | Provider | Variables | Spatial res. | Temporal res. | Coverage | Access route | State (27 Nov 2026) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| geoBoundaries KEN ADM1/2/3 | William & Mary geoLab | Boundaries, names, areas | Vector units | Static (2020 reference) | Kenya; Nyeri subset derived | Public API + GeoJSON | **Acquired** — 6 files, 25.4 MB, 3 Nyeri derivatives |
| NASA POWER daily | NASA LaRC | T2M, T2M_MAX, T2M_MIN, PRECTOTCORR, RH2M, WS2M, ALLSKY_SFC_SW_DWN | MERRA-2 cell (~0.5°) | Daily, 1991–2025 | 6 constituency points | Public REST API | **Acquired** — 6 series, 76,704 site-days |
| Copernicus DEM GLO-30 | ESA / Copernicus | Elevation | 1 arc-second (~30 m) | Static | Tiles S01E036, S01E037 | Public AWS COG bucket | **Acquired** — 2 tiles + county window; 0.010° northern sliver uncovered |
| SoilGrids 2.0 | ISRIC | clay, phh2o, soc at 0–5 and 5–15 cm | 250 m | Static (2020) | Nyeri window (314×276 px) | Public OGC WCS | **Acquired** — 6 coverages + DescribeCoverage XML; scaling not applied |
| Sentinel-2 L2A | Copernicus | B02/B03/B04/B08/SCL | 10/20/60 m | ~5-day revisit | 100 scenes, Jan–Mar 2025 | Public STAC (AWS mirror) | **Inventory only** — no pixels |
| Sentinel-1 GRD | Copernicus | VV, VH | ~10 m | 6–12 day revisit | 100 scenes, Jan–Sep 2025 | Public STAC (AWS mirror) | **Inventory only** — no pixels |
| NOAA GFS 0.25° | NOAA NCEP | TMP_2m, RH_2m, PRES_surface | 0.25° | Cycle 2026-11-27 00z | 4×3 grid around Nyeri | NOMADS filter service | **Acquired** — hour 000 only, 771 bytes |
| CHIRPS v3.0 | UCSB Climate Hazards Center | Precipitation (mm) | 0.05° (~5.5 km) | Monthly | Africa domain | Public HTTPS archive | **Failed** — host unreachable (TCP timeout); no file |
| ERA5-Land | ECMWF / Copernicus C3S | Temperature, precipitation, soil moisture, radiation | 0.1° | Hourly | Global; Nyeri extraction planned | CDS API; account and licence | **Blocked** — no `CDSAPI_TOKEN` |
| GPM IMERG V07 | NASA GES DISC | Precipitation | 0.1° | 30 min, daily | Global; Nyeri subset planned | Earthdata login | **Blocked** — no credentials |
| MODIS MOD13Q1 | NASA LP DAAC | NDVI, EVI, pixel reliability | 250 m | 16 days | Global tiles | Earthdata login | **Blocked** — no credentials |
| SRTM 30 m | NASA / USGS | Elevation | ~30 m | Static | Global 60°N–56°S | Earthdata login | **Not acquired** — redundant with Copernicus DEM for now |
| ESA WorldCover | ESA | Land-cover class | 10 m | 2020, 2021 | Global tiles | Open COG bucket | **Verified, deferred** — 135 MB tile exceeds Stage 02 disk budget |
| KMD station records | Kenya Meteorological Department | Station observations | Point | Varies | Kenya | **Formal institutional request required** | **Not requested** |
| KMD ENACTS | KMD / IRI | Gridded rainfall and temperature | ~4–5 km | Daily, dekadal | Kenya | Institutional agreement | **Not requested** |
| KAOP | Kenya Agricultural Observatory Platform | Agrometeorology | Point / ward | Daily | Kenya | Portal / agreement | **Not investigated** — no verified API |

### Notes on specific sources

- **CHIRPS** combines satellite cold-cloud duration with station data. It is a
  satellite-gauge estimate, not a station measurement, and must never be
  displayed as one. Its skill is limited at daily and sub-county scale. The
  Stage 02 attempt failed at the network layer; the connector is implemented and
  the failure is recorded rather than papered over.
- **IMERG** is satellite-only (with gauge adjustment in the `Final` run). The
  `Early` run is lower latency and lower accuracy; the run used must be recorded
  per dataset version.
- **ERA5-Land** is reanalysis: physically constrained, not observed. Accumulated
  fields such as precipitation require documented unit conversion and
  de-accumulation.
- **Sentinel-2** has cloud gaps; every vegetation product must state observation
  date and cloud-masked pixel fraction per area, not an annual average that
  hides gaps. Stage 02 acquired an inventory of available scenes, not imagery.
- **KMD** data and ENACTS products are the most relevant authoritative national
  sources for Nyeri. They require a formal request and, typically, a data-sharing
  agreement. NCI will document the request route and record the response; it
  will not scrape or redistribute restricted data.
- **NASA POWER** is convenient for gap filling and context, but is coarse and
  model-derived; it is not a substitute for KMD station data. The six series are
  grid cells at constituency representative points, not stations.
- **geoBoundaries ADM2** contains the six constituencies, not the eight
  sub-counties, despite the provider's "sub-county" label. NCI records the unit
  type truthfully and keeps sub-county boundaries as an open dependency.
- **SoilGrids** values are 250 m model predictions with published uncertainty.
  Raw integer values are retained unscaled until the scaling is confirmed in a
  test.

## 3. Access classes and what they mean for delivery

| Class | Examples | Requirement | Consequence |
| --- | --- | --- | --- |
| Open, unauthenticated | geoBoundaries, NASA POWER, Copernicus DEM, SoilGrids WCS, STAC AWS mirror, GFS, WorldCover | None | Can be automated immediately |
| Registration required | GPM IMERG, MODIS, SRTM | Earthdata account | Credentials stored server-side only |
| Account + licence acceptance | ERA5-Land (CDS) | CDS account, per-dataset terms | Terms recorded in `datasets.licence` |
| Institutional agreement | KMD, ENACTS | Formal request, signed agreement | Blocking external dependency for authoritative station data |
| Owner-supplied | Future project-owner datasets | Upload + validation | Data Intelligence Centre workflow |

## 4. Acquisition sequence

Stage 02 executed the open-access layer first, in this order:

1. **Boundaries** — geoBoundaries ADM1/2/3, with Nyeri derivatives. Complete.
2. **Long daily context** — NASA POWER, six constituency points. Complete.
3. **Elevation** — Copernicus DEM GLO-30. Complete, with the northern sliver gap
   documented.
4. **Soil context** — SoilGrids WCS. Complete, unscaled.
5. **Earth observation availability** — Sentinel-2 and Sentinel-1 scene
   inventories. Complete as inventories only.
6. **Forecast reference** — one GFS cycle. Complete, reference only.
7. **Rainfall** — CHIRPS attempted and failed at the network layer.
8. **Reanalysis** — ERA5-Land blocked on credentials.

Still to be resolved: CHIRPS reachability, a CDS token for ERA5-Land, Earthdata
credentials for IMERG/MODIS, and the KMD institutional request. These are
external dependencies, not code gaps.

## 5. Storage and volume strategy

- Source files: private object storage, date-partitioned paths
  (`datasets/{slug}/{version}/{layer}/{file}`).
- Reference products derived once (boundaries, DEM, land cover): stored as COG
  or GeoJSON and referenced, not duplicated per version.
- Time-series rasters (CHIRPS, ERA5-Land): prefer cloud-optimised Zarr or COG
  with a time dimension, one object namespace per dataset version.
- Database holds metadata, checksums, extents and small approved aggregates.
- Retention: original source files are retained for reproducibility; derived
  intermediates may be pruned after the dependent aggregates are approved and
  verified.
- Work directories are deleted after a run: stored objects are the only copy.

## 6. Licensing and attribution

Each dataset records its licence and attribution string in
`datasets.licence` and `data_providers.licence_url`. The UI must display the
required attribution wherever the product is shown. Redistribution is only
permitted where the licence allows it; otherwise the platform displays derived
statistics and links to the provider.

## 7. What has and has not happened

Happened, with recorded evidence:

- Seven datasets acquired through public, documented endpoints and validated.
- Every file stored with a SHA-256 checksum and a provenance record.
- Failures for CHIRPS, ERA5-Land, GPM IMERG and MODIS recorded as job failures
  with specific reasons.
- Idempotent re-runs proven on the boundary dataset.

Not happened:

- No Supabase Storage bucket — files live in the local object store. (Stage 03
  validated and loaded the boundaries into a project-local PostGIS cluster;
  Stage 04 processed the POWER and DEM files into validated period products in
  the same cluster. The hosted Supabase project is reachable but its schema has
  not been applied, so nothing is stored there.)
- No account created with any credential-requiring provider.
- No KMD request submitted.
- No dataset version approved or published.
- No aggregate, indicator, dashboard figure or forecast computed from the
  acquired files.
