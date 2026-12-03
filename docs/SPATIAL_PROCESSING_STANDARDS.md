# Spatial processing standards

Stage 4 reuses the Stage 3 geographic foundation. It does not define a second
hierarchy, a second CRS convention or a second boundary source.

## 1. Coordinate reference systems

| Purpose | CRS | Rule |
| --- | --- | --- |
| Storage and exchange | EPSG:4326 | geometry and GeoJSON |
| Area and distance | EPSG:32737 (UTM 37S) | the only CRS used for metric measurement in Nyeri |
| Source rasters | as delivered | read, never relabelled |

- A raster without a declared CRS is refused. Assigning a CRS to unverified
  coordinates is forbidden; `nci_geo.raster` raises instead.
- A polygon supplied for intersection must already be EPSG:4326; a different
  SRID is rejected rather than silently reprojected.
- Raster-to-polygon work transforms the polygon into the raster's CRS, and the
  result records `source_crs` and `source_resolution_m`.

## 2. Resolution

Source resolution is published with every product (`source.resolution_m`, or
`location.spatial_representation` for a point product) and must accompany any
aggregate.

- NASA POWER is a point extraction from a MERRA-2/POWER grid cell (nominally
  0.5 × 0.625°). Six sites in Nyeri are six samples of coarse cells, **not**
  six ward measurements. The product says so in `location.spatial_representation`
  and in `limitations`.
- The Copernicus DEM window is 30 m (30.92 m as reported by the delivered file);
  a ward mean from it is a terrain summary, not a measurement at ward scale.
- `spatial.resolution_note()` returns the sentence that states which way the
  mismatch runs: a coarse source averaged into a fine zone is not independent
  observation at zone scale.
- Resampling to force two datasets onto a common grid is not done. If it becomes
  necessary, the method is chosen per variable class and recorded.

## 3. Resampling rules

| Variable class | Method | Reason |
| --- | --- | --- |
| categorical (land cover) | nearest | interpolation would invent classes |
| continuous (temperature, rainfall depth, humidity, index, terrain) | bilinear / cubic | values exist between pixels |

`spatial.resampling_for(kind)` raises for an undeclared class rather than
defaulting to nearest.

## 4. Zonal statistics

Implemented in `nci_geo.raster.zonal_statistics` (Stage 3) and used by the
elevation product.

| Mode | Method | When |
| --- | --- | --- |
| area weighted | exact pixel-polygon overlap weight | small polygons, boundary-dominated |
| pixel centre | pixel centre inside the polygon | large polygons, fast summaries |

Every result carries: `valid_pixel_count`, `nodata_pixel_count`,
`coverage_pct`, `covered_area_km2`, `pixel_area_km2`, `source_resolution_m`,
`source_crs` and `no_data_value`. A mean without its coverage is not a result.

Summary by variable class (`spatial.summary_for`):

- continuous variables: mean, min, max, standard deviation, valid count;
- categorical variables: class counts, class shares and the dominant class
  (`summarise_categorical`), never a mean;
- rainfall depth: a zonal mean is a legitimate statistic; the sum of ward means
  is not a volume and is never labelled as one.

## 5. Area products

A period product is either area-based or point-based, never both:

- area-based rows carry `admin_area_id` (Stage 3 `admin_areas`, current edition);
- point-based rows carry `latitude`/`longitude` and no area id;
- the table's `climate_aggregates_placement` constraint enforces this.

Ward-level rainfall from a coarse gridded source is a Stage 5 decision and is
not implied by this stage.

## 6. Limitations to carry into any display

1. A ward mean from a 0.5° grid is a coarse-cell average assigned to a ward, not
   a ward measurement.
2. The DEM mean hides the terrain range; report min/max with it.
3. 98.89 % of Nyeri's ward area is covered by source wards (Stage 3); 37.16 km²
   has no ward polygon and no product.
4. Elevation statistics are static and not a climate observation.
