import uuid

from django.test import TestCase

from accounts.models import User
from activities.models import Activity, EventLog, Task
from contacts.models import Company, Contact
from deals.models import Deal, Stage
from scoring.models import AiQualification
from workspaces.models import ApiToken, Workspace


class ApiTestCase(TestCase):
    def setUp(self):
        user = User.objects.create_user("owner@example.com", "a-long-test-password-9")
        self.ws = Workspace.create_for_owner(user, "Acme")
        self.ws.price_min, self.ws.price_max = 500, 2000
        self.ws.save()
        _, self.raw = ApiToken.issue(self.ws, "n8n")

    def call(self, method, path, data=None, token=None, **headers):
        token = self.raw if token is None else token
        if token:
            headers["HTTP_AUTHORIZATION"] = f"Bearer {token}"
        return getattr(self.client, method)(f"/api/v1/{path}", data, content_type="application/json", **headers)

    def lead(self, **overrides):
        data = {
            "source": "website",
            "name": "Priya Sharma",
            "email": "Priya@Bloom.com",
            "phone": "+91 1",
            "company": "Bloom Coaching",
            "message": "Need a LinkedIn brand.",
            "lead_id": "LD-1-0",
            "request_id": "req-1",
        }
        data.update(overrides)
        return self.call("post", "leads", data)


class AuthTests(ApiTestCase):
    def test_missing_token_is_401_in_wf1_shape(self):
        r = self.call("post", "leads", {}, token="")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["status"], "error")
        self.assertEqual(r.json()["code"], 401)
        self.assertIn("request_id", r.json())

    def test_wrong_and_revoked_tokens_are_refused(self):
        self.assertEqual(self.call("post", "leads", {}, token="crm_nope").status_code, 401)
        ApiToken.objects.update(revoked_at="2026-01-01T00:00:00Z")
        self.assertEqual(self.call("post", "leads", {}).status_code, 401)

    def test_token_use_is_recorded(self):
        self.lead()
        self.assertIsNotNone(ApiToken.objects.get().last_used_at)


class LeadTests(ApiTestCase):
    def test_new_lead_creates_contact_company_deal_and_message(self):
        r = self.lead()
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual((body["status"], body["code"], body["request_id"]), ("ok", 201, "req-1"))
        self.assertTrue(body["created"])
        self.assertEqual(body["lead_id"], "LD-1-0")
        self.assertEqual(r["X-Request-Id"], "req-1")
        contact = Contact.objects.get(pk=body["contact_id"])
        self.assertEqual((contact.email, contact.company.name), ("priya@bloom.com", "Bloom Coaching"))
        deal = Deal.objects.get(pk=body["deal_id"])
        self.assertEqual((deal.stage, deal.external_ref), (Stage.NEW, "LD-1-0"))
        self.assertEqual(Activity.objects.get(deal=deal).body, "Need a LinkedIn brand.")

    def test_same_lead_id_twice_is_a_replay(self):
        first = self.lead().json()
        r = self.lead(message="again")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["deal_id"], first["deal_id"])
        self.assertEqual(Activity.objects.count(), 1)

    def test_repeat_email_merges_only_missing_details_and_keeps_open_deal(self):
        self.lead(name="", phone="")
        r = self.lead(lead_id="LD-2-0", email="PRIYA@bloom.com", name="Priya S", phone="+91 2", message="Second note")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["created"])
        contact = Contact.objects.get()
        self.assertEqual((contact.name, contact.phone), ("Priya S", "+91 2"))
        self.assertEqual(Deal.objects.count(), 1)
        self.assertEqual(Activity.objects.filter(type="lead_message").count(), 2)

    def test_repeat_email_keeps_existing_details(self):
        self.lead()
        self.lead(lead_id="LD-2-0", name="Someone Else")
        self.assertEqual(Contact.objects.get().name, "Priya Sharma")

    def test_closed_deal_means_new_deal(self):
        self.lead()
        Deal.objects.update(stage=Stage.LOST)
        r = self.lead(lead_id="LD-3-0")
        self.assertEqual(r.status_code, 201)
        self.assertFalse(r.json()["contact_created"])
        self.assertEqual(Deal.objects.count(), 2)

    def test_validation_errors(self):
        r = self.lead(email="not-an-email", source="tiktok")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["message"], "Validation failed.")
        self.assertEqual(set(r.json()["errors"]), {"email", "source"})
        self.assertEqual(Contact.objects.count(), 0)

    def test_nulls_from_n8n_are_accepted(self):
        r = self.lead(phone=None, company=None, message=None)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertIsNone(Contact.objects.get().company)


class QualificationTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        body = self.lead().json()
        self.contact_id, self.deal_id = body["contact_id"], body["deal_id"]

    def test_context_has_contact_message_and_price_range(self):
        r = self.call("get", f"contacts/{self.contact_id}/qualification-context")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["contact"]["email"], "priya@bloom.com")
        self.assertEqual(body["lead_message"], "Need a LinkedIn brand.")
        self.assertEqual(body["deal"]["id"], self.deal_id)
        self.assertEqual((body["workspace"]["price_min"], body["workspace"]["price_max"]), ("500.00", "2000.00"))
        self.assertIsNone(body["latest_qualification"])
        self.call("post", f"contacts/{self.contact_id}/qualifications", {"score": 70, "tier": "warm"})
        body = self.call("get", f"contacts/{self.contact_id}/qualification-context").json()
        self.assertEqual(body["latest_qualification"]["tier"], "warm")

    def test_save_score_once_per_request_id(self):
        payload = {"score": 86, "tier": "hot", "summary": "Great fit", "details": {"a": 1}, "request_id": "q-1"}
        r1 = self.call("post", f"contacts/{self.contact_id}/qualifications", payload)
        r2 = self.call("post", f"contacts/{self.contact_id}/qualifications", payload)
        self.assertEqual((r1.status_code, r2.status_code), (201, 200))
        q = AiQualification.objects.get()
        self.assertEqual((q.score, q.tier, str(q.deal_id)), (86, "hot", self.deal_id))

    def test_bad_score_is_400(self):
        r = self.call("post", f"contacts/{self.contact_id}/qualifications", {"score": 140, "tier": "boiling"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(set(r.json()["errors"]), {"score", "tier"})

    def test_company_update_and_create(self):
        r = self.call("patch", f"contacts/{self.contact_id}/company", {"domain": "Bloom.com", "website_title": "Bloom"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Company.objects.get().domain, "bloom.com")
        other = Contact.objects.create(workspace=self.ws, email="x@newco.io")
        r = self.call("patch", f"contacts/{other.id}/company", {"domain": "newco.io"})
        self.assertEqual(r.status_code, 201)
        other.refresh_from_db()
        self.assertEqual(other.company.name, "newco.io")

    def test_company_domain_clash_never_crashes(self):
        self.call("patch", f"contacts/{self.contact_id}/company", {"domain": "bloom.com"})
        # a second contact without a company, same domain: linked to the existing company
        second = Contact.objects.create(workspace=self.ws, email="ann@bloom.com")
        r = self.call("patch", f"contacts/{second.id}/company", {"domain": "bloom.com", "website_title": "Bloom"})
        self.assertEqual(r.status_code, 201)
        second.refresh_from_db()
        self.assertEqual(second.company.name, "Bloom Coaching")
        # a third contact with its own company, same domain: domain left alone
        third = self.lead(email="t@other.com", company="Other Co", lead_id="LD-9-0").json()["contact_id"]
        r = self.call("patch", f"contacts/{third}/company", {"domain": "bloom.com", "website_title": "X"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Company.objects.get(name="Other Co").domain, "")


class TaskAndEventTests(ApiTestCase):
    def test_task_created_once(self):
        contact_id = self.lead().json()["contact_id"]
        payload = {"contact_id": contact_id, "title": "Call Priya", "due_at": "2026-12-16T09:00:00Z"}
        r1 = self.call("post", "tasks", payload)
        r2 = self.call("post", "tasks", payload)
        self.assertEqual((r1.status_code, r2.status_code), (201, 200))
        self.assertEqual(Task.objects.count(), 1)
        self.assertIsNotNone(Task.objects.get().deal)

    def test_event_logged(self):
        r = self.call("post", "events", {"workflow": "WF1", "status": "error", "http_status": 500, "message": "boom"})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(EventLog.objects.get().workspace, self.ws)


class WorkspaceIsolationTests(ApiTestCase):
    def test_token_cannot_reach_another_workspaces_contact(self):
        other_user = User.objects.create_user("b@example.com", "a-long-test-password-9")
        other_ws = Workspace.create_for_owner(other_user, "B")
        secret = Contact.objects.create(workspace=other_ws, email="secret@example.com")
        for method, path, data in [
            ("get", f"contacts/{secret.id}/qualification-context", None),
            ("post", f"contacts/{secret.id}/qualifications", {"tier": "hot"}),
            ("patch", f"contacts/{secret.id}/company", {"name": "Hijack"}),
            ("post", "tasks", {"contact_id": str(secret.id), "title": "x"}),
        ]:
            r = self.call(method, path, data)
            self.assertEqual(r.status_code, 404, path)
        self.assertFalse(AiQualification.objects.exists())
        self.assertFalse(Task.objects.exists())

    def test_unknown_contact_and_bad_deal_id_are_404(self):
        contact_id = self.lead().json()["contact_id"]
        self.assertEqual(self.call("get", f"contacts/{uuid.uuid4()}/qualification-context").status_code, 404)
        r = self.call("get", f"contacts/{contact_id}/qualification-context?deal_id=nope")
        self.assertEqual(r.status_code, 404)
