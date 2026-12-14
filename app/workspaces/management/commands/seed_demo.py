"""Fill a separate demo workspace with realistic, made-up leads so the app
can be shown (screenshots, portfolio, walkthroughs) without real customer data.

    python manage.py seed_demo                 # creates demo@example.com / workspace "Brightpath Studio"
    python manage.py seed_demo --reset         # wipe the demo workspace and build it again
    python manage.py seed_demo --password ...  # choose the demo login password

All people, companies and emails are fictional (example.com addresses).
Only the demo workspace is touched; other workspaces are never read or changed.
"""

import re
import secrets
from datetime import timedelta
from decimal import Decimal
from itertools import product

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from activities.models import Activity, EventLog, Task
from contacts.models import Company, Contact, Source
from deals.models import CLOSED_STAGES, Deal, Stage
from scoring.models import AiQualification, Tier
from workspaces.models import Membership, Workspace

DEMO_EMAIL = "demo@example.com"
DEMO_WORKSPACE = "Brightpath Studio"
DEMO_SLUG = "demo"

# name, company, domain, source, stage, value, score, action, hours in stage, message, summary
LEADS = [
    ("Maya Fernandes", "Northlight Coaching", "northlight-coaching.example", Source.LINKEDIN, Stage.NEW, 1800, 91,
     "call_within_24h", 3,
     "I coach 40 founders a year and lose track of follow-ups in my inbox. Need a system live before January, budget around $2k.",
     "Founder coach with clear urgency and a stated budget inside your range; wants a follow-up system before January."),
    ("Daniel Okafor", "Okafor Outreach", "okafor-outreach.example", Source.WEBSITE, Stage.NEW, 1200, 74,
     "send_proposal", 20,
     "We send ~2,000 cold emails a month for B2B clients. Looking for lead scoring plus a clean pipeline view.",
     "Outbound agency with clear requirements (scoring + pipeline); budget not stated."),
    ("Sofia Lindqvist", "", "", Source.FACEBOOK_ADS, Stage.NEW, None, 38,
     "nurture", 46,
     "Saw your ad. How does this work for a solo LinkedIn creator?",
     "Solo creator, early-stage interest, no timeline or budget given."),
    ("Arjun Mehta", "Mehta Career Labs", "mehtacareerlabs.example", Source.LINKEDIN, Stage.NEW, None, None,
     "manual_review", 1,
     "Following up on my DM, can we talk this week?",
     "AI analysis unavailable; needs manual review."),
    ("Hannah Weiss", "Clearline Consulting", "clearline.example", Source.WEBSITE, Stage.CONTACTED, 2400, 82,
     "call_within_24h", 30,
     "Our 3-person consultancy needs a shared pipeline and AI help prioritising inbound leads this quarter. We have about $2,500 set aside.",
     "Small consultancy, clear need and timeline, strong ICP fit."),
    ("Lucas Moreau", "Brandcraft Collective", "brandcraft.example", Source.LINKEDIN, Stage.CONTACTED, 900, 57,
     "request_more_info", 52,
     "Interested in automating LinkedIn lead follow-ups for my personal branding clients.",
     "Personal-branding agency, good fit; budget and timeline unknown."),
    ("Priya Raman", "Raman Talent Partners", "ramantalent.example", Source.WEBSITE, Stage.REPLIED, 1500, 79,
     "send_proposal", 26,
     "Thanks for the reply. Yes, Gmail sync matters most for us. Can you send pricing?",
     "Recruiting firm asking for pricing; Gmail sync is the key requirement."),
    ("Ethan Brooks", "Summit Sales Co", "summitsales.example", Source.FACEBOOK_ADS, Stage.REPLIED, 600, 45,
     "nurture", 70,
     "Maybe next quarter. Keep me posted on the AI scoring feature.",
     "Interested but deferring to next quarter."),
    ("Chloe Martin", "Elevate Coaching Group", "elevatecg.example", Source.LINKEDIN, Stage.CALL, 3200, 88,
     "call_within_24h", 18,
     "Booked a slot for Thursday. We have 6 coaches who all need a shared view of leads, and budget is approved up to $3,000.",
     "Coaching group of six, call booked, budget at top of range."),
    ("Noah Kim", "Kim & Co Advisory", "kimco.example", Source.WEBSITE, Stage.PROPOSAL, 2800, 84,
     "send_proposal", 40,
     "Proposal looks good and $2,800 fits our budget. Checking with my partner and will confirm by Friday.",
     "Advisory firm reviewing proposal; decision expected Friday."),
    ("Isabella Rossi", "Rossi Digital", "rossidigital.example", Source.LINKEDIN, Stage.PROPOSAL, 1600, 69,
     "send_proposal", 95,
     "Can we start with a smaller plan and upgrade later?",
     "Agency negotiating a smaller starting plan."),
    ("Oliver Grant", "Grant Growth Partners", "grantgrowth.example", Source.WEBSITE, Stage.WON, 2200, 86,
     "call_within_24h", 120,
     "Signed! The $2,200 plan works for us. Looking forward to onboarding next week.",
     "Closed: growth consultancy, onboarding next week."),
    ("Amelia Clarke", "Clarke Coaching", "clarkecoaching.example", Source.LINKEDIN, Stage.WON, 1400, 77,
     "send_proposal", 200,
     "Happy to go ahead with the $1,400 starter plan for my coaching practice.",
     "Closed: solo coach on starter setup."),
    ("Ryan Patel", "Northgate Enterprises", "northgate.example", Source.FACEBOOK_ADS, Stage.LOST, None, 22,
     "disqualify", 160,
     "We already have a sales-ops team and Salesforce, just browsing.",
     "Large company with in-house sales ops; poor fit."),
]

TASKS = {
    "Maya Fernandes": ("Call Maya Fernandes (hot lead)", 5),
    "Arjun Mehta": ("Review lead Arjun Mehta (AI could not score)", -2),
    "Hannah Weiss": ("Call Hannah Weiss (hot lead)", 2),
    "Lucas Moreau": ("Ask Lucas about budget and timeline", 30),
    "Priya Raman": ("Send pricing to Priya Raman", -20),
    "Chloe Martin": ("Prep call with Elevate Coaching Group", 48),
    "Noah Kim": ("Follow up on proposal with Noah Kim", 72),
    "Sofia Lindqvist": ("Nurture Sofia Lindqvist", 336),
}

WEIGHTS = {"buying_intent": 30, "budget": 25, "business_fit": 20, "requirements_clarity": 15}
SHARE = {"high": 1, "medium": 0.6, "low": 0.25, "none": 0, "unknown": 0}
BUDGET_WORDS = ("$", "budget", "pricing", "price", "plan")
EVIDENCE_WORDS = {
    "buying_intent": ("before", "this week", "this month", "this quarter", "booked", "signed", "go ahead", "confirm", "can we", "talk", "pricing", "need"),
    "budget": BUDGET_WORDS,
    "business_fit": ("coach", "agency", "consult", "recruit", "outreach", "linkedin", "founder", "creator", "advisory", "sales"),
    "requirements_clarity": ("need", "want", "track", "scoring", "sync", "pipeline", "view", "follow-up", "plan"),
}
STAGE_PATH = [Stage.NEW, Stage.CONTACTED, Stage.REPLIED, Stage.CALL, Stage.PROPOSAL, Stage.WON]

NEEDS = {
    "Maya Fernandes": (["Follow-up reminders for ~40 clients a year", "Live before January"], ["Losing track of follow-ups in the inbox"]),
    "Daniel Okafor": (["Lead scoring", "Clean pipeline view for client campaigns"], ["High outbound volume to triage"]),
    "Hannah Weiss": (["Shared pipeline for 3 people", "AI help prioritising inbound leads"], ["No shared view of who follows up"]),
    "Priya Raman": (["Gmail sync", "Pricing"], []),
    "Chloe Martin": (["Shared lead view for 6 coaches"], ["Leads scattered across coaches"]),
    "Noah Kim": (["Proposal sign-off with partner"], []),
}

NOTES = {
    "Hannah Weiss": [(Activity.Type.CALL, "Left a voicemail, sent a short intro email with two time slots.")],
    "Priya Raman": [(Activity.Type.NOTE, "Asked for pricing by email. Gmail sync is the deciding feature for her team.")],
    "Chloe Martin": [(Activity.Type.MEETING, "Intro call booked for Thursday 15:00. Six coaches, wants one shared board.")],
    "Noah Kim": [(Activity.Type.NOTE, "Sent proposal v2 with the annual option. Partner decides by Friday.")],
    "Oliver Grant": [(Activity.Type.CALL, "Signed. Onboarding call scheduled for next Tuesday.")],
}

DONE_TASKS = {
    "Oliver Grant": "Send onboarding checklist",
    "Amelia Clarke": "Share starter setup guide",
    "Chloe Martin": "Send call invite",
}


def score_details(target, message, has_phone, has_company, domain, name):
    """AI-style score breakdown whose points add up close to `target`."""
    engagement_parts = {
        "phone_provided": 3 if has_phone else 0,
        "company_provided": 2 if has_company else 0,
        "message_20_chars": 3 if len(message) >= 20 else 0,
        "message_100_chars": 2 if len(message) >= 100 else 0,
    }
    engagement = sum(engagement_parts.values())
    budget_levels = ("high", "medium", "low") if any(w in message.lower() for w in BUDGET_WORDS) else ("unknown",)
    levels = ("high", "medium", "low", "unknown")
    best = None
    for intent, fit, clarity, budget in product(levels, levels, levels, budget_levels):
        chosen = {"buying_intent": intent, "budget": budget, "business_fit": fit, "requirements_clarity": clarity}
        total = engagement + sum(WEIGHTS[k] * SHARE[v] for k, v in chosen.items())
        gap = abs(round(total) - target)
        if best is None or gap < best[0]:
            best = (gap, chosen, round(total))
    _, chosen, total = best
    sentences = [x.strip().rstrip(".!?") for x in re.split(r"(?<=[.!?])\s+", message) if x.strip()]

    def quote(words):
        for sentence in sentences:
            if any(w in sentence.lower() for w in words):
                return sentence[:200]
        return None
    breakdown = {k: {"level": v, "points": round(WEIGHTS[k] * SHARE[v], 1), "max": WEIGHTS[k]} for k, v in chosen.items()}
    breakdown["engagement"] = {"points": engagement, "max": 10, "parts": engagement_parts}
    needs, pains = NEEDS.get(name, ([], []))
    return total, {
        "model": "models/gemini-flash-latest",
        "score_valid": True,
        "score_breakdown": breakdown,
        "dimensions": {
            k: {"level": v, "evidence": None if v == "unknown" else quote(EVIDENCE_WORDS[k])} for k, v in chosen.items()
        },
        "requirements": needs,
        "pain_points": pains,
        "research": (
            {"status": "found", "findings": f"Source: homepage of {domain} (self-description, not verified)."}
            if domain else {"status": "skipped", "findings": "Not researched: no business email domain."}
        ),
        "pricing_set": True,
        "errors": [],
        "demo": True,
    }


def tier_for(score):
    if score is None:
        return Tier.UNSCORED
    return Tier.HOT if score >= 80 else Tier.WARM if score >= 50 else Tier.COLD


class Command(BaseCommand):
    help = "Create (or rebuild with --reset) a demo workspace full of fictional leads."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete the demo workspace and build it again.")
        parser.add_argument("--password", help="Password for demo@example.com (random if omitted).")

    @transaction.atomic
    def handle(self, *args, reset=False, password=None, **opts):
        existing = Workspace.objects.filter(slug=DEMO_SLUG).first()
        if existing and not reset:
            self.stdout.write("Demo workspace already exists. Use --reset to rebuild it.")
            return
        if existing:
            for model in (EventLog, Task, Activity, AiQualification, Deal, Contact, Company):
                model.objects.filter(workspace=existing).delete()
            existing.delete()

        user = User.objects.filter(email=DEMO_EMAIL).first()
        new_password = password or secrets.token_urlsafe(12)
        if user is None:
            user = User.objects.create_user(DEMO_EMAIL, new_password, name="Alex Rivera")
        elif password:
            user.set_password(password)
            user.save()

        ws = Workspace.objects.create(
            name=DEMO_WORKSPACE, slug=DEMO_SLUG, price_currency="USD",
            price_min=Decimal("800"), price_max=Decimal("3000"),
            ideal_customer_profile="Coaches, personal-branding experts and small outreach agencies.",
        )
        Membership.objects.create(workspace=ws, user=user, role=Membership.Role.OWNER)

        now = timezone.now()
        events = []
        for i, (name, company_name, domain, source, stage, value, score, action, hours, message, summary) in enumerate(LEADS):
            created = now - timedelta(hours=hours + 24 + i * 7)
            company = None
            if company_name:
                company = Company.objects.create(
                    workspace=ws, name=company_name, domain=domain,
                    website_title=company_name if domain else "",
                    website_summary=f"{company_name}: {summary}" if domain else "",
                )
            first, last = name.lower().split()
            contact = Contact.objects.create(
                workspace=ws, company=company, name=name, source=source,
                email=f"{first}.{last}@example.com", phone=f"+1 555 01{i:02d}",
            )
            deal = Deal.objects.create(
                workspace=ws, contact=contact, title=company_name or name, stage=stage, source=source,
                value=Decimal(value) if value else None, currency="USD",
                external_ref=f"LD-DEMO-{i + 1}", stage_changed_at=now - timedelta(hours=hours),
                closed_at=now - timedelta(hours=hours) if stage in CLOSED_STAGES else None,
                lost_reason="Has an in-house sales-ops team" if stage == Stage.LOST else "",
            )
            Contact.objects.filter(pk=contact.pk).update(created_at=created)
            Deal.objects.filter(pk=deal.pk).update(created_at=created)
            Activity.objects.create(
                workspace=ws, contact=contact, deal=deal, type=Activity.Type.LEAD_MESSAGE,
                subject=f"New lead from {Source(source).label}", body=message, occurred_at=created, via=Activity.Via.N8N,
            )

            # stage history from New to where the deal is now
            path = STAGE_PATH[: STAGE_PATH.index(stage) + 1] if stage in STAGE_PATH else [Stage.NEW, Stage.LOST]
            moved_at = now - timedelta(hours=hours)
            steps = list(zip(path, path[1:]))
            for n, (old, new) in enumerate(steps):
                when = created + (moved_at - created) * (n + 1) / len(steps)
                Activity.objects.create(
                    workspace=ws, contact=contact, deal=deal, type=Activity.Type.STAGE_CHANGE,
                    subject=f"{Stage(old).label} → {Stage(new).label}", occurred_at=when,
                    created_by=user, via=Activity.Via.APP,
                )
            for n, (kind, body) in enumerate(NOTES.get(name, [])):
                Activity.objects.create(
                    workspace=ws, contact=contact, deal=deal, type=kind, body=body,
                    occurred_at=moved_at + timedelta(minutes=20 + n), created_by=user,
                )

            request_id = f"req_demo_{i + 1:02d}"
            if score is None:
                total, details = None, {"model": "models/gemini-flash-latest", "score_valid": False,
                                        "errors": ["AI call failed: model output did not fit the required format"]}
            else:
                total, details = score_details(score, message, True, bool(company_name), domain, name)
            tier = tier_for(total)
            AiQualification.objects.create(
                workspace=ws, contact=contact, deal=deal, score=total, tier=tier,
                recommended_action=action, summary=summary, model="models/gemini-flash-latest",
                request_id=request_id, details=details,
            )
            if name in TASKS:
                title, due_in = TASKS[name]
                Task.objects.create(workspace=ws, contact=contact, deal=deal, title=title,
                                    due_at=now + timedelta(hours=due_in), assigned_to=user)
            if name in DONE_TASKS:
                Task.objects.create(workspace=ws, contact=contact, deal=deal, title=DONE_TASKS[name],
                                    due_at=moved_at, done_at=moved_at + timedelta(hours=2), assigned_to=user)

            ref = f"LD-DEMO-{i + 1}"
            events += [
                (created, "WF1", "created", 201, f"Created lead {ref}", request_id),
                (created + timedelta(seconds=34), "WF2", "needs_review" if total is None else "qualified", None,
                 f"Lead {ref} tier={tier} score={total if total is not None else 'none'} action={action} | sent to WF3",
                 request_id),
                (created + timedelta(seconds=38), "WF3", "assigned", None,
                 f"Lead {ref} follow-up task set and added to sheet (tier={tier})", request_id),
            ]

        events.append((now - timedelta(hours=30), "WF1", "duplicate", 200,
                       "Duplicate of lead LD-DEMO-7; fields merged", "req_demo_dup"))
        events.append((now - timedelta(hours=52), "WF3_lead assignment", "error", 500,
                       "Node 'add lead to sheet' failed: The credential \"Google Sheets account\" needs to be reconnected.",
                       "req_demo_err"))
        for when, wf, st, http, msg, rid in events:
            entry = EventLog.objects.create(workspace=ws, request_id=rid, workflow=wf, status=st,
                                            http_status=http, message=msg, n8n_execution_id="demo")
            EventLog.objects.filter(pk=entry.pk).update(created_at=when)

        self.stdout.write(self.style.SUCCESS(f"Demo workspace '{DEMO_WORKSPACE}' ready with {len(LEADS)} deals."))
        if password or user.date_joined >= now - timedelta(minutes=1):
            self.stdout.write(f"Log in as {DEMO_EMAIL} / {new_password}")
