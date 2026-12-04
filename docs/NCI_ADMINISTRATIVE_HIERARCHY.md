# NCI Administrative Hierarchy

**Edition:** Stage 16, 2026-12-03
**Scope:** Nyeri County

---

## 1. Two hierarchies, deliberately separate

Kenya runs an electoral system and a county administrative system. They overlap but are not the same thing, and NCI stores both independently.

```
Electoral                        Administrative
─────────                        ──────────────
Nyeri County                     Nyeri County
  └─ Constituency (6)             └─ Administrative sub-county (8)
       └─ Electoral ward (30)          └─ Electoral ward (30)
```

- `admin_areas.parent_id` records the **electoral** parent: a ward's parent is its constituency.
- `subcounty_ward_memberships` records the **administrative** parent: which sub-county contains the ward.
- A sub-county's own parent is the county, recorded in `county_id` with `parent_id` null, matching the existing constraint `admin_areas_parent_scope`.

The two hierarchies are not assumed to be identical. In Nyeri every sub-county lies inside one constituency, but that is a property of this county, not a rule the schema enforces by collapsing the two links.

---

## 2. Levels and their meaning

| Level value | Human label | Definition used by NCI |
|---|---|---|
| `county` | County | The 47-county tier; Nyeri is code 019 |
| `constituency` | Constituency | Electoral representation unit for the National Assembly |
| `sub_county` | Administrative Sub-County | County administration unit (Kieni East, Kieni West, …) |
| `ward` | Electoral Ward | County assembly electoral unit; the lowest unit with a published boundary |

NCI does not use "sub-county" and "constituency" interchangeably in data, API responses or interface copy.

---

## 3. The eight sub-counties and their constituencies

| Sub-county | Constituency | Wards |
|---|---|---|
| Kieni East | Kieni | Gakawa, Naromoru/Kiamathaga, Thegu River, Kabaru |
| Kieni West | Kieni | Gatarakwa, Mugunda, Endarasha/Mwiyogo, Mweiga |
| Mathira East | Mathira | Iria-ini (Mathira), Karatina Town, Magutu, Konyu |
| Mathira West | Mathira | Ruguru, Kirimukuyu |
| Tetu | Tetu | Aguthi/Gaaki, Dedan Kimathi, Wamagana |
| Mukurwe-ini | Mukurwe-ini | Rugi, Gikondi, Mukurwe-ini Central, Mukurwe-ini West |
| Nyeri Town | Nyeri Town | Kamakwa/Mukaro, Kiganjo/Mathari, Rware, Ruring'u, Gatitu/Muruguru |
| Othaya | Othaya | Chinga, Mahiga, Iria-ini (Othaya), Karima |

The constituency column is derived through the wards, not stored on the sub-county. `GET /geo/subcounties` aggregates it per row.

---

## 4. Complete ward mapping (30)

| Ward (display) | Official name | Constituency | Administrative sub-county |
|---|---|---|---|
| Gakawa | Gakawa | Kieni | Kieni East |
| Naromoru/Kiamathaga | Naromoru/Kiamathaga | Kieni | Kieni East |
| Thegu River | Thegu River | Kieni | Kieni East |
| Kabaru | Kabaru | Kieni | Kieni East |
| Gatarakwa | Gatarakwa | Kieni | Kieni West |
| Mugunda | Mugunda | Kieni | Kieni West |
| Endarasha/Mwiyogo | Endarasha/Mwiyogo | Kieni | Kieni West |
| Mweiga | Mweiga | Kieni | Kieni West |
| Ruguru | Ruguru | Mathira | Mathira West |
| Kirimukuyu | Kirimukuyu | Mathira | Mathira West |
| Iria-ini (Mathira) | Iria-ini | Mathira | Mathira East |
| Karatina Town | Karatina Town | Mathira | Mathira East |
| Magutu | Magutu | Mathira | Mathira East |
| Konyu | Konyu | Mathira | Mathira East |
| Aguthi/Gaaki | Aguthi/Gaaki | Tetu | Tetu |
| Dedan Kimathi | Dedan Kimathi | Tetu | Tetu |
| Wamagana | Wamagana | Tetu | Tetu |
| Rugi | Rugi | Mukurwe-ini | Mukurwe-ini |
| Gikondi | Gikondi | Mukurwe-ini | Mukurwe-ini |
| Mukurwe-ini Central | Mukurwe-ini Central | Mukurwe-ini | Mukurwe-ini |
| Mukurwe-ini West | Mukurwe-ini West | Mukurwe-ini | Mukurwe-ini |
| Kamakwa/Mukaro | Kamakwa/Mukaro | Nyeri Town | Nyeri Town |
| Kiganjo/Mathari | Kiganjo/Mathari | Nyeri Town | Nyeri Town |
| Rware | Rware | Nyeri Town | Nyeri Town |
| Ruring'u | Ruring'u | Nyeri Town | Nyeri Town |
| Gatitu/Muruguru | Gatitu/Muruguru | Nyeri Town | Nyeri Town |
| Chinga | Chinga | Othaya | Othaya |
| Mahiga | Mahiga | Othaya | Othaya |
| Iria-ini (Othaya) | Iria-ini | Othaya | Othaya |
| Karima | Karima | Othaya | Othaya |

---

## 5. Ward counts by parent

Electoral parent (constituency):

| Constituency | Wards |
|---|---|
| Kieni | 8 |
| Mathira | 6 |
| Tetu | 3 |
| Mukurwe-ini | 4 |
| Nyeri Town | 5 |
| Othaya | 4 |
| **Total** | **30** |

Administrative parent (sub-county):

| Sub-county | Wards |
|---|---|
| Kieni East | 4 |
| Kieni West | 4 |
| Mathira East | 4 |
| Mathira West | 2 |
| Tetu | 3 |
| Mukurwe-ini | 4 |
| Nyeri Town | 5 |
| Othaya | 4 |
| **Total** | **30** |

Both totals are enforced by the migration's acceptance block.

---

## 6. How the hierarchy is exposed

| Surface | What it shows |
|---|---|
| `/geo/areas?level=constituency` | 6 constituency rows |
| `/geo/areas?level=sub_county` | 8 sub-county rows with `geometry_status = withheld` |
| `/geo/areas?level=ward` | 30 ward rows, each with `parent_display_name` (constituency) and `subcounty_name` |
| `/geo/subcounties` | 8 sub-counties with ward arrays and constituency names |
| `/geo/search?q=` | Any level, with level label and parent context |
| `/geo/point?lon=&lat=&level=` | Smallest matching area at or above the requested level |
| `/map` | Boundaries at county, constituency and ward; a sub-county register table |
| `/search` | Search results stating level and parent, with boundary status |
| Home, rainfall, temperature, agriculture | Monitoring-point selector labelled as a constituency |
| `/forecast` | Location chips labelled `Constituency` under the area name |

`GET /geo/areas?level=sub_county` returns `parent_display_name: null` because a sub-county's parent is the county, not another `admin_areas` row. Its constituency context is returned by `/geo/subcounties` and by search results.

---

## 7. Rules the implementation enforces

1. A ward has exactly one constituency (`admin_areas.parent_id`, foreign key).
2. A ward has exactly one sub-county (`subcounty_ward_memberships`, unique index on `ward_id`).
3. A sub-county has no `parent_id`; its county is `county_id`.
4. A ward's display name is unique within the county; its official name is not required to be.
5. An alias belongs to one area and cannot create another area.
6. A member cannot be its own parent.
7. A level is one of `county`, `constituency`, `sub_county`, `ward`, `division`, `location`, `other` — the existing enum, no new value invented.

---

## 8. What is not claimed

- Sub-county boundaries are **not published**. Records and memberships are authoritative; polygons are withheld pending an authoritative sub-county boundary source.
- Constituency and ward polygons do not perfectly nest in the acquired source edition. This is recorded, not smoothed away; see `NCI_BOUNDARY_VALIDATION_REPORT.md`.
- No official IEBC ward code is stored, because none was present in the acquired edition. `external_id` is the source feature identifier, not an official code.
- **Country** is represented as the jurisdiction of the county row (`counties.country_code = KE`, county 019). It is not duplicated as an `admin_areas` row because there is no second Kenyan county in this database and no country geometry loaded.
- **Administrative divisions, locations, sublocations and villages** are supported by the `administrative_level` enum (`division`, `location`, `other`) but no rows are loaded. No authoritative Nyeri register or geometry for those levels was acquired, so none was inferred from ward names. The hierarchy stops at ward; this is a known coverage limit, not a completed layer.
