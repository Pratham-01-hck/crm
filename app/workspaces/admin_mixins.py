from django.contrib import admin


class WorkspaceInline(admin.TabularInline):
    """Inline rows inherit the parent's workspace instead of asking for it."""

    extra = 0
    exclude = ("workspace",)
    show_change_link = True


class InheritWorkspaceAdmin(admin.ModelAdmin):
    def save_formset(self, request, form, formset, change):
        for obj in formset.save(commit=False):
            obj.workspace_id = form.instance.workspace_id
            obj.save()
        for obj in formset.deleted_objects:
            obj.delete()
        formset.save_m2m()
