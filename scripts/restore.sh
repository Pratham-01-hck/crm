#!/bin/sh
# Restore the CRM database from a backup made by backup.sh.
#   sh scripts/restore.sh backups/2026-12-20_0315.tar.gz
# n8n: the archive's n8n/ folder can be imported with
#   n8n import:workflow --separate --input=... and n8n import:credentials ...
# (credentials need the same N8N_ENCRYPTION_KEY).
set -eu
cd "$(dirname "$0")/.."
. ./.env
ARCHIVE=$1
TMP=$(mktemp -d)
tar -xzf "$ARCHIVE" -C "$TMP"
echo "Restoring $(ls "$TMP") into database $POSTGRES_DB. Ctrl+C within 5 s to cancel."
sleep 5
gunzip -c "$TMP"/*/crm.sql.gz | ${COMPOSE:-docker compose -f docker-compose.yml} exec -T db psql -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"
rm -rf "$TMP"
echo "done"
