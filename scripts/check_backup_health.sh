#!/bin/sh
set -eu

BACKUP_DIR="${BACKUP_DIR:-/backups}"
MAX_AGE_MINUTES="${BACKUP_MAX_AGE_MINUTES:-1500}"

case "$MAX_AGE_MINUTES" in
  ''|*[!0-9]*|0) echo "BACKUP_MAX_AGE_MINUTES deve ser um inteiro positivo." >&2; exit 2 ;;
esac
if [ "${#MAX_AGE_MINUTES}" -gt 6 ] || [ "$MAX_AGE_MINUTES" -gt 525600 ]; then
  echo "BACKUP_MAX_AGE_MINUTES não pode exceder 525600." >&2
  exit 2
fi

LATEST=""
for candidate in "$BACKUP_DIR"/investai-*.dump; do
  [ -f "$candidate" ] || continue
  if [ -z "$LATEST" ] || [ "$candidate" -nt "$LATEST" ]; then
    LATEST="$candidate"
  fi
done

if [ -z "$LATEST" ]; then
  echo "Nenhum backup PostgreSQL encontrado." >&2
  exit 1
fi

if [ ! -f "$LATEST.sha256" ]; then
  echo "Checksum do backup mais recente ausente." >&2
  exit 1
fi

NOW_EPOCH="$(date +%s)"
FILE_EPOCH="$(stat -c %Y "$LATEST")"
AGE_SECONDS=$((NOW_EPOCH - FILE_EPOCH))
MAX_AGE_SECONDS=$((MAX_AGE_MINUTES * 60))

if [ "$AGE_SECONDS" -lt 0 ] || [ "$AGE_SECONDS" -gt "$MAX_AGE_SECONDS" ]; then
  echo "Backup PostgreSQL mais recente está fora da janela de validade." >&2
  exit 1
fi

BACKUP_NAME="$(basename "$LATEST")"
(
  cd "$BACKUP_DIR"
  sha256sum -c "$BACKUP_NAME.sha256" >/dev/null
) || {
  echo "Checksum do backup PostgreSQL inválido." >&2
  exit 1
}

echo "Backup PostgreSQL recente e checksum válido."
