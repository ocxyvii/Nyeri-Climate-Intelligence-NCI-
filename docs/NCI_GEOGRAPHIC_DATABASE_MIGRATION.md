# NCI Geographic Database Migration

**Stage:** 16
**Executed:** 2026-12-03
**Migrations:** `20261203000100_stage16_administrative_geography.sql`, `20261203000200_stage16_geometry_status.sql`
**Target:** Nyeri County (code 019)

---

## 1. State before the migration

| Fact | Value |
|---|---|
| County rows | 1 (Nyeri, 019) |
| Constituencies | 6 |
| Administrative sub-counties | 0 |
| Wards | 30 |
| `admin_areas` rows | 36 (6 constituencies + 30 wards) |
| Ward parent links | all correct (8/6/3/4/5/4) |
| Ward names | source spellings, several non-official; `Iriaini` and `Iria-Ini` both present |
| Official codes | null |
| Sub-county memberships | none |
| Aliases | none |
| Boundaries | county, constituency and ward geometry published |

The existing boundary validation report (`docs/reports/boundary-validation-019.json`) recorded `valid_with_warnings` with 8 units extending beyond the county outline by at most 14 m², and no duplicate geometry or identifiers.

---

## 2. Pre-change inspection

1. **Foreign keys.** `admin_areas.id` is referenced by `data_observations.admin_area_id`, forecast value rows, zonal statistics and `subcounty_ward_memberships` (new). `admin_areas.parent_id` references itself with `on delete restrict`.
2. **Constraints.** `admin_areas_parent_scope` requires null `parent_id` for `constituency` and `sub_county`; `unique (county_id, level, name)` prevented two wards with the same official name; `unique (county_id, code) where code is not null`.
3. **Levels.** `administrative_level` already contained `sub_county`, so no enum change was needed.
4. **Orphans and duplicates.** No ward without a parent; no duplicate `external_id`; all 30 wards had `geom` and `is_current = true`.
5. **Data that must not move.** No observation, indicator, forecast or alert row names a ward. Live locations use the six constituency centroids. Renaming a ward cannot orphan stored values because joins use `admin_area_id`, not names.

---

## 3. Backup

Before any change:

```sql
create table if not exists public.stage16_admin_areas_backup as
select * from public.admin_areas;
```

Result: 36 rows copied, including original `name`, `parent_id`, `geom`, `area_km2`, `external_id`, `boundary_version_id` and timestamps. The table is never read by the application.

---

## 4. Migration 1 — hierarchy correction

| Step | Effect |
|---|---|
| Add `official_name`, `display_name`, `source_version`, `verification_status` | columns added with defaults |
| Backfill official/display names from `name` | 36 rows |
| Drop `unique (county_id, level, name)` | allows two Iria-ini wards |
| Add `unique (county_id, level, display_name)` | 36 rows satisfy it |
| Add `unique (county_id, external_id)` | 36 rows satisfy it |
| Create `geographic_aliases` with RLS and grants | new table |
| Create `subcounty_ward_memberships` with one-per-ward unique index | new table |
| Insert 8 sub-counties | 8 rows |
| Update 30 wards with official name, display name, source version, verification | 30 rows |
| Correct `Mukurweni` constituency display to `Mukurwe-ini` | 1 row; technical name unchanged |
| Insert 30 memberships | 30 rows |
| Insert 27 aliases | 27 rows |
| Insert derived sub-county boundary version | 1 row |
| Compute sub-county geometry from ward unions | 8 rows updated |
| Recreate `map_admin_areas` with descriptive and sub-county fields | view replaced |
| Acceptance `DO` block | aborts unless 6/8/30/30 and no unmapped ward |

Applied output:

```
INSERT 0 8
UPDATE 30
UPDATE 6
UPDATE 1
INSERT 0 30
INSERT 0 27
INSERT 0 1
UPDATE 8
DROP VIEW
CREATE VIEW
NOTICE:  Stage 16 geography verified: 6 constituencies, 8 sub-counties, 30 wards, 30 memberships
COMMIT
```

### Failure and rollback during development

The first attempt failed at the geometry assignment:

```
ERROR: Geometry type (Polygon) does not match column type (MultiPolygon)
```

The migration ran inside a single transaction, so the failure rolled the database back to the pre-migration state: `sub_county` count returned 0 afterwards. The statement was corrected to wrap both geometry assignments in `st_multi(...)`; the re-run committed.

---

## 5. Migration 2 — geometry status and withholding

Validation showed the derived sub-county unions do not nest inside their parent constituencies (Mathira 544.7 km² against 453.9; Othaya 504.7 against 355.2). Migration 2 therefore:

| Step | Effect |
|---|---|
| Add `geometry_status`, `geometry_note` | columns with constrained vocabulary |
| Mark constituency and ward geometry `published` | 36 rows |
| Mark county geometry `published` | 1 row in `counties` (via view literal) |
| Null sub-county geometry, area, boundary version | 8 rows |
| Set sub-counties `withheld` with the measured reason | 8 rows |
| Delete the derived `boundary_versions` row | 1 row |
| Recreate `map_admin_areas` with `geometry_status` and `geometry_note` | view replaced |
| Acceptance `DO` block | 8 withheld, 36 published |

Applied output:

```
UPDATE 8
DELETE 1
DROP VIEW
CREATE VIEW
NOTICE:  Stage 16 geometry status verified: 8 sub-counties withheld, 36 constituency/ward geometries published
COMMIT
```

---

## 6. Post-migration verification

| Check | Value |
|---|---|
| `admin_areas` rows | 44 (6 + 8 + 30) |
| Constituencies | 6 |
| Sub-counties | 8 |
| Wards | 30 |
| Memberships | 30 |
| Aliases | 27 |
| Published geometry invalid | 0 |
| Sub-county geometry published | 0 |
| Ward identifiers changed | 0 |
| Observation / indicator / forecast rows updated | 0 |
| Assignment of historical values to new areas | none |

Ward name changes are presentation and search only; `id`, `external_id`, parent links and geometry are unchanged.

---

## 7. Reversibility

The migration ends with a rollback outline:

```sql
begin;
delete from public.geographic_aliases;
delete from public.subcounty_ward_memberships;
delete from public.boundary_versions where slug = 'nyeri-subcounty-derived-2026-12-03';
delete from public.admin_areas where level = 'sub_county';
-- restore name and descriptive columns from stage16_admin_areas_backup
commit;
```

`stage16_admin_areas_backup` is the restore source for original names and columns. Because the new tables are not referenced by any historical fact table, dropping them cannot affect observations, analytics or forecasts.

Caveats:

- Reversing would restore the ambiguous `Iria-Ini` / `Iriaini` names and the `unique (county_id, level, name)` constraint would need to be re-added after renaming one of them.
- The map view must be recreated in its pre-Stage-16 shape if the new columns are dropped.

---

## 8. Consumers affected, and how

| Consumer | Effect | Action taken |
|---|---|---|
| `/live/locations` | reads `admin_areas` where level is county/constituency | now also returns `display_name`; slugs unchanged |
| `/geo/areas` | reads names and parents | returns official/display/status/sub-county context |
| `/geo/search` | new | searches names and aliases |
| `/geo/subcounties` | new | returns 8 sub-counties with wards |
| `/map` | view shape changed | view recreated; page lists sub-counties |
| Map component | level type widened | `sub_county` title and default visibility added |
| Home / rainfall / temperature / agriculture | site selector | option labels now say "constituency"; Mukurweni displays as Mukurwe-ini |
| Forecast | location chips | display name plus "Constituency" label |
| Reports / exports | read `admin_areas` | corrected names flow through with no code change |
| Administration | reads datasets and providers | no change required |

---

## 9. Residual migration risks

1. A future authoritative sub-county boundary will require a new boundary version and a geometry update; the withheld rows are ready for it.
2. If an official code register is obtained, add codes rather than replacing `external_id`; keep both.
3. If the constituency/ward nesting is corrected upstream, re-run containment checks before publishing any derived layer.
