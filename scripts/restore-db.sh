#!/bin/sh
# Run inside the db container by scripts/restore.ps1: replaces the app database with /tmp/bharat.dump.
set -e
psql -U "$POSTGRES_USER" -d postgres -q -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE IF EXISTS \"$POSTGRES_DB\" WITH (FORCE)" -c "CREATE DATABASE \"$POSTGRES_DB\""
pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --exit-on-error /tmp/bharat.dump
rm -f /tmp/bharat.dump
echo "tables restored: $(psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")"
