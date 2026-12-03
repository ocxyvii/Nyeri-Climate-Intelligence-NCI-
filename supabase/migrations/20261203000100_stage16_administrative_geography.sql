-- ---------------------------------------------------------------------------
-- NCI Stage 16 — Authoritative Nyeri administrative geography
--
-- Corrects the hierarchy without deleting or guessing historical records:
--
--   * adds the eight administrative sub-counties, a level that did not exist;
--   * keeps the electoral hierarchy  county -> constituency -> ward  in
--     admin_areas.parent_id, unchanged;
--   * records the administrative hierarchy county -> sub-county -> ward in a
--     separate membership table, because a ward's constituency and its
--     sub-county are different systems and must not be conflated;
--   * corrects official ward names and stores a distinct display name, so two
--     wards called Iria-ini can co-exist without a fabricated identifier;
--   * stores aliases separately instead of creating duplicate records;
--   * derives sub-county geometry only as the union of their authoritative
--     ward polygons, labelled as derived, never as a surveyed boundary;
--   * refuses to commit unless the reference counts and memberships are
--     exactly right.
--
-- Original rows are preserved in stage16_admin_areas_backup. No observation,
-- indicator or forecast row is rewritten: nothing in this migration assigns a
-- historical value to a new area.
-- ---------------------------------------------------------------------------

begin;

-- 1. Reversible backup of every affected area row.
create table if not exists public.stage16_admin_areas_backup as
select * from public.admin_areas;

comment on table public.stage16_admin_areas_backup is
  'Point-in-time copy of public.admin_areas before the Stage 16 hierarchy correction. Rollback source; never read by the application.';

-- 2. Extend admin_areas with the descriptive fields the register requires.
alter table public.admin_areas
  add column if not exists official_name text,
  add column if not exists display_name text,
  add column if not exists source_version text,
  add column if not exists verification_status text not null default 'unverified';

alter table public.admin_areas
  drop constraint if exists admin_areas_verification_status_check;

alter table public.admin_areas
  add constraint admin_areas_verification_status_check check (
    verification_status in ('verified', 'provisional', 'unverified', 'conflicting')
  );

comment on column public.admin_areas.official_name is
  'Official name as published by the source. Two units may share it (Iria-ini in Mathira and Othaya); it is not an identifier.';
comment on column public.admin_areas.display_name is
  'Name shown to users. Unique within county and level so a selector cannot show two indistinguishable options.';
comment on column public.admin_areas.verification_status is
  'verified: name and parent checked against the baseline register. provisional: derived or awaiting source confirmation.';

update public.admin_areas
set official_name = coalesce(official_name, name),
    display_name = coalesce(display_name, name)
where official_name is null or display_name is null;

-- The old unique (county_id, level, name) made a repeated official ward name
-- impossible, which is exactly the ambiguity this stage must represent.
alter table public.admin_areas
  drop constraint if exists admin_areas_county_id_level_name_key;

alter table public.admin_areas
  add constraint admin_areas_display_name_key unique (county_id, level, display_name);

alter table public.admin_areas
  add constraint admin_areas_external_id_key unique (county_id, external_id);

-- 3. Aliases: alternative names never become duplicate administrative rows.
create table if not exists public.geographic_aliases (
  id bigint generated always as identity primary key,
  admin_area_id uuid not null references public.admin_areas (id) on delete cascade,
  alias text not null,
  alias_type text not null default 'variant'
    check (alias_type in ('variant', 'former', 'common', 'misspelling', 'official')),
  source text,
  source_version text,
  is_searchable boolean not null default true,
  created_at timestamptz not null default now(),
  unique (admin_area_id, alias)
);

comment on table public.geographic_aliases is
  'Alternative and historical names for an administrative area. Search reads these; no alias creates a second area record.';

create index if not exists geographic_aliases_alias_idx
  on public.geographic_aliases (lower(alias));

alter table public.geographic_aliases enable row level security;

create policy geographic_aliases_public_read
  on public.geographic_aliases for select to anon, authenticated
  using (true);

create policy geographic_aliases_admin_manage
  on public.geographic_aliases for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

grant select on public.geographic_aliases to anon, authenticated;

-- 4. Ward membership of an administrative sub-county, independent of the
--    electoral constituency link stored in admin_areas.parent_id.
create table if not exists public.subcounty_ward_memberships (
  ward_id uuid not null references public.admin_areas (id) on delete cascade,
  subcounty_id uuid not null references public.admin_areas (id) on delete cascade,
  source text not null,
  source_version text,
  effective_from date,
  verification_status text not null default 'provisional'
    check (verification_status in ('verified', 'provisional', 'unverified', 'conflicting')),
  notes text,
  created_at timestamptz not null default now(),
  primary key (ward_id, subcounty_id),
  constraint subcounty_ward_memberships_distinct check (ward_id <> subcounty_id)
);

comment on table public.subcounty_ward_memberships is
  'Which administrative sub-county contains each electoral ward. Deliberately separate from admin_areas.parent_id, which records the electoral constituency.';

create unique index if not exists subcounty_ward_memberships_one_per_ward
  on public.subcounty_ward_memberships (ward_id);

create index if not exists subcounty_ward_memberships_subcounty_idx
  on public.subcounty_ward_memberships (subcounty_id);

alter table public.subcounty_ward_memberships enable row level security;

create policy subcounty_ward_memberships_public_read
  on public.subcounty_ward_memberships for select to anon, authenticated
  using (true);

create policy subcounty_ward_memberships_admin_manage
  on public.subcounty_ward_memberships for all to authenticated
  using (public.is_admin())
  with check (public.is_admin());

grant select on public.subcounty_ward_memberships to anon, authenticated;

-- 5. The eight administrative sub-counties, parented to the county.
insert into public.admin_areas
  (county_id, parent_id, level, name, official_name, display_name,
   external_id, code, source_name, source_version, verification_status)
select c.id, null, 'sub_county', v.name, v.official_name, v.name,
       null, null,
       'Nyeri County administrative structure (Stage 16 baseline)',
       '2026-12-03',
       'provisional'
from public.counties c
cross join (values
  ('Kieni East',  'Kieni East'),
  ('Kieni West',  'Kieni West'),
  ('Mathira East','Mathira East'),
  ('Mathira West','Mathira West'),
  ('Tetu',        'Tetu'),
  ('Mukurwe-ini', 'Mukurwe-ini'),
  ('Nyeri Town',  'Nyeri Town / Nyeri Central'),
  ('Othaya',      'Othaya / Nyeri South')
) as v(name, official_name)
where c.code = '019'
  and not exists (
    select 1 from public.admin_areas a
    where a.county_id = c.id and a.level = 'sub_county' and a.display_name = v.name
  );

-- 6. Correct ward names and parents against the baseline.
--    current_name identifies the row as loaded from geoBoundaries; the
--    constituency disambiguates the two Iria-ini wards.
update public.admin_areas a
set name = v.official,
    official_name = v.official,
    display_name = v.display,
    verification_status = 'verified',
    source_name = coalesce(a.source_name, 'geoBoundaries gbOpen 2026-11-02'),
    source_version = 'geoBoundaries gbOpen 2026-11-02; Nyeri structure baseline 2026-12-03'
from (values
  -- Kieni constituency
  ('Gakawa',              'Kieni',    'Gakawa',              'Gakawa',              'Kieni East'),
  ('Naromoru Kiamathaga', 'Kieni',    'Naromoru/Kiamathaga', 'Naromoru/Kiamathaga', 'Kieni East'),
  ('Thegu River',         'Kieni',    'Thegu River',         'Thegu River',         'Kieni East'),
  ('Kabaru',              'Kieni',    'Kabaru',              'Kabaru',              'Kieni East'),
  ('Gatarakwa',           'Kieni',    'Gatarakwa',           'Gatarakwa',           'Kieni West'),
  ('Mugunda',             'Kieni',    'Mugunda',             'Mugunda',             'Kieni West'),
  ('Mwiyogo/Endarasha',   'Kieni',    'Endarasha/Mwiyogo',   'Endarasha/Mwiyogo',   'Kieni West'),
  ('Mweiga',              'Kieni',    'Mweiga',              'Mweiga',              'Kieni West'),
  -- Mathira constituency
  ('Ruguru',              'Mathira',  'Ruguru',              'Ruguru',              'Mathira West'),
  ('Kirimukuyu',          'Mathira',  'Kirimukuyu',          'Kirimukuyu',          'Mathira West'),
  ('Iriaini',             'Mathira',  'Iria-ini',            'Iria-ini (Mathira)',  'Mathira East'),
  ('Karatina Town',       'Mathira',  'Karatina Town',       'Karatina Town',       'Mathira East'),
  ('Magutu',              'Mathira',  'Magutu',              'Magutu',              'Mathira East'),
  ('Konyu',               'Mathira',  'Konyu',               'Konyu',               'Mathira East'),
  -- Tetu constituency
  ('Aguthi-Gaaki',        'Tetu',     'Aguthi/Gaaki',        'Aguthi/Gaaki',        'Tetu'),
  ('Dedan Kimanthi',      'Tetu',     'Dedan Kimathi',       'Dedan Kimathi',       'Tetu'),
  ('Wamagana',            'Tetu',     'Wamagana',            'Wamagana',            'Tetu'),
  -- Mukurwe-ini constituency
  ('Rugi',                'Mukurweni','Rugi',                'Rugi',                'Mukurwe-ini'),
  ('Gikondi',             'Mukurweni','Gikondi',             'Gikondi',             'Mukurwe-ini'),
  ('Mukurwe-Ini Central', 'Mukurweni','Mukurwe-ini Central', 'Mukurwe-ini Central', 'Mukurwe-ini'),
  ('Mukurwe-Ini West',    'Mukurweni','Mukurwe-ini West',    'Mukurwe-ini West',    'Mukurwe-ini'),
  -- Nyeri Town constituency
  ('Kamakwa/Mukaro',      'Nyeri Town','Kamakwa/Mukaro',     'Kamakwa/Mukaro',      'Nyeri Town'),
  ('Kiganjo/Mathari',     'Nyeri Town','Kiganjo/Mathari',    'Kiganjo/Mathari',     'Nyeri Town'),
  ('Rware',               'Nyeri Town','Rware',              'Rware',               'Nyeri Town'),
  ('Ruring''U',           'Nyeri Town','Ruring''u',          'Ruring''u',           'Nyeri Town'),
  ('Gatitu/Muruguru',     'Nyeri Town','Gatitu/Muruguru',    'Gatitu/Muruguru',     'Nyeri Town'),
  -- Othaya constituency
  ('Chinga',              'Othaya',   'Chinga',              'Chinga',              'Othaya'),
  ('Mahiga',              'Othaya',   'Mahiga',              'Mahiga',              'Othaya'),
  ('Iria-Ini',            'Othaya',   'Iria-ini',            'Iria-ini (Othaya)',   'Othaya'),
  ('Karima',              'Othaya',   'Karima',              'Karima',              'Othaya')
) as v(current_name, constituency, official, display, subcounty)
where a.level = 'ward'
  and a.name = v.current_name
  and a.parent_id = (
    select p.id from public.admin_areas p
    where p.level = 'constituency'
      and p.name = v.constituency
      and p.county_id = a.county_id
  );

-- Constituencies keep their electoral name as display name and are marked
-- verified because their parentage is the county record.
update public.admin_areas
set official_name = coalesce(official_name, name),
    display_name = coalesce(display_name, name),
    verification_status = 'verified',
    source_version = coalesce(source_version, 'geoBoundaries gbOpen 2026-11-02')
where level = 'constituency';

-- The stored technical name stays 'Mukurweni' because live location slugs and
-- stored forecast rows already use it. Only the displayed and official names
-- change, so no historical row is reassigned.
update public.admin_areas
set official_name = 'Mukurwe-ini',
    display_name = 'Mukurwe-ini'
where level = 'constituency' and name = 'Mukurweni';

-- 7. Elected ward -> administrative sub-county membership.
insert into public.subcounty_ward_memberships
  (ward_id, subcounty_id, source, source_version, verification_status)
select w.id, s.id,
       'Nyeri County administrative structure (Stage 16 baseline)',
       '2026-12-03',
       'provisional'
from (values
  ('Gakawa',              'Kieni East'),
  ('Naromoru/Kiamathaga', 'Kieni East'),
  ('Thegu River',         'Kieni East'),
  ('Kabaru',              'Kieni East'),
  ('Gatarakwa',           'Kieni West'),
  ('Mugunda',             'Kieni West'),
  ('Endarasha/Mwiyogo',   'Kieni West'),
  ('Mweiga',              'Kieni West'),
  ('Ruguru',              'Mathira West'),
  ('Kirimukuyu',          'Mathira West'),
  ('Iria-ini (Mathira)',  'Mathira East'),
  ('Karatina Town',       'Mathira East'),
  ('Magutu',              'Mathira East'),
  ('Konyu',               'Mathira East'),
  ('Aguthi/Gaaki',        'Tetu'),
  ('Dedan Kimathi',       'Tetu'),
  ('Wamagana',            'Tetu'),
  ('Rugi',                'Mukurwe-ini'),
  ('Gikondi',             'Mukurwe-ini'),
  ('Mukurwe-ini Central', 'Mukurwe-ini'),
  ('Mukurwe-ini West',    'Mukurwe-ini'),
  ('Kamakwa/Mukaro',      'Nyeri Town'),
  ('Kiganjo/Mathari',     'Nyeri Town'),
  ('Rware',               'Nyeri Town'),
  ('Ruring''u',           'Nyeri Town'),
  ('Gatitu/Muruguru',     'Nyeri Town'),
  ('Chinga',              'Othaya'),
  ('Mahiga',              'Othaya'),
  ('Iria-ini (Othaya)',   'Othaya'),
  ('Karima',              'Othaya')
) as m(ward_display, subcounty_display)
join public.admin_areas w
  on w.level = 'ward' and w.display_name = m.ward_display
join public.admin_areas s
  on s.level = 'sub_county' and s.display_name = m.subcounty_display
 and s.county_id = w.county_id
on conflict (ward_id) do nothing;

-- 8. Aliases, kept out of the area table.
insert into public.geographic_aliases (admin_area_id, alias, alias_type, source, source_version)
select a.id, v.alias, v.alias_type,
       'Nyeri structure baseline; geoBoundaries attributes',
       '2026-12-03'
from (values
  ('Kieni East',          'Kieni East Sub-County',   'common'),
  ('Kieni West',          'Kieni West Sub-County',   'common'),
  ('Mukurwe-ini',         'Mukurweini',              'variant'),
  ('Mukurwe-ini',         'Mukurwe Ini',             'variant'),
  ('Nyeri Town',          'Nyeri Central',           'common'),
  ('Nyeri Town',          'Nyeri Town / Nyeri Central', 'official'),
  ('Othaya',              'Nyeri South',             'common'),
  ('Othaya',              'Othaya / Nyeri South',    'official'),
  ('Iria-ini (Mathira)',  'Iriaini',                 'variant'),
  ('Iria-ini (Othaya)',   'Iriaini',                 'variant'),
  ('Naromoru/Kiamathaga', 'Naromoru Kiamathaga',     'variant'),
  ('Endarasha/Mwiyogo',   'Mwiyogo/Endarasha',       'variant'),
  ('Dedan Kimathi',       'Dedan Kimanthi',          'misspelling'),
  ('Aguthi/Gaaki',        'Aguthi-Gaaki',            'variant'),
  ('Ruring''u',           'Ruring''U',               'variant'),
  ('Mukurwe-ini Central', 'Mukurweini Central',      'variant'),
  ('Mukurwe-ini West',    'Mukurweini West',         'variant'),
  ('Nyeri Town',          'Nyeri Town Constituency', 'common'),
  ('Mukurwe-ini',         'Mukurweni',               'variant')
) as v(area_display, alias, alias_type)
join public.admin_areas a on a.display_name = v.area_display
where a.level in ('ward', 'sub_county', 'constituency')
on conflict (admin_area_id, alias) do nothing;

-- 9. Provenance for the derived sub-county geometry.
insert into public.boundary_versions
  (slug, administrative_level, coverage_code, coverage_name, country_code,
   provider, licence, version_label, source_url, published_date, acquired_date,
   effective_from, crs_srid, geometry_type, feature_count, validation_status,
   validation_report, is_current)
values
  ('nyeri-subcounty-derived-2026-12-03', 'sub_county', '019', 'Nyeri', 'KE',
   'NCI derived union of geoBoundaries ADM3 ward polygons',
   'CC BY 4.0 (source ward polygons)',
   'stage16-derived-from-adm3',
   'https://www.geoboundaries.org/',
   '2026-11-02', '2026-11-02', null,
   4326, 'MultiPolygon', 8, 'valid_with_warnings',
   jsonb_build_object(
     'method', 'union of the authoritative ward polygons assigned to each sub-county',
     'warning', 'Derived boundary. Not a surveyed or gazetted sub-county boundary; do not use for legal or cadastral purposes.',
     'source_edition', 'geoBoundaries gbOpen KEN ADM3 2026-11-02',
     'checked_at', '2026-12-03'
   ),
   true)
on conflict (slug) do nothing;

-- 10. Derived sub-county geometry, measured in UTM 37S.
update public.admin_areas s
set geom = st_multi(u.geom),
    geom_display = st_multi(st_simplifypreservetopology(u.geom, 0.0007)),
    area_km2 = round((st_area(st_transform(u.geom, 32737)) / 1000000.0)::numeric, 3),
    area_crs_srid = 32737,
    boundary_version_id = (
      select id from public.boundary_versions
      where slug = 'nyeri-subcounty-derived-2026-12-03'
    ),
    source_name = 'Derived from geoBoundaries ADM3 ward union',
    source_version = 'geoBoundaries gbOpen 2026-11-02',
    verification_status = 'provisional'
from (
  select m.subcounty_id, st_multi(st_union(w.geom)) as geom
  from public.subcounty_ward_memberships m
  join public.admin_areas w on w.id = m.ward_id
  group by m.subcounty_id
) u
where s.id = u.subcounty_id
  and s.level = 'sub_county';

-- 11. Map view carries the corrected descriptive fields and the sub-county
--     context of each ward.
drop view if exists public.map_admin_areas;

create view public.map_admin_areas
with (security_invoker = true) as
select
  a.id,
  a.county_id,
  c.code as county_code,
  a.parent_id,
  a.level::text as level,
  a.name,
  a.official_name,
  a.display_name,
  a.code,
  a.external_id,
  a.area_km2,
  a.overlap_share,
  a.boundary_version_id,
  m.subcounty_id,
  sc.display_name as subcounty_name,
  st_asgeojson(coalesce(a.geom_display, st_multi(a.geom)))::jsonb as geometry
from public.admin_areas a
join public.counties c on c.id = a.county_id
left join public.subcounty_ward_memberships m on m.ward_id = a.id
left join public.admin_areas sc on sc.id = m.subcounty_id
where a.is_current
union all
select
  c.id,
  c.id,
  c.code,
  null::uuid,
  'county',
  c.name,
  c.name,
  c.name,
  c.code,
  c.external_id,
  c.area_km2,
  null::numeric(5, 2),
  c.boundary_version_id,
  null::uuid,
  null::text,
  st_asgeojson(coalesce(c.geom_display, st_multi(c.geom)))::jsonb
from public.counties c
where c.is_current;

comment on view public.map_admin_areas is
  'Administrative areas for web mapping and parent display, including county, constituency, sub-county and ward. Geometry is the display generalisation; area_km2 is measured geometry.';

-- 12. Acceptance guards: the migration fails rather than commit a wrong
--     hierarchy.
do $$
declare
  v_county uuid;
  v_constituencies integer;
  v_subcounties integer;
  v_wards integer;
  v_memberships integer;
  v_unmapped integer;
  v_invalid integer;
  v_duplicate_display integer;
begin
  select id into v_county from public.counties where code = '019';
  if v_county is null then
    raise exception 'Nyeri county 019 is missing';
  end if;

  select count(*) into v_constituencies
  from public.admin_areas where county_id = v_county and level = 'constituency';
  select count(*) into v_subcounties
  from public.admin_areas where county_id = v_county and level = 'sub_county';
  select count(*) into v_wards
  from public.admin_areas where county_id = v_county and level = 'ward';
  select count(*) into v_memberships
  from public.subcounty_ward_memberships;

  if v_constituencies <> 6 then
    raise exception 'expected 6 constituencies, found %', v_constituencies;
  end if;
  if v_subcounties <> 8 then
    raise exception 'expected 8 administrative sub-counties, found %', v_subcounties;
  end if;
  if v_wards <> 30 then
    raise exception 'expected 30 wards, found %', v_wards;
  end if;
  if v_memberships <> 30 then
    raise exception 'expected 30 ward-subcounty memberships, found %', v_memberships;
  end if;

  select count(*) into v_unmapped
  from public.admin_areas w
  where w.level = 'ward'
    and w.county_id = v_county
    and not exists (select 1 from public.subcounty_ward_memberships m where m.ward_id = w.id);
  if v_unmapped <> 0 then
    raise exception '% ward(s) have no sub-county membership', v_unmapped;
  end if;

  select count(*) into v_duplicate_display
  from (
    select display_name from public.admin_areas
    where county_id = v_county and level = 'ward'
    group by display_name having count(*) > 1
  ) d;
  if v_duplicate_display <> 0 then
    raise exception 'ward display names are not unique';
  end if;

  select count(*) into v_invalid
  from public.admin_areas
  where level = 'sub_county' and geom is not null and not st_isvalid(geom);
  if v_invalid <> 0 then
    raise exception '% sub-county geometry value(s) are invalid', v_invalid;
  end if;

  raise notice 'Stage 16 geography verified: % constituencies, % sub-counties, % wards, % memberships',
    v_constituencies, v_subcounties, v_wards, v_memberships;
end $$;

commit;

-- Rollback (manual, deliberate):
--   begin;
--   delete from public.geographic_aliases;
--   delete from public.subcounty_ward_memberships;
--   delete from public.boundary_versions where slug = 'nyeri-subcounty-derived-2026-12-03';
--   delete from public.admin_areas where level = 'sub_county';
--   -- restore names and geometry-bearing columns from stage16_admin_areas_backup
--   commit;
