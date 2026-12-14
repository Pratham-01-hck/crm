from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from contacts.models import Contact
from deals.models import Deal
from workspaces.models import WorkspaceScopedModel


class Activity(WorkspaceScopedModel):
    """One entry on a contact's timeline."""

    class Type(models.TextChoices):
        NOTE = "note", "Note"
        LEAD_MESSAGE = "lead_message", "Lead message"
        EMAIL_IN = "email_in", "Email received"
        EMAIL_OUT = "email_out", "Email sent"
        CALL = "call", "Call"
        MEETING = "meeting", "Meeting"
        STAGE_CHANGE = "stage_change", "Stage change"

    class Via(models.TextChoices):
        APP = "app", "CRM app"
        N8N = "n8n", "n8n"
        IMPORT = "import", "Import"
        SYSTEM = "system", "System"

    contact = models.ForeignKey(Contact, on_delete=models.CASCADE, related_name="activities")
    deal = models.ForeignKey(Deal, null=True, blank=True, on_delete=models.SET_NULL, related_name="activities")
    type = models.CharField(max_length=20, choices=Type.choices)
    subject = models.CharField(max_length=300, blank=True)
    body = models.TextField(blank=True)
    gmail_message_id = models.CharField(max_length=200, blank=True)
    occurred_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    via = models.CharField(max_length=10, choices=Via.choices, default=Via.APP)

    class Meta:
        ordering = ["-occurred_at"]
        verbose_name_plural = "activities"
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "gmail_message_id"],
                condition=~Q(gmail_message_id=""),
                name="unique_activity_gmail_message",
            ),
        ]
        indexes = [models.Index(fields=["workspace", "-occurred_at"])]

    def __str__(self):
        return f"{self.get_type_display()}: {self.subject or self.body[:40]}"


class TaskQuerySet(models.QuerySet):
    def for_workspace(self, workspace):
        return self.filter(workspace=workspace)

    def open(self):
        return self.filter(done_at__isnull=True)

    def due_by(self, moment):
        return self.open().filter(due_at__lte=moment)


class Task(WorkspaceScopedModel):
    contact = models.ForeignKey(Contact, on_delete=models.CASCADE, related_name="tasks")
    deal = models.ForeignKey(Deal, null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks")
    title = models.CharField(max_length=300)
    due_at = models.DateTimeField(null=True, blank=True)
    done_at = models.DateTimeField(null=True, blank=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    objects = TaskQuerySet.as_manager()

    class Meta:
        ordering = ["done_at", "due_at"]
        indexes = [models.Index(fields=["workspace", "done_at", "due_at"])]

    def __str__(self):
        return self.title

    @property
    def is_done(self):
        return self.done_at is not None


class EventLog(WorkspaceScopedModel):
    """What n8n did, and any errors. Replaces the n8n `lead_log` table."""

    request_id = models.CharField(max_length=64, blank=True, db_index=True)
    workflow = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=30)
    http_status = models.PositiveSmallIntegerField(null=True, blank=True)
    message = models.TextField(blank=True)
    n8n_execution_id = models.CharField(max_length=50, blank=True)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "event log entry"
        verbose_name_plural = "event log"

    def __str__(self):
        return f"{self.workflow} {self.status} {self.request_id}"
