#!/bin/sh
# Nightly backup on the server: the CRM database and n8n (workflows + encrypted
# credentials). Keeps 14 days. Run from the project folder, e.g. from cron:
#   15 3 * * * cd /home/ubuntu/crm && sh scripts/backup.sh >> backups/backup.log 2>&1
set -eu
cd "$(dirname "$0")/.."
. ./.env
STAMP=$(date +%Y-%m-%d_%H%M)
DIR=backups/$STAMP
mkdir -p "$DIR"
COMPOSE=${COMPOSE:-"docker compose -f docker-compose.yml --profile server"}

$COMPOSE exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists | gzip > "$DIR/crm.sql.gz"
$COMPOSE exec -T n8n sh -c 'rm -rf /tmp/bk && mkdir -p /tmp/bk/wf /tmp/bk/cred \
  && n8n export:workflow --all --separate --output=/tmp/bk/wf/ \
  && n8n export:credentials --all --separate --output=/tmp/bk/cred/' > /dev/null
$COMPOSE cp n8n:/tmp/bk/. "$DIR/n8n/" > /dev/null 2>&1
tar -czf "backups/$STAMP.tar.gz" -C backups "$STAMP" && rm -rf "$DIR"

find backups -name '*.tar.gz' -mtime +14 -delete
echo "$(date -Is) backup ok: backups/$STAMP.tar.gz"
