#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Backup and restore verification for a local/isolated NCI PostgreSQL database.
#
# Usage:
#   NCI_DATABASE_URL='postgresql://...' scripts/backup-local.sh
#   NCI_DATABASE_URL='postgresql://...' scripts/backup-local.sh --backup-only
#
# It refuses non-loopback hosts unless ALLOW_REMOTE_RESTORE_TEST=1 is set, so it
# cannot accidentally create/drop a verification database on production. The
# restore always targets a NEW database whose name starts with
# nci_restore_verify_ and is dropped after verification.
#
# Output: .local/backups/nci-<timestamp>.dump (never committed).
# ---------------------------------------------------------------------------
set -euo pipefail

DSN="${NCI_DATABASE_URL:-}"
if [ -z "$DSN" ]; then
  echo "NCI_DATABASE_URL is not set." >&2
  exit 2
fi

HOST="$(python3 - "$DSN" <<'PY'
import sys
from urllib.parse import urlparse
u = urlparse(sys.argv[1])
print(u.hostname or "")
PY
)"
case "$HOST" in
  127.0.0.1|localhost|::1) ;;
  *)
    if [ "${ALLOW_REMOTE_RESTORE_TEST:-0}" != "1" ]; then
      echo "Refusing to create/drop a verification database on non-loopback host '$HOST'." >&2
      echo "Set ALLOW_REMOTE_RESTORE_TEST=1 only against an isolated staging database." >&2
      exit 3
    fi
    ;;
esac

PG_BIN="${PG_BIN:-}"
if [ -z "$PG_BIN" ]; then
  if command -v pg_dump >/dev/null 2>&1 && command -v pg_restore >/dev/null 2>&1; then
    PG_BIN="$(dirname "$(command -v pg_dump)")"
  else
    PG_BIN="$PWD/.local/pgis/bin"
  fi
fi
PG_DUMP="$PG_BIN/pg_dump"
PG_RESTORE="$PG_BIN/pg_restore"
PSQL="$PG_BIN/psql"
for binary in "$PG_DUMP" "$PG_RESTORE" "$PSQL"; do
  [ -x "$binary" ] || { echo "Missing PostgreSQL binary: $binary" >&2; exit 4; }
done

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_DIR="$PWD/.local/backups"
mkdir -p "$OUT_DIR"
DUMP="$OUT_DIR/nci-$STAMP.dump"

echo "--- backup ---"
"$PG_DUMP" "$DSN" --format=custom --no-owner --file="$DUMP"
SIZE="$(wc -c < "$DUMP" | tr -d ' ')"
echo "backup=$DUMP bytes=$SIZE"
[ "$SIZE" -gt 0 ] || { echo "Backup is empty" >&2; exit 5; }

if [ "${1:-}" = "--backup-only" ]; then
  echo "backup only; no restore test performed"
  exit 0
fi

DB_NAME="nci_restore_verify_$(echo "$STAMP" | tr '[:upper:]' '[:lower:]')"
BASE_DSN="${DSN%%\?*}"
ADMIN_DSN="${BASE_DSN%/*}/postgres"
RESTORE_DSN="${BASE_DSN%/*}/$DB_NAME"
cleanup() {
  "$PSQL" "$ADMIN_DSN" -v ON_ERROR_STOP=1 \
    -c "drop database if exists \"$DB_NAME\" with (force)" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "--- restore into $DB_NAME ---"
"$PSQL" "$ADMIN_DSN" -v ON_ERROR_STOP=1 -c "create database \"$DB_NAME\"" >/dev/null
"$PG_RESTORE" --dbname="$RESTORE_DSN" --no-owner --exit-on-error "$DUMP" >/dev/null
echo "restore=ok"

echo "--- verification ---"
"$PSQL" "$RESTORE_DSN" -v ON_ERROR_STOP=1 -At <<'SQL'
select 'tables=' || count(*) from pg_tables where schemaname='public';
select 'datasets=' || count(*) from public.datasets;
select 'dataset_versions=' || count(*) from public.dataset_versions;
select 'migrations=' || count(*) from public.nci_schema_migrations;
select 'alerts=' || count(*) from public.alerts;
select 'postgis=' || extensions.postgis_version();
SQL

echo "restore verification passed; $DB_NAME dropped"
