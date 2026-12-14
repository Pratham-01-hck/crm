from .models import Membership


class CurrentWorkspaceMiddleware:
    """Sets request.workspace from the logged-in user's memberships.
    The chosen workspace is remembered in the session."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.workspace = None
        request.membership = None
        if request.user.is_authenticated:
            memberships = Membership.objects.filter(user=request.user).select_related("workspace")
            chosen = request.session.get("workspace_id")
            membership = memberships.filter(workspace_id=chosen).first() if chosen else None
            membership = membership or memberships.order_by("created_at").first()
            if membership:
                request.workspace = membership.workspace
                request.membership = membership
                request.session["workspace_id"] = str(membership.workspace_id)
        return self.get_response(request)
