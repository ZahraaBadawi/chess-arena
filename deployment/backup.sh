#!/usr/bin/env bash
# Daily PostgreSQL backup (cron: 0 3 * * * /opt/chess-arena/deployment/backup.sh)
set -euo pipefail
BACKUP_DIR="${BACKUP_DIR:-/var/backups/chess-arena}"
DB_NAME="${DB_NAME:-chess_arena}"
KEEP_DAYS="${KEEP_DAYS:-14}"
mkdir -p "$BACKUP_DIR"
STAMP="$(date +%Y%m%d-%H%M%S)"
pg_dump --format=custom "$DB_NAME" > "$BACKUP_DIR/chess_arena-$STAMP.dump"
find "$BACKUP_DIR" -name 'chess_arena-*.dump' -mtime +"$KEEP_DAYS" -delete
echo "Backup written: $BACKUP_DIR/chess_arena-$STAMP.dump"
