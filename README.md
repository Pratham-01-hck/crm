# CRM

A multi-workspace CRM built with Django + HTMX and Postgres, with n8n doing the automation
(lead intake, AI scoring, Gmail reply logging).

Design doc: https://claude.ai/artifact/W3yHUbfZg2oFtNhmfe3TNM

## Run it on your PC

Needs Docker Desktop.

```sh
cp .env.example .env        # then set DJANGO_SECRET_KEY and POSTGRES_PASSWORD
docker compose up -d --build
```

Open http://127.0.0.1:8000, sign up, and you land on an empty pipeline board.
Locally, the CRM uses your existing n8n; the compose file's own n8n only starts on the server.

Useful commands:

```sh
docker compose run --rm app python manage.py test              # run the tests
docker compose run --rm app python manage.py makemigrations    # after changing models
docker compose run --rm app python manage.py createsuperuser   # admin login for /admin
docker compose logs -f app
docker compose down                                            # stop (data is kept)
```

## Run it on the server (Oracle Cloud)

```sh
# .env: DJANGO_DEBUG=0, CRM_ALLOW_SIGNUP=0 (after you sign up), CRM_DOMAIN, DJANGO_ALLOWED_HOSTS,
#       DJANGO_CSRF_TRUSTED_ORIGINS=https://<domain>, N8N_ENCRYPTION_KEY
docker compose -f docker-compose.yml --profile server up -d --build
```

Caddy serves HTTPS and exposes only the web app and `/webhook/*` (n8n lead intake).
The n8n editor is reached through an SSH tunnel to port 5678.

## Layout

```
app/            Django project
  config/       settings, urls
  accounts/     users (log in with email)
  workspaces/   workspaces, memberships, the per-workspace data filter
  templates/    HTML + HTMX
  tests/
n8n/workflows/  exported n8n workflows
scripts/        backups and one-off data moves
```
