#!/bin/sh
set -eu

: "${PGHOST:?PGHOST é obrigatório}"
: "${PGUSER:?PGUSER é obrigatório}"
: "${PGDATABASE:?PGDATABASE é obrigatório}"
: "${PGPASSWORD:?PGPASSWORD é obrigatório}"

BACKUP_DIR="${BACKUP_DIR:-/backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
case "$RETENTION_DAYS" in
  ''|*[!0-9]*) echo "BACKUP_RETENTION_DAYS deve ser um inteiro não negativo." >&2; exit 2 ;;
esac

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
umask 077

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
FILE="investai-${STAMP}.dump"
TMP_DUMP="$(mktemp "$BACKUP_DIR/.investai-dump.XXXXXX")"
TMP_SUM="$(mktemp "$BACKUP_DIR/.investai-sum.XXXXXX")"
cleanup() {
  rm -f "$TMP_DUMP" "$TMP_SUM"
}
trap cleanup EXIT HUP INT TERM

pg_dump --format=custom --no-owner --no-acl --file="$TMP_DUMP"
HASH="$(sha256sum "$TMP_DUMP" | awk '{print $1}')"
printf '%s  %s\n' "$HASH" "$FILE" > "$TMP_SUM"

mv "$TMP_DUMP" "$BACKUP_DIR/$FILE"
mv "$TMP_SUM" "$BACKUP_DIR/$FILE.sha256"
chmod 600 "$BACKUP_DIR/$FILE" "$BACKUP_DIR/$FILE.sha256"

find "$BACKUP_DIR" -type f -name 'investai-*.dump' -mtime "+$RETENTION_DAYS" -delete
find "$BACKUP_DIR" -type f -name 'investai-*.dump.sha256' -mtime "+$RETENTION_DAYS" -delete

printf 'Backup PostgreSQL criado e verificado: %s\n' "$FILE"
