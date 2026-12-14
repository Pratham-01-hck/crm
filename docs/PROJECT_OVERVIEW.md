# Project overview: CRM with AI lead scoring

*Status as of 15 December 2026: build steps 1 to 4 of 7 are complete. Step 7, going online, is
prepared and rehearsed: the server setup, n8n workflow export, backups and a step-by-step
[deploy guide](DEPLOY.md). It goes live once the server is created.*

## In one paragraph

Small service businesses lose clients because they reply to the wrong leads, or reply too late. This
project collects every lead in one place, lets AI judge each one within about a minute, and tells the
owner who to call first, with a dated follow-up task for every lead. It combines a Django CRM, n8n
workflows and Google Gemini, and is built so many businesses can each use their own private workspace.

## Who it is for

Coaches, consultants, freelancers and small agencies who:

- get enquiries from a website form, LinkedIn and Facebook or Instagram ads;
- have no sales team and no time to sort leads by hand;
- find big CRMs (HubSpot, Salesforce) too expensive or too slow to set up for this one job.

## The problem it solves

| Without it | With it |
|---|---|
| Leads scattered across email, forms and DMs | Every lead lands on one pipeline board automatically |
| Reading every message to judge who is serious | AI scores each lead from 0 to 100 and shows why |
| "Who should I call first?" | Hot leads sit at the top with a recommended next step |
| Forgotten follow-ups | Every lead gets a dated task; overdue tasks show in red |
| The same person entered twice | Repeat enquiries are merged into the existing contact |
| No record of what happened | A timeline per lead, plus a log of every automated step |

What matters most is speed: replying to the right lead first, within hours instead of days, is what
turns enquiries into clients.

## How it works

```mermaid
flowchart LR
    S[Website form / Facebook ads / LinkedIn tool] -->|webhook + API key| WF1
    subgraph n8n
      WF1[WF1 Intake] --> WF2[WF2 AI qualification]
      WF2 --> WF3[WF3 Follow-up]
      EH[Error handler]
    end
    WF1 & WF2 & WF3 & EH -->|REST API| CRM[(CRM: Django + Postgres)]
    WF3 --> GS[Google Sheet copy]
    O[Business owner] -->|browser| CRM
```

### A lead's journey

| When | What happens |
|---|---|
| 0 s | **WF1** receives the form, checks the API key and the fields, and saves the lead to the CRM. A new contact gets a deal in *New*; a repeat email updates the existing contact instead. The form gets an immediate reply. |
| ~30 s | **WF2** loads the lead and the business's price range and ideal customer. For a business email address, it reads the company's homepage. Gemini rates four signals: buying intent, budget, fit and requirements clarity. Each rating comes with a quote from the lead's message as evidence. |
| ~35 s | Code (not the AI) turns those ratings into a score from 0 to 100: **hot** is 80 and up, **warm** 50–79, **cold** below 50. The score and the evidence are saved to the CRM. |
| ~40 s | **WF3** creates the follow-up task: call within 24 h for hot leads, 3 days for warm, 2 weeks for cold, or a review task if the AI could not score. It then copies the lead to a Google Sheet. |
| Any time | If any step fails, the **error handler** writes it to the CRM's automation log with the lead's request ID, so nothing disappears silently. |

### Scoring

| Signal | Points |
|---|---:|
| Buying intent (timeline, urgency, asks for a call or pricing) | 30 |
| Budget (stated budget compared with the business's own prices) | 25 |
| Fit with the ideal customer | 20 |
| Requirements clarity | 15 |
| Engagement (phone given, company given, message length) | 10 |

The AI is only allowed to use the text it is given, and must answer *unknown* when there is no
evidence. An invalid AI answer never becomes a score: the lead is marked *needs review* and gets a
review task instead.

## Where leads come from

All sources use one entry point: WF1's webhook, which takes `source, name, email, phone, company,
message` and needs a secret API key.

| Source | How it connects |
|---|---|
| Website form | A form builder (Tally, Typeform, Webflow, Google Forms) posts to the webhook. The key stays on the form builder's server, never in page code. |
| Facebook / Instagram Lead Ads | n8n's Facebook Lead Ads trigger receives each lead and passes it to WF1. |
| LinkedIn | Through a connector tool (Zapier or Make) for LinkedIn Lead Gen Forms, or added by hand with **New deal**. |
| By hand or in bulk | The **New deal** form, or rows pasted into a Google Sheet that **WF0** imports every 5 minutes through the same webhook, writing *imported* / *duplicate* / *rejected* back into each row. |

The webhook needs a public address before outside sources can reach it. That comes with step 7.

## How a business uses it day to day

1. Open the CRM in the morning and check the stats row: hot leads, and tasks due today or overdue.
2. Open a hot lead. The deal page shows the score, the reasons behind it, what the lead needs and the
   recommended next step, so the call starts informed.
3. After the call, add a note, then drag the card to the next stage: *Contacted → Replied → Call booked →
   Proposal sent → Won / Lost*. Every move is logged.
4. Tick off tasks as they are done. Cold leads stay out of the way until their nurture task comes up.

Leads are never typed in by hand unless the owner wants to; they arrive on their own.

## What has been achieved

| Milestone | Result |
|---|---|
| Lead automation in n8n | WF1 intake, WF2 AI qualification, WF3 follow-up and an error handler, all live and tested end to end with real Gemini calls |
| Step 1: foundation | Django 5.2 + Postgres 17 in Docker Compose, email login, sign-up that creates a private workspace |
| Step 2: data model | 12 tables (contacts, companies, deals, AI qualifications, activities, tasks, automation log and more); links between workspaces refused at save time; import command for old leads |
| Step 3: API and retargeting | `/api/v1` with hashed bearer tokens, idempotent writes and one response format; all four n8n workflows moved from n8n tables to the CRM and verified with live test leads |
| Portfolio polish | Demo workspace with 14 fictional leads, light and dark screenshots, README with diagrams |
| Step 4: main screens | Deal page with the score breakdown, drag-and-drop board, contacts with live search, tasks, activity feed with the automation log, New deal form |
| Step 7: server prepared | HTTPS with Caddy, the workflows exported to the repo, a script that sets up n8n on a fresh server, a public demo login reset nightly, backup and restore scripts; the whole setup rehearsed on an empty copy |

**By the numbers:** 5 n8n workflows · 6 API endpoints · 12 database tables · 9 screens ·
67 automated tests · light and dark mode.

### Engineering decisions worth noting

- **AI rates, code scores.** The model never picks the number, so scores are consistent and explainable.
- **Safe under retries.** n8n retries cannot create duplicates: leads replay by `lead_id`, scores are
  saved once per `request_id`, and an identical open task is never added twice.
- **Workspace isolation in the data layer.** Every model shares a base that filters by workspace and
  refuses a link to another workspace's record, so a bug in one screen cannot leak another business's data.
- **Failures are visible.** Every automated step and every error is written to the automation log with a
  request ID, so any lead can be traced from form to task.
- **One expired login cannot block the important work.** WF3 creates the CRM task before the Google Sheet
  copy, so a Google outage only affects the copy.
- **Simple to run.** Server-rendered pages with HTMX and 90 lines of plain JavaScript, no frontend build
  step; one `docker compose up` starts everything.

## Limits today

- Until the server is created, it runs on a local machine, so outside lead sources cannot reach it yet.
- Replies by email are not yet attached to contacts (step 5).
- Price range and ideal customer are not yet editable on screen; until a price range is set, any stated
  budget counts as *medium* (step 6).
- Designed for small teams, not large sales departments.

## What comes next

| Step | What it adds |
|---|---|
| 7. Go online | Create the Oracle Cloud server and follow [DEPLOY.md](DEPLOY.md); real leads flow in, plus a live demo link |
| 6. Settings and tools | Price range, ideal customer profile, API tokens, rescoring after price changes, data export |
| 5. Gmail sync | A fourth workflow logs replies on the lead's timeline and moves the deal to *Replied* |

## Try it

See the [README](../README.md#run-it-locally): three commands start the app with a demo workspace full
of fictional leads.
