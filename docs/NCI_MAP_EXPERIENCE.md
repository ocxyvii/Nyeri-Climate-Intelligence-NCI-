# Map experience

The map is the geographic entry point. It draws validated administrative
boundaries and refuses to draw a climate surface that does not exist.

## Source

`/api/geo/areas?level=county|constituency|ward&county=019` returns a
FeatureCollection built from the NCI geographic service
(`/geo/areas?include_geometry=true`), with Supabase `map_admin_areas` as a
fallback. The county geometry comes from the same validated edition
(geoBoundaries gbOpen 2026-11-02). Display geometry is a 60 m generalised
derivative; measured area and any statistic use the unmodified analytical
geometry.

No boundary is bundled in the JavaScript. If both sources fail, the component
shows an error with the upstream code and a retry action; it never draws an
approximate outline.

## Layers

| Layer | Status | Rendering |
| --- | --- | --- |
| County boundary | available | 2.4 px solid line |
| Constituency boundary | available | 1.5 px dashed line |
| Ward boundary and fill | available | 6% fill, 1 px line |
| Selected feature | available | 2.6 px highlight |
| OSM basemap | available | raster tiles, orientation only |
| Rainfall / temperature surface | not served | none |
| Elevation / terrain | not served | none |
| Vegetation indices | no data | none |
| Soil moisture | no data | none |
| Land cover | no data | none |
| Drought / hazard footprints | not served | none |
| Warning coverage | not integrated | none |

Each entry is shown in the layer register with the reason it is absent. The map
legend states that no climate or environmental overlay is active.

## Interaction

* Pan, zoom, scale bar and attribution are MapLibre controls.
* Layer checkboxes toggle visibility; counts show the number of features loaded
  (1 county, 6 constituencies, 30 wards).
* Clicking a ward, constituency or county opens a panel with name, level, area
  in UTM 37S (`area_km2`), parent overlap share, source identifier, and the
  interpretation of an overlap below 100%.
* Clear removes the highlight.
* Fit-to-boundaries runs on load; an empty collection does not reset the view.

## Selection and climate values

A ward selection deliberately returns **no climate indicator**. The climate
record is a point extraction of a reanalysis grid cell; attaching those values to
a ward polygon would imply a measurement at a resolution that does not exist.
The map page states this next to the map and links to the rainfall workspace,
where the point values are shown with their spatial resolution.

When a raster product is published in future, the selection panel can read a
zonal statistic keyed by `admin_area_id`. That contract exists in the geospatial
schema; it is not populated.

## Attribute precision

* Area is measured on the analytical geometry, not the display geometry.
* `overlap_share` below 95% is flagged as an ambiguous ward-to-constituency
  assignment. Seven wards fall below that threshold.
* Ward coverage is 98.89% of the county area; 37.16 km² at the county edge are
  uncovered. Neither figure is rounded up to 100%.

## Adding a layer

A new layer must have: title, unit, period, source, native resolution, ramp type
(sequential, diverging, categorical), a legend, a no-data rule, a methodology
reference and a publication status. `lib/geo.ts` already defines
`MapLayerSummary`; the map route `/api/geo/layers` serves the publication
contract. A layer without geometry or a tile URL is registered as unavailable,
not drawn as a placeholder.
