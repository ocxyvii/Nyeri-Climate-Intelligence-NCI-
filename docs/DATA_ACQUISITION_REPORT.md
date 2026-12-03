# Data acquisition report — Stage 02

Date of run: **27 November 2026** (UTC). Environment: the development
workstation (macOS, PostgreSQL 16.16 with PostGIS stubbed, local object store).
No Supabase project exists yet, so the registry was verified against a scratch
PostgreSQL instance and files were written to `data/objects/` instead of a
Supabase Storage bucket. Everything below was measured, not estimated.

## 1. Result

| Measure | Value |
| --- | --- |
| Datasets acquired and validated | 7 |
| Dataset versions | 7 (all `validated`, verdict `validated_with_warnings`) |
| Files stored | 27 (18 raw, 9 derived) |
| Total bytes | 127,361,581 (≈121.4 MiB) |
| Providers registered | 5 |
| Validation checks | 97 — 89 pass, 8 warning, 0 fail, 0 missing |
| Ingestion jobs | 12 — 8 `completed_with_warnings`, 4 `failed` |
| Sources that failed or were blocked | 4 (CHIRPS, ERA5-Land, GPM IMERG, MODIS) |
| Sources acquired as scene inventory only | 2 (Sentinel-2 L2A, Sentinel-1 GRD) |

A `failed` job is a recorded outcome, not a hidden one: CHIRPS timed out, ERA5
raised `AccessBlocked`, and one worker was interrupted mid-run and recovered.
No synthetic data was inserted into any dataset.

## 2. Datasets

| Dataset | Version | Coverage | Files | Bytes |
| --- | --- | --- | --- | --- |
| `geoboundaries-ken` | `gbopen-2026-11-02` | Kenya ADM1/2/3, Nyeri subset | 6 | 25,398,130 |
| `nasa-power-daily` | `1991-01-01-2025-12-31` | 6 constituency points, 76,704 site-days | 6 | 12,138,687 |
| `copernicus-dem-glo30` | `glo30-2021` | Tiles S01E036, S01E037 + county window | 3 | 89,043,738 |
| `soilgrids-v2` | `v2.0-2020` | 314×276 px window, 6 coverages | 9 | 468,376 |
| `sentinel-2-l2a` | `inventory-2025` | 100 scenes, 2025-01-02 → 2025-03-20 | 1 | 205,418 |
| `sentinel-1-grd` | `inventory-2025` | 100 scenes, 2025-01-01 → 2025-09-18 | 1 | 106,461 |
| `noaa-gfs-subset` | `gfs-20261127-00z` | 4×3 grid, 0.25°, hour 000 | 1 | 771 |

Licences recorded per dataset: geoBoundaries (ADM1 public domain, ADM2 CC BY 3.0
IGO, ADM3 CC BY 4.0), NASA open data, Copernicus DEM open with attribution,
SoilGrids CC BY 4.0, Copernicus Sentinel data (CC BY 3.0 IGO), NOAA/US open data.

## 3. File manifest

Every file below is stored at
`datasets/{slug}/{version}/{layer}/{filename}` in the `nci-datasets` store and
has its SHA-256 recorded in `dataset_assets.checksum_sha256`.

| Dataset | Layer | File | Bytes | SHA-256 |
| --- | --- | --- | --- | --- |
| geoboundaries-ken | raw | geoBoundaries-KEN-ADM1.geojson | 7,955,858 | `5daff5ae86c21c1b1ade354d03e33941cb248e67f460c5d74aaa4290a4bc6112` |
| geoboundaries-ken | raw | geoBoundaries-KEN-ADM2.geojson | 10,888,579 | `5aad558bf35bbd549efe5c29195f06a5cf7815054cb67d8c019a7ec0c1c7960e` |
| geoboundaries-ken | raw | geoBoundaries-KEN-ADM3.geojson | 5,628,049 | `904690cd7680e0ae99eb812955c23650b037476bb42e6aea7ba3cb2173b843cf` |
| geoboundaries-ken | derived | nyeri-adm1.geojson | 145,827 | `0ef344ced83daca1a0a875696d5b5272fb83556b1b2022b424c216c202a97f21` |
| geoboundaries-ken | derived | nyeri-adm2.geojson | 361,350 | `f0ad3d4fdf2c215e748df9a457516ce7920029652d10b89912cac72e8eba42d3` |
| geoboundaries-ken | derived | nyeri-adm3.geojson | 418,467 | `8dd5b47f77f39ee85024515e1a44ec2f980295d2887758e8009077e4365457c0` |
| nasa-power-daily | raw | nasa-power-daily-kieni.json | 2,024,627 | `8da4396527964c492db74121faf4d485133e446c38317d849c61e82dac85ab1d` |
| nasa-power-daily | raw | nasa-power-daily-mathira.json | 2,022,757 | `c96c4f781c08cbed4f33c8c7c23f38c90caac56d8e92c8cad40b8a3c52b68489` |
| nasa-power-daily | raw | nasa-power-daily-mukurweni.json | 2,022,757 | `5f23845abd38ae620b4676eed0b4b745db9431578abb8131c088cb93d2ccaeb3` |
| nasa-power-daily | raw | nasa-power-daily-nyeri-town.json | 2,022,848 | `f2ded517ac1595881b5365393275969644bf6c61f3691dfef37bcc658c038c0a` |
| nasa-power-daily | raw | nasa-power-daily-othaya.json | 2,022,849 | `cd115b6d005eb8e1ba2e94689940013fecbfc907715f7c65f882af3c4c578830` |
| nasa-power-daily | raw | nasa-power-daily-tetu.json | 2,022,849 | `4e04b629787ba2495cc705e8d9b57b5820c5a0b820ae3ec0f8bcd82d65201005` |
| copernicus-dem-glo30 | raw | Copernicus_DSM_COG_10_S01_00_E036_00_DEM.tif | 38,630,504 | `7dafec3ed79d8d318ca76e0432bf1627c26f8bbe207303075998560ea9404d6f` |
| copernicus-dem-glo30 | raw | Copernicus_DSM_COG_10_S01_00_E037_00_DEM.tif | 40,188,741 | `fd1a13c4ccab36f4a7d80466c5ea3348a007b6a18d95842db11303d28dd30146` |
| copernicus-dem-glo30 | derived | nyeri-dem-30m-window.tif | 10,224,493 | `9bf8d17f7c13e896541db5cff66c3ed4ed1a40c8c01c101cb57b9e11388f192a` |
| soilgrids-v2 | raw | soilgrids-clay-describe.xml | 2,531 | `1f2f2709707cd02b0663ee2719711c6fa55efeb93efc9d94109f7092b3096ff1` |
| soilgrids-v2 | raw | soilgrids-clay_0-5cm_mean.tif | 86,783 | `f6011cfbb74524860722b9238e8d9c985d07a464b17411a9ae9eb3b5ecf4ed88` |
| soilgrids-v2 | raw | soilgrids-clay_5-15cm_mean.tif | 86,662 | `b495633d9ff3610c0cfdd372666bb1628c126baedafc892031f1c88232156415` |
| soilgrids-v2 | raw | soilgrids-phh2o-describe.xml | 2,535 | `967770398980215524e116d8e9a8c6901202f8072a07b709a99430530026012e` |
| soilgrids-v2 | raw | soilgrids-phh2o_0-5cm_mean.tif | 34,802 | `907f665f9309054545867f0e92e10609a5fab8e7328a19cf90e8a547d271869b` |
| soilgrids-v2 | raw | soilgrids-phh2o_5-15cm_mean.tif | 34,724 | `1beee1c9ad1aa7a0ff493b13240ff80c704c57f0de9cfcc56d7bf3e52c28bd93` |
| soilgrids-v2 | raw | soilgrids-soc-describe.xml | 2,527 | `c1fd62b64e5496f58eb2c7d5f89cb85ddf73fee9362f792f0249edf2913c92e1` |
| soilgrids-v2 | raw | soilgrids-soc_0-5cm_mean.tif | 112,740 | `18d6875b19d0053997c022e6f81b21e8157c5fdc099edcbba851cd452fe8413d` |
| soilgrids-v2 | raw | soilgrids-soc_5-15cm_mean.tif | 105,072 | `37cb9f3b116761d3563381cfe26e06591d5586a688abc12ad5409ac736862b68` |
| sentinel-2-l2a | raw | sentinel-2-l2a-inventory-2025.geojson | 205,418 | `3923f84b0e69ed0e961c0dcff9cff2f813120494819c46bb3d1c1d11ced69e39` |
| sentinel-1-grd | raw | sentinel-1-grd-inventory-2025.geojson | 106,461 | `893d7a0715387e81e3fcc1b6fae80a5aa2d6bef94067d24b9922dcb92bc7e5bd` |
| noaa-gfs-subset | raw | gfs-0p25-20261127-00z-f000.grib2 | 771 | `2716122a80a2284d2425a1532aa1df66d8488b0f8e0b04f74f02a6cff445ba74` |

## 4. Validation

97 checks ran across the seven versions. None failed and none were skipped.

| Status | Count | Meaning |
| --- | --- | --- |
| pass | 89 | file presence, magic-byte format detection, parseability, checksum computation, extent/CRS/units sanity |
| warning | 8 | recorded limitation, not a defect to hide |
| fail | 0 | — |
| missing | 0 | — |

The eight warnings, verbatim from `quality_reports`:

1. `copernicus-dem-glo30` — `coverage.equator_sliver`: the county outline extends
   0.010° north of the equator; the N00 tiles are not acquired.
2. `geoboundaries-ken` — `boundary.ward_overshoot`: some wards extend beyond the
   county outline; the derived layer is clipped and the clipping ratio recorded.
3. `nasa-power-daily` — `scientific.representativeness`: POWER values are
   MERRA-2 model estimates for a grid cell, not station observations.
4. `noaa-gfs-subset` — `product.status`: global NWP reference output, not an NCI
   forecast and not validated for Nyeri.
5. `sentinel-1-grd` — `inventory.pixels_not_acquired`: scene inventory only.
6. `sentinel-2-l2a` — `inventory.pixels_not_acquired`: scene inventory only.
7. `soilgrids-v2` — `scientific.representativeness`: 250 m model predictions with
   published uncertainty, not field measurements.
8. `soilgrids-v2` — `scientific.units`: integer scaling is documented but was not
   applied; raw integers are retained unconverted.

## 5. Failures and blocks (recorded, not concealed)

| Source | Outcome | Evidence |
| --- | --- | --- |
| CHIRPS v3.0 | `failed` — `DownloadError` | `data.chc.ucsb.edu` TCP connect timed out after 14–45 s on repeated attempts; no file existed to store |
| ERA5-Land | `failed` — `AccessBlocked` | No `CDSAPI_TOKEN`; the connector refused to make a request and named the account and licence step required |
| GPM IMERG | not attempted | No NASA Earthdata credentials |
| MODIS MOD13Q1 | not attempted | No NASA Earthdata credentials |
| ESA WorldCover | verified, deferred | 135 MB tile larger than the remaining disk budget; windowed COG read is a Stage 06 task |
| One interrupted worker | recovered | Job stuck in `processing`; `nci-ingest recover` marked it `failed` with a reason rather than leaving it "running" |

## 6. Geographic quality assurance

Computed with Shapely/PyProj from the acquired geometry; methodology and numbers
are stored in the version's `coverage` and `processing` records.

- Nyeri county area: **3,335.59 km²** (UTM 37S) against a published **3,325 km²**
  — a **+0.32 %** difference, attributable to generalisation and to the
  definition of the county outline, not to a coordinate error.
- Hierarchy: 1 county → **6 constituencies** (ADM2) → **30 wards** (ADM3),
  record count 37.
- **The ADM2 layer is not the eight sub-counties.** The provider labels ADM2
  "sub-county"; the unit names are Kieni, Mathira, Mukurwe-ini, Nyeri Town,
  Othaya and Tetu — constituencies. NCI relabels them and records that
  sub-county boundaries are still unavailable pending an authoritative source.
- Units that overshoot the county outline are retained in the raw file and
  clipped only in the derived layer. Clipped/parent area ratios: 0.9885 (ADM2),
  0.9889 (ADM3).
- County bbox from ADM1: `[36.601151, −0.643567, 37.307785, 0.009813]`.

## 7. Known coverage and scientific limits

- **DEM:** both tiles are south of the equator (`S01`); the county's 0.010°
  northern sliver has no elevation data. Tile-wide elevation statistics (min
  1,551 m, max 4,000 m, mean 2,323 m) include Mt Kenya and are **not** a county
  mean. The DEM is a surface model, not bare earth.
- **NASA POWER:** one MERRA-2 grid cell per constituency representative point,
  not a station and not a ward average. Seven variables, daily, with −999 fill
  values retained as reported.
- **SoilGrids:** three properties at two depths over a 314×276 px window; raw
  integers are stored unscaled until DescribeCoverage scaling is confirmed in a
  test. Values are model predictions with uncertainty.
- **Sentinel-1/2:** inventories of scene footprints only. No pixels, no indices,
  no cloud masking. They prove availability, nothing about surface conditions.
- **GFS:** one analysis field on a 4×3 grid, retained as a decoding fixture and
  reference. It is not a forecast product.
- **CHIRPS:** no rainfall time series exists. Rainfall products therefore remain
  unavailable, and the platform says so.

## 8. Reproducibility

```bash
# 1. Schema on a scratch PostgreSQL instance (PostGIS stubbed)
bash scripts/verify-schema.sh

# 2. Environment
cd services/climate-api
python3 -m venv .venv && .venv/bin/pip install -e ".[dev,ingestion]"
export NCI_DATABASE_URL=postgresql://...   # any PostgreSQL with the migrations applied
export NCI_DATA_ROOT=../../data

# 3. Acquisition, one source at a time
.venv/bin/nci-ingest sources
.venv/bin/nci-ingest run --source geoboundaries-ken
.venv/bin/nci-ingest run --source nasa-power
.venv/bin/nci-ingest run --source copernicus-dem-glo30
.venv/bin/nci-ingest run --source soilgrids-v2
.venv/bin/nci-ingest run --source sentinel-2-l2a
.venv/bin/nci-ingest run --source sentinel-1-grd
.venv/bin/nci-ingest run --source noaa-gfs
.venv/bin/nci-ingest recover --older-than 30
.venv/bin/nci-ingest report
```

Idempotency was exercised by re-running `geoboundaries-ken`: dataset, version
and asset counts were unchanged (7 versions, 27 assets, 5 providers) while a new
job row recorded the attempt. Re-running does not duplicate data.

Reproduction caveat: the STAC and NOMADS products are moving targets. A later
run will produce different scene inventories and a different GFS cycle; the
version labels record which cycle and window were used.

## 9. What this does not establish

- No Supabase project exists: the registry was written to a scratch PostgreSQL
  database, and files went to the local object store, not `nci-datasets` in
  Supabase Storage.
- PostGIS is not installed on this machine. Geometry columns and GiST indexes
  were stubbed as `text` for schema verification. Stage 03 validated the
  boundary edition and wrote the loader and geospatial migration, but the
  geometry is still **not** loaded into `counties`/`admin_areas`: no
  `NCI_DATABASE_URL` was supplied and the hosted project has no schema. See
  `docs/STAGE_03_REPORT.md`.
- No zonal aggregate, indicator, dashboard value or forecast has been computed
  from these files. Acquisition is not analysis.
- No dataset version has been `approved` or `published`. Every version is in
  `validated` state pending scientific review.
- The CHIRPS failure is an environment/network failure, not a statement that the
  product is unavailable in general. It must be retried from a network that can
  reach `data.chc.ucsb.edu`.
