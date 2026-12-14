"""Fill a separate demo workspace with realistic, made-up leads so the app
can be shown (screenshots, portfolio, walkthroughs) without real customer data.

    python manage.py seed_demo                 # creates demo@example.com / workspace "Brightpath Studio"
    python manage.py seed_demo --reset         # wipe the demo workspace and build it again
    python manage.py seed_demo --password ...  # choose the demo login password

All people, companies and emails are fictional (example.com addresses).
Only the demo workspace is touched; other workspaces are never read or changed.
"""

import secrets
from datetime import timedelta
from decimal import Decimal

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
     "Our 3-person consultancy needs a shared pipeline and AI help prioritising inbound leads this quarter.",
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
     "Booked a slot for Thursday. We have 6 coaches who all need a shared view of leads.",
     "Coaching group of six, call booked, budget at top of range."),
    ("Noah Kim", "Kim & Co Advisory", "kimco.example", Source.WEBSITE, Stage.PROPOSAL, 2800, 84,
     "send_proposal", 40,
     "Proposal looks good, checking with my partner and will confirm by Friday.",
     "Advisory firm reviewing proposal; decision expected Friday."),
    ("Isabella Rossi", "Rossi Digital", "rossidigital.example", Source.LINKEDIN, Stage.PROPOSAL, 1600, 69,
     "send_proposal", 95,
     "Can we start with a smaller plan and upgrade later?",
     "Agency negotiating a smaller starting plan."),
    ("Oliver Grant", "Grant Growth Partners", "grantgrowth.example", Source.WEBSITE, Stage.WON, 2200, 86,
     "call_within_24h", 120,
     "Signed! Looking forward to onboarding next week.",
     "Closed: growth consultancy, onboarding next week."),
    ("Amelia Clarke", "Clarke Coaching", "clarkecoaching.example", Source.LINKEDIN, Stage.WON, 1400, 77,
     "send_proposal", 200,
     "Happy to go ahead with the starter setup.",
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
        for i, (name, company_name, domain, source, stage, value, score, action, hours, message, summary) in enumerate(LEADS):
            created = now - timedelta(hours=hours + 24 + i * 7)
            company = None
            if company_name:
                company = Company.objects.create(workspace=ws, name=company_name, domain=domain)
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
            Activity.objects.create(
                workspace=ws, contact=contact, deal=deal, type=Activity.Type.LEAD_MESSAGE,
                body=message, occurred_at=created, via=Activity.Via.N8N,
            )
            AiQualification.objects.create(
                workspace=ws, contact=contact, deal=deal, score=score, tier=tier_for(score),
                recommended_action=action, summary=summary, model="models/gemini-flash-latest",
                request_id=f"req_demo_{i + 1}", details={"demo": True},
            )
            if name in TASKS:
                title, due_in = TASKS[name]
                Task.objects.create(workspace=ws, contact=contact, deal=deal, title=title,
                                    due_at=now + timedelta(hours=due_in), assigned_to=user)

        self.stdout.write(self.style.SUCCESS(f"Demo workspace '{DEMO_WORKSPACE}' ready with {len(LEADS)} deals."))
        if password or user.date_joined >= now - timedelta(minutes=1):
            self.stdout.write(f"Log in as {DEMO_EMAIL} / {new_password}")
