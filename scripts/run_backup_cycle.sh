#!/bin/sh
set -u

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
if sh "$SCRIPT_DIR/backup_postgres.sh"; then
  if ! BACKUP_DIR="${BACKUP_DIR:-/backups}" sh "$SCRIPT_DIR/write_backup_status.sh" success; then
    echo "Backup succeeded but publishing its success status failed." >&2
    exit 1
  fi
  exit 0
fi

echo "PostgreSQL backup failed; publishing failure status for monitoring." >&2
if ! BACKUP_DIR="${BACKUP_DIR:-/backups}" sh "$SCRIPT_DIR/write_backup_status.sh" failure; then
  echo "Could not publish PostgreSQL backup failure status." >&2
fi
exit 1
