# NCI Geographic Data Provenance

**Stage:** 16
**Date:** 2026-12-03
**Scope:** Nyeri County, Kenya (019)

---

## 1. Source editions held

| Level | Source | Edition | Licence | Features | Geometry |
|---|---|---|---|---|---|
| County | geoBoundaries gbOpen KEN ADM1 | 2026-11-02 | CC BY 4.0 | 1 (Nyeri) | published |
| Constituency | geoBoundaries gbOpen KEN ADM2 | 2026-11-02 | CC BY 4.0 | 6 | published |
| Electoral ward | geoBoundaries gbOpen KEN ADM3 | 2026-11-02 | CC BY 4.0 | 30 | published |
| Administrative sub-county | Nyeri administrative structure baseline + ward membership | 2026-12-03 | NCI compilation | 8 | **withheld** |

Files:

- `data/objects/nci-datasets/datasets/geoboundaries-ken/gbopen-2026-11-02/raw/geoBoundaries-KEN-ADM1.geojson`
- `.../raw/geoBoundaries-KEN-ADM2.geojson`
- `.../raw/geoBoundaries-KEN-ADM3.geojson`
- derived Nyeri extracts in the same dataset's `derived/` directory

---

## 2. What the source is, and what it is not

geoBoundaries is an open, licensed boundary compilation. It is **not** the IEBC gazette and **not** a Survey of Kenya survey product.

NCI did not obtain:

- an IEBC official boundary file or ward code register;
- a County Government of Nyeri GIS boundary file;
- a Survey of Kenya administrative boundary product;
- a KNBS sub-county boundary product.

Therefore:

- **Official IEBC codes are absent.** `admin_areas.code` is null for every Nyeri unit. No code was generated to fill the column.
- `external_id` holds the geoBoundaries feature identifier (for example `90231094B9975186557388`). It is a source identifier, not an official code.
- Geometry is authoritative only in the sense that it is the best licensed source held and has passed the checks in `NCI_BOUNDARY_VALIDATION_REPORT.md`. It is not a legal boundary.

The register's names and parent relationships follow the operator-supplied Nyeri structure baseline of 2026-12-03, which matches the 6 / 8 / 30 structure and the ward lists in the Stage 16 brief.

---

## 3. Sub-county geometry: derived, then withheld

### 3.1 What was attempted

The eight sub-counties have no polygon in the government sources held. A union of their authoritative ward polygons was constructed:

- Kieni East = Gakawa + Naromoru/Kiamathaga + Thegu River + Kabaru
- Kieni West = Gatarakwa + Mugunda + Endarasha/Mwiyogo + Mweiga
- Mathira East = Iria-ini (Mathira) + Karatina Town + Magutu + Konyu
- Mathira West = Ruguru + Kirimukuyu
- Tetu = Aguthi/Gaaki + Dedan Kimathi + Wamagana
- Mukurwe-ini = Rugi + Gikondi + Mukurwe-ini Central + Mukurwe-ini West
- Nyeri Town = Kamakwa/Mukaro + Kiganjo/Mathari + Rware + Ruring'u + Gatitu/Muruguru
- Othaya = Chinga + Mahiga + Iria-ini (Othaya) + Karima

### 3.2 Why it is not published

The union is geometrically valid, but the source's constituency and ward editions do not nest. Measured results:

| Constituency | Constituency area | Ward union area | Union inside constituency |
|---|---|---|---|
| Kieni | 1,782.7 km² | 1,680.7 km² | 1,651.2 km² |
| Mathira | 453.9 km² | 544.7 km² | 444.4 km² |
| Mukurwe-ini | 177.4 km² | 181.4 km² | 176.0 km² |
| Nyeri Town | 169.3 km² | 168.7 km² | 161.0 km² |
| Othaya | 355.2 km² | 504.7 km² | 352.3 km² |
| Tetu | 358.7 km² | 218.1 km² | 205.7 km² |

Two wards are the main cause:

| Ward | Parent constituency | Ward area | Share inside parent |
|---|---|---|---|
| Mahiga | Othaya | 366.1 km² | 59.8% |
| Ruguru | Mathira | 340.8 km² | 71.2% |

Publishing the unions would draw Mathira East/West and Othaya sub-counties extending across neighbouring constituencies. That is a visible false statement about geography.

### 3.3 Decision

- The 8 sub-county records and the 30 ward memberships are retained and authoritative for selection, search and parent context.
- Their `geom` and `geom_display` are null.
- `geometry_status = 'withheld'` with `geometry_note` recording the reason.
- The derived `boundary_versions` row was deleted, so no edition claims to serve it.
- No clipping, snapping or manual vertex editing was applied to force the unions into their parents.

An authoritative sub-county boundary from the county or IEBC is required before publication.

---

## 4. Naming provenance

| Fact | Source |
|---|---|
| Constituency, sub-county and ward composition | Nyeri structure baseline supplied for Stage 16 (2026-12-03) |
| Source feature names | geoBoundaries gbOpen 2026-11-02 attributes |
| Corrections (Dedan Kimathi, Naromoru/Kiamathaga, Endarasha/Mwiyogo, Ruring'u, Aguthi/Gaaki, Iria-ini) | Baseline spelling and separators |
| Mukurwe-ini technical slug | Kept as `Mukurweni` to preserve stored forecast locations |

Every correction is reversible: the old name is stored as an alias, and the original `name` values are preserved in `stage16_admin_areas_backup`.

---

## 5. Geometric provenance

| Property | Value |
|---|---|
| Storage SRID | 4326 |
| Metric SRID | 32737 (UTM 37S) |
| Area method | `st_area(st_transform(geom, 32737)) / 1,000,000` |
| Display geometry | `st_simplifypreservetopology(geom, 0.0007)` for sub-county attempt; existing constituency/ward display geometry unchanged |
| Source geometry retained | yes, `geom` |
| Validity | all published geometries `st_isvalid` true |
| Repairs | none recorded in Stage 16 |

---

## 6. Attribution

- Boundary polygons: **geoBoundaries** (gbOpen), CC BY 4.0. Attribution is rendered on the map and in the API layer metadata.
- Basemap: © OpenStreetMap contributors, used for orientation only.
- Reanalysis and forecast values shown at centroids: NASA POWER and Open-Meteo, attributed separately in their own panels.

---

## 7. Outstanding provenance gaps

| Gap | Effect | Action |
|---|---|---|
| No IEBC boundary edition or ward codes | `code` null; geometry is a licensed compilation, not the gazette | Obtain the IEBC register and codes; store as a new boundary version |
| No sub-county polygon | Sub-county map layer absent | Obtain County Government of Nyeri or Survey of Kenya sub-county boundaries |
| Constituency/ward editions do not nest | Two wards largely outside their parent polygon | Report to source; do not clip silently |
| No country table or settlement gazetteer | No settlement search | Acquire a gazetteer before adding a settlements table |
