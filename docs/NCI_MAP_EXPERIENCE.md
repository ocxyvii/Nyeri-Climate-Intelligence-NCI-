# NCI Map Experience

**Implementation:** `components/map/admin-boundary-map.tsx`, `components/nyeri-map.tsx`, `app/map/page.tsx`.
**Engine:** MapLibre GL JS 6 with OpenStreetMap raster tiles.
**Geometry:** NCI geographic register; EPSG:4326 storage, EPSG:32737 metric measurements.

## 1. What the map is for

The map is the geographic entry point to the service, not a decorative locator. It answers:

- where are the county, constituencies and wards?
- what is the selected boundary and its parent context?
- where are the six forecast monitoring points and what do they currently show?
- which climate and environmental layers exist, and which do not?

It does not answer “what is the climate value of this ward?” because NCI does not hold a ward climate surface.

## 2. Implemented interactions

| Interaction | Behaviour |
|---|---|
| Zoom and pan | MapLibre navigation control and native gestures; scale control in metric units |
| Boundary search | Searches loaded county/constituency/ward features by name or display name; fits bounds; opens the selected-area detail |
| Layer checkboxes | Show/hide county, constituency and ward layers independently |
| Ward fill opacity | Slider from 0% to 80%; updates the MapLibre fill paint immediately |
| Boundary click | Selects a county, constituency or ward; highlights it; displays name, level, code, measured area and parent-overlap share |
| Monitoring markers | Six forecast points at constituency centroids; clicking one opens its temperature, 24-hour rainfall and retrieval age |
| Legend disclosure | County/constituency/ward symbols, sources, generalisation note and the no-climate-raster statement |
| Export | Ward boundaries as GeoJSON through the existing export route |
| Keyboard alternative | Boundary search provides a non-pointer way to select a feature; the map canvas is labelled as an application |

The selected-area panel states that area is measured in UTM 37S and that a share below 100% records disagreement between source outlines; it is not smoothed.

## 3. Layer register

The page lists every layer with status, source and reason:

| Layer | Status | Treatment |
|---|---|---|
| County, constituency and ward boundaries | available | 37 validated features, generalised to 60 m for display |
| Live forecast monitoring points | available | six constituency centroids; model forecast, point values only |
| Administrative sub-counties | no data | eight records exist; polygons withheld because ward unions overlap neighbouring constituencies |
| Rainfall and temperature surfaces | not served | six point extractions of two MERRA-2 cells; no continuous surface or tile service |
| Elevation and terrain | not served | DEM held, no published tile/zonal layer |
| Vegetation indices | no data | Sentinel-2 inventory only; no pixels, cloud mask or composite |
| Soil moisture | no data | ERA5-Land not acquired |
| Land cover | no data | ESA WorldCover deferred |
| Drought and hazard footprints | not served | drought is per point/month; no polygon footprint |
| Warning coverage | not integrated | no KMD warning feed and no active NCI warning polygon |
| Basemap | available | OpenStreetMap for orientation only |

## 4. Why there is no climate raster

The climate record is six point extractions that resolve to **two distinct rainfall series**. Interpolating those points into a county-wide colour wash would:

- imply spatial precision that the source does not have;
- hide the difference between a grid cell and a ward;
- turn a point forecast into a hazard map without a validated method;
- load or generate raster data that NCI does not serve.

No raster is loaded into the browser. When a tile service and validated surface exist, the layer register is the place to add it.

## 5. Marker data

Markers are forecast values, not observations:

- source: Open-Meteo numerical forecast;
- location: six verified constituency centroids;
- value shown: next hourly temperature and the sum of the next 24 hourly rainfall values;
- age: provider retrieval time;
- no marker is shown where no forecast is stored.

The marker panel repeats that a marker is not a ward measurement and not a station observation.

## 6. Test evidence

- `/map` returned HTTP 200 in the production build.
- Basemap, county outline, constituency boundaries and 30 ward features loaded.
- Boundary search for **Mweiga** selected the ward and displayed **71.18 km²** and **99.4%** parent overlap.
- Ward-fill opacity changed from 6% to **80%** using the keyboard-accessible range control.
- The page reported **6 monitoring point(s)**.
- The map console had no errors during the check.
- Responsive map heights: 280 px on the Overview at 390 px viewport, 420 px on the map page at 390 px; no page-level horizontal overflow.

## 7. Unverified and limited

- A monitoring marker was not clicked with a real pointer during the final visual check. The click handler and detail panel are implemented; this remains a verification gap.
- Pan/zoom gestures were not exhaustively exercised.
- No raster layer, time slider or opacity control for climate surfaces exists because no such layer is published.
- Administrative sub-county polygons remain withheld, so selecting a sub-county in the location picker does not draw its boundary.
- MapLibre canvas interaction is not a substitute for the search field for screen-reader users; the search is the tested keyboard path.
