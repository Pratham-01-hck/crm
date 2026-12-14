from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from workspaces.models import Membership, Workspace

PASSWORD = "a-long-test-password-9"


def signup_data(**overrides):
    data = {
        "name": "Test Owner",
        "email": "Owner@Example.com",
        "password1": PASSWORD,
        "password2": PASSWORD,
        "workspace_name": "Acme Coaching",
    }
    data.update(overrides)
    return data


@override_settings(CRM_ALLOW_SIGNUP=True)
class SignupTests(TestCase):
    def test_signup_creates_user_workspace_and_owner_membership(self):
        response = self.client.post(reverse("signup"), signup_data())
        self.assertRedirects(response, reverse("home"))

        user = User.objects.get()
        self.assertEqual(user.email, "owner@example.com")
        workspace = Workspace.objects.get()
        self.assertEqual(workspace.slug, "acme-coaching")
        self.assertTrue(
            Membership.objects.filter(user=user, workspace=workspace, role=Membership.Role.OWNER).exists()
        )

    def test_duplicate_email_is_rejected_case_insensitively(self):
        User.objects.create_user("owner@example.com", PASSWORD)
        response = self.client.post(reverse("signup"), signup_data(email="OWNER@example.com"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 1)

    def test_workspace_slugs_stay_unique(self):
        self.client.post(reverse("signup"), signup_data())
        self.client.logout()
        self.client.post(reverse("signup"), signup_data(email="second@example.com"))
        self.assertEqual(
            sorted(Workspace.objects.values_list("slug", flat=True)),
            ["acme-coaching", "acme-coaching-2"],
        )


@override_settings(CRM_ALLOW_SIGNUP=False)
class ClosedSignupTests(TestCase):
    def test_signup_is_404_when_closed(self):
        self.assertEqual(self.client.get(reverse("signup")).status_code, 404)


class HomeTests(TestCase):
    def test_home_requires_login(self):
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, f"{reverse('login')}?next=/")

    def test_home_shows_own_workspace_and_pipeline(self):
        user = User.objects.create_user("me@example.com", PASSWORD)
        Workspace.create_for_owner(user, "Mine")
        other = User.objects.create_user("other@example.com", PASSWORD)
        Workspace.create_for_owner(other, "Someone Else")

        self.client.force_login(user)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Mine")
        self.assertNotContains(response, "Someone Else")
        self.assertContains(response, "Proposal sent")

    def test_user_without_workspace_gets_403(self):
        user = User.objects.create_user("lonely@example.com", PASSWORD)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("home")).status_code, 403)

    def test_login_with_email(self):
        User.objects.create_user("me@example.com", PASSWORD)
        response = self.client.post(reverse("login"), {"username": "me@example.com", "password": PASSWORD})
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)


class HealthTests(TestCase):
    def test_healthz(self):
        self.assertEqual(self.client.get(reverse("healthz")).json(), {"status": "ok"})
