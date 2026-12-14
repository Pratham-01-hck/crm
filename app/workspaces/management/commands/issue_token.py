"""Create an API token for n8n and print it once.

    python manage.py issue_token                 # the only workspace (demo ignored)
    python manage.py issue_token --workspace acme --name "n8n server"
"""

from django.core.management.base import BaseCommand, CommandError

from workspaces.models import ApiToken, Workspace


class Command(BaseCommand):
    help = "Create an API token for a workspace. The token is shown once; only its hash is stored."

    def add_arguments(self, parser):
        parser.add_argument("--workspace", help="Workspace slug (optional when there is only one besides the demo)")
        parser.add_argument("--name", default="n8n", help="Label for the token, e.g. 'n8n server'")

    def handle(self, workspace=None, name="n8n", **options):
        if workspace:
            ws = Workspace.objects.filter(slug=workspace).first()
            if ws is None:
                raise CommandError(f"No workspace with slug '{workspace}'.")
        else:
            candidates = list(Workspace.objects.exclude(slug="demo")[:2])
            if len(candidates) != 1:
                slugs = ", ".join(Workspace.objects.values_list("slug", flat=True)) or "none yet"
                raise CommandError(f"Pass --workspace (workspaces: {slugs}).")
            ws = candidates[0]
        _, raw = ApiToken.issue(ws, name)
        self.stdout.write(f"Token for workspace '{ws.slug}' (copy it now, it is not shown again):")
        self.stdout.write(raw)
