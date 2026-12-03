# NCI Provider Access and Licensing

**Checked:** 1 December 2026 (Africa/Nairobi) with `curl` from the project host, using a descriptive NCI user agent.

This document records what access actually exists. A source is only listed as usable when an authorised, documented route returned data. Nothing here describes a scrape of a protected service, and no access control was bypassed.

---

## 1. Kenya Meteorological Department

### What was checked

| URL | Result | Interpretation |
| --- | --- | --- |
| `https://meteo.go.ke/` | HTTP 200, `text/html` | Public website |
| `https://meteo.go.ke/our-products/county-forecasts/` | HTTP 200, `text/html` | County forecasts published as web pages |
| `https://kmddl.meteo.go.ke/` | connection failed (no response on 443) | The Maproom host does not answer on HTTPS |
| `http://kmddl.meteo.go.ke:8081/SOURCES/.KMD/` | HTTP 200, `text/html` (after a 301 to the directory) | KMD/ENACTS Data Library (Ingrid) is reachable over plain HTTP |

The Data Library directory lists KMD/ENACTS dataset families (`Kenya_v00` … `Kenya_v04`, `Forecast`) and states its own last update. Its ENACTS documentation describes merged station–satellite products at 0.05° for rainfall (daily from 1981) and temperature (daily from 1974), with reported gaps in updates.

### What that means for automation

- **There is no documented public JSON/REST API for KMD county forecasts, warnings, seasonal outlooks or agro-met bulletins.** The products are HTML pages and PDFs.
- The KMD Data Library is a public Ingrid interface. It is technically reachable, but using it for automated acquisition would require verifying KMD's terms and the stability of that interface; that verification has not been done, so **no KMD ingestion is implemented**.
- Station-level climate data is obtained through KMD's **eCitizen** request process (`kmd.ecitizen.go.ke`) — an application, not an API. KMD's own *State of the Climate in Kenya* report describes this route. Requests are reviewed and may be paid.
- Consequently `forecast_sources.kmd-official` remains `not_requested`, and the dashboard states that no official forecast is integrated.

### Supported route for official products

Until KMD provides a documented feed or an institutional agreement is signed:

1. An authorised NCI administrator downloads the published county forecast, warning or bulletin.
2. The platform records the document, its source URL, publication time and validity period.
3. Any extract is labelled as an official KMD product and retains attribution.

Document ingestion with provenance is the correct design here; scraping is not.

---

## 2. Open-Meteo

| Item | Finding |
| --- | --- |
| Endpoint | `https://api.open-meteo.com/v1/forecast` |
| Authentication | None |
| Documented | Yes — `https://open-meteo.com/en/docs` |
| Terms | Free for non-commercial use; commercial use requires a paid plan. Data licensed CC BY 4.0 with attribution |
| Attribution shown | "Weather data by Open-Meteo.com (CC BY 4.0)" on the forecast page and in the API response |
| Models | `best_match` (Open-Meteo selection, may be ECMWF IFS or ICON); the requested model is stored and displayed |
| Rate behaviour | Not rate-limited in this configuration (one request per hour); 429 is retried with backoff |

**Labelling rule enforced in the UI:** Open-Meteo output is a model forecast on the provider's grid. It is not an observation, not a station reading, and not a KMD product.

**Commercial-use note:** if NCI is operated commercially, an Open-Meteo paid subscription is required by their terms. That decision belongs to the operator; the code does not assume a paid tier.

---

## 3. NASA POWER

| Item | Finding |
| --- | --- |
| Endpoint | `https://power.larc.nasa.gov/api/temporal/daily/point` |
| Authentication | None |
| Documented | Yes — POWER API v2 |
| Licence | NASA open data; attribution requested, no warranty |
| Product | MERRA-2 reanalysis, grid cell |
| Latency observed | Values for 21–26 November 2026 published; 27–30 November returned `-999` on 1 December |
| Rate behaviour | Point requests spaced 0.6 s in the worker |

POWER values are stored as `value_kind = 'reanalysis'` and labelled as a grid-cell sample, never as a station observation.

---

## 4. Sources evaluated but not integrated

| Source | Access status | Reason not integrated |
| --- | --- | --- |
| GPM IMERG (`gpm.nasa.gov/data/imerg`) | Earthdata login required for most products | No credentials configured; also large volume with no raster store in the live path |
| CHIRPS v3 (`chc.ucsb.edu/data/chirps3`) | Public downloads, but the product is distributed as large GeoTIFF/NetCDF | Connector exists in `nci_ingest`; not scheduled. A live integration needs a raster pipeline decision first |
| ECMWF open data | Free under ECMWF licence, but requires GRIB handling and enrolment for some products | Not acquired; Open-Meteo is used as the numerical forecast source instead |
| Copernicus CDS / ERA5-Land | Account + API token | No token configured (`AccessBlocked` is raised before any request) |
| Copernicus Data Space / Sentinel-2 | OAuth client credentials | No credentials; imagery not acquired, so no NDVI is computed |
| MODIS vegetation | Earthdata login | No credentials |
| NOAA GFS | Public NOMADS | One analysis file held, not scheduled; no forecast horizon |
| SoilGrids | Public | One static file held, unregistered |

Every credentialed connector in `nci_ingest` raises `AccessBlocked` when its token is missing; none falls back to a mock.

---

## 5. Attribution currently displayed

| Provider | Attribution | Where |
| --- | --- | --- |
| Open-Meteo | Weather data by Open-Meteo.com (CC BY 4.0) | Forecast page source line; `/live/forecast` response |
| NASA POWER | NASA POWER (NASA Langley Research Center) | Forecast page POWER panel; `/live/providers` |
| geoBoundaries | geoBoundaries (William & Mary geoLab), CC BY 4.0 | Map page |

---

## 6. What NCI must never do with these sources

- Present a model forecast as an official KMD forecast or warning.
- Present a grid-cell value as a measurement at a ward, farm or household.
- Store a provider fill value (`-999`) or a null as a zero measurement.
- Scrape KMD pages or use the Data Library without confirming KMD's terms.
