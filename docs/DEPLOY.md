# Deploying to a free Oracle Cloud server

This puts the CRM and n8n online at `https://<name>.duckdns.org`, with HTTPS, a public demo login,
nightly backups and a demo that resets every night. It costs nothing: Oracle's *Always Free* tier and a
free DuckDNS subdomain.

The whole setup was rehearsed on an empty copy of this stack. That rehearsal covered HTTPS, the
webhook key check, lead intake, AI scoring failing safely without a valid Gemini key, error logging,
the demo login, and backup and restore.

**Time:** about an hour, most of it in Oracle's web console.

```mermaid
flowchart LR
    I((Internet)) -->|443| C[Caddy<br/>HTTPS]
    C -->|/webhook/*| N[n8n]
    C -->|everything else| A[CRM app]
    N -->|http://app:8000/api/v1| A
    A --- D[(Postgres)]
    Y[Your PC] -. SSH tunnel :5679 .-> N
```

Only ports 80 and 443 are open. The n8n editor and the database are never reachable from the internet.

---

## 1. Create the server (Oracle Cloud console)

1. Sign up at <https://www.oracle.com/cloud/free/>. Pick the **home region** closest to you, for example
   *India South (Hyderabad)* or *India West (Mumbai)*. It cannot be changed later. Oracle asks for a card
   to verify you; Always Free resources are not charged.
2. **Compute → Instances → Create instance**
   - **Image:** Canonical Ubuntu 24.04.
   - **Shape:** *Ampere* `VM.Standard.A1.Flex`, 2 OCPU and 12 GB memory, which is inside the free
     4 OCPU / 24 GB.
     If it says *out of capacity*, try another availability domain or try again later. As a fallback,
     use `VM.Standard.E2.1.Micro` (1 GB). See [Small server](#small-server-1-gb) below.
   - **Networking:** create a new virtual cloud network with a public subnet, and make sure *Assign a
     public IPv4 address* is on.
   - **SSH keys:** *Generate a key pair for me* and **download the private key**. Keep it safe; it is
     the only way in.
3. When the instance is running, copy its **Public IP address**.
4. Open the web ports: **Networking → Virtual cloud networks → (your VCN) → Security Lists → Default
   Security List → Add Ingress Rules**. Add two rules with source CIDR `0.0.0.0/0`, IP protocol TCP and
   destination ports `80` and `443`.

> Oracle can reclaim Always Free instances that sit idle for 7 days. This server is never fully idle,
> but upgrading the account to *Pay As You Go* removes the risk. Always Free resources remain free.

## 2. Free subdomain (DuckDNS)

1. Sign in at <https://www.duckdns.org> with GitHub or Google.
2. Add a subdomain, for example `mycrm`, and set its **current ip** to the server's public IP.
   Your address is now `mycrm.duckdns.org`.

## 3. Prepare the server

From your PC (PowerShell or Git Bash):

```sh
ssh -i path/to/ssh-key.key ubuntu@<server ip>
```

On the server:

```sh
# Oracle's Ubuntu image blocks ports in its own firewall too; open 80 and 443.
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
sudo netfilter-persistent save

# Docker
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu
exit        # log out and ssh in again so the docker group applies
```

## 4. Get the code and fill in `.env`

```sh
git clone https://github.com/Pratham-01-hck/crm.git
cd crm
cp .env.example .env

# Generate the secrets: run these and paste the values into .env
openssl rand -hex 32   # DJANGO_SECRET_KEY
openssl rand -hex 24   # POSTGRES_PASSWORD
openssl rand -hex 32   # N8N_ENCRYPTION_KEY   (also save it in your password manager)
openssl rand -hex 12   # CRM_DEMO_PASSWORD

nano .env
```

Set these values in `.env` and leave the rest as they are:

```ini
DJANGO_SECRET_KEY=<generated>
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=mycrm.duckdns.org,app
DJANGO_CSRF_TRUSTED_ORIGINS=https://mycrm.duckdns.org
CRM_ALLOW_SIGNUP=1            # only until you have signed up (step 6)
CRM_TIME_ZONE=Asia/Kolkata
CRM_DEMO_EMAIL=demo@example.com
CRM_DEMO_PASSWORD=<generated>
POSTGRES_PASSWORD=<generated>
CRM_DOMAIN=mycrm.duckdns.org
N8N_ENCRYPTION_KEY=<generated>
```

`app` in `DJANGO_ALLOWED_HOSTS` is needed because n8n reaches the CRM by that name inside the server.
`.env` never leaves the server; it is in `.gitignore`.

Add a shortcut for the server's Docker commands. The plain `docker compose` would also load the
local-development override file.

```sh
echo "alias dc='docker compose -f docker-compose.yml --profile server'" >> ~/.bashrc && . ~/.bashrc
```

## 5. Start everything

```sh
dc up -d --build          # the first build takes a few minutes
dc ps                     # db, app, n8n and caddy should be "running"
curl https://mycrm.duckdns.org/healthz      # {"status": "ok"}
```

Caddy gets the HTTPS certificate on its own within a minute. If `curl` fails, see
[Troubleshooting](#troubleshooting).

## 6. Your account, prices and the demo

1. Open `https://mycrm.duckdns.org/signup/` and create your account and workspace (your business
   name). Use a strong password.
2. Close sign-up so strangers cannot create workspaces: set `CRM_ALLOW_SIGNUP=0` in `.env`, then run
   `dc up -d app`.
3. Tell the AI your prices and ideal customer. Until the Settings screen exists (step 6 of the build),
   use the admin pages:
   ```sh
   dc exec app python manage.py createsuperuser    # a separate admin login, e.g. admin@<your domain>
   ```
   At `https://mycrm.duckdns.org/admin/`, open **Workspaces → (yours)** and fill in *price min*,
   *price max*, *price currency* and *ideal customer profile*.
4. Create the public demo with fictional leads, using the password from `.env`:
   ```sh
   dc exec app sh -c 'python manage.py seed_demo --password "$CRM_DEMO_PASSWORD"'
   ```
   The login page now shows **Try the live demo**. Demo visitors only see the demo workspace, never
   yours.

## 7. Connect n8n

1. Create the key n8n uses to call the CRM. It is shown once; copy it:
   ```sh
   dc exec app python manage.py issue_token --name "n8n server"
   ```
2. Run the setup script. It asks for each key with your typing hidden, creates the n8n credentials,
   imports WF0–WF3 and the error handler from `n8n/workflows/`, and switches them on (WF0 only when you give an import sheet).
   ```sh
   sh scripts/setup_n8n.sh
   ```
   | It asks for | Where to get it |
   |---|---|
   | CRM API token | Step 1 above |
   | Header name | Press Enter for `X-API-Key` |
   | Webhook key | Press Enter to generate one. **Save the printed key**; lead sources need it |
   | Gemini API key | <https://aistudio.google.com/apikey> (the key you use locally works too) |
   | Google Sheet ID | The sheet WF3 copies each lead into: the long ID in its URL, or Enter to skip |
   | Import sheet ID | A sheet with a `leads` tab (`name, email, phone, company, source, message, status`) that WF0 imports from every 5 minutes, or Enter to skip |
   | Google OAuth client ID and secret | Google Cloud console → APIs & Services → Credentials (the client your local n8n uses) |
3. Open the n8n editor through an SSH tunnel. Port 5679 keeps it apart from the n8n on your PC.
   ```sh
   ssh -i path/to/ssh-key.key -L 5679:localhost:5678 ubuntu@<server ip>
   ```
   Then browse to <http://localhost:5679> and create the n8n owner account. You will see the four
   workflows, already published.
4. **Only if you use the Google Sheet:**
   - In Google Cloud console → your OAuth client → *Authorized redirect URIs*, add
     `http://localhost:5679/rest/oauth2-credential/callback`.
   - Then, in n8n, open **Credentials → Google Sheets account → Sign in with Google**.

## 8. Send a test lead

From your PC:

```sh
curl -X POST https://mycrm.duckdns.org/webhook/lead-incoming \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <your webhook key>" \
  -d '{"source":"website","name":"Test Lead","email":"test.lead@example.com","company":"Test Co","message":"We need a shared pipeline before next month, budget around $1,500."}'
```

You should get `201 LEAD_CREATED`. Within about a minute the lead is on your board with a score and a
follow-up task. *Activity → Automation log* shows each step. Delete the test deal afterwards in
`/admin/`.

**Point your lead sources at the same URL and header:**

| Source | Setting |
|---|---|
| Form builder (Tally, Typeform, Webflow…) | Webhook to `https://mycrm.duckdns.org/webhook/lead-incoming` with header `X-API-Key`; map the fields to `source, name, email, phone, company, message` |
| Facebook / Instagram Lead Ads | In n8n, add a *Facebook Lead Ads Trigger* workflow that calls WF1 |
| LinkedIn | A Zapier or Make step that POSTs the lead, or **New deal** in the CRM |
| A Google Sheet (bulk or by hand) | Add rows to the import sheet; WF0 sends them through WF1 and writes `imported` / `duplicate` / `rejected` back into each row |

Never put the webhook key in a web page's own code. Only a form builder's server, or Zapier or Make,
should hold it.

## 9. Backups and the nightly demo reset

```sh
crontab -e
```

Add these two lines:

```cron
15 3 * * * cd /home/ubuntu/crm && sh scripts/backup.sh >> backups/backup.log 2>&1
0 3 * * *  cd /home/ubuntu/crm && sh scripts/reset_demo.sh >> backups/demo.log 2>&1
```

`backup.sh` saves the database and n8n (workflows and encrypted credentials) to `backups/` and keeps
14 days. Now and then, copy them off the server:

```sh
scp -i path/to/ssh-key.key -r ubuntu@<server ip>:crm/backups ./crm-backups
```

To restore the database, run `sh scripts/restore.sh backups/<file>.tar.gz`. Restoring n8n credentials
needs the same `N8N_ENCRYPTION_KEY`, which is why it belongs in your password manager.

## Updating

```sh
cd ~/crm && git pull && dc up -d --build
```

Database changes run on their own at start-up. If the workflows in `n8n/workflows/` changed, run
`sh scripts/setup_n8n.sh` again; it updates them in place.

## Changing or revoking keys

- **CRM token:**
  1. Issue a new one with `issue_token`.
  2. Run `setup_n8n.sh` again.
  3. Revoke the old one in `/admin/` → API tokens.
- **Webhook key:** run `setup_n8n.sh` again with a new key, then update your lead sources.

## Small server (1 GB)

On `VM.Standard.E2.1.Micro`, add swap and use fewer web workers:

```sh
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile \
  && sudo swapon /swapfile && echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
echo "GUNICORN_WORKERS=2" >> .env && dc up -d app
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `curl` to the domain times out | Ports 80/443 are not open. Check the Security List rules (step 1.4) and the `iptables` lines (step 3) |
| Browser shows a certificate error | The DuckDNS IP is wrong or not updated yet. Check `dc logs caddy` |
| `Bad Request (400)` | The domain is missing from `DJANGO_ALLOWED_HOSTS`. Fix `.env`, then `dc up -d app` |
| `CSRF verification failed` on login | `DJANGO_CSRF_TRUSTED_ORIGINS` must be `https://` plus your domain |
| Webhook returns `403` | Wrong key or header name. Run `setup_n8n.sh` again or check the lead source |
| Leads are created but never scored | Check the Gemini key. *Activity → Automation log* shows the error; the lead gets a *Review* task meanwhile |
| Sheet step fails in the log | Sign in to Google in n8n (step 7.4). CRM tasks are still created |
| Anything else | `dc logs -f app` and `dc logs -f n8n` |
