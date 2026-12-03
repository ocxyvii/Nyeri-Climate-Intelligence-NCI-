#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Apply the NCI migrations to a real PostgreSQL database with PostGIS.
#
# This is the only script that proves the spatial DDL. It refuses to run
# against a database that does not already have PostGIS available, and it never
# creates or drops the database.
#
# Usage:
#   NCI_DATABASE_URL='postgresql://...' scripts/apply-geo-migrations.sh --check
#   NCI_DATABASE_URL='postgresql://...' scripts/apply-geo-migrations.sh
#   NCI_DATABASE_URL='postgresql://...' scripts/apply-geo-migrations.sh --baseline
#
# --check     inspect the target and list applied/pending migrations.
# --baseline  record the checksums of an existing, already-migrated schema
#             without running the files. Only valid when public.datasets exists
#             and the ledger is empty. Never use it to pretend a fresh database
#             has been migrated.
# (default)   apply pending migration files in filename order with ON_ERROR_STOP
#             and record each checksum in public.nci_schema_migrations.
#
# Checksums make the run repeatable: a file already recorded with the same
# checksum is skipped, and a changed file aborts instead of silently drifting.
# ---------------------------------------------------------------------------
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DSN="${NCI_DATABASE_URL:-}"
MODE="${1:-apply}"

case "$MODE" in
  --check|--baseline|apply) ;;
  *)
    echo "Unknown option: $MODE (use --check, --baseline or no option)" >&2
    exit 2
    ;;
esac

if [ -z "$DSN" ]; then
  cat >&2 <<'MSG'
NCI_DATABASE_URL is not set.

Add the Supabase Session pooler URI to .env.local, for example:
  NCI_DATABASE_URL='postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require'

Then re-run:
  set -a; . ./.env.local; set +a; scripts/apply-geo-migrations.sh
MSG
  exit 2
fi

PSQL=(psql "$DSN" -v ON_ERROR_STOP=1 -q)

if command -v shasum >/dev/null 2>&1; then
  checksum() { shasum -a 256 "$1" | awk '{print $1}'; }
elif command -v sha256sum >/dev/null 2>&1; then
  checksum() { sha256sum "$1" | awk '{print $1}'; }
else
  echo "Neither shasum nor sha256sum is available; cannot track migration checksums." >&2
  exit 2
fi

echo "--- target ---"
"${PSQL[@]}" -At <<'SQL'
select 'server=' || version();
select 'database=' || current_database();
select 'current_user=' || current_user;
select 'postgis_available=' || exists (select 1 from pg_available_extensions where name = 'postgis');
select 'postgis_installed=' || exists (select 1 from pg_extension where extname = 'postgis');
select 'postgis_schema=' || coalesce(
  (select n.nspname from pg_extension e join pg_namespace n on n.oid = e.extnamespace
   where e.extname = 'postgis'), 'not installed');
select 'roles_present=' || (
  select count(*) from pg_roles where rolname in ('anon','authenticated','service_role')
);
SQL

if [ "$MODE" = "--check" ]; then
  echo "--- migrations ---"
  CHECK_LEDGER="$("${PSQL[@]}" -tAc "select to_regclass('public.nci_schema_migrations') is not null" | grep -q t && echo yes || echo no)"
  echo "ledger=$CHECK_LEDGER"
  if [ "$CHECK_LEDGER" = "yes" ]; then
    echo "recorded=$("${PSQL[@]}" -tAc "select count(*) from public.nci_schema_migrations")"
  else
    echo "recorded=0"
  fi
  for migration in "$ROOT"/supabase/migrations/*.sql; do
    name="$(basename "$migration")"
    recorded="$("${PSQL[@]}" -tAc "select checksum from public.nci_schema_migrations where filename = '$name'" 2>/dev/null || true)"
    if [ -n "$recorded" ]; then
      if [ "$recorded" = "$(checksum "$migration")" ]; then
        echo "applied  $name"
      else
        echo "CHANGED  $name (recorded checksum differs from the file)"
      fi
    else
      echo "pending  $name"
    fi
  done
  echo "check only; no migration applied"
  exit 0
fi

if ! "${PSQL[@]}" -tAc "select exists (select 1 from pg_available_extensions where name='postgis')" | grep -q t; then
  echo "PostGIS is not available on this server. Supabase includes it; a plain" >&2
  echo "PostgreSQL install needs the postgis package. Nothing was applied." >&2
  exit 3
fi

# Fail before writing anything if this is an unrelated non-empty schema.
TABLE_COUNT="$("${PSQL[@]}" -tAc "select count(*) from pg_tables where schemaname='public'")"
if [ "$TABLE_COUNT" -ne 0 ] && ! "${PSQL[@]}" -tAc "select to_regclass('public.datasets') is not null" | grep -q t; then
  echo "Target has $TABLE_COUNT public tables but no public.datasets; refusing to apply" >&2
  echo "NCI migrations into an unrelated schema." >&2
  exit 4
fi

LEDGER_EXISTS="$("${PSQL[@]}" -tAc "select to_regclass('public.nci_schema_migrations') is not null" | grep -q t && echo yes || echo no)"
RECORDED=0
if [ "$LEDGER_EXISTS" = "yes" ]; then
  RECORDED="$("${PSQL[@]}" -tAc "select count(*) from public.nci_schema_migrations")"
fi

if [ "$MODE" = "--baseline" ]; then
  if [ "$RECORDED" -ne 0 ]; then
    echo "The migration ledger already has $RECORDED rows; nothing to baseline." >&2
    exit 5
  fi
  if ! "${PSQL[@]}" -tAc "select to_regclass('public.datasets') is not null" | grep -q t; then
    echo "public.datasets is absent; a database without the NCI schema cannot be baselined." >&2
    echo "Run the script without --baseline to apply the migrations." >&2
    exit 6
  fi
  "${PSQL[@]}" -c "create table if not exists public.nci_schema_migrations (
    filename text primary key,
    checksum text not null,
    applied_at timestamptz not null default now()
  );"
  for migration in "$ROOT"/supabase/migrations/*.sql; do
    name="$(basename "$migration")"
    "${PSQL[@]}" -c "insert into public.nci_schema_migrations (filename, checksum)
      values ('$name', '$(checksum "$migration")')
      on conflict (filename) do nothing;"
  done
  echo "baselined $(basename "$ROOT")/supabase/migrations without executing DDL"
  exit 0
fi

# A pre-existing NCI schema with no ledger must be inspected and baselined
# deliberately. Applying from the start would fail halfway on existing objects.
if [ "$LEDGER_EXISTS" = "no" ] && [ "$TABLE_COUNT" -ne 0 ]; then
  echo "Target already has $TABLE_COUNT public tables but no migration ledger." >&2
  echo "If the schema is the expected NCI schema, run once with --baseline, then" >&2
  echo "re-run --check. Otherwise inspect the target before applying anything." >&2
  exit 5
fi

"${PSQL[@]}" -c "create table if not exists public.nci_schema_migrations (
  filename text primary key,
  checksum text not null,
  applied_at timestamptz not null default now()
);"

for migration in "$ROOT"/supabase/migrations/*.sql; do
  name="$(basename "$migration")"
  sum="$(checksum "$migration")"
  recorded="$("${PSQL[@]}" -tAc "select checksum from public.nci_schema_migrations where filename = '$name'" 2>/dev/null || true)"
  if [ -n "$recorded" ]; then
    if [ "$recorded" != "$sum" ]; then
      echo "Migration $name changed after it was applied; refusing to continue." >&2
      echo "Add a new migration instead of editing an applied one." >&2
      exit 7
    fi
    echo "skipping $name (already applied)"
    continue
  fi
  echo "applying $name"
  "${PSQL[@]}" -f "$migration" >/dev/null
  "${PSQL[@]}" -c "insert into public.nci_schema_migrations (filename, checksum)
    values ('$name', '$sum');"
done

echo
echo "--- result ---"
"${PSQL[@]}" -At <<'SQL'
select 'postgis=' || postgis_version();
select 'tables=' || count(*) from pg_tables where schemaname = 'public';
select 'geo_tables=' || count(*) from pg_tables
  where schemaname = 'public'
    and tablename in ('crs_definitions','boundary_versions','boundary_geometry_repairs',
                      'geographic_layers','raster_products','zonal_statistics','map_layers');
select 'spatial_indexes=' || count(*) from pg_indexes
  where schemaname = 'public' and indexdef ilike '%using gist%';
select 'policies=' || count(*) from pg_policies where schemaname = 'public';
select 'migrations_recorded=' || count(*) from public.nci_schema_migrations;
select 'counties=' || count(*) from public.counties;
select 'admin_areas=' || count(*) from public.admin_areas;
SQL

echo "migrations applied"
