#!/usr/bin/env bash
# Restore an encrypted backup into an EMPTY database:  ./deploy/restore.sh /path/chb-YYYY-MM-DD-HHMM.sql.gz.enc
set -euo pipefail
: "${BACKUP_PASSPHRASE_FILE:?set BACKUP_PASSPHRASE_FILE}"
openssl enc -d -aes-256-cbc -pbkdf2 -pass "file:$BACKUP_PASSPHRASE_FILE" -in "$1" | gunzip | docker compose exec -T db psql -U bank_owner -d bank
