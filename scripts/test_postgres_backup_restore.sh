#!/bin/sh
set -eu

NETWORK="investai-backup-ci"
DB_CONTAINER="investai-backup-postgres-ci"
BACKUP_DIR="$(mktemp -d)"
cleanup() {
  docker rm -f "$DB_CONTAINER" >/dev/null 2>&1 || true
  docker network rm "$NETWORK" >/dev/null 2>&1 || true
  find "$BACKUP_DIR" -type f -delete
  rmdir "$BACKUP_DIR"
}
trap cleanup EXIT

docker network create "$NETWORK" >/dev/null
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
grep -Eq '^investai_backup_last_attempt_success 1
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

echo "Backup, checksum, restauração isolada e rejeição de arquivo adulterado: OK"
 "$METRICS_FILE"
grep -Eq '^investai_backup_last_success_timestamp_seconds [1-9][0-9]*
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

echo "Backup, checksum, restauração isolada e rejeição de arquivo adulterado: OK"
 "$METRICS_FILE"

if docker run --rm --network "$NETWORK" \
  -e PGHOST=missing-postgres-host -e PGUSER=investai -e PGPASSWORD=ci-backup-password \
  -e PGDATABASE=investai -e BACKUP_DIR=/backups -e BACKUP_METRICS_DIR=/backups/metrics \
  -v "$BACKUP_DIR:/backups" -v "$PWD/scripts:/opt/scripts:ro" \
  postgres:16-alpine sh /opt/scripts/run_backup_cycle.sh >/dev/null 2>&1; then
  echo "O ciclo de backup não sinalizou uma falha de conexão." >&2
  exit 1
fi
grep -Eq '^investai_backup_last_attempt_success 0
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

echo "Backup, checksum, restauração isolada e rejeição de arquivo adulterado: OK"
 "$METRICS_FILE"
grep -Eq '^investai_backup_last_success_timestamp_seconds [1-9][0-9]*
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

echo "Backup, checksum, restauração isolada e rejeição de arquivo adulterado: OK"
 "$METRICS_FILE"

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

echo "Backup, checksum, restauração isolada e rejeição de arquivo adulterado: OK"
