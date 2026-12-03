# Data sources

The register of every source NCI has investigated, what its access route is, and
what actually happened when it was used. Machine-readable form:
`services/climate-api/nci_ingest/catalogue/sources.yaml`. Acquisition state is
never asserted in prose — it comes from `dataset_versions` and `dataset_assets`
after files are retrieved and checksummed.

- Register version: 1, last verified 2026-11-27.
- Connectors implemented: 11 (`services/climate-api/nci_ingest/connectors/`).
- Sources publicly reachable and acquired in Stage 02: 7 datasets from 5 providers.

## 1. Access classes

| Class | Meaning | Consequence |
| --- | --- | --- |
| `publicly_accessible` | No account, no licence click | Can be automated now |
| `registration_required` | Free account (e.g. NASA Earthdata) | Credentials server-side only |
| `credentials_required` | Account plus per-dataset licence acceptance | Token in worker environment; terms recorded |
| `formal_permission_required` | Institutional request or agreement | Blocking external dependency |
| `temporarily_unavailable` | Open in principle, unreachable when tested | Retry; no substitution with another product |
| `investigating` | Access route not yet confirmed | No download attempted |

## 2. Register

| ID | Source | Access class | Access check (2026-11-27) | Stage 02 outcome |
| --- | --- | --- | --- | --- |
| `geoboundaries-ken` | geoBoundaries gbOpen KEN ADM1/2/3 | publicly_accessible | API and GeoJSON downloads HTTP 200 | **Acquired** — 3 raw + 3 Nyeri derivatives; Stage 03 validation `valid_with_warnings`, PostGIS load pending database credentials |
| `nasa-power` | NASA POWER daily, MERRA-2 | publicly_accessible | Point API HTTP 200 for all 6 sites | **Acquired** — 6 series, 1991–2025 |
| `copernicus-dem-glo30` | Copernicus DEM GLO-30 | publicly_accessible | COG range requests HTTP 206 | **Acquired** — 2 tiles + county window |
| `soilgrids-v2` | ISRIC SoilGrids 2.0 | publicly_accessible | WCS 2.0.1 GetCoverage/DescribeCoverage HTTP 200 | **Acquired** — 6 coverages + 3 XML descriptors |
| `sentinel-2-l2a` | Sentinel-2 L2A via earth-search STAC | publicly_accessible | STAC search HTTP 200 | **Inventory only** — 100 scenes, no pixels |
| `sentinel-1-grd` | Sentinel-1 GRD via earth-search STAC | publicly_accessible | STAC search HTTP 200 | **Inventory only** — 100 scenes, no pixels |
| `noaa-gfs` | NOAA GFS 0.25° via NOMADS | publicly_accessible | Filter service HTTP 200 | **Acquired** — one cycle, hour 000, 4×3 grid |
| `chirps-v3` | CHIRPS v3.0 monthly, Africa | temporarily_unavailable | `data.chc.ucsb.edu` TCP connect timed out (>45 s, repeated) | **Failed, recorded** — no file, no claim |
| `era5-land` | ERA5-Land via CDS API | credentials_required | Not attempted: no `CDSAPI_TOKEN` | **Blocked with reason** |
| `gpm-imerg` | GPM IMERG V07, GES DISC | registration_required | Not attempted: no Earthdata credentials | **Blocked with reason** |
| `modis-vegetation` | MODIS MOD13Q1 v061 | registration_required | Not attempted: no Earthdata credentials | **Blocked with reason** |
| `srtm-30m` | SRTMGL1 v003 | registration_required | Not attempted: no Earthdata credentials | **Not acquired** (Copernicus DEM used instead) |
| `esa-worldcover` | ESA WorldCover 10 m v200 | publicly_accessible | COG range request HTTP 206 | **Verified, deferred** — 135 MB tile exceeds Stage 02 disk budget |
| `kmd-county-products` | KMD forecasts, advisories, station records | formal_permission_required | Not requested | **Not requested** |
| `kmd-enacts` | KMD/IRI ENACTS gridded climate | formal_permission_required | Not requested | **Not requested** |
| `kaop` | Kenya Agricultural Observatory Platform | investigating | No verified API or bulk route | **Not investigated further** |

## 3. Connector-to-source map

| Connector module | Catalogue IDs | Behaviour |
| --- | --- | --- |
| `geoboundaries.py` | `geoboundaries-ken` | Downloads ADM1/2/3, selects units by representative point inside the county, clips to the county outline, computes areas in UTM 37S (EPSG:32737) |
| `nasa_power.py` | `nasa-power` | One daily series per constituency representative point, 1991-01-01 to 2025-12-31, fill value −999 recorded |
| `copernicus_dem.py` | `copernicus-dem-glo30` | 1° COG tiles intersecting the window, plus a clipped county window GeoTIFF |
| `soilgrids.py` | `soilgrids-v2` | WCS GetCoverage for clay/phh2o/soc at 0–5 cm and 5–15 cm, with DescribeCoverage XML retained |
| `sentinel2_stac.py` | `sentinel-2-l2a`, `sentinel-1-grd` | STAC search, scene inventory retained as GeoJSON; pixels deliberately not downloaded |
| `noaa_gfs.py` | `noaa-gfs` | NOMADS subregion filter, one cycle, forecast hour 000 |
| `chirps.py` | `chirps-v3` | Monthly Africa GeoTIFF download |
| `credentialed.py` | `era5-land`, `gpm-imerg`, `modis-vegetation`, `srtm-30m` | Raises `AccessBlocked` with the exact missing credential and route; makes no request |

## 4. Sources deliberately not used

- **SRTM** — redundant with Copernicus DEM GLO-30 for the initial elevation layer;
  retained in the register for cross-checking later.
- **ESA WorldCover** — access verified, but a 135 MB global tile is the wrong
  acquisition shape when only the county window is needed. Deferred to Stage 06
  with a windowed COG read.
- **KMD and ENACTS** — the authoritative national sources, but they require a
  formal request and, typically, a data-sharing agreement. No scraping and no
  substitution with a reanalysis product labelled as observation.

## 5. Access rules enforced by the code

1. No connector invents an endpoint. Every URL is taken from the register and
   was exercised (or explicitly skipped) at the recorded date.
2. A missing credential raises `AccessBlocked` before any request; the job is
   recorded as failed with the credential and route named.
3. Rate limits and fair-use terms are respected with bounded retries, backoff and
   a configurable timeout (`NCI_HTTP_TIMEOUT`, `NCI_HTTP_RETRIES`).
4. Provider user-agent requirements are honoured; a 403 caused by the default
   Python user agent is not treated as "data unavailable".
5. Licences and attribution strings are stored per dataset and must be displayed
   wherever the data is shown.
