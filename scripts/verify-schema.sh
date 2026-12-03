#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Apply every NCI migration to a throwaway PostgreSQL cluster.
#
# Why this exists: the development machine has PostgreSQL but no PostGIS, and
# the hosted Supabase project does not exist yet. This script bootstraps the
# Supabase-provided objects (auth schema, anon/authenticated/service_role,
# storage tables) and substitutes `text` for geometry columns so that the
# non-spatial DDL, constraints, functions, triggers and RLS policies can still
# be exercised on every change.
#
# It does NOT prove PostGIS behaviour. Geometry types, GiST indexes and spatial
# predicates must be validated with `supabase db reset` once PostGIS is present.
#
# Usage: scripts/verify-schema.sh
# ---------------------------------------------------------------------------
set -euo pipefail

export LC_ALL=C LANG=C

PORT="${NCI_VERIFY_PORT:-55432}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLUSTER="$(mktemp -d "${TMPDIR:-/tmp}/nci-schema-XXXXXX")"
STUBBED="$(mktemp -d "${TMPDIR:-/tmp}/nci-sql-XXXXXX")"

cleanup() {
  pg_ctl -D "$CLUSTER" stop -m immediate >/dev/null 2>&1 || true
  rm -rf "$CLUSTER" "$STUBBED"
}
trap cleanup EXIT

if ! command -v initdb >/dev/null 2>&1; then
  echo "initdb not found; install PostgreSQL or run this in CI with a service container." >&2
  exit 2
fi

initdb -D "$CLUSTER" -A trust -U postgres --locale=C -E UTF8 >/dev/null
pg_ctl -D "$CLUSTER" -o "-p ${PORT} -k ${CLUSTER}" -l "$CLUSTER/server.log" start >/dev/null

PSQL=(psql -h "$CLUSTER" -p "$PORT" -U postgres -v ON_ERROR_STOP=1 -q)

"${PSQL[@]}" -c "create database nci;"

"${PSQL[@]}" -d nci <<'SQL'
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
SQL

for migration in "$ROOT"/supabase/migrations/*.sql; do
  out="$STUBBED/$(basename "$migration")"
  # PostGIS is absent: geometry columns become text and GiST indexes become
  # btree so the remaining DDL can be validated. Comment text is untouched.
  perl -pe 's/create extension if not exists postgis with schema extensions;\n//;
            s/extensions\.geometry\((?:MultiPolygon|Polygon|Point), 4326\)/text/g;
            s/ using gist \(/ (/g' "$migration" > "$out"
  if ! "${PSQL[@]}" -d nci -f "$out" >/dev/null 2>"$STUBBED/error.log"; then
    echo "MIGRATION FAILED: $(basename "$migration")" >&2
    cat "$STUBBED/error.log" >&2
    exit 1
  fi
  echo "applied $(basename "$migration")"
done

"${PSQL[@]}" -d nci -At <<'SQL'
select 'tables=' || count(*) from pg_tables where schemaname = 'public';
select 'policies=' || count(*) from pg_policies where schemaname = 'public';
select 'enums=' || count(*) from pg_type t
  join pg_namespace n on n.oid = t.typnamespace
  where n.nspname = 'public' and t.typtype = 'e';
select 'quality_reports=' || count(*) from information_schema.tables
  where table_schema = 'public' and table_name = 'quality_reports';
SQL

echo "schema verification OK (PostGIS stubbed; see script header)"
