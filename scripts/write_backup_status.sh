#!/bin/sh
set -eu

RESULT="${1:-}"
case "$RESULT" in
  success|failure) ;;
  *) echo "Uso: write_backup_status.sh success|failure" >&2; exit 2 ;;
esac

BACKUP_DIR="${BACKUP_DIR:-/backups}"
METRICS_DIR="${BACKUP_METRICS_DIR:-$BACKUP_DIR/metrics}"
STATUS_FILE="$METRICS_DIR/investai_backup.prom"
mkdir -p "$METRICS_DIR"
chmod 700 "$METRICS_DIR"
umask 077

LAST_SUCCESS=0
if [ -f "$STATUS_FILE" ]; then
  EXISTING="$(awk '$1 == "investai_backup_last_success_timestamp_seconds" {print $2; exit}' "$STATUS_FILE" 2>/dev/null || true)"
  case "$EXISTING" in
    ''|*[!0-9.]*) LAST_SUCCESS=0 ;;
    *) LAST_SUCCESS="$EXISTING" ;;
  esac
fi

NOW="$(date +%s)"
if [ "$RESULT" = "success" ]; then
  LAST_SUCCESS="$NOW"
  ATTEMPT_SUCCESS=1
else
  ATTEMPT_SUCCESS=0
fi

TMP_FILE="$(mktemp "$METRICS_DIR/.investai_backup.XXXXXX")"
trap 'rm -f "$TMP_FILE"' EXIT HUP INT TERM
{
  printf '# HELP investai_backup_last_success_timestamp_seconds Unix timestamp of the last successful PostgreSQL backup.\n'
  printf '# TYPE investai_backup_last_success_timestamp_seconds gauge\n'
  printf 'investai_backup_last_success_timestamp_seconds %s\n' "$LAST_SUCCESS"
  printf '# HELP investai_backup_last_attempt_timestamp_seconds Unix timestamp of the last backup attempt.\n'
  printf '# TYPE investai_backup_last_attempt_timestamp_seconds gauge\n'
  printf 'investai_backup_last_attempt_timestamp_seconds %s\n' "$NOW"
  printf '# HELP investai_backup_last_attempt_success Whether the last backup attempt succeeded.\n'
  printf '# TYPE investai_backup_last_attempt_success gauge\n'
  printf 'investai_backup_last_attempt_success %s\n' "$ATTEMPT_SUCCESS"
} > "$TMP_FILE"
chmod 600 "$TMP_FILE"
mv -f "$TMP_FILE" "$STATUS_FILE"
