from datetime import datetime, time

from django.conf import settings
from django.utils import timezone
from django.utils.functional import SimpleLazyObject


def tasks_due(workspace):
    """Open tasks due by the end of today (overdue included), for the sidebar badge."""
    from activities.models import Task

    end_of_today = timezone.make_aware(datetime.combine(timezone.localdate(), time.max))
    return Task.objects.for_workspace(workspace).due_by(end_of_today).count()


def workspace(request):
    ws = getattr(request, "workspace", None)
    return {
        "workspace": ws,
        "allow_signup": settings.CRM_ALLOW_SIGNUP,
        "brand_name": settings.CRM_BRAND_NAME,
        "demo_email": settings.CRM_DEMO_EMAIL if settings.CRM_DEMO_PASSWORD else "",
        # lazy: only counted on pages that show the sidebar
        "tasks_due_count": SimpleLazyObject(lambda: tasks_due(ws) if ws else 0),
    }
