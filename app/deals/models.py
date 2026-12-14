from django.db import models
from django.db.models import Q
from django.utils import timezone

from contacts.models import Contact, Source
from workspaces.models import WorkspaceScopedModel


class Stage(models.TextChoices):
    NEW = "new", "New"
    CONTACTED = "contacted", "Contacted"
    REPLIED = "replied", "Replied"
    CALL = "call", "Call booked"
    PROPOSAL = "proposal", "Proposal sent"
    WON = "won", "Won"
    LOST = "lost", "Lost"


CLOSED_STAGES = {Stage.WON, Stage.LOST}


class DealQuerySet(models.QuerySet):
    def for_workspace(self, workspace):
        return self.filter(workspace=workspace)

    def open(self):
        return self.exclude(stage__in=CLOSED_STAGES)


class Deal(WorkspaceScopedModel):
    contact = models.ForeignKey(Contact, on_delete=models.CASCADE, related_name="deals")
    title = models.CharField(max_length=200)
    stage = models.CharField(max_length=20, choices=Stage.choices, default=Stage.NEW)
    value = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default="USD")
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    external_ref = models.CharField(max_length=50, blank=True, help_text="Old lead id, e.g. LD-227-0")
    expected_close = models.DateField(null=True, blank=True)
    stage_changed_at = models.DateTimeField(default=timezone.now)
    lost_reason = models.CharField(max_length=300, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    objects = DealQuerySet.as_manager()

    class Meta:
        ordering = ["-stage_changed_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "external_ref"], condition=~Q(external_ref=""), name="unique_deal_external_ref"
            ),
        ]
        indexes = [models.Index(fields=["workspace", "stage"])]

    def __str__(self):
        return self.title

    @property
    def is_closed(self):
        return self.stage in CLOSED_STAGES

    def move_to(self, stage, by=None, lost_reason=""):
        """Change stage, keep the dates right and log it on the timeline."""
        from activities.models import Activity

        stage = Stage(stage)
        if stage == self.stage:
            return
        old = self.get_stage_display()
        now = timezone.now()
        self.stage = stage
        self.stage_changed_at = now
        self.closed_at = now if stage in CLOSED_STAGES else None
        if stage == Stage.LOST:
            self.lost_reason = lost_reason
        self.save()
        Activity.objects.create(
            workspace=self.workspace,
            contact=self.contact,
            deal=self,
            type=Activity.Type.STAGE_CHANGE,
            subject=f"{old} → {self.get_stage_display()}",
            created_by=by,
            via=Activity.Via.APP if by else Activity.Via.SYSTEM,
        )
