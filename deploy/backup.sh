#!/usr/bin/env bash
# Encrypted PostgreSQL backup. Run from the project folder on the server (e.g. daily from cron).
#   BACKUP_DIR=/var/backups/chb BACKUP_PASSPHRASE_FILE=/root/.chb-backup-pass ./deploy/backup.sh
# Keep a COPY of the backups AND of DATA_KEY somewhere else (another server / storage): a backup stored only on
# the same machine does not survive losing that machine, and without DATA_KEY the personal data stays unreadable.
set -euo pipefail
: "${BACKUP_DIR:?set BACKUP_DIR}" "${BACKUP_PASSPHRASE_FILE:?set BACKUP_PASSPHRASE_FILE}"
mkdir -p "$BACKUP_DIR"
OUT="$BACKUP_DIR/chb-$(date +%F-%H%M).sql.gz.enc"
docker compose exec -T db pg_dump -U bank_owner bank | gzip | openssl enc -aes-256-cbc -pbkdf2 -salt -pass "file:$BACKUP_PASSPHRASE_FILE" > "$OUT"
find "$BACKUP_DIR" -name 'chb-*.sql.gz.enc' -mtime +14 -delete
echo "backup written: $OUT"
