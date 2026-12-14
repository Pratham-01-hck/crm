import hashlib
import secrets
import uuid

from django.conf import settings
from django.db import models
from django.utils.text import slugify


class Workspace(models.Model):
    """One customer account. Every CRM row belongs to exactly one workspace."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=110, unique=True)
    plan = models.CharField(max_length=20, default="free")
    # Used by the AI scoring prompt. Empty = budget is treated as unknown, not low.
    price_currency = models.CharField(max_length=3, default="USD")
    price_min = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    price_max = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    ideal_customer_profile = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    @classmethod
    def unique_slug(cls, name):
        base = slugify(name)[:100] or "workspace"
        slug, n = base, 2
        while cls.objects.filter(slug=slug).exists():
            slug, n = f"{base}-{n}", n + 1
        return slug

    @classmethod
    def create_for_owner(cls, user, name):
        workspace = cls.objects.create(name=name, slug=cls.unique_slug(name))
        Membership.objects.create(workspace=workspace, user=user, role=Membership.Role.OWNER)
        return workspace


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        MEMBER = "member", "Member"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["workspace", "user"], name="unique_membership"),
        ]

    def __str__(self):
        return f"{self.user} in {self.workspace} ({self.role})"


class WorkspaceQuerySet(models.QuerySet):
    def for_workspace(self, workspace):
        return self.filter(workspace=workspace)


class WorkspaceScopedModel(models.Model):
    """Base for every CRM table (contacts, deals, ...). Always query through
    `Model.objects.for_workspace(request.workspace)` so one workspace never
    sees another's rows."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = WorkspaceQuerySet.as_manager()

    class Meta:
        abstract = True

    def check_same_workspace(self):
        """Refuse links to rows of another workspace (e.g. a deal in workspace A
        pointing at a contact in workspace B)."""
        for field in self._meta.concrete_fields:
            if not field.is_relation or field.name == "workspace":
                continue
            if not issubclass(field.related_model, WorkspaceScopedModel):
                continue
            related = getattr(self, field.name, None)
            if related is not None and related.workspace_id != self.workspace_id:
                raise ValueError(
                    f"{self._meta.label}.{field.name} points to another workspace."
                )

    def save(self, *args, **kwargs):
        self.check_same_workspace()
        super().save(*args, **kwargs)


class ApiToken(WorkspaceScopedModel):
    """Key n8n uses to call the CRM API. Only a hash is stored; the raw token
    is shown once when created."""

    PREFIX = "crm_"

    name = models.CharField(max_length=100)
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    token_hint = models.CharField(max_length=12, editable=False, help_text="First characters, to recognise the token.")
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.name} ({self.token_hint}…)"

    @staticmethod
    def hash(raw):
        return hashlib.sha256(raw.encode()).hexdigest()

    @classmethod
    def issue(cls, workspace, name):
        raw = cls.PREFIX + secrets.token_urlsafe(32)
        token = cls.objects.create(
            workspace=workspace, name=name, token_hash=cls.hash(raw), token_hint=raw[:10]
        )
        return token, raw

    @classmethod
    def find_active(cls, raw):
        return cls.objects.select_related("workspace").filter(
            token_hash=cls.hash(raw), revoked_at__isnull=True
        ).first()
