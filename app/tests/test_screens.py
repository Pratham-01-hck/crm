"""Step 4 screens: deal page, stage moves, notes, tasks, contacts, activity, new deal."""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from activities.models import Activity, EventLog, Task
from contacts.models import Company, Contact
from deals.models import Deal, Stage
from scoring.models import AiQualification, Tier
from workspaces.models import Workspace

PASSWORD = "a-long-test-password-9"


def make_deal(ws, name="Maya Fernandes", email="maya@example.com", stage=Stage.NEW):
    company = Company.objects.create(workspace=ws, name=f"{name} Co", domain="")
    contact = Contact.objects.create(workspace=ws, name=name, email=email, company=company)
    deal = Deal.objects.create(workspace=ws, contact=contact, title=company.name, stage=stage)
    return contact, deal


class ScreenTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner@example.com", PASSWORD, name="Alex Rivera")
        self.ws = Workspace.create_for_owner(self.user, "Acme")
        self.contact, self.deal = make_deal(self.ws)
        self.client.login(email="owner@example.com", password=PASSWORD)

        other = User.objects.create_user("other@example.com", PASSWORD)
        self.other_ws = Workspace.create_for_owner(other, "Other")
        self.other_contact, self.other_deal = make_deal(self.other_ws, "Not Mine", "x@example.com")


class PageTests(ScreenTestCase):
    def test_all_pages_render(self):
        AiQualification.objects.create(
            workspace=self.ws, contact=self.contact, deal=self.deal, score=88, tier=Tier.HOT,
            recommended_action="call_within_24h", summary="Strong fit",
            details={"score_breakdown": {"budget": {"level": "high", "points": 25, "max": 25},
                                         "engagement": {"points": 8, "max": 10}},
                     "dimensions": {"budget": {"level": "high", "evidence": "Budget is $2k"}},
                     "requirements": ["Pipeline view"]},
        )
        urls = [
            reverse("home"), reverse("deal-detail", args=[self.deal.pk]),
            reverse("contact-detail", args=[self.contact.pk]), reverse("contacts"), reverse("tasks"),
            reverse("activity"), reverse("activity") + "?tab=automation", reverse("deal-new"),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
        page = self.client.get(reverse("deal-detail", args=[self.deal.pk]))
        self.assertContains(page, "Call within 24 hours")
        self.assertContains(page, "Budget is $2k")
        self.assertContains(page, reverse("deal-detail", args=[self.deal.pk]))

    def test_board_cards_link_to_deal_pages(self):
        self.assertContains(self.client.get(reverse("home")), reverse("deal-detail", args=[self.deal.pk]))

    def test_other_workspaces_records_are_404(self):
        for name, obj in (("deal-detail", self.other_deal), ("contact-detail", self.other_contact)):
            self.assertEqual(self.client.get(reverse(name, args=[obj.pk])).status_code, 404)
        r = self.client.post(reverse("deal-stage", args=[self.other_deal.pk]), {"stage": "won"})
        self.assertEqual(r.status_code, 404)
        self.other_deal.refresh_from_db()
        self.assertEqual(self.other_deal.stage, Stage.NEW)

    def test_logged_out_is_sent_to_login(self):
        self.client.logout()
        r = self.client.get(reverse("deal-detail", args=[self.deal.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("login"), r["Location"])


class StageTests(ScreenTestCase):
    def test_form_post_moves_and_logs(self):
        r = self.client.post(reverse("deal-stage", args=[self.deal.pk]), {"stage": "call"})
        self.assertRedirects(r, reverse("deal-detail", args=[self.deal.pk]))
        self.deal.refresh_from_db()
        self.assertEqual(self.deal.stage, Stage.CALL)
        log = Activity.objects.get(deal=self.deal, type=Activity.Type.STAGE_CHANGE)
        self.assertEqual(log.subject, "New → Call booked")
        self.assertEqual(log.created_by, self.user)

    def test_drag_and_drop_gets_json(self):
        r = self.client.post(reverse("deal-stage", args=[self.deal.pk]), {"stage": "lost", "lost_reason": "No budget"},
                             HTTP_ACCEPT="application/json")
        self.assertEqual(r.json(), {"ok": True, "stage": "lost", "label": "Lost"})
        self.deal.refresh_from_db()
        self.assertEqual(self.deal.lost_reason, "No budget")
        self.assertIsNotNone(self.deal.closed_at)

    def test_unknown_stage_is_refused(self):
        r = self.client.post(reverse("deal-stage", args=[self.deal.pk]), {"stage": "maybe"}, HTTP_ACCEPT="application/json")
        self.assertEqual(r.status_code, 400)

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(reverse("deal-stage", args=[self.deal.pk])).status_code, 405)


class NotesAndTasksTests(ScreenTestCase):
    def test_add_call_note(self):
        self.client.post(reverse("deal-note", args=[self.deal.pk]), {"body": "Left a voicemail", "kind": "call"})
        note = Activity.objects.get(deal=self.deal, type=Activity.Type.CALL)
        self.assertEqual(note.body, "Left a voicemail")
        self.assertEqual(note.created_by, self.user)

    def test_add_task_and_toggle(self):
        due = timezone.localdate() + timedelta(days=2)
        self.client.post(reverse("deal-task", args=[self.deal.pk]), {"title": "Send proposal", "due": due.isoformat()})
        task = Task.objects.get(deal=self.deal)
        self.assertEqual(timezone.localtime(task.due_at).date(), due)

        r = self.client.post(reverse("task-toggle", args=[task.pk]), HTTP_HX_REQUEST="true")
        self.assertContains(r, "is-done")
        self.assertNotContains(r, "<html")
        task.refresh_from_db()
        self.assertIsNotNone(task.done_at)

        self.client.post(reverse("task-toggle", args=[task.pk]))
        task.refresh_from_db()
        self.assertIsNone(task.done_at)

    def test_toggle_never_redirects_off_site(self):
        task = Task.objects.create(workspace=self.ws, contact=self.contact, title="x")
        r = self.client.post(reverse("task-toggle", args=[task.pk]), {"next": "https://evil.example/"})
        self.assertRedirects(r, reverse("tasks"))

    def test_cannot_toggle_other_workspaces_task(self):
        task = Task.objects.create(workspace=self.other_ws, contact=self.other_contact, title="x")
        self.assertEqual(self.client.post(reverse("task-toggle", args=[task.pk])).status_code, 404)

    def test_tasks_page_groups_and_sidebar_badge(self):
        Task.objects.create(workspace=self.ws, contact=self.contact, title="Late one",
                            due_at=timezone.now() - timedelta(days=1))
        Task.objects.create(workspace=self.ws, contact=self.contact, title="Later one",
                            due_at=timezone.now() + timedelta(days=5))
        Task.objects.create(workspace=self.other_ws, contact=self.other_contact, title="Not mine",
                            due_at=timezone.now() - timedelta(days=1))
        page = self.client.get(reverse("tasks"))
        self.assertContains(page, "Late one")
        self.assertContains(page, "Later one")
        self.assertNotContains(page, "Not mine")
        self.assertContains(page, '<span class="nav-badge" title="Due today or overdue">1</span>', html=True)

    def test_edit_deal_value(self):
        self.client.post(reverse("deal-edit", args=[self.deal.pk]), {"title": "Bigger deal", "value": "2500", "expected_close": ""})
        self.deal.refresh_from_db()
        self.assertEqual((self.deal.title, self.deal.value), ("Bigger deal", 2500))


class NewDealTests(ScreenTestCase):
    def test_creates_contact_deal_and_message(self):
        r = self.client.post(reverse("deal-new"), {
            "name": "Daniel Okafor", "email": "Daniel@Example.com", "company": "Okafor Outreach",
            "source": "linkedin", "value": "1200", "message": "Wants lead scoring",
        })
        deal = Deal.objects.get(workspace=self.ws, contact__email="daniel@example.com")
        self.assertRedirects(r, reverse("deal-detail", args=[deal.pk]))
        self.assertEqual((deal.value, deal.source, deal.stage), (1200, "linkedin", Stage.NEW))
        message = Activity.objects.get(deal=deal, type=Activity.Type.LEAD_MESSAGE)
        self.assertEqual((message.body, message.via), ("Wants lead scoring", Activity.Via.APP))

    def test_existing_email_merges_into_open_deal(self):
        r = self.client.post(reverse("deal-new"), {
            "name": "Maya F", "email": "maya@example.com", "phone": "+1 555", "source": "manual",
        }, follow=True)
        self.assertEqual(Deal.objects.filter(workspace=self.ws, contact=self.contact).count(), 1)
        self.assertContains(r, "already had an open deal")
        self.contact.refresh_from_db()
        self.assertEqual(self.contact.phone, "+1 555")

    def test_bad_email_shows_error(self):
        r = self.client.post(reverse("deal-new"), {"name": "X", "email": "not-an-email", "source": "manual"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "has-error")


class ContactsAndActivityTests(ScreenTestCase):
    def test_search_and_live_results(self):
        make_deal(self.ws, "Priya Raman", "priya@example.com")
        page = self.client.get(reverse("contacts"), {"q": "priya"})
        self.assertContains(page, "Priya Raman")
        self.assertNotContains(page, "Maya Fernandes")
        self.assertNotContains(page, "Not Mine")
        live = self.client.get(reverse("contacts"), {"q": "maya"}, HTTP_HX_REQUEST="true")
        self.assertContains(live, "Maya Fernandes")
        self.assertNotContains(live, "<html")

    def test_automation_log_is_per_workspace(self):
        EventLog.objects.create(workspace=self.ws, workflow="WF1", status="created", message="mine")
        EventLog.objects.create(workspace=self.other_ws, workflow="WF1", status="created", message="theirs")
        page = self.client.get(reverse("activity"), {"tab": "automation"})
        self.assertContains(page, "mine")
        self.assertNotContains(page, "theirs")


class DemoLoginTests(TestCase):
    def setUp(self):
        User.objects.create_user("demo@example.com", PASSWORD, name="Alex Rivera")

    def test_hidden_and_404_when_not_configured(self):
        self.assertNotContains(self.client.get(reverse("login")), "Try the live demo")
        self.assertEqual(self.client.post(reverse("demo-login")).status_code, 404)

    def test_button_logs_into_demo(self):
        with self.settings(CRM_DEMO_EMAIL="demo@example.com", CRM_DEMO_PASSWORD=PASSWORD):
            self.assertContains(self.client.get(reverse("login")), "Try the live demo")
            self.assertEqual(self.client.get(reverse("demo-login")).status_code, 405)
            r = self.client.post(reverse("demo-login"))
            self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)
            self.assertEqual(self.client.session["_auth_user_id"], str(User.objects.get(email="demo@example.com").pk))

    def test_wrong_password_is_404_not_login(self):
        with self.settings(CRM_DEMO_EMAIL="demo@example.com", CRM_DEMO_PASSWORD="wrong-password-123"):
            self.assertEqual(self.client.post(reverse("demo-login")).status_code, 404)
            self.assertNotIn("_auth_user_id", self.client.session)
