import json
import tempfile
from io import StringIO

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from activities.models import Activity, Task
from contacts.models import Company, Contact
from deals.models import Deal, Stage
from scoring.models import AiQualification, Tier
from workspaces.models import ApiToken, Workspace


def make_workspace(email="owner@example.com", name="Acme"):
    user = User.objects.create_user(email, "a-long-test-password-9")
    return user, Workspace.create_for_owner(user, name)


class WorkspaceSeparationTests(TestCase):
    def setUp(self):
        self.user_a, self.ws_a = make_workspace("a@example.com", "A")
        self.user_b, self.ws_b = make_workspace("b@example.com", "B")

    def test_cannot_link_rows_across_workspaces(self):
        contact_b = Contact.objects.create(workspace=self.ws_b, email="x@example.com")
        with self.assertRaises(ValueError):
            Deal.objects.create(workspace=self.ws_a, contact=contact_b, title="Sneaky")

    def test_same_email_allowed_in_two_workspaces_but_not_twice_in_one(self):
        Contact.objects.create(workspace=self.ws_a, email="Same@Example.com")
        Contact.objects.create(workspace=self.ws_b, email="same@example.com")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Contact.objects.create(workspace=self.ws_a, email="SAME@example.com")

    def test_for_workspace_filters(self):
        Contact.objects.create(workspace=self.ws_a, email="a1@example.com")
        Contact.objects.create(workspace=self.ws_b, email="b1@example.com")
        self.assertEqual(
            list(Contact.objects.for_workspace(self.ws_a).values_list("email", flat=True)), ["a1@example.com"]
        )


class DealTests(TestCase):
    def setUp(self):
        self.user, self.ws = make_workspace()
        self.contact = Contact.objects.create(workspace=self.ws, email="c@example.com", name="Cara")
        self.deal = Deal.objects.create(workspace=self.ws, contact=self.contact, title="Cara")

    def test_move_to_updates_dates_and_logs_activity(self):
        self.deal.move_to(Stage.WON, by=self.user)
        self.deal.refresh_from_db()
        self.assertEqual(self.deal.stage, Stage.WON)
        self.assertIsNotNone(self.deal.closed_at)
        activity = Activity.objects.get(deal=self.deal)
        self.assertEqual(activity.type, Activity.Type.STAGE_CHANGE)
        self.assertEqual(activity.subject, "New → Won")

    def test_reopening_clears_closed_at(self):
        self.deal.move_to(Stage.LOST, lost_reason="No budget")
        self.deal.move_to(Stage.CONTACTED)
        self.deal.refresh_from_db()
        self.assertIsNone(self.deal.closed_at)

    def test_open_excludes_won_and_lost(self):
        Deal.objects.create(workspace=self.ws, contact=self.contact, title="Won one", stage=Stage.WON)
        self.assertEqual(Deal.objects.open().count(), 1)

    def test_gmail_message_logged_once(self):
        Activity.objects.create(
            workspace=self.ws, contact=self.contact, type=Activity.Type.EMAIL_IN, gmail_message_id="m1"
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Activity.objects.create(
                workspace=self.ws, contact=self.contact, type=Activity.Type.EMAIL_IN, gmail_message_id="m1"
            )


class ApiTokenTests(TestCase):
    def test_issue_find_and_revoke(self):
        _, ws = make_workspace()
        token, raw = ApiToken.issue(ws, "n8n")
        self.assertTrue(raw.startswith("crm_"))
        self.assertNotIn(raw, token.token_hash)
        self.assertEqual(ApiToken.find_active(raw), token)
        token.revoked_at = timezone.now()
        token.save()
        self.assertIsNone(ApiToken.find_active(raw))
        self.assertIsNone(ApiToken.find_active("crm_wrong"))


LEADS = [
    {
        "lead_id": "LD-1-0",
        "name": "Priya",
        "email": "Priya@Bloom.com",
        "phone": "+91 1",
        "company": "Bloom Coaching",
        "message": "Need help with LinkedIn.",
        "source": "website",
        "created_at": "2026-12-13T10:00:00.000Z",
        "lead_score": 86,
        "lead_tier": "hot",
        "recommended_action": "call_now",
        "qualification_summary": "Great fit.",
        "qualification_details": json.dumps({"model": "models/gemini-flash-latest"}),
        "qualified_at": "2026-12-13T10:01:00.000Z",
    },
    {
        "lead_id": "LD-2-0",
        "name": "No Score",
        "email": "noscore@example.com",
        "phone": None,
        "company": None,
        "message": "",
        "source": "unknown_source",
        "created_at": "2026-12-13T11:00:00.000Z",
        "lead_score": None,
        "lead_tier": "unscored",
        "qualification_details": "not json",
    },
]


class ImportLeadsTests(TestCase):
    def setUp(self):
        self.user, self.ws = make_workspace()
        self.file = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(LEADS, self.file)
        self.file.close()

    def run_import(self, *args):
        out = StringIO()
        call_command("import_leads", self.file.name, *args, stdout=out)
        return out.getvalue()

    def test_import_maps_everything(self):
        self.run_import()
        priya = Contact.objects.get(email="priya@bloom.com")
        self.assertEqual(priya.company, Company.objects.get(name="Bloom Coaching"))
        self.assertEqual(priya.created_at.isoformat(), "2026-12-13T10:00:00+00:00")
        deal = Deal.objects.get(external_ref="LD-1-0")
        self.assertEqual((deal.stage, deal.title, deal.source), (Stage.NEW, "Bloom Coaching", "website"))
        self.assertEqual(Activity.objects.get(deal=deal).body, "Need help with LinkedIn.")
        q = AiQualification.objects.get(contact=priya)
        self.assertEqual((q.score, q.tier, q.model), (86, Tier.HOT, "models/gemini-flash-latest"))

        other = Deal.objects.get(external_ref="LD-2-0")
        self.assertEqual(other.source, "api")  # unknown source falls back
        self.assertFalse(Activity.objects.filter(deal=other).exists())  # empty message
        q2 = AiQualification.objects.get(contact=other.contact)
        self.assertEqual((q2.score, q2.tier, q2.details), (None, Tier.UNSCORED, {"raw": "not json"}))

    def test_import_twice_creates_nothing_new(self):
        self.run_import()
        out = self.run_import()
        self.assertIn("Imported 0 lead(s), skipped 2", out)
        self.assertEqual(Deal.objects.count(), 2)

    def test_dry_run_changes_nothing(self):
        out = self.run_import("--dry-run")
        self.assertIn("Would import 2", out)
        self.assertEqual(Contact.objects.count(), 0)


class BoardTests(TestCase):
    def test_board_shows_deal_with_latest_score_and_stats(self):
        user, ws = make_workspace()
        contact = Contact.objects.create(workspace=ws, email="p@example.com", name="Priya Sharma")
        deal = Deal.objects.create(workspace=ws, contact=contact, title="Priya", value=1200)
        AiQualification.objects.create(workspace=ws, contact=contact, score=40, tier=Tier.COLD)
        AiQualification.objects.create(workspace=ws, contact=contact, score=88, tier=Tier.HOT)
        Task.objects.create(workspace=ws, contact=contact, deal=deal, title="Call", due_at=timezone.now())

        self.client.force_login(user)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Priya Sharma")
        self.assertContains(response, "Hot · 88")
        self.assertNotContains(response, "Cold · 40")
        stats = {s["label"]: s["value"] for s in response.context["stats"]}
        self.assertEqual(stats["Open deals"], 1)
        self.assertEqual(stats["Hot leads"], 1)
        self.assertEqual(stats["Pipeline value"], "$1,200")
        self.assertEqual(stats["Tasks due today"], 1)

    def test_board_hides_other_workspaces_deals(self):
        user, ws = make_workspace("a@example.com", "A")
        _, other_ws = make_workspace("b@example.com", "B")
        other = Contact.objects.create(workspace=other_ws, email="secret@example.com", name="Secret Person")
        Deal.objects.create(workspace=other_ws, contact=other, title="Secret")
        self.client.force_login(user)
        self.assertNotContains(self.client.get(reverse("home")), "Secret Person")


class SeedDemoTests(TestCase):
    def test_builds_demo_workspace_and_leaves_others_alone(self):
        user, ws = make_workspace("real@example.com", "Real business")
        Contact.objects.create(workspace=ws, email="client@example.com")

        call_command("seed_demo", password="demo-password-123", stdout=StringIO())
        demo = Workspace.objects.get(slug="demo")
        self.assertEqual(Deal.objects.for_workspace(demo).count(), 14)
        self.assertTrue(Task.objects.for_workspace(demo).exists())

        call_command("seed_demo", reset=True, stdout=StringIO())  # rebuild, no duplicates
        demo = Workspace.objects.get(slug="demo")
        self.assertEqual(Deal.objects.for_workspace(demo).count(), 14)
        self.assertEqual(Contact.objects.for_workspace(ws).count(), 1)

        self.client.login(email="demo@example.com", password="demo-password-123")
        self.assertContains(self.client.get(reverse("home")), "Maya Fernandes")
