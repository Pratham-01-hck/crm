from django.conf import settings
from django.contrib.auth import login
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render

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
