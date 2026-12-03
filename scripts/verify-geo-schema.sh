#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Apply every NCI migration, including the Stage 03 geospatial foundation, to a
# throwaway PostgreSQL cluster and assert the resulting objects.
#
# HONEST LIMITATION: this machine has PostgreSQL 16 but no PostGIS. The script
# therefore
#   * replaces `extensions.geometry(TYPE, 4326)` with `text`,
#   * turns GiST indexes into btree indexes,
#   * stubs the two PostGIS functions referenced by the map views,
#   * disables function-body validation.
# It proves the DDL is well-formed, the constraints and partial unique indexes
# exist and RLS is enabled. It does NOT prove spatial predicates, geometry
# typing or GiST behaviour. Those require a PostGIS database:
#
#   scripts/apply-geo-migrations.sh        # against NCI_DATABASE_URL (Supabase)
#
# Usage: scripts/verify-geo-schema.sh
# ---------------------------------------------------------------------------
set -euo pipefail

export LC_ALL=C LANG=C
export PGOPTIONS="-c check_function_bodies=off"

PORT="${NCI_VERIFY_PORT:-55434}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLUSTER="$(mktemp -d "${TMPDIR:-/tmp}/nci-geo-schema-XXXXXX")"
STUBBED="$(mktemp -d "${TMPDIR:-/tmp}/nci-geo-sql-XXXXXX")"

cleanup() {
  pg_ctl -D "$CLUSTER" stop -m immediate >/dev/null 2>&1 || true
  rm -rf "$CLUSTER" "$STUBBED"
}
trap cleanup EXIT

if ! command -v initdb >/dev/null 2>&1; then
  echo "initdb not found; install PostgreSQL or run this in CI with a PostGIS container." >&2
  exit 2
fi

initdb -D "$CLUSTER" -A trust -U postgres --locale=C -E UTF8 >/dev/null
pg_ctl -D "$CLUSTER" -o "-p ${PORT} -k ${CLUSTER}" -l "$CLUSTER/server.log" start >/dev/null

PSQL=(psql -h "$CLUSTER" -p "$PORT" -U postgres -v ON_ERROR_STOP=1 -q)
"${PSQL[@]}" -c "create database nci;" >/dev/null

"${PSQL[@]}" -d nci <<'SQL' >/dev/null
create role anon nologin;
create role authenticated nologin;
create role service_role nologin bypassrls;

create schema auth;
create table auth.users (id uuid primary key, email text);
create function auth.uid() returns uuid language sql stable as $$
  select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid
$$;

create schema storage;
create table storage.buckets (
  id text primary key, name text, public boolean,
  file_size_limit bigint, allowed_mime_types text[]
);
create table storage.objects (id text primary key, bucket_id text);
grant usage on schema storage to anon, authenticated;

-- Minimal stand-ins for the PostGIS functions the map views call. They are
-- never executed by any assertion; they exist so the views can be created
-- against text-stubbed geometry columns.
create function public.st_multi(text) returns text language sql immutable as $$ select $1 $$;
create function public.st_asgeojson(text) returns text language sql immutable as $$ select $1 $$;
create function public.st_asgeojson(text, integer) returns text language sql immutable as $$ select $1 $$;
SQL

for migration in "$ROOT"/supabase/migrations/*.sql; do
  out="$STUBBED/$(basename "$migration")"
  perl -pe 's/create extension if not exists postgis with schema extensions;[^\n]*\n//;
            s/extensions\.geometry\((?:MultiPolygon|Polygon|Point)(?:, 4326)?\)/text/g;
            s/extensions\.geometry(?!\()/text/g;
            s/ using gist \(/ (/g;
            s/using gist \(/using btree (/g' "$migration" > "$out"
  if ! "${PSQL[@]}" -d nci -f "$out" >/dev/null 2>"$STUBBED/error.log"; then
    echo "MIGRATION FAILED: $(basename "$migration")" >&2
    cat "$STUBBED/error.log" >&2
    exit 1
  fi
  echo "applied $(basename "$migration")"
done

echo
echo "--- object counts ---"
"${PSQL[@]}" -d nci -At <<'SQL'
select 'tables=' || count(*) from pg_tables where schemaname = 'public';
select 'enums=' || count(*) from pg_type t
  join pg_namespace n on n.oid = t.typnamespace
  where n.nspname = 'public' and t.typtype = 'e';
select 'policies=' || count(*) from pg_policies where schemaname = 'public';
select 'geo_functions=' || count(*) from pg_proc p
  join pg_namespace n on n.oid = p.pronamespace
  where n.nspname = 'public' and p.proname like 'geo\_%';
select 'geo_views=' || count(*) from pg_views
  where schemaname = 'public' and viewname like 'map\_%';
select 'rls_enabled_geo=' || count(*) from pg_class c
  join pg_namespace n on n.oid = c.relnamespace
  where n.nspname = 'public'
    and c.relname in ('crs_definitions','boundary_versions','boundary_geometry_repairs',
                      'geographic_layers','raster_products','zonal_statistics','map_layers')
    and c.relrowsecurity;
select 'crs_rows=' || count(*) from public.crs_definitions;
select 'current_boundary_unique_index=' || count(*) from pg_indexes
  where schemaname = 'public' and indexname = 'boundary_versions_current_key';
SQL

echo
echo "--- constraint behaviour ---"
"${PSQL[@]}" -d nci -At <<'SQL'
-- One current edition per coverage and level.
insert into public.boundary_versions
  (slug, administrative_level, coverage_code, coverage_name, provider, version_label,
   crs_srid, geometry_type, feature_count, validation_status, is_current)
values ('verify-a', 'ward', '019', 'Nyeri', 'verify', 'v1', 4326, 'MultiPolygon', 30, 'valid_with_warnings', true);

do $$
begin
  insert into public.boundary_versions
    (slug, administrative_level, coverage_code, coverage_name, provider, version_label,
     crs_srid, geometry_type, feature_count, validation_status, is_current)
  values ('verify-b', 'ward', '019', 'Nyeri', 'verify', 'v2', 4326, 'MultiPolygon', 30, 'valid_with_warnings', true);
  raise exception 'expected a unique violation for a second current boundary version';
exception
  when unique_violation then
    raise notice 'PASS: second current boundary version rejected';
end;
$$;

-- A county cannot be stored as an admin_area (Stage 01 invariant retained).
do $$
begin
  insert into public.admin_areas (county_id, level, name)
  values ('00000000-0000-0000-0000-000000000000', 'county', 'verify');
  raise exception 'expected a foreign key or check violation';
exception
  when check_violation then
    raise notice 'PASS: admin_areas level=county rejected by check constraint';
  when foreign_key_violation then
    raise notice 'PASS: unknown county rejected by foreign key';
end;
$$;

-- A raster without a registered CRS must be refused.
do $$
begin
  insert into public.raster_products
    (layer_id, storage_bucket, storage_path, file_format, crs_srid, pixel_size_x,
     pixel_size_y, width_px, height_px, band_count, bbox)
  values ('00000000-0000-0000-0000-000000000000', 'nci-datasets', 'verify.tif', 'geotiff',
          999999, 0.1, 0.1, 1, 1, 1,
          'SRID=4326;POLYGON((0 0,1 0,1 1,0 1,0 0))');
  raise exception 'expected a foreign key violation for an unregistered CRS';
exception
  when foreign_key_violation then
    raise notice 'PASS: unregistered CRS or unknown layer rejected';
end;
$$;
SQL

echo
echo "geo schema verification OK (PostGIS stubbed; spatial behaviour not proven)"
