#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Project-local PostgreSQL 16 + PostGIS cluster.
#
# The hosted Supabase project is the deployment target; this cluster exists so
# the migrations, spatial functions and boundary loader can be executed for
# real on a developer machine. Everything lives under .local/ (git-ignored):
#
#   .tools/micromamba        micromamba binary
#   .local/pgis/             PostgreSQL 16 + PostGIS 3.5 prefix
#   .local/pgdata/           cluster data directory
#   .local/pgsock/           unix socket directory
#   .local/pg.log            server log
#
# Usage:
#   scripts/local-pgis-cluster.sh install   # download micromamba, create prefix
#   scripts/local-pgis-cluster.sh start     # initdb (first run) and start
#   scripts/local-pgis-cluster.sh apply     # compat shim + all migrations
#   scripts/local-pgis-cluster.sh load      # load the validated Nyeri edition
#   scripts/local-pgis-cluster.sh psql      # interactive shell on the cluster
#   scripts/local-pgis-cluster.sh stop
#   scripts/local-pgis-cluster.sh destroy   # stop and delete .local state
#
# Port 55435 keeps it clear of a system PostgreSQL on 5432.
# ---------------------------------------------------------------------------
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PREFIX="$ROOT/.local/pgis"
DATA="$ROOT/.local/pgdata"
SOCK="$ROOT/.local/pgsock"
LOG="$ROOT/.local/pg.log"
PORT="${NCI_LOCAL_PG_PORT:-55435}"
DB="${NCI_LOCAL_PG_DB:-nci}"
DSN="postgresql://postgres@127.0.0.1:$PORT/$DB"
DERIVED="$ROOT/data/objects/nci-datasets/datasets/geoboundaries-ken/gbopen-2026-11-02/derived"

PGCTL="$PREFIX/bin/pg_ctl"
PSQL="$PREFIX/bin/psql"
CREATEDB="$PREFIX/bin/createdb"
DROPDB="$PREFIX/bin/dropdb"

require_prefix() {
  [ -x "$PGCTL" ] || {
    echo "PostgreSQL/PostGIS prefix missing; run: scripts/local-pgis-cluster.sh install" >&2
    exit 1
  }
}

case "${1:-}" in
  install)
    mkdir -p "$ROOT/.tools"
    if [ ! -x "$ROOT/.tools/micromamba" ]; then
      curl -fLs https://micro.mamba.pm/api/micromamba/osx-64/latest \
        | tar -xj -C "$ROOT/.tools" --strip-components=1 bin/micromamba
    fi
    "$ROOT/.tools/micromamba" create -y -p "$PREFIX" -c conda-forge \
      "postgresql=16" postgis
    ;;

  start)
    require_prefix
    mkdir -p "$SOCK"
    if [ ! -d "$DATA" ]; then
      "$PREFIX/bin/initdb" -D "$DATA" -U postgres --encoding=UTF8 --locale=C >/dev/null
    fi
    "$PGCTL" -D "$DATA" -l "$LOG" -w \
      -o "-p $PORT -k $SOCK -c listen_addresses=127.0.0.1" start
    ;;

  stop)
    require_prefix
    "$PGCTL" -D "$DATA" -m fast stop || true
    ;;

  apply)
    require_prefix
    "$PSQL" -h 127.0.0.1 -p "$PORT" -U postgres -d postgres -q \
      -c "drop database if exists $DB" -c "create database $DB" 2>/dev/null || {
        "$DROPDB" -h 127.0.0.1 -p "$PORT" -U postgres --if-exists "$DB"
        "$CREATEDB" -h 127.0.0.1 -p "$PORT" -U postgres "$DB"
      }
    # Supabase puts `extensions` on the default search_path; do the same.
    "$PSQL" -h 127.0.0.1 -p "$PORT" -U postgres -d "$DB" -q \
      -c "alter database $DB set search_path = \"\$user\", public, extensions;"
    "$PSQL" -h 127.0.0.1 -p "$PORT" -U postgres -d "$DB" -v ON_ERROR_STOP=1 -q \
      -f "$ROOT/scripts/local-supabase-compat.sql"
    NCI_DATABASE_URL="$DSN" "$ROOT/scripts/apply-geo-migrations.sh"
    ;;

  load)
    require_prefix
    cd "$ROOT/services/climate-api"
    NCI_DATABASE_URL="$DSN" .venv/bin/python -m nci_geo.cli load --county 019 \
      --adm1 "$DERIVED/nyeri-adm1.geojson" \
      --adm2 "$DERIVED/nyeri-adm2.geojson" \
      --adm3 "$DERIVED/nyeri-adm3.geojson" \
      --dataset-slug geoboundaries-ken --version gbopen-2026-11-02 \
      --approved-by 00000000-0000-4000-8000-000000000019
    ;;

  psql)
    require_prefix
    "$PSQL" -h 127.0.0.1 -p "$PORT" -U postgres -d "$DB"
    ;;

  destroy)
    require_prefix
    "$PGCTL" -D "$DATA" -m immediate stop >/dev/null 2>&1 || true
    rm -rf "$PREFIX" "$DATA" "$SOCK" "$LOG"
    echo "local cluster removed"
    ;;

  *)
    sed -n '2,26p' "${BASH_SOURCE[0]}"
    exit 2
    ;;
esac
