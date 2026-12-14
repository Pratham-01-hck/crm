from django.contrib import admin

from .models import ExportJob


@admin.register(ExportJob)
class ExportJobAdmin(admin.ModelAdmin):
    list_display = ("created_at", "workspace", "requested_by", "status", "finished_at")
    list_filter = ("status",)
