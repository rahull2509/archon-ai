#!/usr/bin/env bash
# Runs once on first container start (empty data directory).
# Creates extensions and the two application roles described in docs/DATABASE_SCHEMA.md:
#   archon_migrator - owns schemas/tables, runs Alembic (DDL). Not used at runtime.
#   archon_app      - runtime role for API + workers. DML only, NOBYPASSRLS, not an owner,
#                     so FORCE ROW LEVEL SECURITY policies always apply.
set -euo pipefail

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set migrator_pw="$ARCHON_MIGRATOR_PASSWORD" \
  --set app_pw="$ARCHON_APP_PASSWORD" \
  --set db="$POSTGRES_DB" <<'SQL'
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS citext;
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE ROLE archon_migrator LOGIN PASSWORD :'migrator_pw' NOSUPERUSER NOCREATEROLE NOBYPASSRLS;
CREATE ROLE archon_app      LOGIN PASSWORD :'app_pw'      NOSUPERUSER NOCREATEROLE NOBYPASSRLS;

GRANT CONNECT, TEMPORARY ON DATABASE :"db" TO archon_app;
GRANT CONNECT, CREATE    ON DATABASE :"db" TO archon_migrator;

-- Lock down the public schema; application objects live in domain schemas.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
SQL
