from datetime import datetime, time

from django.contrib.auth.decorators import login_required
from django.db import connection
from django.db.models import F, OuterRef, Subquery, Sum
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone

from activities.models import Task
from deals.models import Deal, Stage
from scoring.models import AiQualification, Tier

from .templatetags.crm import format_money

# key drives the colour in app.css (.stage-<key>)
STAGE_HINTS = {
    Stage.NEW: "Fresh leads from your forms",
    Stage.CONTACTED: "You reached out",
    Stage.REPLIED: "They wrote back",
    Stage.CALL: "A call is on the calendar",
    Stage.PROPOSAL: "Waiting on a yes",
    Stage.WON: "New clients",
    Stage.LOST: "Not this time",
}


@login_required
def home(request):
    ws = request.workspace
    if ws is None:
        return render(request, "no_workspace.html", status=403)

    latest = AiQualification.objects.filter(contact=OuterRef("contact")).order_by("-created_at")
    deals = (
        Deal.objects.for_workspace(ws)
        .select_related("contact", "contact__company")
        .annotate(score=Subquery(latest.values("score")[:1]), tier=Subquery(latest.values("tier")[:1]))
        .order_by(F("score").desc(nulls_last=True), "-stage_changed_at")  # best leads at the top of each column
    )

    by_stage = {s.value: [] for s in Stage}
    for deal in deals:
        by_stage[deal.stage].append(deal)

    stages = [
        {"key": s.value, "name": s.label, "hint": STAGE_HINTS[s], "deals": by_stage[s.value]}
        for s in Stage
    ]

    open_deals = [d for d in deals if not d.is_closed]
    pipeline_value = Deal.objects.for_workspace(ws).open().aggregate(v=Sum("value"))["v"] or 0
    end_of_today = timezone.make_aware(datetime.combine(timezone.localdate(), time.max))
    due_today = Task.objects.for_workspace(ws).due_by(end_of_today).count()
    overdue = Task.objects.for_workspace(ws).due_by(timezone.now()).count()

    stats = [
        {"label": "Open deals", "value": len(open_deals), "note": "across all stages"},
        {"label": "Pipeline value", "value": format_money(ws.price_currency, pipeline_value), "note": "open deals"},
        {
            "label": "Hot leads",
            "value": sum(1 for d in open_deals if d.tier == Tier.HOT),
            "note": "scored 80+ by AI",
        },
        {
            "label": "Tasks due today",
            "value": due_today,
            "note": f"{overdue} overdue" if overdue else "nothing overdue",
        },
    ]
    return render(request, "home.html", {"stages": stages, "stats": stats, "nav": "pipeline"})


def healthz(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})
