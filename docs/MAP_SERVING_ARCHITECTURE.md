# Map serving architecture

## 1. Delivery path

```
public.map_admin_areas (view, security_invoker, GeoJSON geometry)
        │  anon key + RLS
        ▼
app/api/geo/areas/route.ts      GET /api/geo/areas?level=ward&county=019
        │  FeatureCollection + meta (count, attribution)
        ▼
lib/geo.ts  fetchAdminAreas()
        ▼
components/map/admin-boundary-map.tsx   MapLibre GL JS
```

Nothing in the path holds a bundled copy of a boundary. If the database has no
geography, the route answers `503 geography_not_loaded` and the component shows
that message. There is no fallback GeoJSON, no placeholder polygon and no
"sample data" on the map.

`/api/geo/layers` follows the same pattern for the published layer register and
is currently expected to return `[]`: no analytical layer is approved.

## 2. Component architecture

| File | Responsibility |
| --- | --- |
| `components/map/admin-boundary-map.tsx` | Reusable map: fetch, draw, layer toggles, selection, legend, loading and error states |
| `components/nyeri-map.tsx` | Nyeri composition: county code, levels, centre, zoom, aria label |
| `lib/map-style.ts` | Cartographic standards: basemap, boundary styling, ramp families, attribution |
| `lib/geo.ts` | Types, fetch helpers, bounds calculation, typed API error |

The map knows nothing about Nyeri. Another county is another `<AdminBoundaryMap
countyCode="…" />`. Levels are a prop, not an `if` chain.

## 3. Rendering decisions

| Decision | Choice | Reason |
| --- | --- | --- |
| Engine | MapLibre GL JS 5 | Open, vector and raster capable, no vendor lock-in |
| Data format | GeoJSON from the view | 37 features totalling ~0.9 MB ungeneralised; a tile server would be infrastructure without a requirement |
| Display geometry | `geom_display` (60 m simplification) | Keeps ward outlines legible without touching analysis geometry |
| Basemap (development) | OpenStreetMap raster | Acceptable for development; OSM tile policy does not permit production load |
| Basemap (production) | Undecided | Candidates: a commercial vector provider, Protomaps/PMTiles, self-hosted OpenMapTiles. Requires a usage decision, so it is not guessed here |
| Tile server | Not introduced | Justified only when feature count or geometry size makes one GeoJSON response impractical |

When a tile server is justified, the documented path is: publish simplified
display geometry as vector tiles (PMTiles or a PostGIS-backed tile function),
keep `geom` authoritative, and version the tile set with the boundary edition.

## 4. Caching

- Route: `revalidate = 600`, `cache-control: public, max-age=60,
  s-maxage=600, stale-while-revalidate=300`. Boundaries change when a new
  edition is approved, not between requests.
- Layer register: 300 s.
- The database view is cheap (37 rows); caching protects the free-tier API, not
  the database.

## 5. Cartography

Standards live in `lib/map-style.ts`:

| Element | Encoding |
| --- | --- |
| County | solid 2.4 px, deep pine `#0e3a38` |
| Constituency | dashed 1.5 px, water blue `#1f5c86` |
| Ward | 1 px rule `#4c5a5b`, 6% fill of deep pine |
| Selection | 2.6 px amber `#9a5a12` outline |
| No-data | `#d9d6cc` (reserved, not yet used by a layer) |

Ramps are declared by family, because the same colours must not imply different
things in different layers:

- **sequential** — magnitude (rainfall, temperature, elevation);
- **diverging** — signed anomaly about a meaningful zero;
- **categorical** — classes (land cover).

`map_layers.ramp_type` records which family a published layer uses, so a
diverging variable cannot be rendered with a sequential ramp by accident.

## 6. Information the map must show

Every analytical layer carries, from `map_layers`: title, unit, period,
resolution note, attribution, limitations, legend and no-data treatment. The
boundary map shows attribution, CRS, the display-generalisation note, the source
licence and a statement that no climate layer is drawn.

## 7. Interaction and accessibility

- Layer toggles are native checkboxes with labels and feature counts.
- Selection is announced through `aria-live="polite"` and rendered as text below
  the map, not only as colour on the canvas.
- The container has `role="application"` and a descriptive `aria-label`.
- Keyboard: MapLibre's canvas supports pan/zoom via its own handlers; the layer
  controls, legend and selection panel are ordinary focusable DOM elements.
- Loading and error states are text, not spinners alone; errors name the code
  (`geography_not_loaded`, `supabase_not_configured`, …).
- Reduced motion is respected by the site-wide CSS rule; the map fit uses
  `duration: 0`.

## 8. Known limitations

- The OSM basemap will not load if the tile host is unreachable; boundaries still
  render because they are a separate source. The tile provider is not a
  dependency of the data layer.
- 37 features at full resolution are fine; a future national dataset would need
  tiles or server-side simplification by zoom.
- The map has not been visually verified against a live database in this
  environment, because the hosted database has no schema yet. The error path is
  the state that can be observed today, and it is deliberate.
