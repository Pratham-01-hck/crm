from django.conf import settings
from django.contrib.auth import authenticate, login
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from workspaces.models import Workspace

from .forms import SignupForm


def signup(request):
    if not settings.CRM_ALLOW_SIGNUP:
        raise Http404("Sign-up is closed.")
    if request.user.is_authenticated:
        return redirect("home")

    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
            workspace = Workspace.create_for_owner(user, form.cleaned_data["workspace_name"])
        login(request, user)
        request.session["workspace_id"] = str(workspace.id)
        return redirect("home")
    return render(request, "registration/signup.html", {"form": form})


@require_POST
def demo_login(request):
    """Log in to the public demo account. Only works when CRM_DEMO_* are set."""
    if not (settings.CRM_DEMO_EMAIL and settings.CRM_DEMO_PASSWORD):
        raise Http404("No demo on this server.")
    user = authenticate(request, username=settings.CRM_DEMO_EMAIL, password=settings.CRM_DEMO_PASSWORD)
    if user is None:
        raise Http404("The demo account is not set up yet.")
    login(request, user)
    return redirect("home")
