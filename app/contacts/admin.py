from django.contrib import admin

from activities.models import Activity, Task
from deals.models import Deal
from scoring.models import AiQualification
from workspaces.admin_mixins import InheritWorkspaceAdmin, WorkspaceInline

from .models import Company, Contact


class DealInline(WorkspaceInline):
    model = Deal
    fields = ("title", "stage", "value", "currency", "external_ref")


class QualificationInline(WorkspaceInline):
    model = AiQualification
    fields = ("score", "tier", "recommended_action", "summary", "created_at")
    readonly_fields = ("created_at",)


class ActivityInline(WorkspaceInline):
    model = Activity
    fields = ("type", "subject", "occurred_at", "via")


class TaskInline(WorkspaceInline):
    model = Task
    fields = ("title", "due_at", "done_at")


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "domain", "workspace", "created_at")
    list_filter = ("workspace",)
    search_fields = ("name", "domain")


@admin.register(Contact)
class ContactAdmin(InheritWorkspaceAdmin):
    list_display = ("__str__", "email", "company", "source", "workspace", "created_at")
    list_filter = ("source", "workspace")
    search_fields = ("name", "email", "phone", "company__name")
    autocomplete_fields = ("company",)
    inlines = [DealInline, QualificationInline, ActivityInline, TaskInline]
