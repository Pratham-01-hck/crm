from io import StringIO

from django.core.management import CommandError, call_command
from django.test import TestCase

from accounts.models import User
from workspaces.models import ApiToken, Workspace


class IssueTokenTests(TestCase):
    def run_cmd(self, *args):
        out = StringIO()
        call_command("issue_token", *args, stdout=out)
        return out.getvalue().strip().splitlines()[-1]

    def test_needs_a_workspace(self):
        with self.assertRaisesMessage(CommandError, "none yet"):
            self.run_cmd()

    def test_picks_the_only_real_workspace_and_ignores_demo(self):
        ws = Workspace.create_for_owner(User.objects.create_user("a@example.com", "a-long-test-password-9"), "Acme")
        Workspace.create_for_owner(User.objects.create_user("demo@example.com", "a-long-test-password-9"), "Demo")
        Workspace.objects.filter(name="Demo").update(slug="demo")
        raw = self.run_cmd()
        token = ApiToken.find_active(raw)
        self.assertEqual(token.workspace, ws)
        self.assertNotIn(raw, ApiToken.objects.values_list("token_hash", flat=True))

    def test_two_workspaces_need_a_slug(self):
        for e in ("a@example.com", "b@example.com"):
            Workspace.create_for_owner(User.objects.create_user(e, "a-long-test-password-9"), e[0])
        with self.assertRaisesMessage(CommandError, "Pass --workspace"):
            self.run_cmd()
        slug = Workspace.objects.first().slug
        self.assertTrue(ApiToken.find_active(self.run_cmd("--workspace", slug, "--name", "n8n server")))
