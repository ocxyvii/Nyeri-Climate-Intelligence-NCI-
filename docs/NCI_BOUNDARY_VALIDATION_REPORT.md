# NCI Boundary Validation Report

**Stage:** 16
**Date:** 2026-12-03
**Database:** Nyeri County geography after migrations `20261203000100` and `20261203000200`
**Verdict:** Structure correct; published geometry valid; two source-alignment defects recorded and not hidden.

---

## 1. Structural checks

| # | Check | Expected | Measured | Result |
|---|---|---|---|---|
| 1 | Constituency rows | 6 | 6 | pass |
| 2 | Administrative sub-county rows | 8 | 8 | pass |
| 3 | Electoral ward rows | 30 | 30 | pass |
| 4 | Ward → sub-county memberships | 30 | 30 | pass |
| 5 | Wards without a membership | 0 | 0 | pass |
| 6 | Wards per constituency | 8/6/3/4/5/4 | 8/6/3/4/5/4 | pass |
| 7 | Wards per sub-county | 4/4/4/2/3/4/5/4 | 4/4/4/2/3/4/5/4 | pass |
| 8 | Duplicate ward display names | 0 | 0 | pass |
| 9 | Duplicate `external_id` within county | 0 | 0 | pass |
| 10 | Wards named Iria-ini | 2 records, 2 identifiers | 2, 2 | pass |
| 11 | Kieni East and Kieni West distinct | 2 identifiers | distinct | pass |
| 12 | Mathira East and Mathira West distinct | 2 identifiers | distinct | pass |
| 13 | Sub-county geometry published | 0 | 0 | pass by withholding |
| 14 | Published geometries invalid | 0 | 0 | pass |

The migration's own `DO` block re-checks counts 1–5 and 8 and aborts the transaction if any fails. Applied output:

```
NOTICE:  Stage 16 geography verified: 6 constituencies, 8 sub-counties, 30 wards, 30 memberships
DO
COMMIT
```

Second migration output:

```
NOTICE:  Stage 16 geometry status verified: 8 sub-counties withheld, 36 constituency/ward geometries published
```

---

## 2. Geometry validity

| Check | Method | Result |
|---|---|---|
| Validity of published polygons | `st_isvalid(geom)` for all rows with `geometry_status = 'published'` | 0 invalid (37 county/constituency/ward rows incl. county) |
| Geometry type | `geometry(MultiPolygon,4326)` enforced by column type | pass |
| SRID consistency | all geometries 4326 in storage | pass |
| Metric area computed in projected CRS | `area_crs_srid = 32737` | pass |
| Null geometry with published status | none | pass |
| Published geometry with missing boundary version | constituency/ward rows retain their edition | pass |

No geometry was repaired in Stage 16; `boundary_geometry_repairs` has no new rows.

---

## 3. Containment checks (constituency ↔ ward)

Area measured in EPSG:32737.

| Constituency | Constituency km² | Ward union km² | Union inside constituency km² | Coverage of constituency |
|---|---|---|---|---|
| Kieni | 1,782.7 | 1,680.7 | 1,651.2 | 92.6% |
| Mathira | 453.9 | 544.7 | 444.4 | 97.9% |
| Mukurwe-ini | 177.4 | 181.4 | 176.0 | 99.2% |
| Nyeri Town | 169.3 | 168.7 | 161.0 | 95.1% |
| Othaya | 355.2 | 504.7 | 352.3 | 99.2% |
| Tetu | 358.7 | 218.1 | 205.7 | 57.3% |

Interpretation:

- For every ward, the constituency with the largest intersection is still its assigned parent. No ward is mis-parented relative to the geometry.
- Tetu's wards cover only 57.3% of the Tetu constituency polygon: the source's Tetu constituency is much larger than the union of its three wards.
- Mathira and Othaya unions extend beyond their constituency polygons (100.3 km² and 152.4 km² respectively), driven by two large wards.

This is a **source alignment defect**, not a hierarchy defect. NCI does not clip or rewrite the source geometry.

---

## 4. Lowest containment shares

| Ward | Parent | Ward km² | Share inside parent |
|---|---|---|---|
| Mahiga | Othaya | 366.1 | 59.8% |
| Ruguru | Mathira | 340.8 | 71.2% |
| Kiganjo/Mathari | Nyeri Town | 76.7 | 92.1% |
| Chinga | Othaya | 59.5 | 93.2% |
| Aguthi/Gaaki | Tetu | 47.8 | 93.3% |
| Dedan Kimathi | Tetu | 116.5 | 93.5% |
| Mukurwe-ini West | Mukurwe-ini | 34.4 | 94.2% |
| Gikondi | Mukurwe-ini | 41.2 | 95.5% |
| Gatarakwa | Kieni | 462.8 | 95.5% |
| Karima | Othaya | 33.1 | 96.5% |

Twenty-eight of thirty wards are at least 90% inside their parent. The two exceptions are recorded here and in the gap register; they are not used to reassign any ward.

---

## 5. Sub-county derivation check

| Test | Result |
|---|---|
| Union of the correct wards per sub-county | yes, by baseline membership |
| Union valid geometry | yes |
| Union inside parent constituency | no for Mathira East/West and Othaya |
| Union area vs parent area | exceeds parent for Mathira (544.7 > 453.9) and Othaya (504.7 > 355.2) |
| Decision | withhold all eight polygons |
| Rows kept | 8 sub-counties, 30 memberships |
| `geometry_status` | `withheld` for all 8 |
| Boundary edition | deleted (`nyeri-subcounty-derived-2026-12-03`) |

A published sub-county layer would have shown boundaries crossing into neighbouring constituencies. Withholding is the only option that does not misstate geography.

---

## 6. Identifier checks

| Check | Result |
|---|---|
| Ward identifiers unchanged | yes; `id` and `external_id` preserved for all 30 |
| Official codes present | none in the source; `code` null for all Nyeri units |
| Fabricated codes | none |
| Alias collisions (same alias on two areas) | allowed and intended for `Iriaini`, which refers to two distinct wards; the alias table is unique per area, not globally |
| Alias creating a duplicate area | none; alias rows reference an existing area |

---

## 7. API-level checks

| Request | Observed |
|---|---|
| `/geo/areas?level=sub_county` | 8 items, `geometry_status = withheld` |
| `/geo/subcounties` | 8 items; ward counts 4/4/4/2/3/4/5/4; constituency names present |
| `/geo/search?q=Kieni` | 3 items: Kieni (constituency), Kieni East and Kieni West (sub-counties) |
| `/geo/search?q=Iria` | 2 ward items with distinct display names and different parents |
| `/geo/search?q=Mukurweini` | constituency, sub-county and 2 wards resolved through alias |
| `/geo/areas?level=ward` | 30 items with `parent_display_name` and `subcounty_name` |
| `/geo/point?lon=36.9667&lat=-0.4188` | ward `Ruring'u`, parent id, 126.1 m from the boundary |
| `/geo/point?level=sub_county` | 404 with an explicit withheld-geometry message |

`/geo/point` initially returned 503 for every valid point because UUID identifiers were passed to a string-typed response model. The serialization was fixed and the endpoint retested to 200; see `NCI_GEOGRAPHIC_TEST_RESULTS.md` §4.2.

Full request/response evidence is in `NCI_GEOGRAPHIC_TEST_RESULTS.md`.

---

## 8. Failures and limitations

1. The first migration attempt failed at the geometry update (`Geometry type (Polygon) does not match column type (MultiPolygon)`), the transaction rolled back, and the statement was corrected to wrap both assignments in `st_multi`. No partial state was committed.
2. Sub-county geometry cannot be published from the sources held.
3. Constituency/ward nesting cannot be corrected without a better source.
4. No official code comparison was possible.
5. The map, search and API were checked by HTTP and server-rendered HTML; no interactive browser click-through or screenshot review was performed in this stage.
