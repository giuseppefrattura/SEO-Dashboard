#!/usr/bin/env bash
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "Uso: $0 <percorso/al/backup.sql.gz>"
  exit 1
fi

BACKUP_FILE="$1"
if [ ! -f "$BACKUP_FILE" ]; then
  echo "File non trovato: $BACKUP_FILE"
  exit 1
fi

if [ -f .env ]; then
  # shellcheck disable=SC1091
  source .env
fi

PG_USER="${POSTGRES_USER:-seodashboard}"
PG_DB="${POSTGRES_DB:-seodashboard}"

echo "Ripristino database ${PG_DB} da ${BACKUP_FILE}..."
gunzip -c "$BACKUP_FILE" | docker compose exec -T db psql -U "$PG_USER" -d "$PG_DB"
echo "Ripristino completato."
