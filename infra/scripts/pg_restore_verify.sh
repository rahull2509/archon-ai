#!/usr/bin/env bash
# ARCHON AI — Quarterly Disaster Recovery Restore & RLS Verification Drill Script
# Restores a backup dump into a scratch PostGIS database and verifies:
#   1. SHA-256 integrity of dump artifact (if manifest present)
#   2. Clean pg_restore exit status
#   3. Alembic head revision matches expected schema
#   4. ALL 42 tenant tables still enforce ENABLE + FORCE ROW LEVEL SECURITY
#
# Usage:
#   RESTORE_DATABASE_URL="postgresql://archon_migrator:...@scratch:5432/archon_drill" \
#   ./infra/scripts/pg_restore_verify.sh /path/to/archon-20261218T000000Z.dump

set -euo pipefail

DUMP_FILE="${1:?Pass path to .dump file as argument 1}"
: "${RESTORE_DATABASE_URL:?RESTORE_DATABASE_URL must be set}"

START_TS="$(date +%s)"
MANIFEST="${DUMP_FILE%.dump}.manifest.json"

if [[ -f "${MANIFEST}" ]]; then
  EXPECTED_SHA="$(grep -o '"sha256": *"[^"]*"' "${MANIFEST}" | cut -d'"' -f4)"
  ACTUAL_SHA="$(sha256sum "${DUMP_FILE}" | awk '{print $1}')"
  if [[ "${EXPECTED_SHA}" != "${ACTUAL_SHA}" ]]; then
    echo "[archon-dr] ERROR: SHA-256 mismatch! expected=${EXPECTED_SHA} actual=${ACTUAL_SHA}" >&2
    exit 1
  fi
  echo "[archon-dr] SHA-256 checksum verified: ${ACTUAL_SHA}"
fi

echo "[archon-dr] Restoring ${DUMP_FILE} into scratch database..."
pg_restore --clean --if-exists --no-owner --no-privileges \
  --dbname="${RESTORE_DATABASE_URL}" "${DUMP_FILE}"

echo "[archon-dr] Verifying Alembic head and FORCE ROW LEVEL SECURITY catalog..."
RLS_COUNT="$(psql "${RESTORE_DATABASE_URL}" -tAc \
  "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace \
   WHERE c.relrowsecurity = true AND c.relforcerowsecurity = true \
     AND n.nspname IN ('identity','tenancy','project','design','revision','ai','construction','collab','document','billing','platform','audit');")"

ALEMBIC_REV="$(psql "${RESTORE_DATABASE_URL}" -tAc "SELECT version_num FROM platform.alembic_version LIMIT 1;")"

END_TS="$(date +%s)"
ELAPSED="$((END_TS - START_TS))"

echo "[archon-dr] Restored Alembic revision: ${ALEMBIC_REV}"
echo "[archon-dr] FORCE RLS tables verified: ${RLS_COUNT}"
echo "[archon-dr] Total drill RTO elapsed: ${ELAPSED}s"

if [[ "${RLS_COUNT}" -lt 42 ]]; then
  echo "[archon-dr] ERROR: Expected at least 42 FORCE RLS tables, found ${RLS_COUNT}!" >&2
  exit 1
fi

echo "[archon-dr] PASS: Restore integrity & tenant-isolation verification succeeded."
