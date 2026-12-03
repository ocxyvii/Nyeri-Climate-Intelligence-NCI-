# Geospatial architecture

Stage 03 establishes NCI's geographic engine: validated administrative
geography in PostGIS, a reusable spatial processing layer, a read-only spatial
API and a map that draws only what the database has approved.

## 1. Principles

1. **No invented geography.** County, constituency and ward geometry, names and
   identifiers come from a documented source. Where the source lacks a value
   (ward codes, sub-counties) the value is absent, not guessed.
2. **Provenance follows the polygon.** Every boundary row references the
   edition (`boundary_versions`) and, through it, the checksummed dataset
   version from Stage 02.
3. **Storage CRS is EPSG:4326; measurement CRS is EPSG:32737.** No stored area
   or distance is computed in degrees.
4. **The map shows validated layers only.** A layer appears when it is
   published, not when its table exists.
5. **Resolution travels with the number.** Every zonal statistic records the
   source resolution and the valid-pixel coverage.
6. **Geography is data, not code.** A county is a row plus a reference entry; a
   level is an enum value; a layer is a register entry.

## 2. Layers of the system

```
┌─────────────────────────────────────────────────────────────────────┐
│ Presentation   app/page.tsx → components/nyeri-map.tsx              │
│                components/map/admin-boundary-map.tsx (MapLibre)     │
├─────────────────────────────────────────────────────────────────────┤
│ Next.js API    /api/geo/areas, /api/geo/layers  (anon key + RLS)    │
├─────────────────────────────────────────────────────────────────────┤
│ FastAPI        /geo/counties, /geo/areas, /geo/point,               │
│                /geo/intersections, /geo/layers, /geo/rasters,       │
│                /geo/zonal-statistics          (nci_geo.api)        │
├─────────────────────────────────────────────────────────────────────┤
│ Python         nci_geo.boundaries (validate, hierarchy, simplify)   │
│                nci_geo.raster     (metadata, zonal statistics)      │
│                nci_geo.store      (idempotent writes)               │
│                nci_geo.service    (bounded reads)                   │
├─────────────────────────────────────────────────────────────────────┤
│ PostgreSQL     counties, admin_areas, boundary_versions,            │
│ + PostGIS      geographic_layers, raster_products,                  │
│                zonal_statistics, map_layers, crs_definitions        │
│                views: map_counties, map_admin_areas                 │
├─────────────────────────────────────────────────────────────────────┤
│ Object store   raw GeoJSON, GeoTIFF, NetCDF, GRIB (never in the DB) │
└─────────────────────────────────────────────────────────────────────┘
```

## 3. Database entities and why they exist

| Entity | Justification |
| --- | --- |
| `counties`, `admin_areas` | One home for administrative geography; already existed in Stage 01, extended rather than duplicated |
| `boundary_versions` | An edition is the unit of provenance, validation and approval; historical editions must survive |
| `boundary_geometry_repairs` | A repair is a transformation of authoritative data and must be reproducible and visible |
| `crs_definitions` | The CRS strategy is queryable, and a geometry cannot name an unregistered SRID |
| `geographic_layers` | Catalogue for terrain, soil, land cover, satellite and derived layers without one generic geometry table |
| `raster_products` | Raster metadata and footprints; payloads stay in object storage |
| `zonal_statistics` | Area-weighted summaries with method, resolution, coverage and pixel counts |
| `map_layers` | The publish contract: legend, units, period, attribution, limitations, ramp type |

There is no generic "features" table. Rasters are not stored as PostGIS rasters:
a 30 m DEM over Nyeri is 24 MB of float32 before compression, and range reads
from a COG are cheaper and more portable than database raster tiles.

## 4. Coordinate reference systems

See `docs/COORDINATE_REFERENCE_SYSTEMS.md`. Summary:

| Role | EPSG | Use |
| --- | --- | --- |
| Storage | 4326 | all geometry |
| Web | 3857 | basemap display only |
| Metric | 32737 (UTM 37S) | area, distance, intersection, weighting |
| Equal-area | 6933 | reserved for cross-zone comparison |

## 5. Administrative geography

See `docs/ADMINISTRATIVE_BOUNDARIES.md`. Summary:

- Source: geoBoundaries gbOpen 2026-11-02, 1 + 6 + 30 features.
- ADM2 is the six **constituencies**; ADM3 is the 30 **wards**. The enum gained
  `constituency` rather than mislabelling ADM2 as `sub_county`.
- Validation: `valid_with_warnings`. No invalid geometry, no overlaps, no
  duplicates, no repairs.
- Wards cover 98.89% of the county; 37.16 km² adjacent to the county edge is
  uncovered and documented.
- 7 of 30 ward→constituency assignments fall below 95% area agreement; assigned
  by majority and flagged, with Mahiga (59.8%) and Ruguru (71.2%) the material
  disagreements.
- No sub-county layer and no official ward codes exist in the source.

## 6. Spatial services

| Service | Contract |
| --- | --- |
| Boundary validation | `nci_geo.boundaries.build_bundle` → checks + report + normalised layers |
| Boundary load | `GeoStore.load_boundaries` → one transaction, idempotent, refuses invalid |
| Point lookup | `geo_admin_area_at_point` (boundary-inclusive) and `…_containing_point` (interior) |
| Hierarchy | `geo_admin_children`, `geo_admin_descendants`, `geo_county_admin_areas` |
| Intersection | `geo_admin_areas_intersecting` with share per area |
| Raster metadata | `nci_geo.raster.inspect_raster` → grid, CRS, bands, footprint, COG flag |
| Zonal statistics | `nci_geo.raster.zonal_statistics` → area-weighted statistics + coverage |
| Registration | `GeoStore.upsert_layer / upsert_raster_product / upsert_zonal_statistics / upsert_map_layer` |

Long-running work (boundary load, raster registration, zonal computation) runs
through `nci-geo` on the command line, using the same registry and job tables as
Stage 02. No HTTP handler computes statistics.

## 7. API

FastAPI, prefix `/geo`, documented at `/docs` outside production. Responses are
bounded (`limit ≤ 500`), coordinates and bounding boxes are validated before
SQL, bboxes are capped at 10 degrees, and intersection payloads at 2,000
vertices. Errors are structured: `404` not found, `422` invalid input, `503`
datastore unavailable.

The Next.js routes serve the map: they read the views with the anon key so RLS
applies, and return `503 geography_not_loaded` when the schema is absent.

## 8. Map

`components/map/admin-boundary-map.tsx` is a reusable component configured by a
county code and a level list. Nyeri is a wrapper. Styling and ramps come from
`lib/map-style.ts`; no page defines its own colours. Full detail in
`docs/MAP_SERVING_ARCHITECTURE.md`.

## 9. Performance

- 37 features, ~0.9 MB of GeoJSON; no tile server.
- GiST indexes on `geom`, `geom_display`, `bbox`, `footprint`; btree on
  `(county_id, level)` and `parent_id`.
- Every spatial predicate is index-friendly (`&&` before the predicate).
- Display geometry is simplified once, not per request.
- Route responses are cached for 10 minutes.

Measured on the project-local PostgreSQL 16 + PostGIS 3.5 cluster with the 37
validated features loaded (18 MB database, warm session):

| Query | Plan | Execution |
| --- | --- | ---: |
| `geo_admin_area_at_point(36.95, -0.42, 'ward')` | function scan → GiST `&&` + `st_covers` | 0.52 ms |
| `geo_admin_children(constituency)` | `admin_areas_parent_idx` | 2.9 ms |
| `geo_admin_areas_intersecting(0.05° box, 'ward')` | GiST `&&` + `st_intersects` | 12.3 ms |
| `map_admin_areas where level = 'ward'` | sequential scan (36 rows) + county pkey | 11.8 ms |

At this volume the planner correctly prefers a sequential scan for a bare
`level` filter; `admin_areas_county_level_idx` is used when the county is also
named (2.1 ms for all wards in Nyeri). Cold first calls cost 40–110 ms because
PROJ initialises per backend. Full output in `docs/STAGE_03_REPORT.md` §17.

## 10. Security

RLS on every geographic table; public read only for current, valid editions and
published layers; raster storage paths restricted to staff; writes restricted to
`system_admin`; audit trigger on geometry changes; one `SECURITY DEFINER`
function (trigger-only, `search_path` pinned, `EXECUTE` revoked). Details in
`docs/POSTGIS_SCHEMA.md` §6.

## 11. What is implemented and what is blocked

| Component | State |
| --- | --- |
| Boundary validation pipeline | implemented, run on the real files |
| Boundary load into PostGIS | implemented and **run** on the local cluster: 36 areas, 37 map rows, 0 invalid, 0 repairs. Not loaded into the hosted project |
| Migration + schema | applied for real on PostgreSQL 16 + PostGIS 3.5 (31 tables, 9 GiST indexes, 63 policies) |
| Spatial functions | executed on real geometry: point lookup, children, descendants, intersecting, metric area |
| Python processing (validation, hierarchy, raster, zonal) | implemented and tested on real Nyeri files |
| FastAPI `/geo` endpoints | implemented, contract-tested with a stub service |
| Next.js map routes | implemented; the hosted project returns `503 geography_not_loaded` until its schema is applied |
| Map component | implemented; renders the error state against the hosted project, which has no geography |
| Raster registration | implemented; DEM metadata read successfully; not registered |
| Zonal statistics | implemented and tested on the DEM; no statistic published |

## 12. Risks

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Source ward/constituency disagreement | Misleading ward-to-constituency claims | Majority assignment, stored share, published caveat |
| 1.11% uncovered county area | Aggregates not county-complete | Coverage reported per polygon; no gap-filled assignment |
| Coarse grids over complex terrain | A county mean hides the elevation range | Resolution and coverage stored; sub-county aggregates later |
| Boundary edition change | Broken time series | Versioned editions; no silent recomputation |
| No approval UI | Approval is operator-driven | CLI records approver; UI in the institutional release |
