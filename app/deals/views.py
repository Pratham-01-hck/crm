from datetime import datetime, time

from django.contrib import messages
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from activities.models import Activity, Task
from scoring.models import AiQualification
from scoring.presenters import present
from workspaces.decorators import workspace_required

from .forms import DealForm, NewDealForm, NoteForm, TaskForm
from .models import Deal, Stage
from .services import intake_lead


def get_deal(request, deal_id):
    return get_object_or_404(
        Deal.objects.for_workspace(request.workspace).select_related("contact", "contact__company"), pk=deal_id
    )


def qualification_for(deal):
    """The score made for this deal, else the contact's latest one."""
    return (
        AiQualification.objects.filter(deal=deal).order_by("-created_at").first()
        or deal.contact.latest_qualification
    )


@workspace_required
def deal_detail(request, deal_id):
    deal = get_deal(request, deal_id)
    activities = (
        Activity.objects.filter(contact=deal.contact)
        .filter(Q(deal=deal) | Q(deal__isnull=True))
        .select_related("created_by")[:100]
    )
    tasks = Task.objects.filter(deal=deal).order_by("done_at", "due_at")
    return render(request, "deals/detail.html", {
        "deal": deal,
        "contact": deal.contact,
        "score": present(qualification_for(deal)),
        "activities": activities,
        "tasks": tasks,
        "stages": Stage.choices,
        "deal_form": DealForm(instance=deal),
        "note_form": NoteForm(),
        "task_form": TaskForm(),
        "other_deals": deal.contact.deals.exclude(pk=deal.pk),
        "nav": "pipeline",
    })


@workspace_required
@require_POST
def move_stage(request, deal_id):
    deal = get_deal(request, deal_id)
    stage = request.POST.get("stage", "")
    if stage not in Stage.values:
        if request.headers.get("Accept") == "application/json":
            return JsonResponse({"ok": False, "error": "Unknown stage"}, status=400)
        messages.error(request, "Unknown stage.")
        return redirect("deal-detail", deal.pk)
    deal.move_to(stage, by=request.user, lost_reason=request.POST.get("lost_reason", "").strip()[:300])
    if request.headers.get("Accept") == "application/json":
        return JsonResponse({"ok": True, "stage": deal.stage, "label": deal.get_stage_display()})
    return redirect("deal-detail", deal.pk)


@workspace_required
@require_POST
def edit_deal(request, deal_id):
    deal = get_deal(request, deal_id)
    form = DealForm(request.POST, instance=deal)
    if form.is_valid():
        form.save()
        messages.success(request, "Deal saved.")
    else:
        messages.error(request, "Could not save: " + "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect("deal-detail", deal.pk)


@workspace_required
@require_POST
def add_note(request, deal_id):
    deal = get_deal(request, deal_id)
    form = NoteForm(request.POST)
    if form.is_valid():
        kind = form.cleaned_data["kind"] or Activity.Type.NOTE
        Activity.objects.create(
            workspace=request.workspace, contact=deal.contact, deal=deal, type=kind,
            body=form.cleaned_data["body"].strip(), created_by=request.user,
        )
    return redirect("deal-detail", deal.pk)


def end_of_day(day):
    return timezone.make_aware(datetime.combine(day, time(17, 0)))


@workspace_required
@require_POST
def add_task(request, deal_id):
    deal = get_deal(request, deal_id)
    form = TaskForm(request.POST)
    if form.is_valid():
        due = form.cleaned_data["due"]
        Task.objects.create(
            workspace=request.workspace, contact=deal.contact, deal=deal, title=form.cleaned_data["title"].strip(),
            due_at=end_of_day(due) if due else None, assigned_to=request.user,
        )
    return redirect("deal-detail", deal.pk)


@workspace_required
def new_deal(request):
    form = NewDealForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        result = intake_lead(request.workspace, {
            "name": data["name"], "email": data["email"], "phone": data["phone"],
            "company": data["company"], "source": data["source"], "message": data["message"],
        }, via=Activity.Via.APP)
        deal = result.deal
        if data["value"] is not None and deal.value is None:
            deal.value = data["value"]
            deal.save(update_fields=["value", "updated_at"])
        if result.deal_created:
            messages.success(request, f"Deal added for {deal.contact}.")
        else:
            messages.info(request, f"{deal.contact} already had an open deal, so the details were added to it.")
        return redirect("deal-detail", deal.pk)
    return render(request, "deals/new.html", {"form": form, "nav": "pipeline"})
