from django.contrib import admin

from .models import Activity, EventLog, Task


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ("type", "subject", "contact", "deal", "via", "occurred_at")
    list_filter = ("type", "via", "workspace")
    search_fields = ("subject", "body", "contact__name", "contact__email")
    autocomplete_fields = ("contact", "deal")


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "contact", "due_at", "done_at", "assigned_to")
    list_filter = ("workspace",)
    search_fields = ("title", "contact__name")
    autocomplete_fields = ("contact", "deal")


@admin.register(EventLog)
class EventLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "workflow", "status", "http_status", "request_id", "message")
    list_filter = ("status", "workflow", "workspace")
    search_fields = ("request_id", "message", "n8n_execution_id")
