from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import render


def workspace_required(view):
    """Logged in and inside a workspace; every query in the view must then
    go through `for_workspace(request.workspace)`."""

    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.workspace is None:
            return render(request, "no_workspace.html", status=403)
        return view(request, *args, **kwargs)

    return wrapper
