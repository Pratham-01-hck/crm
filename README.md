# CRM with AI lead scoring

A multi-workspace CRM for coaches, consultants and small agencies. Leads arrive on their own
from website forms, LinkedIn and Facebook ads. An AI pipeline built in **n8n** researches each one
and scores it from 0 to 100. The CRM shows who is worth a call today.

Built with **Django 5.2, Postgres 17, n8n and Google Gemini**, all running in Docker.

**[Project overview](docs/PROJECT_OVERVIEW.md):** who it's for, how a lead moves through the system,
what has been built so far and what comes next.

![Pipeline board](docs/screenshots/board-light.png)

**Deal page:** the AI's score with the reasons behind it, the timeline, tasks and stage controls.

![Deal page with AI score breakdown](docs/screenshots/deal.png)

<details>
<summary>More screens: contacts, tasks, automation log, dark mode, login</summary>

![Contacts with live search](docs/screenshots/contacts.png)
![Tasks grouped by due date](docs/screenshots/tasks.png)
![Automation log from n8n](docs/screenshots/automation-log.png)
![Pipeline board, dark mode](docs/screenshots/board-dark.png)
![Login screen](docs/screenshots/login.png)

</details>

## What it does

- **Lead intake API.** One endpoint takes leads from any source. Each email is stored once: a repeat lead
  fills in only the details that were missing and keeps its open deal. Retries are safe, so the same
  `lead_id` is never saved twice.
- **AI qualification.** Gemini reads the lead's message and the company's website, then rates buying intent,
  budget, fit with your ideal customer and how clear the requirements are. The score is computed **in
  code** from those ratings, not guessed by the model, so it is consistent and explainable.
- **Pipeline board.** Seven stages from *New* to *Won/Lost*. Drag a card to move it, and the move is
  logged on the deal's timeline. In each column the best leads come first. The stats row shows open deals,
  pipeline value, hot leads and tasks due today.
- **Deal page.** The AI's score broken down per signal, each with the sentence it was based on. Below it
  sit the lead's needs and pain points, a timeline of messages, notes, calls and stage changes, and the
  deal's tasks.
- **Contacts, tasks and activity.** Live search across name, email, phone and company. Tasks are grouped
  into overdue, today and upcoming, and are ticked off in place. The activity feed has an automation log
  showing what n8n did with each lead.
- **Manual and bulk leads.** *New deal* adds a lead from LinkedIn or a call. For many at once, paste rows
  into a Google Sheet: n8n (WF0) imports them every 5 minutes through the same intake, and writes
  *imported*, *duplicate* or *rejected (reason)* back into each row.
- **Automatic follow-ups.** Every scored lead gets a follow-up task: hot leads within 24 hours, warm within
  3 days, cold within 2 weeks. Leads the AI could not score get a review task.
- **Audit trail.** Every automation step writes to an event log with a request id, so any lead can be traced
  from the web form to the follow-up task. Failures go to a dedicated n8n error workflow.
- **Multi-workspace.** Each business gets its own workspace, and a link between two workspaces' records is
  refused when it is saved.
- **Light and dark mode**, which follows the system setting.

## How it works

```mermaid
flowchart LR
    F[Website / LinkedIn / Facebook ads] -->|POST webhook + API key| WF1
    subgraph n8n
      WF1[WF1 Intake<br/>validate, dedupe] --> WF2[WF2 Qualify<br/>website research + Gemini]
      WF2 --> WF3[WF3 Assign<br/>task + sheet copy]
      E[Error handler]
    end
    WF1 & WF2 & WF3 -->|REST /api/v1, bearer token| CRM[(Django CRM<br/>Postgres)]
    WF3 --> GS[Google Sheet copy]
    E --> CRM
    U[You] -->|browser| CRM
```

1. **WF1, intake.** Checks the API key, validates and normalises the lead, saves it with `POST /api/v1/leads`
   and answers the form with `201 created` or `200 duplicate`. Only new deals go on to scoring.
2. **WF2, qualification.** Loads the contact, your price range and your ideal customer profile from the CRM.
   For a business email address it reads the company homepage. Gemini then returns strict JSON, which is
   validated before the score is calculated and saved.
3. **WF3, assignment.** Creates the follow-up task in the CRM, then copies the lead to a Google Sheet.

### Scoring

| Signal | Points | How it is judged |
|---|---:|---|
| Buying intent | 30 | timeline, urgency, asks for a call or pricing |
| Budget | 25 | a stated budget, compared with your price range |
| Fit with your ideal customer | 20 | what the lead says plus the company website |
| Requirements clarity | 15 | how specific the need is |
| Engagement | 10 | phone given, company given, message length |

Each AI rating (high / medium / low / none / unknown) converts to a share of its points.
**Hot** is 80–100, **warm** 50–79, **cold** 0–49. If the AI output is missing or invalid, the lead is
marked *unscored* and gets a review task. The model is told to use only the text it is given and to answer
`unknown` when there is no evidence, so it never invents facts about a company.

## Engineering notes

- **API** (Django REST Framework). Each workspace gets its own bearer tokens, stored only as SHA-256 hashes.
  Every response has the same shape, `{status, code, request_id, message, errors?}`, plus an `X-Request-Id`
  header.

  | Endpoint | Purpose |
  |---|---|
  | `POST /api/v1/leads` | save a lead (dedupe by email, replay-safe by `lead_id`) |
  | `GET /api/v1/contacts/{id}/qualification-context` | everything the AI needs about a contact |
  | `PATCH /api/v1/contacts/{id}/company` | save company website findings |
  | `POST /api/v1/contacts/{id}/qualifications` | save an AI score (idempotent per `request_id`) |
  | `POST /api/v1/tasks` | create a follow-up task (no duplicate open tasks) |
  | `POST /api/v1/events` | append to the automation event log |

- **Safe under retries and races.** Unique constraints apply per workspace. A clash between two requests
  creating the same contact is retried once, and n8n retries cannot create duplicate rows.
- **Workspace isolation.** All data models share a base model. Its manager filters by workspace, and its
  `save()` refuses a link to another workspace's record.
- **Tests.** 67 tests cover the API contract, dedupe and replay, workspace separation, every screen,
  stage moves, tasks and the lead import.
- **Server-rendered UI.** Django templates with [HTMX](https://htmx.org) for live search and ticking off
  tasks, plus about 100 lines of plain JavaScript for drag and drop. There is no build step.
- **Security.** Secrets live only in `.env`. The app runs as a non-root user. On the server, Caddy serves
  HTTPS and exposes only the app and the lead webhook; the n8n editor is reached through an SSH tunnel.

## Run it locally

Needs Docker Desktop.

```sh
cp .env.example .env                 # set DJANGO_SECRET_KEY and POSTGRES_PASSWORD
docker compose up -d --build
docker compose exec app python manage.py seed_demo --password choose-a-password
```

Open http://127.0.0.1:8000 and log in as `demo@example.com` with the password you chose. The demo
workspace is filled with fictional leads. Run `seed_demo --reset` to rebuild it. You can also sign up
to start with an empty workspace.

```sh
docker compose exec app python manage.py test                      # run the tests
docker compose exec app python manage.py import_leads leads.json   # move leads from an old n8n table
docker compose logs -f app
docker compose down                                                # stop (data is kept)
```

## Deploy (single server)

One small server runs everything: Caddy (HTTPS), the CRM, n8n and Postgres. Only ports 80 and 443 are
public. The n8n editor is reached through an SSH tunnel.

```sh
docker compose -f docker-compose.yml --profile server up -d --build
docker compose -f docker-compose.yml exec app python manage.py issue_token   # key for n8n
sh scripts/setup_n8n.sh        # n8n credentials + import and publish the workflows
```

**[docs/DEPLOY.md](docs/DEPLOY.md)** is the full guide for a free Oracle Cloud server with a DuckDNS
subdomain. It also covers the nightly backups (`scripts/backup.sh`), the demo reset and updating. The
workflows themselves live in [`n8n/workflows/`](n8n/workflows), cleaned of secrets and personal IDs.

## Project layout

```
app/
  config/       settings, urls
  accounts/     users (log in with email)
  workspaces/   workspaces, memberships, API tokens, the per-workspace data filter, demo data
  contacts/     contacts and companies
  deals/        deals, pipeline stages, lead intake service
  scoring/      AI qualifications
  activities/   timeline, tasks, automation event log
  api/          REST API for n8n
  templates/    server-rendered HTML (HTMX)
  static/       CSS and the drag-and-drop script
  tests/
n8n/workflows/  WF0-WF3 and the error handler, ready to import
scripts/        n8n setup, backup, restore, demo reset
docs/           project overview, deploy guide, screenshots
```

## Roadmap

- Settings: your price range, ideal customer profile and API tokens
- Gmail sync: replies are logged on the contact's timeline and move the deal to *Replied*
- CSV export and rescoring after pricing changes
