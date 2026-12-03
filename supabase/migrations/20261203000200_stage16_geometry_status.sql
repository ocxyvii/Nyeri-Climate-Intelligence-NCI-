-- ---------------------------------------------------------------------------
-- NCI Stage 16 — Withhold derived sub-county geometry after validation
--
-- The first Stage 16 migration derived the eight sub-county polygons as the
-- union of their authoritative wards. A containment check then showed that the
-- source's constituency (ADM2) and ward (ADM3) editions do not align:
--
--   * Mahiga ward (Othaya) is 59.8% inside Othaya constituency;
--   * Ruguru ward (Mathira) is 71.2% inside Mathira constituency;
--   * consequently the unions exceed their parent: Mathira East+West
--     544.7 km2 against a 453.9 km2 constituency, Othaya 504.7 against 355.2.
--
-- Publishing those unions would draw sub-counties overlapping neighbouring
-- constituencies. The records stay; the geometry is withheld and the reason is
-- recorded on the row. No geometry is clipped or invented to hide the
-- mismatch.
-- ---------------------------------------------------------------------------

begin;

alter table public.admin_areas
  add column if not exists geometry_status text not null default 'missing',
  add column if not exists geometry_note text;

alter table public.admin_areas
  drop constraint if exists admin_areas_geometry_status_check;

alter table public.admin_areas
  add constraint admin_areas_geometry_status_check check (
    geometry_status in ('published', 'withheld', 'missing')
  );

comment on column public.admin_areas.geometry_status is
  'published: geometry may be served. withheld: geometry exists in a source but is not published because a validation check failed. missing: no authoritative geometry held.';
comment on column public.admin_areas.geometry_note is
  'Human-readable reason for the geometry status, shown by the API and the map layer register.';

update public.admin_areas
set geometry_status = 'published',
    geometry_note = null
where geom is not null
  and level in ('constituency', 'ward');

update public.admin_areas
set geometry_status = 'published',
    geometry_note = null
where level = 'county'
  and geom is not null;

update public.admin_areas
set geom = null,
    geom_display = null,
    area_km2 = null,
    area_crs_srid = null,
    boundary_version_id = null,
    verification_status = 'unverified',
    geometry_status = 'withheld',
    geometry_note = (
      'Derived union of ward polygons withheld: the geoBoundaries ADM2 and ADM3 '
      'editions do not align, so the union would overlap neighbouring constituencies '
      '(Mahiga 59.8% and Ruguru 71.2% inside their parent). An authoritative '
      'sub-county boundary is required before publication.'
    ),
    source_name = 'Nyeri County administrative structure (Stage 16 baseline)',
    source_version = '2026-12-03'
where level = 'sub_county';

-- The derived boundary edition is no longer served.
delete from public.boundary_versions
where slug = 'nyeri-subcounty-derived-2026-12-03';

-- Map view exposes the status so the interface can say why a unit is absent.
drop view if exists public.map_admin_areas;

create view public.map_admin_areas
with (security_invoker = true) as
select
  a.id, a.county_id, c.code as county_code, a.parent_id,
  a.level::text as level, a.name, a.official_name, a.display_name,
  a.code, a.external_id, a.area_km2, a.overlap_share,
  a.boundary_version_id, a.geometry_status, a.geometry_note,
  m.subcounty_id, sc.display_name as subcounty_name,
  st_asgeojson(coalesce(a.geom_display, st_multi(a.geom)))::jsonb as geometry
from public.admin_areas a
join public.counties c on c.id = a.county_id
left join public.subcounty_ward_memberships m on m.ward_id = a.id
left join public.admin_areas sc on sc.id = m.subcounty_id
where a.is_current
union all
select
  c.id, c.id, c.code, null::uuid, 'county', c.name, c.name, c.name,
  c.code, c.external_id, c.area_km2, null::numeric(5, 2),
  c.boundary_version_id, 'published', null::text,
  null::uuid, null::text,
  st_asgeojson(coalesce(c.geom_display, st_multi(c.geom)))::jsonb
from public.counties c
where c.is_current;

comment on view public.map_admin_areas is
  'Administrative areas for web mapping and parent display. Units with withheld or missing geometry have a null geometry and a recorded reason.';

do $$
declare
  v_withheld integer;
  v_published integer;
begin
  select count(*) into v_withheld
  from public.admin_areas where level = 'sub_county' and geometry_status = 'withheld' and geom is null;

  select count(*) into v_published
  from public.admin_areas where level in ('constituency', 'ward') and geometry_status = 'published';

  if v_withheld <> 8 then
    raise exception 'expected 8 withheld sub-county geometries, found %', v_withheld;
  end if;
  if v_published <> 36 then
    raise exception 'expected 36 published constituency/ward geometries, found %', v_published;
  end if;

  raise notice 'Stage 16 geometry status verified: % sub-counties withheld, % constituency/ward geometries published',
    v_withheld, v_published;
end $$;

commit;
