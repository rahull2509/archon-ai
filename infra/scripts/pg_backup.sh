#!/usr/bin/env bash
# ARCHON AI — Logical PostgreSQL/PostGIS Backup Script with SHA-256 & Optional S3 Upload
# Usage:
#   DATABASE_URL="postgresql://archon_migrator:...@host:5432/archon" \
#   BACKUP_DIR="/var/backups/archon" \
#   S3_BUCKET="s3://archon-prod-backups" \
#   ./infra/scripts/pg_backup.sh

set -euo pipefail

: "${DATABASE_URL:?DATABASE_URL must be set}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${BACKUP_DIR}/archon-${TIMESTAMP}.dump"
MANIFEST="${BACKUP_DIR}/archon-${TIMESTAMP}.manifest.json"

mkdir -p "${BACKUP_DIR}"

echo "[archon-backup] Starting pg_dump (custom compressed format) at ${TIMESTAMP}..."
pg_dump --format=custom --compress=6 --no-owner --no-privileges \
  --file="${OUT_FILE}" "${DATABASE_URL}"

SHA256="$(sha256sum "${OUT_FILE}" | awk '{print $1}')"
SIZE_BYTES="$(stat -c%s "${OUT_FILE}" 2>/dev/null || stat -f%z "${OUT_FILE}")"

cat > "${MANIFEST}" <<EOF
{
  "timestamp_utc": "${TIMESTAMP}",
  "file": "$(basename "${OUT_FILE}")",
  "sha256": "${SHA256}",
  "size_bytes": ${SIZE_BYTES}
}
EOF

echo "[archon-backup] Completed: ${OUT_FILE} (${SIZE_BYTES} bytes, sha256=${SHA256})"

if [[ -n "${S3_BUCKET:-}" ]]; then
  echo "[archon-backup] Uploading to ${S3_BUCKET%/}/postgres/ with SSE-KMS..."
  aws s3 cp "${OUT_FILE}" "${S3_BUCKET%/}/postgres/$(basename "${OUT_FILE}")" --sse aws:kms
  aws s3 cp "${MANIFEST}" "${S3_BUCKET%/}/postgres/$(basename "${MANIFEST}")" --sse aws:kms
  echo "[archon-backup] S3 upload complete."
fi
