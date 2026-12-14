from django.conf import settings
from django.db import models
from django.db.models import Q

from workspaces.models import WorkspaceScopedModel


class Source(models.TextChoices):
    WEBSITE = "website", "Website"
    LINKEDIN = "linkedin", "LinkedIn"
    FACEBOOK_ADS = "facebook_ads", "Facebook ads"
    MANUAL = "manual", "Manual"
    API = "api", "API"


class Company(WorkspaceScopedModel):
    name = models.CharField(max_length=200)
    domain = models.CharField(max_length=253, blank=True, help_text="e.g. example.com, lowercase")
    website_title = models.CharField(max_length=300, blank=True)
    website_summary = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = "companies"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "domain"], condition=~Q(domain=""), name="unique_company_domain"
            ),
        ]

    def save(self, *args, **kwargs):
        self.domain = self.domain.strip().lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Contact(WorkspaceScopedModel):
    """A person. One per email address per workspace."""

    company = models.ForeignKey(Company, null=True, blank=True, on_delete=models.SET_NULL, related_name="contacts")
    name = models.CharField(max_length=200, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=50, blank=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "email"], condition=~Q(email=""), name="unique_contact_email"
            ),
        ]
        indexes = [models.Index(fields=["workspace", "-created_at"])]

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name or self.email or "Unnamed contact"

    @property
    def latest_qualification(self):
        return self.qualifications.order_by("-created_at").first()
