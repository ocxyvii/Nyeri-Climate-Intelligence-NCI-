# Administrative boundaries

Nyeri County, Kenya. County code `019`, ISO 3166-2 `KE-36`.

This document records what was acquired, what was measured, what was accepted,
what was rejected, and what remains unavailable. Every number below comes from
the files in `data/objects/` and the report produced by
`nci-geo validate` (`docs/reports/boundary-validation-019.json`).

## 1. Selected source

| Field | Value |
| --- | --- |
| Provider | geoBoundaries, William & Mary geoLab |
| Dataset | geoBoundaries gbOpen KEN ADM1 / ADM2 / ADM3 |
| Edition | gbOpen snapshot 2026-11-02 (as delivered by the API on 2026-11-27) |
| Access | Public API plus direct GeoJSON download. No credential. |
| Licence | ADM1 public domain; ADM2 CC BY 3.0 IGO; ADM3 CC BY 4.0 |
| Attribution | geoBoundaries (William & Mary geoLab); Kenya ADM1 source RCMRD GeoPortal |
| Native CRS | EPSG:4326 (GeoJSON, RFC 7946) |
| Geometry type | `Polygon` per feature; stored as `MultiPolygon` |
| Feature counts | 1 county, 6 second-level units, 30 third-level units |
| Acquisition date | 2026-11-27 (Stage 02) |

Original files, retained unmodified:

| Layer | File | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| ADM1 | `geoBoundaries-KEN-ADM1.geojson` | 7,955,858 | `5daff5ae86c21c1b1ade354d03e33941cb248e67f460c5d74aaa4290a4bc6112` |
| ADM2 | `geoBoundaries-KEN-ADM2.geojson` | 10,888,579 | `5aad558bf35bbd549efe5c29195f06a5cf7815054cb67d8c019a7ec0c1c7960e` |
| ADM3 | `geoBoundaries-KEN-ADM3.geojson` | 5,628,049 | `904690cd7680e0ae99eb812955c23650b037476bb42e6aea7ba3cb2173b843cf` |

Paths: `data/objects/nci-datasets/datasets/geoboundaries-ken/gbopen-2026-11-02/raw/`.
The Stage 02 Nyeri subsets are in `.../derived/nyeri-adm{1,2,3}.geojson`; Stage 03
reads the derived files, which were extracted from the same raw files by
attribute match on `shapeName`/county membership, and never rewrites them.

## 2. Administrative levels: what the source actually contains

The source's level labels do **not** map onto Kenya's official terminology:

| Source | Contents | NCI `administrative_level` | Why |
| --- | --- | --- | --- |
| ADM1 | Nyeri County | `county` | Matches |
| ADM2 | Kieni, Mathira, Mukurweni, Nyeri Town, Othaya, Tetu | `constituency` | These are the **six constituencies**, not the eight sub-counties |
| ADM3 | 30 units (Karatina Town, Gikondi, Mahiga, …) | `ward` | These are the 30 county assembly wards |

Migration `20261127000700_geospatial_foundation.sql` therefore adds
`constituency` to `public.administrative_level`. Storing ADM2 as `sub_county`
would have been a factual error reproduced throughout the API and the map.

**Sub-counties are not present in this source.** Nyeri's eight sub-counties
(Kieni East, Kieni West, Mathira East, Mathira West, Mukurweini, Nyeri Central,
Othaya, Tetu) exist in official county documentation, but no open dataset with
their geometry and identifiers was obtained and verified. NCI does not
synthesise them, and does not derive them by splitting constituencies: a
constituency is not a sub-county.

**Official ward codes are absent.** The source supplies `shapeID` (a
geoBoundaries identifier) but `shapeISO` is empty for every ADM2 and ADM3 unit.
`admin_areas.code` is therefore `NULL` for all wards and constituencies;
`external_id` holds the source identifier. NCI does not invent a code.

## 3. Measured results

Validation status: **`valid_with_warnings`**.

| Check | Result | Measured value |
| --- | --- | --- |
| Geometry types | pass | all polygonal; no mixed collections |
| Duplicate geometry / duplicate source id | pass | 0 / 0 |
| Geometry repair needed | pass | 0 geometries repaired |
| Units inside county | pass | 8 units exceed the outline by ≤ 14.0 m² (generalisation residual, retained as supplied) |
| Overlaps between units | pass | 0 overlapping pairs among wards; 0 among constituencies |
| Coverage of county by wards | warning | 3,298.44 km² of 3,335.59 km² = **98.89%**; 37.16 km² (1.11%) uncovered |
| Coverage of county by constituencies | warning | 3,297.22 km² = 98.85% |
| Ward → constituency hierarchy | warning | 30 wards assigned to 6 parents by majority area; 7 below the 95% agreement threshold |
| Parent without wards | pass | none |

Area is computed in EPSG:32737 (UTM 37S). The county measures 3,335.59 km²;
the published figure for Nyeri is 3,325 km² (+0.32%), which is consistent with
boundary generalisation, not with a projection error. A degrees-based area would
have been meaningless.

## 4. Hierarchy: method and disagreement

The source carries no parent identifier on ADM3 features. Containment is not
sufficient to establish a legal relationship, but with no official identifier
available the only defensible method is a measured one:

1. every ward is intersected with every constituency in the metric CRS;
2. the constituency holding the largest share of the ward's area is assigned;
3. the share is stored in `admin_areas.overlap_share` and reported;
4. a share below 95% is flagged `ambiguous`; below 50% the edition fails.

Result: 30/30 wards assigned, every constituency has wards, no ward is
unparented. Seven assignments fall below 95%:

| Ward | Assigned parent | Share | Runner-up | Runner-up share |
| --- | --- | ---: | --- | ---: |
| Mahiga | Othaya | 59.79% | Tetu | 35.41% |
| Ruguru | Mathira | 71.22% | Kieni | 28.72% |
| Kiganjo/Mathari | Nyeri Town | 92.14% | Kieni | 6.26% |
| Chinga | Othaya | 93.19% | Mukurweni | 0.12% |
| Aguthi-Gaaki | Tetu | 93.29% | Nyeri Town | 4.21% |
| Dedan Kimanthi | Tetu | 93.52% | Kieni | 3.25% |
| Mukurwe-Ini West | Mukurweni | 94.16% | Tetu | 3.43% |

For Mahiga and Ruguru the ADM2 and ADM3 layers disagree materially: roughly a
third of each ward lies inside a different constituency polygon. This is a
source-level inconsistency, not a processing bug. NCI assigns by majority area,
records the ambiguity, and does not move polygons to force agreement. Any
ward-level statement about Mahiga or Ruguru must carry that caveat until an
authoritative ward/constituency relationship is obtained.

## 5. The 37 km² gap

Wards cover 98.89% of the county outline. The missing 37.16 km² is not scattered
slivers: it is the part of the county outline that the ADM3 layer does not
partition, most plausibly the Aberdare forest/escarpment edge where the county
boundary and ward boundaries were digitised from different sources.

Consequences, all recorded rather than silently patched:

- a ward-level aggregation does not cover the full county;
- `boundary_coverage` is reported as a warning with the measured figure;
- the zonal-statistics contract reports `coverage_pct` per polygon, so a
  statistic never implies full coverage;
- the uncovered area is not assigned to a neighbouring ward by NCI.

## 6. Geometry policy

The source geometries are valid. No repair was applied and the
`boundary_geometry_repairs` table is empty for this edition. Had a repair been
needed, the pipeline would have:

1. kept the original file untouched;
2. recorded the validation errors and a SHA-256 of the original geometry;
3. tried `shapely.make_valid`, then `buffer(0)`;
4. recorded the method and the area change in the metric CRS;
5. refused to load a geometry that could not be repaired.

Overshoot of a few square metres is retained: clipping a ward to the county
would alter an authoritative polygon to hide a source artefact, and the overshoot
is three orders of magnitude below the resolution of any NCI product.

## 7. Display geometry

A separate display derivative is produced by simplifying in EPSG:32737 with a
60 m tolerance and transforming back to EPSG:4326. It lives in
`counties.geom_display` / `admin_areas.geom_display` and is used only by the map
views. Analysis geometry (`geom`) is never simplified and never replaced.

## 8. Commands

```bash
cd services/climate-api

# Validate only: writes a JSON report, touches no database.
.venv/bin/python -m nci_geo.cli validate \
  --county 019 \
  --adm1 ../../data/objects/nci-datasets/datasets/geoboundaries-ken/gbopen-2026-11-02/derived/nyeri-adm1.geojson \
  --adm2 ../../data/objects/nci-datasets/datasets/geoboundaries-ken/gbopen-2026-11-02/derived/nyeri-adm2.geojson \
  --adm3 ../../data/objects/nci-datasets/datasets/geoboundaries-ken/gbopen-2026-11-02/derived/nyeri-adm3.geojson

# Load into PostGIS (requires NCI_DATABASE_URL and the Stage 02 registry version).
.venv/bin/python -m nci_geo.cli load \
  --county 019 --adm1 … --adm2 … --adm3 … \
  --dataset-slug geoboundaries-ken --version gbopen-2026-11-02
```

The load refuses an `invalid` edition, refuses a county absent from
`nci_geo/admin_reference.py`, and refuses to write an area without a resolved
parent.

## 9. Remaining gaps

| Gap | Status | Consequence |
| --- | --- | --- |
| Eight sub-counties | Not in source, not synthesised | No sub-county level; constituency is used and labelled correctly |
| Official ward/constituency codes | Not in source | `code` is NULL; API returns `external_id` |
| 1.11% county area outside wards | Documented | Ward aggregates are not county-complete |
| Mahiga / Ruguru ambiguity | Documented | Ward-to-constituency statements carry a caveat |
| Boundary geometry in the hosted database | Blocked: no `NCI_DATABASE_URL` | Migrations written and DDL-verified; production load not performed |
