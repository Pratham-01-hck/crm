from django.contrib import admin

from .models import Deal


@admin.register(Deal)
class DealAdmin(admin.ModelAdmin):
    list_display = ("title", "contact", "stage", "value", "currency", "source", "stage_changed_at")
    list_filter = ("stage", "source", "workspace")
    search_fields = ("title", "contact__name", "contact__email", "external_ref")
    autocomplete_fields = ("contact",)
