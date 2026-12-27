#!/bin/sh
set -eu

: "${RESTORE_CONFIRM:?Defina RESTORE_CONFIRM=YES após confirmar o destino.}"
: "${RESTORE_TARGET_DATABASE:?Informe RESTORE_TARGET_DATABASE.}"
: "${PGHOST:?PGHOST é obrigatório}"
: "${PGUSER:?PGUSER é obrigatório}"
: "${PGPASSWORD:?PGPASSWORD é obrigatório}"
: "${BACKUP_FILE:?Informe BACKUP_FILE com o caminho do arquivo .dump.}"

if [ "$RESTORE_CONFIRM" != "YES" ]; then
  echo "Restauração cancelada: RESTORE_CONFIRM precisa ser exatamente YES." >&2
  exit 2
fi
case "$RESTORE_TARGET_DATABASE" in
  ''|*[!A-Za-z0-9_]*)
    echo "RESTORE_TARGET_DATABASE contém caracteres não permitidos." >&2
    exit 2
    ;;
esac
case "$BACKUP_FILE" in
  *.dump) ;;
  *) echo "BACKUP_FILE precisa apontar para um arquivo .dump." >&2; exit 2 ;;
esac
[ -f "$BACKUP_FILE" ] || { echo "Arquivo de backup não encontrado." >&2; exit 2; }
[ -f "$BACKUP_FILE.sha256" ] || { echo "Checksum do backup não encontrado." >&2; exit 2; }

BACKUP_DIR="$(dirname "$BACKUP_FILE")"
BACKUP_NAME="$(basename "$BACKUP_FILE")"
(
  cd "$BACKUP_DIR"
  sha256sum -c "$BACKUP_NAME.sha256"
)
pg_restore --list "$BACKUP_FILE" >/dev/null
printf 'Restaurando backup em banco de destino: %s\n' "$RESTORE_TARGET_DATABASE"
pg_restore --clean --if-exists --no-owner --no-privileges \
  --dbname="$RESTORE_TARGET_DATABASE" "$BACKUP_FILE"
printf 'Restauração concluída. Execute as verificações funcionais antes de liberar o ambiente.\n'
