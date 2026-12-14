#!/bin/sh
# One-time n8n setup on the server: creates the credentials the workflows need,
# imports WF0-WF3 and the error handler from n8n/workflows, and publishes them.
# Asks for each key (typing is hidden); nothing is written to disk on the host.
#
#   sh scripts/setup_n8n.sh
#
# Safe to run again (e.g. to change a key): credentials and workflows keep the
# same IDs, so they are updated in place.
set -eu
cd "$(dirname "$0")/.."
COMPOSE=${COMPOSE:-"docker compose -f docker-compose.yml --profile server"}
CRM_DOMAIN=${CRM_DOMAIN:-$(grep -s "^CRM_DOMAIN=" .env | cut -d= -f2- || true)}

ask() { # ask VAR "Question" [hidden]
  printf '%s ' "$2" >&2
  if [ "${3:-}" = hidden ] && [ -t 0 ]; then stty -echo; read -r REPLY; stty echo; echo >&2
  else read -r REPLY; fi
  case $REPLY in *'"'*|*'\'*) echo "Quotes and backslashes are not allowed here." >&2; exit 1 ;; esac
  eval "$1=\$REPLY"
}

echo "CRM API token: create one first with: dc exec app python manage.py issue_token --name 'n8n server'"
ask CRM_TOKEN "CRM API token (crm_...):" hidden
case $CRM_TOKEN in crm_*) ;; *) echo "That does not look like a CRM token." >&2; exit 1 ;; esac

ask HOOK_HEADER "Header name lead sources must send [X-API-Key]:"
HOOK_HEADER=${HOOK_HEADER:-X-API-Key}
ask HOOK_KEY "Webhook key (leave empty to generate one):" hidden
GENERATED=""
if [ -z "$HOOK_KEY" ]; then
  HOOK_KEY=$(head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 40)
  GENERATED=1
fi

ask GEMINI_KEY "Google Gemini API key (aistudio.google.com):" hidden
ask SHEET_ID "Google Sheet ID for the lead copy (from its URL; empty to skip):"
case $SHEET_ID in *[!A-Za-z0-9_-]*) echo "A sheet ID only has letters, digits, - and _." >&2; exit 1 ;; esac
ask IMPORT_SHEET_ID "Google Sheet ID to import leads from, with a 'leads' tab (empty to skip WF0):"
case $IMPORT_SHEET_ID in *[!A-Za-z0-9_-]*) echo "A sheet ID only has letters, digits, - and _." >&2; exit 1 ;; esac
if [ -n "$SHEET_ID$IMPORT_SHEET_ID" ]; then
  ask G_CLIENT_ID "Google OAuth client ID:"
  ask G_CLIENT_SECRET "Google OAuth client secret:" hidden
fi

# IDs match the credential references inside n8n/workflows/*.json.
CREDS="[
 {\"id\":\"WGHPRbortKIrn7ni\",\"name\":\"authorization\",\"type\":\"httpHeaderAuth\",
  \"data\":{\"name\":\"Authorization\",\"value\":\"Bearer $CRM_TOKEN\"}},
 {\"id\":\"UWqGeJeOn4lRKhRV\",\"name\":\"Lead Api Auth\",\"type\":\"httpHeaderAuth\",
  \"data\":{\"name\":\"$HOOK_HEADER\",\"value\":\"$HOOK_KEY\"}},
 {\"id\":\"yCpNeFk1qn51JUlU\",\"name\":\"Google Gemini(PaLM) Api account\",\"type\":\"googlePalmApi\",
  \"data\":{\"host\":\"https://generativelanguage.googleapis.com\",\"apiKey\":\"$GEMINI_KEY\"}}"
if [ -n "$SHEET_ID$IMPORT_SHEET_ID" ]; then
  CREDS="$CREDS,
 {\"id\":\"oJSgXrCRJkeXkvks\",\"name\":\"Google Sheets account\",\"type\":\"googleSheetsOAuth2Api\",
  \"data\":{\"clientId\":\"$G_CLIENT_ID\",\"clientSecret\":\"$G_CLIENT_SECRET\"}}"
fi
CREDS="$CREDS]"

echo "Importing credentials..."
printf '%s' "$CREDS" | $COMPOSE exec -T n8n sh -c \
  'umask 077; cat > /tmp/creds.json; n8n import:credentials --input=/tmp/creds.json; rc=$?; rm -f /tmp/creds.json; exit $rc' \
  2>&1 | grep -v "Error tracking" || true

echo "Importing workflows..."
$COMPOSE exec -T n8n sh -c "rm -rf /tmp/wf && cp -r /workflows /tmp/wf \
  && sed -i 's/YOUR_GOOGLE_SHEET_ID/${SHEET_ID:-YOUR_GOOGLE_SHEET_ID}/g; s/YOUR_IMPORT_SHEET_ID/${IMPORT_SHEET_ID:-YOUR_IMPORT_SHEET_ID}/g' /tmp/wf/*.json \
  && n8n import:workflow --separate --input=/tmp/wf; rc=\$?; rm -rf /tmp/wf; exit \$rc" \
  2>&1 | grep -v "Error tracking"

echo "Publishing..."
IDS="ykQRGCt6VEln2r6o gaZKIvM3vHuvmN4m zQzzXWN2F2VAO2qf Dbk5zBg4HxlejSEf"
# WF0 polls the import sheet every 5 minutes, so it is only switched on when one is given.
[ -n "$IMPORT_SHEET_ID" ] && IDS="$IDS 6SwCNapAVtZNoj0K"
for id in $IDS; do
  $COMPOSE exec -T n8n n8n publish:workflow --id=$id > /dev/null 2>&1
done
$COMPOSE restart n8n > /dev/null 2>&1

echo
echo "Done. Lead sources send POST https://${CRM_DOMAIN:-<your domain>}/webhook/lead-incoming"
echo "with the header '$HOOK_HEADER'."
if [ -n "$GENERATED" ]; then
  echo "Generated webhook key (save it in your password manager now; it is not shown again):"
  echo "$HOOK_KEY"
fi
if [ -n "$SHEET_ID$IMPORT_SHEET_ID" ]; then
  echo "Last step: open n8n through the SSH tunnel, Credentials > Google Sheets account > Sign in with Google."
  echo "(SSH tunnel: ssh -L 5679:localhost:5678 ubuntu@<server ip>, then http://localhost:5679)"
fi
