#!/bin/sh
set -eu

NETWORK="investai-backup-ci"
DB_CONTAINER="investai-backup-postgres-ci"
METRICS_VOLUME="investai-backup-metrics-ci"
BACKUP_DIR="$(mktemp -d)"
cleanup() {
  docker rm -f "$DB_CONTAINER" >/dev/null 2>&1 || true
  docker network rm "$NETWORK" >/dev/null 2>&1 || true
  docker volume rm "$METRICS_VOLUME" >/dev/null 2>&1 || true
  docker run --rm --user 0:0 -v "$BACKUP_DIR:/cleanup" postgres:16-alpine sh -c 'chmod -R a+rwX /cleanup 2>/dev/null || true' >/dev/null 2>&1 || true
  rm -rf "$BACKUP_DIR"
}
trap cleanup EXIT

docker network create "$NETWORK" >/dev/null

docker volume create "$METRICS_VOLUME" >/dev/null
docker run --rm --user 0:0 -v "$METRICS_VOLUME:/backup-metrics" postgres:16-alpine \
  sh -c 'chown postgres:postgres /backup-metrics && chmod 755 /backup-metrics'
docker run --rm --user postgres -e BACKUP_METRICS_DIR=/backup-metrics \
  -v "$METRICS_VOLUME:/backup-metrics" -v "$PWD/scripts:/opt/scripts:ro" \
  postgres:16-alpine sh /opt/scripts/write_backup_status.sh success
docker run --rm --user nobody -v "$METRICS_VOLUME:/metrics:ro" postgres:16-alpine \
  sh -c 'test -r /metrics/investai_backup.prom'
docker run -d --name "$DB_CONTAINER" --network "$NETWORK" \
  -e POSTGRES_USER=investai -e POSTGRES_PASSWORD=ci-backup-password \
  -e POSTGRES_DB=investai postgres:16-alpine >/dev/null

for attempt in $(seq 1 40); do
  if docker exec "$DB_CONTAINER" psql -v ON_ERROR_STOP=1 -At -U investai -d investai -c 'SELECT 1' >/dev/null 2>&1; then break; fi
  sleep 1
done
docker exec "$DB_CONTAINER" psql -v ON_ERROR_STOP=1 -At -U investai -d investai -c 'SELECT 1' >/dev/null

docker exec "$DB_CONTAINER" psql -v ON_ERROR_STOP=1 -U investai -d investai \
  -c 'CREATE TABLE backup_probe (id integer PRIMARY KEY, value text NOT NULL)' \
  -c "INSERT INTO backup_probe VALUES (1, 'restore-ok')" >/dev/null

docker run --rm --network "$NETWORK" \
  -e PGHOST="$DB_CONTAINER" -e PGUSER=investai -e PGPASSWORD=ci-backup-password \
  -e PGDATABASE=investai -e BACKUP_DIR=/backups -e BACKUP_METRICS_DIR=/backups/metrics -e BACKUP_RETENTION_DAYS=14 \
  -v "$BACKUP_DIR:/backups" -v "$PWD/scripts:/opt/scripts:ro" \
  postgres:16-alpine sh /opt/scripts/run_backup_cycle.sh

BACKUP_FILE="$(find "$BACKUP_DIR" -maxdepth 1 -name 'investai-*.dump' -type f | head -n 1)"
[ -n "$BACKUP_FILE" ]
[ -f "$BACKUP_FILE.sha256" ]

METRICS_FILE="$BACKUP_DIR/metrics/investai_backup.prom"
[ -f "$METRICS_FILE" ]
grep -Fq 'investai_backup_last_attempt_success 1' "$METRICS_FILE"
LAST_SUCCESS="$(awk '$1 == "investai_backup_last_success_timestamp_seconds" {print $2}' "$METRICS_FILE")"
test "$LAST_SUCCESS" -gt 0

docker exec "$DB_CONTAINER" createdb -U investai investai_restore_test
docker run --rm --network "$NETWORK" \
  -e PGHOST="$DB_CONTAINER" -e PGUSER=investai -e PGPASSWORD=ci-backup-password \
  -e RESTORE_CONFIRM=YES -e RESTORE_TARGET_DATABASE=investai_restore_test \
  -e BACKUP_FILE="/backups/$(basename "$BACKUP_FILE")" \
  -v "$BACKUP_DIR:/backups:ro" -v "$PWD/scripts:/opt/scripts:ro" \
  postgres:16-alpine sh /opt/scripts/restore_postgres.sh

VALUE="$(docker exec "$DB_CONTAINER" psql -At -U investai -d investai_restore_test -c 'SELECT value FROM backup_probe WHERE id = 1')"
test "$VALUE" = "restore-ok"

docker run --rm -v "$BACKUP_DIR:/backups" postgres:16-alpine sh -c "printf 'corrupt' >> /backups/$(basename "$BACKUP_FILE")"
if docker run --rm --network "$NETWORK" \
  -e PGHOST="$DB_CONTAINER" -e PGUSER=investai -e PGPASSWORD=ci-backup-password \
  -e RESTORE_CONFIRM=YES -e RESTORE_TARGET_DATABASE=investai_restore_test \
  -e BACKUP_FILE="/backups/$(basename "$BACKUP_FILE")" \
  -v "$BACKUP_DIR:/backups:ro" -v "$PWD/scripts:/opt/scripts:ro" \
  postgres:16-alpine sh /opt/scripts/restore_postgres.sh >/dev/null 2>&1; then
  echo "Restore aceitou um backup adulterado." >&2
  exit 1
fi

if docker run --rm --network "$NETWORK" \
  -e PGHOST=missing-postgres-host -e PGUSER=investai -e PGPASSWORD=ci-backup-password \
  -e PGDATABASE=investai -e BACKUP_DIR=/backups -e BACKUP_METRICS_DIR=/backups/metrics \
  -v "$BACKUP_DIR:/backups" -v "$PWD/scripts:/opt/scripts:ro" \
  postgres:16-alpine sh /opt/scripts/run_backup_cycle.sh >/dev/null 2>&1; then
  echo "O ciclo de backup não sinalizou uma falha de conexão." >&2
  exit 1
fi
grep -Fq 'investai_backup_last_attempt_success 0' "$METRICS_FILE"
CURRENT_SUCCESS="$(awk '$1 == "investai_backup_last_success_timestamp_seconds" {print $2}' "$METRICS_FILE")"
test "$CURRENT_SUCCESS" = "$LAST_SUCCESS"

echo "Backup, checksum, restauração isolada, rejeição de arquivo adulterado e métricas de sucesso/falha: OK"
