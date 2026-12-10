#!/usr/bin/env bash
# Back up the production-like KnowledgeOS stack.
#
# Creates a compressed PostgreSQL dump and a tarball of the shared media volume
# under ./backups. The dump runs inside the database container so no password
# is written to disk or printed by this script.
#
# Usage:
#   ./scripts/backup.sh
#   BACKUP_DIR=/mnt/backups ./scripts/backup.sh
#
# Restore outline (stop the app first):
#   gunzip -c backups/db-<stamp>.sql.gz | \
#     docker compose -f docker-compose.prod.yml exec -T db \
#     sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
#   docker run --rm -v knowledgeos_prod_media:/data -v "$PWD/backups":/backup \
#     alpine sh -c 'cd /data && tar xzf /backup/media-<stamp>.tgz'
set -euo pipefail

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"

if [ -z "$(docker compose -f "$COMPOSE_FILE" ps --status running --quiet db 2>/dev/null)" ]; then
  echo "The db service is not running for $COMPOSE_FILE." >&2
  exit 1
fi

mkdir -p "$BACKUP_DIR"
DB_OUT="$BACKUP_DIR/db-$STAMP.sql.gz"
MEDIA_OUT="$BACKUP_DIR/media-$STAMP.tgz"

echo "Dumping PostgreSQL to $DB_OUT"
docker compose -f "$COMPOSE_FILE" exec -T db \
  sh -c 'pg_dump --no-owner --no-privileges -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
  | gzip -9 >"$DB_OUT"

echo "Archiving media volume to $MEDIA_OUT"
docker run --rm \
  -v knowledgeos_prod_media:/data:ro \
  -v "$(cd "$BACKUP_DIR" && pwd)":/backup \
  alpine:3.20 \
  tar czf "/backup/$(basename "$MEDIA_OUT")" -C /data .

echo "Done."
echo "  $DB_OUT"
echo "  $MEDIA_OUT"
