from django.contrib import admin

from .models import AiQualification


@admin.register(AiQualification)
class AiQualificationAdmin(admin.ModelAdmin):
    list_display = ("contact", "score", "tier", "recommended_action", "model", "created_at")
    list_filter = ("tier", "workspace")
    search_fields = ("contact__name", "contact__email", "summary", "request_id")
    autocomplete_fields = ("contact", "deal")
