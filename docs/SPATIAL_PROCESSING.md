# Spatial processing

Implementation: `services/climate-api/nci_geo/`. Tests:
`services/climate-api/tests/test_geo_*.py`.

## 1. Pipeline

```
raw GeoJSON (immutable)
   └─ boundaries.build_bundle
        ├─ _read_collection      read + CRS declaration check
        ├─ _to_area              validate → repair (recorded) → MultiPolygon
        ├─ checks                types, duplicates, repairs, containment,
        │                        coverage, overlaps, hierarchy, parentless
        ├─ _assign_parents       metric overlap → majority parent + share
        └─ simplify_for_display  60 m display derivative
   └─ store.load_boundaries      one transaction:
        boundary_versions (county/constituency/ward) → counties → admin_areas → repairs
```

Validation never writes. Loading refuses an `invalid` bundle.

## 2. Geometry validation

`validate_geometry` reports, without raising:

| Condition | Reported as |
| --- | --- |
| Null | `is_null`, reason "geometry is null" |
| Empty | `is_empty` |
| Self-intersection / ring error | Shapely `explain_validity` message |
| Non-polygonal type | `unexpected_geometry_type` |
| Multi-part | `part_count` |

## 3. Repair policy

A repair happens only for an invalid geometry, and never silently:

1. the original file is untouched;
2. errors, original type and a SHA-256 of the original geometry are recorded;
3. `shapely.make_valid` is tried first (area-preserving), then `buffer(0)`;
4. only a valid polygonal result is accepted;
5. the method and the metric area delta are stored;
6. a geometry that cannot be repaired aborts the load.

Current edition: zero repairs.

## 4. Area and distance

Always `ST_Area(ST_Transform(geom, 32737))` or the Python equivalent. A null,
empty or zero-area geometry raises rather than returning `0.0`, because zero is
a plausible measurement and would hide a defect.

## 5. Point-in-polygon

`geo_admin_area_at_point(lon, lat, level)`:

- validates ranges (`-180..180`, `-90..90`) before touching geometry;
- `ST_Covers` — a point exactly on a boundary belongs to every polygon that
  touches it;
- deterministic tie-break: smallest metric area, then lowest id;
- returns the distance to the polygon boundary in metres, so a caller can see
  that a point is metres from an edge;
- `geo_admin_area_containing_point` applies the stricter `ST_Contains`
  (interior only) when a boundary point must not be assigned.

The policy is documented in the function comment and in `POSTGIS_SCHEMA.md`.
No caller gets an arbitrary assignment.

## 6. Spatial relationships

Implemented in SQL where the data lives, in Python where the analysis needs it:

| Operation | Where | Use |
| --- | --- | --- |
| `ST_Covers` / `ST_Contains` | SQL | point lookup |
| `ST_Intersects` + `ST_Intersection` | SQL, Python | area intersection, coverage |
| `ST_Union` | Python (`unary_union`) | coverage gap |
| `ST_Area`, `ST_Distance`, `ST_Boundary` | SQL, Python | measurement |
| `ST_Transform` | SQL, Python | explicit reprojection |
| `ST_SimplifyPreserveTopology` equivalent | Python `simplify(..., preserve_topology=True)` | display geometry only |

## 7. Raster metadata

`raster.inspect_raster` reads the file, not the catalogue entry:

- CRS is required; a raster without one raises `RasterError`;
- resolution is computed geodesically for a geographic CRS and reported in
  metres;
- the footprint comes from the outer envelope of valid data where a no-data
  value exists, otherwise the full extent (an honest "no idea where data stops");
- COG detection inspects the header (`LAYOUT=IFDS_BEFORE_DATA`) and tiling, not
  the file extension.

Measured on `nyeri-dem-30m-window.tif`: 2545 × 2354, 1 band float32, EPSG:4326,
no no-data value, 30.0 m resolution, deflate-compressed tiled GeoTIFF, **not** a
COG (no overviews, header layout not COG), bounds `36.601, -0.6439, 37.3079, 0.0100`.

## 8. Zonal statistics

`raster.zonal_statistics(path, polygon, band=1, stats=…)`

Method:

1. the polygon is transformed into the raster's CRS;
2. a window is read with a one-pixel pad, masked by the no-data value;
3. interior pixels (centre inside the polygon) get weight 1;
4. boundary pixels (`all_touched` minus interior) get their **exact overlap
   fraction** from a Shapely intersection in the pixel grid;
5. statistics are weighted by those fractions;
6. `coverage_pct` is the valid weight divided by the total intersecting weight;
7. `source_resolution_m`, `covered_area_km2` and the method string are returned
   with the numbers.

Reported measures: mean (weighted), sum, weighted sum, median (unweighted —
stated in `method_notes`), minimum, maximum, standard deviation (weighted),
valid and no-data pixel counts, coverage.

Refusals:

- non-polygon input;
- a polygon that does not overlap the raster;
- more than 200,000 boundary pixels (run it in the worker, not a request);
- unsupported statistic names.

The output never claims more precision than the source: a 30 m DEM gives a
30 m summary, and a 0.05° rainfall grid would give a ~5.5 km summary. The
resolution travels with the statistic into `zonal_statistics.source_resolution_m`.

## 9. Boundary hierarchy

Assignment is by measured majority area, because the source has no parent
identifier. Thresholds are constants in `nci_geo/boundaries.py`:

- `< 95%` → `ambiguous`, reported;
- `< 50%` → edition `invalid`, load refused;
- one parent per ward, no unparented ward.

See `docs/ADMINISTRATIVE_BOUNDARIES.md` §4 for the seven ambiguous assignments.

## 10. Reproducibility

Every load records, in `boundary_versions.processing_history` and
`validation_report`: tool names, check outcomes, display tolerance, repair
count, and the source file paths with SHA-256s in the registry. Raster and zonal
rows record `processing_version` and `tool_versions` (library versions).
Re-running a load is idempotent on `(county_id, level, name)` and
`(raster_product_id, admin_area_id, variable, method, period_start, period_end)`.

## 11. What is deliberately missing

- No raster is written into PostGIS. Geometry stays in the database, raster
  payloads stay in object storage.
- No zonal statistic is computed inside an HTTP request.
- No resampling to a common grid: that is an analysis decision for Stage 04+ and
  must name its method.
- No flood, drought or vegetation index is computed. The infrastructure exists;
  the science does not yet.
