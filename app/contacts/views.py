from django.core.paginator import Paginator
from django.db.models import OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404, render

from activities.models import Activity, Task
from deals.models import Deal
from scoring.models import AiQualification
from scoring.presenters import present
from workspaces.decorators import workspace_required

from .models import Contact


def search_contacts(workspace, q):
    latest = AiQualification.objects.filter(contact=OuterRef("pk")).order_by("-created_at")
    open_deal = Deal.objects.filter(contact=OuterRef("pk")).open().order_by("-created_at")
    contacts = (
        Contact.objects.for_workspace(workspace)
        .select_related("company")
        .annotate(
            score=Subquery(latest.values("score")[:1]),
            tier=Subquery(latest.values("tier")[:1]),
            deal_id=Subquery(open_deal.values("id")[:1]),
            deal_stage=Subquery(open_deal.values("stage")[:1]),
        )
    )
    if q:
        contacts = contacts.filter(
            Q(name__icontains=q) | Q(email__icontains=q) | Q(phone__icontains=q) | Q(company__name__icontains=q)
        )
    return contacts


@workspace_required
def contact_list(request):
    q = request.GET.get("q", "").strip()
    page = Paginator(search_contacts(request.workspace, q), 50).get_page(request.GET.get("page"))
    context = {"page": page, "q": q, "nav": "contacts", "stage_names": dict(Deal._meta.get_field("stage").choices)}
    if request.headers.get("HX-Request"):  # live search: only the results
        return render(request, "contacts/_rows.html", context)
    return render(request, "contacts/list.html", context)


@workspace_required
def contact_detail(request, contact_id):
    contact = get_object_or_404(Contact.objects.for_workspace(request.workspace).select_related("company"), pk=contact_id)
    return render(request, "contacts/detail.html", {
        "contact": contact,
        "deals": contact.deals.all(),
        "score": present(contact.latest_qualification),
        "activities": Activity.objects.filter(contact=contact).select_related("deal", "created_by")[:100],
        "tasks": Task.objects.filter(contact=contact).order_by("done_at", "due_at"),
        "nav": "contacts",
    })
