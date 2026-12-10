#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${1:-./backups}"
mkdir -p "$BACKUP_DIR"

if [ -f .env ]; then
  # shellcheck disable=SC1091
  source .env
fi

PG_USER="${POSTGRES_USER:-seodashboard}"
PG_DB="${POSTGRES_DB:-seodashboard}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
OUT_FILE="${BACKUP_DIR}/seodashboard_${TIMESTAMP}.sql.gz"

echo "Creazione backup PostgreSQL in ${OUT_FILE}..."
docker compose exec -T db pg_dump -U "$PG_USER" -d "$PG_DB" | gzip > "$OUT_FILE"
echo "Backup completato: ${OUT_FILE}"
