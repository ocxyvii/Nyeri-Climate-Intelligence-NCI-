# NCI Geodata Validation Report — Stage 9

Date: 2026-11-29. Verified against the project-local PostgreSQL 16 + PostGIS 3.5
cluster and, read-only, the hosted Supabase project.

## 1. Boundary inventory

| Level | Rows | Notes |
| --- | --- | --- |
| County | 1 row in `counties`; the county geometry is stored in `admin_areas` | Nyeri County code `019` |
| Constituency | 6 | parented to the county |
| Ward | 30 | parented to constituencies |

`boundary_versions` holds 3 versions, and every administrative row references a
boundary version, so a geometry can be traced to the release it came from.
Source: geoBoundaries Kenya ADM1/ADM2/ADM3 (`gbopen-2026-11-02`), ingested with
per-file SHA-256 in `data/objects/nci-datasets/datasets/geoboundaries-ken/`.

## 2. Geometry validity

| Check | Result |
| --- | --- |
| `ST_IsValid` failures | **0** of 36 |
| Overlap share reported | 36 rows carry a non-null `overlap_share` |
| Ward area range | 6.54 – 462.79 km² |
| Rejected/repair records | `boundary_geometry_repairs` table present; no unrepaired geometry remains |

## 3. Coordinate reference systems

4 CRS definitions are registered. Stored geometries are EPSG:4326; area
calculations use a metric CRS rather than degrees. `nci_geo/crs.py` validates
declared CRS against known definitions and is covered by `test_geo_crs.py`.

## 4. Spatial indexing and query behaviour

| Metric | Value |
| --- | --- |
| GiST indexes | 9 |
| Bounding-box intersect, 36 rows | **Index Scan** using `admin_areas_geom_idx`, 13.9 ms execution, 104 shared buffers |
| Point-in-polygon and zonal paths | exercised by `test_geo_geometry.py`, `test_analytics_spatial.py`, `test_geo_api.py` |

`EXPLAIN (ANALYZE, BUFFERS)` confirms the spatial index is used for a
`ST_Intersects(geom, envelope)` filter; no sequential scan of `admin_areas`.

## 5. Map layer wiring

- `/api/geo/areas` prefers the Python geographic service (project database with
  boundaries loaded), then falls back to the Supabase view `map_admin_areas`.
- The response carries `meta.count`, `meta.level`, `meta.countyCode`,
  `meta.boundaryVersion` and a boundary attribution string, so a client can tell
  which source and version it received.
- Verified live: `200` with features (`Aguthi`, ward level) when the climate
  service is running; `200` with `count: 0`, `boundaryVersion: null` and an empty
  FeatureCollection when the service is stopped **and** the hosted store is empty.

## 6. Hosted project

Schema is applied (PostGIS 3.3 in the `extensions` schema, 9 GiST indexes,
`map_admin_areas` view present). The validated Nyeri edition was loaded on
2026-11-29 from the same derived files and SHA-256 recorded for the local load:

| Row set | Count |
| --- | --- |
| `admin_areas` | 36 (6 constituencies, 30 wards) |
| `counties` | 1 (Nyeri, code 019) |
| `boundary_versions` | 3 (county, constituency, ward) |
| Invalid geometries | 0 |
| `map_admin_areas` view | 37 rows |
| Registry | dataset `geoboundaries-ken` approved; version `gbopen-2026-11-02` recorded as **validated**, not approved, because no authorised approver exists on the hosted project |

Verified through a Next.js instance whose climate service read the hosted
database: `/api/geo/areas` returned `count=1` (county), `count=6`
(constituency) and `count=30` (ward), each with real geometry and a boundary
version id. The hosted map no longer renders empty.

## 7. Resolution disclosure

The UI states that climate values come from a NASA POWER point extraction of a
MERRA-2 grid cell, not from a gauge in a ward, and each indicator definition
carries `spatial_resolution`. Boundaries are far finer than the climate grid;
the platform does not resample the grid to imply ward-level measurements.

## 8. Findings

| # | Finding | Severity |
| --- | --- | --- |
| G1 | Hosted database had no boundaries (empty hosted map) | High — **resolved** 2026-11-29; see §6 |
| G2 | `geographic_layers`, `map_layers`, `raster_products` and `zonal_statistics` are empty, so map layer metadata is not served from the database | Medium |
| G3 | Ward geometry is third-party (geoBoundaries) and not verified against the official IEBC/county boundary gazette | Medium (institutional) |
| G4 | `/api/geo/areas` returns `200` with an empty collection when the primary source is down and the fallback is empty; `boundaryVersion: null` is the only signal | Low |

## 9. Conclusion

Local geodata is valid, indexed and traceable to a boundary version. The hosted
project needs its boundary load, and official boundary provenance requires
institutional confirmation before public use.
