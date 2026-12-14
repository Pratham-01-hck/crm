from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from contacts.models import Contact
from deals.models import Deal
from workspaces.models import WorkspaceScopedModel


class Tier(models.TextChoices):
    HOT = "hot", "Hot"
    WARM = "warm", "Warm"
    COLD = "cold", "Cold"
    UNSCORED = "unscored", "Unscored"


class AiQualification(WorkspaceScopedModel):
    """Every AI score is kept; the newest one is what the app shows."""

    contact = models.ForeignKey(Contact, on_delete=models.CASCADE, related_name="qualifications")
    deal = models.ForeignKey(Deal, null=True, blank=True, on_delete=models.SET_NULL, related_name="qualifications")
    score = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    tier = models.CharField(max_length=10, choices=Tier.choices, default=Tier.UNSCORED)
    recommended_action = models.CharField(max_length=50, blank=True)
    summary = models.TextField(blank=True)
    details = models.JSONField(default=dict, blank=True)
    model = models.CharField(max_length=100, blank=True)
    request_id = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "AI qualification"
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "request_id"], condition=~Q(request_id=""), name="unique_qualification_request"
            ),
            models.CheckConstraint(
                condition=Q(score__isnull=True) | Q(score__lte=100), name="qualification_score_0_100"
            ),
        ]

    def __str__(self):
        score = "–" if self.score is None else self.score
        return f"{self.contact} · {self.get_tier_display()} {score}"
