# Geospatial data governance

## 1. Ownership and provenance

Every geographic layer traces to a registry dataset version, and every boundary
row traces to a boundary edition:

```
dataset (slug) → dataset_version (version_label, provenance, checksummed assets)
                        │
                        └── boundary_versions (provider, licence, edition, validation)
                                    │
                                    ├── counties.boundary_version_id
                                    └── admin_areas.boundary_version_id
```

A boundary row cannot exist without a resolvable source in normal operation.
`boundary_version_id` is nullable only to allow a legacy row to be corrected; the
loader always supplies it, and `admin_areas.external_id` names the source feature.

## 2. What is recorded per layer

| Field | Boundary layers | Raster layers |
| --- | --- | --- |
| Provider | `boundary_versions.provider` | `geographic_layers.provider` |
| Dataset version | `dataset_version_id` | `dataset_version_id` |
| Edition label | `version_label` | `processing_version` |
| Licence | `boundary_versions.licence` | `geographic_layers.licence` |
| Attribution | `geographic_layers.attribution`, `map_layers.attribution` | same |
| Acquisition date | `acquired_date` + asset `retrieved_at` | asset `retrieved_at` |
| Checksum | `dataset_assets.checksum_sha256` | same |
| CRS | `crs_srid` | `raster_products.crs_srid` |
| Feature count / dimensions | `feature_count` | `width_px`, `height_px`, `band_count` |
| Validation | `validation_status`, `validation_report` | `quality_reports` (Stage 02) |
| Processing | `processing_history` | `metadata`, `processing_version` |

## 3. Versioning boundaries

Boundaries change when the constitution, IEBC or a county reorganisation
changes them. The rules are implemented, not aspirational:

1. **Never overwrite.** A new edition is a new `boundary_versions` row with
   `supersedes_id` pointing at the previous one. The old `admin_areas` rows are
   retained with `is_current = false` and their original geometry.
2. **One current edition** per country, coverage and level, enforced by partial
   unique index `boundary_versions_current_key`.
3. **Validate before current.** `validation_status` must be `valid` or
   `valid_with_warnings` for public read (RLS policy); an `invalid` edition is
   not visible to API users.
4. **Compare before switching.** The comparison must record: changed feature
   counts, identifiers that disappeared, identifiers that appeared, names that
   changed, and the area of symmetric difference per unit. That comparison is a
   required step in the runbook; the pipeline records what it measures
   (`validation_report`), and a change report is generated from two editions.
5. **Historical statistics keep their boundary.** `zonal_statistics` and
   `climate_aggregates` reference the geometry through `admin_area_id`; when an
   admin area is superseded, its statistics are not recomputed against the new
   polygon silently. A recomputation is a new row with the new area id.
6. **Explain the break.** Any public statement that compares two periods across
   different boundary editions must say so. Comparing ward rainfall across a
   boundary change without that statement is prohibited.

### Current state

| Edition | Level | Features | Status | Current |
| --- | --- | ---: | --- | --- |
| `geoboundaries-ken-gbopen-2026-11-02-county` | county | 1 | valid_with_warnings | yes (when loaded) |
| `…-constituency` | constituency | 6 | valid_with_warnings | yes |
| `…-ward` | ward | 30 | valid_with_warnings | yes |

Only one edition exists. No supersession has occurred.

## 4. Approval

- `boundary_versions.approved_by` / `approved_at` record who accepted an edition.
- A check constraint requires `approved_at` before an edition can be `valid`;
  `valid_with_warnings` may be approved with its warnings visible.
- Only `system_admin` may insert or update boundary rows (RLS).
- The loader refuses an `invalid` edition regardless of the caller's role.

The current edition has **not** been approved through a UI, because no approval
UI exists. When the database is loaded, the operator supplies `--approved-by`
and the value is a real auth user id; the audit trail records it.

## 5. Audit

`counties` and `admin_areas` carry an `AFTER INSERT OR UPDATE OF geom` trigger
that writes to `public.audit_logs`:

- action `insert_boundary` / `update_boundary`;
- entity type and id;
- code, name, `boundary_version_id`;
- SHA-256 of the geometry (`ST_AsBinary` → `digest`).

The function is `SECURITY DEFINER` (an authenticated admin has no INSERT
privilege on the append-only audit table), pins `search_path`, and has
`EXECUTE` revoked from `PUBLIC`. `audit_logs` itself rejects UPDATE and DELETE.

## 6. Access control

| Data | anon | authenticated member | staff | admin |
| --- | --- | --- | --- | --- |
| Current boundaries (map views) | read | read | read | read + write |
| `boundary_versions` (valid editions) | read | read | read | read + write |
| `boundary_versions` (pending/invalid) | — | — | read | read + write |
| `raster_products` (storage paths) | — | — | read | read + write |
| `boundary_geometry_repairs` | — | — | read | read + write |
| Published `map_layers` | read | read | read | read + write |
| `zonal_statistics` (published) | read | read | read | read + write |

No API role can execute arbitrary SQL. No spatial function is `SECURITY
DEFINER`. Storage buckets stay private; the API returns metadata, never a
bucket path.

## 7. Licences

| Layer | Licence | Obligation |
| --- | --- | --- |
| geoBoundaries ADM1 | Public domain | None |
| geoBoundaries ADM2 | CC BY 3.0 IGO | Attribution to geoBoundaries / RCMRD |
| geoBoundaries ADM3 | CC BY 4.0 | Attribution |
| Copernicus DEM | Free and open, attribution required | "© ESA / Copernicus DEM" |
| SoilGrids 2.0 | CC BY 4.0 | "ISRIC — World Soil Information" |
| Sentinel-1/2 | Copernicus, free and open | "Contains modified Copernicus Sentinel data" |

Attribution strings live in `map_layers.attribution` and
`geographic_layers.attribution`, and are rendered by the map legend. A layer
cannot be published without attribution (NOT NULL on `map_layers`).

## 8. Retention and deletion

- Raw files are never deleted by processing. `data/objects/…/raw/` is immutable.
- Derived display geometry can be regenerated from `geom`, so it is disposable.
- An invalidated edition is kept, marked `is_current = false`, and hidden from
  public read by RLS — not deleted.
- Deleting a boundary edition would cascade to `admin_areas`; that is
  deliberately restricted to admin and is not part of any automated job.

## 9. Open governance gaps

| Gap | Impact | Owner action |
| --- | --- | --- |
| No official sub-county layer | Cannot report by sub-county | Obtain an authoritative sub-county dataset or an official crosswalk |
| No official ward codes | Cross-source joins rely on names and geoBoundaries ids | Obtain IEBC/county ward codes and store in `admin_areas.code` |
| No approval workflow | Approval is a CLI argument | Build the review UI in the institutional release |
| No automated edition comparison report | Manual step in the runbook | Add `nci-geo compare --from --to` |
| Hosted database not migrated | No public geography yet | Supply `NCI_DATABASE_URL`, run `scripts/apply-geo-migrations.sh` |
