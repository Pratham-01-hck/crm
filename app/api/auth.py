from datetime import timedelta

from django.utils import timezone
from rest_framework import authentication, exceptions, permissions

from workspaces.models import ApiToken


class TokenClient:
    """Stands in for a user on API calls: the caller is n8n, acting for one workspace."""

    is_authenticated = True
    is_anonymous = False

    def __init__(self, token):
        self.token = token
        self.workspace = token.workspace

    def __str__(self):
        return f"api:{self.token.name}"


class ApiTokenAuthentication(authentication.BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).decode("latin-1")
        if not header:
            return None
        parts = header.split()
        if len(parts) != 2 or parts[0] != self.keyword:
            raise exceptions.AuthenticationFailed("Use the header: Authorization: Bearer <token>.")
        token = ApiToken.find_active(parts[1])
        if token is None:
            raise exceptions.AuthenticationFailed("Unknown or revoked API token.")
        now = timezone.now()
        if token.last_used_at is None or now - token.last_used_at > timedelta(minutes=1):
            ApiToken.objects.filter(pk=token.pk).update(last_used_at=now)
        return TokenClient(token), token

    def authenticate_header(self, request):
        return self.keyword


class HasWorkspaceToken(permissions.BasePermission):
    def has_permission(self, request, view):
        if isinstance(request.auth, ApiToken):
            request.workspace = request.auth.workspace
            return True
        return False
