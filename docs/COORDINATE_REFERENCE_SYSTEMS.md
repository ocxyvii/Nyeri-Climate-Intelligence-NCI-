# Coordinate reference systems

The CRS strategy is stored as data in `public.crs_definitions` and implemented
in `services/climate-api/nci_geo/crs.py`. A geometry cannot reference an
unregistered SRID: `counties`, `admin_areas`, `boundary_versions` and
`raster_products` all carry a foreign key to the register.

## 1. The four roles

| Role | EPSG | Name | Unit | Used for |
| --- | ---: | --- | --- | --- |
| Geographic storage | 4326 | WGS 84 | degree | Every stored geometry; GeoJSON; interchange |
| Web mapping | 3857 | WGS 84 / Pseudo-Mercator | metre | Basemap tile display only |
| Metric analysis | 32737 | WGS 84 / UTM zone 37S | metre | Area, distance, intersection share, zonal weighting |
| Equal-area (reserved) | 6933 | EASE-Grid 2.0 Global | metre | Multi-county comparisons across UTM zones |

EPSG:4326 is canonical. No table stores a measurement computed from degrees.
`counties.area_km2` and `admin_areas.area_km2` are always written together with
`area_crs_srid = 32737`.

## 2. Why UTM 37S for Nyeri

- UTM zone 37 spans 36°E–42°E; Nyeri lies between 36.601°E and 37.308°E and
  between 0.644°S and 0.010°N, comfortably inside the zone.
- The southern hemisphere code is 32737 (`32700 + 37`), not 32637. Using the
  northern code would mirror northing values and silently corrupt distances.
- Scale distortion inside one UTM zone is below 0.1% for area, which is well
  under the boundary-generalisation error of the source (the county measures
  3,335.59 km² against a published 3,325 km², +0.32%).
- UTM is conformal, not equal-area. For area statistics within Nyeri the error
  is immaterial; for comparisons spanning several UTM zones, EPSG:6933 is
  registered for that purpose and must be named in the result.

`crs.utm_epsg(lon, lat)` derives the zone from coordinates and refuses an
implicit assumption; `crs.crs_summary()` is served at `GET /geo/crs`.

## 3. Rules enforced in code

| Rule | Implementation |
| --- | --- |
| Validate coordinate ranges before use | `crs.validate_lonlat`, and SQL `geo_validate_lonlat` raising SQLSTATE 22023 |
| Never measure area in degrees | `crs.area_km2` transforms to 32737, rejects null/empty/zero-area input |
| Never assume a raster has a CRS | `raster.inspect_raster` raises `RasterError` when `crs` is None |
| Report resolution in metres, not degrees | `crs.ground_sample_distance` uses a geodesic calculation |
| Refuse a wrong-SRID polygon in a spatial query | `geo_admin_areas_intersecting` raises when `ST_SRID <> 4326` |
| Transform explicitly and record it | Boundary loads record `crs_srid`; raster metadata records the native EPSG; zonal statistics record `source_crs` and `source_resolution_m` |

## 4. Defining versus transforming

- **Defining** a CRS means the source file specifies it (GeoJSON: RFC 7946
  mandates WGS 84; GeoTIFF: the GeoTIFF tags). NCI does not assign a CRS to a
  file that lacks one — it refuses the file.
- **Transforming** moves coordinates between CRSs. Every transformation in NCI
  is explicit, goes through `pyproj`/PostGIS, and the target SRID is recorded
  next to the result.

A dataset whose coordinates do not fall in its declared CRS is rejected by
range and extent checks rather than "fixed" by reprojection.

## 5. Raster CRS handling

Stage 02 rasters are stored in their native CRS:

| Raster | Native CRS | Resolution | Note |
| --- | --- | --- | --- |
| Copernicus DEM GLO-30 window | EPSG:4326 | 1 arc-second ≈ 30 m | Pixel size is in degrees; resolution is reported in metres via geodesic calculation |
| SoilGrids 2.0 subsets | EPSG:4326 (as served by WCS) | 250 m nominal | Integer scaling not applied |
| Sentinel-1/2 | per scene (UTM) | 10–60 m | Inventory only; no pixels held |

Rasters are not reprojected on ingest. Reprojection happens per analysis, and
the analysis records both the source and target CRS. Zonal weighting is done in
the raster's own grid (exact pixel overlap), then converted to square kilometres
through the metric CRS.

## 6. Display simplification

Display geometry is produced by transforming the analysis geometry to
EPSG:32737, simplifying with a 60 m tolerance (`preserve_topology=True`), and
transforming back to 4326. This makes the tolerance meaningful: simplifying
0.0005 degrees directly would mean a different ground distance at different
latitudes. The simplification is recorded in
`boundary_versions.processing_history`.

## 7. What is not done

- No geometry is stored in EPSG:3857. Web Mercator exists only inside the map
  renderer.
- No area is computed in EPSG:4326, at any layer.
- No raster is silently resampled to a coarser or finer grid. A future
  aggregation to a common grid must state the resampling method and the target
  resolution.
