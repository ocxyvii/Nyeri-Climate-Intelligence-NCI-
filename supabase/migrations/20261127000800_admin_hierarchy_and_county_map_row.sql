-- ---------------------------------------------------------------------------
-- NCI 0008 — Administrative hierarchy rules and the county map row
--
-- Two defects found by applying the schema to a real PostGIS server and
-- loading the real geoBoundaries edition:
--
--   1. `admin_areas.parent_id` references `admin_areas(id)`, and
--      `admin_areas_not_county` forbids a county row. A constituency's parent
--      is the county, which is already recorded in `county_id`; writing the
--      county id into `parent_id` violated the foreign key. The rule is now
--      explicit: levels whose parent is the county carry a null parent_id.
--
--   2. `map_admin_areas` drew only `admin_areas`, so `level = 'county'`
--      returned nothing and the map's county layer could never display. The
--      view now includes the current county row as level 'county'.
--
-- Neither change invents geography: the county row is the same validated
-- `counties` record, and parentage is still measured and stored in
-- `overlap_share`.
-- ---------------------------------------------------------------------------

begin;

alter table public.admin_areas
  add constraint admin_areas_parent_scope check (
    case
      when level in ('constituency', 'sub_county') then parent_id is null
      else parent_id is not null
    end
  );

comment on constraint admin_areas_parent_scope on public.admin_areas is
  'A unit whose immediate parent is the county (constituency, sub_county) records that link in county_id and leaves parent_id null. Deeper levels must name their parent area.';

comment on column public.admin_areas.parent_id is
  'Immediate parent administrative area. Null for the levels directly under the county (constituency, sub_county), whose parent is counties.id in county_id.';

create or replace view public.map_admin_areas
with (security_invoker = true) as
select
  a.id,
  a.county_id,
  c.code as county_code,
  a.parent_id,
  a.level::text as level,
  a.name,
  a.code,
  a.external_id,
  a.area_km2,
  a.overlap_share,
  a.boundary_version_id,
  st_asgeojson(coalesce(a.geom_display, st_multi(a.geom)))::jsonb as geometry
from public.admin_areas a
join public.counties c on c.id = a.county_id
where a.is_current
union all
select
  c.id,
  c.id,
  c.code,
  null::uuid,
  'county',
  c.name,
  c.code,
  c.external_id,
  c.area_km2,
  null::numeric(5, 2),
  c.boundary_version_id,
  st_asgeojson(coalesce(c.geom_display, st_multi(c.geom)))::jsonb
from public.counties c
where c.is_current;

comment on view public.map_admin_areas is
  'Administrative areas for web mapping, one row per unit including the county itself. Geometry is the display generalisation where present; area_km2 is measured geometry.';

commit;
