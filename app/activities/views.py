from datetime import datetime, time, timedelta

from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from workspaces.decorators import workspace_required

from .models import Activity, EventLog, Task


def day_bounds():
    today = timezone.localdate()
    start = timezone.make_aware(datetime.combine(today, time.min))
    return start, start + timedelta(days=1)


@workspace_required
def task_list(request):
    tasks = Task.objects.for_workspace(request.workspace).select_related("contact", "deal")
    start, end = day_bounds()
    open_tasks = tasks.open()
    groups = [
        ("Overdue", "overdue", open_tasks.filter(due_at__lt=timezone.now())),
        ("Today", "today", open_tasks.filter(due_at__gte=timezone.now(), due_at__lt=end)),
        ("Upcoming", "upcoming", open_tasks.filter(due_at__gte=end)),
        ("No due date", "nodate", open_tasks.filter(due_at__isnull=True)),
        ("Done in the last 7 days", "done",
         tasks.filter(done_at__gte=timezone.now() - timedelta(days=7)).order_by("-done_at")),
    ]
    return render(request, "activities/tasks.html", {
        "groups": [{"title": t, "key": k, "tasks": list(qs)} for t, k, qs in groups],
        "open_count": open_tasks.count(),
        "nav": "tasks",
    })


@workspace_required
@require_POST
def toggle_task(request, task_id):
    task = get_object_or_404(Task.objects.for_workspace(request.workspace).select_related("contact", "deal"), pk=task_id)
    task.done_at = None if task.done_at else timezone.now()
    task.save(update_fields=["done_at", "updated_at"])
    if request.headers.get("HX-Request"):
        return render(request, "partials/task_row.html", {"task": task, "show_contact": request.POST.get("show_contact") == "1"})
    back = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}):
        back = "tasks"
    return redirect(back)


@workspace_required
def activity_feed(request):
    tab = "automation" if request.GET.get("tab") == "automation" else "timeline"
    if tab == "automation":
        items = EventLog.objects.for_workspace(request.workspace)[:150]
    else:
        items = Activity.objects.for_workspace(request.workspace).select_related("contact", "deal", "created_by")[:150]
    return render(request, "activities/feed.html", {"tab": tab, "items": items, "nav": "activity"})
