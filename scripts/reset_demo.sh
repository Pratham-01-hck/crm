#!/bin/sh
# Rebuild the public demo workspace (fictional leads) so visitors always see a
# clean demo. Only the "demo" workspace is touched. From cron, e.g. nightly:
#   0 3 * * * cd /home/ubuntu/crm && sh scripts/reset_demo.sh >> backups/demo.log 2>&1
set -eu
cd "$(dirname "$0")/.."
. ./.env
COMPOSE=${COMPOSE:-"docker compose -f docker-compose.yml --profile server"}
$COMPOSE exec -T app python manage.py seed_demo --reset --password "$CRM_DEMO_PASSWORD" > /dev/null
echo "$(date -Is) demo reset"
