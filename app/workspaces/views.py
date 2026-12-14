from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render

# key drives the colour in app.css (.stage-<key>)
PIPELINE_STAGES = [
    {"key": "new", "name": "New", "hint": "Fresh leads from your forms"},
    {"key": "contacted", "name": "Contacted", "hint": "You reached out"},
    {"key": "replied", "name": "Replied", "hint": "They wrote back"},
    {"key": "call", "name": "Call booked", "hint": "A call is on the calendar"},
    {"key": "proposal", "name": "Proposal sent", "hint": "Waiting on a yes"},
    {"key": "won", "name": "Won", "hint": "New clients"},
    {"key": "lost", "name": "Lost", "hint": "Not this time"},
]


@login_required
def home(request):
    if request.workspace is None:
        return render(request, "no_workspace.html", status=403)
    currency = request.workspace.price_currency
    stats = [
        {"label": "Open deals", "value": "0", "note": "across all stages"},
        {"label": "Pipeline value", "value": f"{currency} 0", "note": "open deals"},
        {"label": "Hot leads", "value": "0", "note": "scored 80+ by AI"},
        {"label": "Tasks due today", "value": "0", "note": "nothing overdue"},
    ]
    return render(
        request,
        "home.html",
        {"stages": PIPELINE_STAGES, "stats": stats, "nav": "pipeline"},
    )


def healthz(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})
