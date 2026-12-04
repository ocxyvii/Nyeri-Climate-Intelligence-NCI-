# NCI Geographic Schema

**Stage:** 16
**Database:** Supabase PostgreSQL 15 + PostGIS
**Migrations:** `20261203000100_stage16_administrative_geography.sql`, `20261203000200_stage16_geometry_status.sql`

---

## 1. Design summary

NCI extends the existing `counties` and `admin_areas` tables rather than creating a parallel geography. The Stage 16 additions are:

| Object | Purpose |
|---|---|
| `admin_areas.official_name` | name as published by the source |
| `admin_areas.display_name` | name shown to users, unique per county and level |
| `admin_areas.source_version` | edition of the source that supplied the row |
| `admin_areas.verification_status` | verified / provisional / unverified / conflicting |
| `admin_areas.geometry_status` | published / withheld / missing |
| `admin_areas.geometry_note` | human-readable reason for the geometry status |
| `geographic_aliases` | alternative, former and misspelled names |
| `subcounty_ward_memberships` | administrative ward → sub-county link |
| `stage16_admin_areas_backup` | point-in-time copy of affected rows |

No recommended entity was created empty. `countries`, `administrative_divisions`, `administrative_locations`, `administrative_sublocations` and `settlements` are **not** in the schema: NCI holds no source data for them, and an empty table would suggest a capability that does not exist. Source and provenance for boundaries live in the existing `boundary_versions` and dataset registry rather than a duplicate `geographic_data_sources` table.

---

## 2. `admin_areas` (existing, extended)

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | stable identifier |
| `county_id` | uuid FK → counties | required |
| `parent_id` | uuid FK → admin_areas | electoral parent; null for constituency and sub-county |
| `level` | `administrative_level` enum | county is forbidden here by constraint |
| `code` | text | official code; null where the source supplied none |
| `external_id` | text | source feature identifier |
| `name` | text | technical name used by stored slugs and joins |
| `official_name` | text | published name |
| `display_name` | text | interface name, unique per county+level |
| `area_km2` | numeric(12,3) | measured, never in degrees |
| `area_crs_srid` | integer FK → crs_definitions | SRID used for the measurement (32737) |
| `overlap_share` | numeric(5,2) | share of child area inside parent, where measured |
| `source_name` | text | provenance label |
| `source_version` | text | source edition |
| `verification_status` | text | constrained vocabulary |
| `geometry_status` | text | constrained vocabulary |
| `geometry_note` | text | reason for withheld/missing |
| `geom` | geometry(MultiPolygon,4326) | full-resolution analysis geometry |
| `geom_display` | geometry(MultiPolygon,4326) | simplified rendering geometry |
| `boundary_version_id` | uuid FK → boundary_versions | edition provenance |
| `valid_from`, `valid_to` | date | validity window |
| `is_current` | boolean | current edition flag |

Constraints:

- `admin_areas_not_county` — county rows live in `counties`.
- `admin_areas_parent_scope` — constituency and sub-county must have `parent_id` null; deeper levels must have one.
- `admin_areas_display_name_key` — `unique (county_id, level, display_name)`.
- `admin_areas_external_id_key` — `unique (county_id, external_id)`.
- `admin_areas_verification_status_check` and `admin_areas_geometry_status_check`.

The previous `unique (county_id, level, name)` was dropped: it made two legitimate Iria-ini wards impossible to store.

Indexes: `admin_areas_parent_idx`, GiST `admin_areas_geom_idx` and `admin_areas_display_geom_idx`, plus county/level, boundary-version and external-id indexes.

---

## 3. `geographic_aliases`

| Column | Type | Notes |
|---|---|---|
| `id` | bigint identity PK | |
| `admin_area_id` | uuid FK → admin_areas, cascade | alias cannot outlive its area |
| `alias` | text | searchable alternative |
| `alias_type` | text | variant / former / common / misspelling / official |
| `source`, `source_version` | text | provenance |
| `is_searchable` | boolean | default true |
| `created_at` | timestamptz | |

`unique (admin_area_id, alias)`; index on `lower(alias)`; RLS public read, admin manage.

---

## 4. `subcounty_ward_memberships`

| Column | Type | Notes |
|---|---|---|
| `ward_id` | uuid FK → admin_areas, cascade | must be a ward (validated by the loader and reports) |
| `subcounty_id` | uuid FK → admin_areas, cascade | must be a sub-county |
| `source` | text | structure baseline |
| `source_version` | text | 2026-12-03 |
| `effective_from` | date | null where not asserted |
| `verification_status` | text | provisional for this baseline |
| `notes` | text | |
| `created_at` | timestamptz | |

- `primary key (ward_id, subcounty_id)`
- `unique index subcounty_ward_memberships_one_per_ward (ward_id)` — a ward belongs to one sub-county
- `check (ward_id <> subcounty_id)`
- index on `subcounty_id`
- RLS public read, admin manage

The table does not enforce level values by constraint because PostgreSQL cannot express a cross-row check without a trigger. The migration's acceptance block verifies that all 30 wards have a membership, and the validation report checks that every referenced `subcounty_id` really is level `sub_county`.

---

## 5. `map_admin_areas` view

Rebuilt twice in Stage 16. Final shape:

| Column | Notes |
|---|---|
| `id`, `county_id`, `county_code`, `parent_id` | identity and parents |
| `level`, `name`, `official_name`, `display_name` | naming |
| `code`, `external_id` | identifiers |
| `area_km2`, `overlap_share` | measurement |
| `boundary_version_id` | provenance |
| `geometry_status`, `geometry_note` | publication state |
| `subcounty_id`, `subcounty_name` | administrative context of a ward |
| `geometry` | GeoJSON of display geometry, or null |

The view unions the county row from `counties`, so the map can draw the county layer. It is `security_invoker`, so RLS on the base tables still applies.

---

## 6. PostGIS usage

| Concern | Implementation |
|---|---|
| Storage CRS | EPSG:4326 (`geometry(MultiPolygon,4326)`) |
| Metric CRS | EPSG:32737 (UTM 37S) for all area and intersection measurement |
| Area rule | every `area_km2` is written with `area_crs_srid = 32737`; no area is computed in degrees |
| Validity | `st_isvalid(geom)` checked for every published geometry; invalid count is zero |
| Repair | `boundary_geometry_repairs` records any repaired geometry and the delta |
| Spatial index | GiST on `geom` and `geom_display` |
| Containment checks | `st_intersection` and `st_area` in UTM 37S, documented in the validation report |
| Web exchange | GeoJSON via `st_asgeojson` from the display geometry |
| Simplification | `st_simplifypreservetopology` for `geom_display`; source geometry retained in `geom` |
| Versioning | `boundary_versions` per edition, `supersedes_id`, `is_current`, partial unique index |
| CRS assignment vs transform | transforms are explicit `st_transform(geom, 32737)`; the schema never relabels coordinates |

---

## 7. Boundary versioning

`boundary_versions` holds one row per delivered edition with provider, licence, version label, source URL, acquisition date, SRID, geometry type, feature count, validation status and report. A partial unique index allows one current edition per country, coverage and level.

Stage 16 inserted a derived sub-county edition, then deleted it after validation failed. The deletion is recorded in `NCI_GEOGRAPHIC_DATA_PROVENANCE.md`, and the sub-county rows now carry `boundary_version_id = null` and `geometry_status = withheld`. Historical editions for county, constituency and ward are untouched.

---

## 8. Row-level security

Both new tables enable RLS with:

- `select` for `anon` and `authenticated` (public reference data);
- `all` for `authenticated` where `public.is_admin()`.

`grant select` is issued to `anon, authenticated`. The Python service connects with its own database role and does not depend on these policies, but the Supabase fallback path does.

---

## 9. Reversibility

`stage16_admin_areas_backup` contains the full pre-change `admin_areas` rows. The migration ends with a documented rollback outline. New tables can be dropped without affecting observations, analytics or forecasts, because none of them reference the new tables by foreign key; only `admin_areas` gained nullable or defaulted columns.

---

## 10. Known schema limitation

The current `administrative_level` enum already contained `sub_county`, but its original comment described the source's second-level units as constituencies. Stage 16 uses `sub_county` for genuine administrative sub-counties and documents that meaning here. No enum value was added or renamed, so no existing row changed meaning.
