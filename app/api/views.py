from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound

from activities.models import Activity, EventLog, Task
from contacts.models import Company, Contact
from deals.models import Deal
from deals.services import intake_lead
from scoring.models import AiQualification

from . import serializers as s
from .errors import respond


def valid(serializer_class, request, **kwargs):
    serializer = serializer_class(data=request.data, **kwargs)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def contact_or_404(request, contact_id):
    return get_object_or_404(Contact.objects.for_workspace(request.workspace), pk=contact_id)


def deal_for(request, contact, deal_id):
    if deal_id:
        try:
            return get_object_or_404(Deal.objects.for_workspace(request.workspace), pk=deal_id, contact=contact)
        except (ValueError, DjangoValidationError):
            raise NotFound("No such deal.")
    return Deal.objects.filter(contact=contact).open().order_by("-created_at").first()


def iso(dt):
    return dt.isoformat() if dt else None


@api_view(["POST"])
def leads(request):
    """WF1: save an incoming lead."""
    data = valid(s.LeadInSerializer, request)
    result = intake_lead(request.workspace, data)
    code = 201 if result.deal_created else 200
    if result.replay:
        message = "Lead already received."
    elif result.deal_created:
        message = "Lead created." if result.contact_created else "Existing contact, new deal opened."
    else:
        message = "Existing contact updated; open deal kept."
    return respond(
        request,
        code,
        message,
        contact_id=str(result.contact.id),
        deal_id=str(result.deal.id),
        lead_id=result.deal.external_ref or str(result.deal.id),
        created=result.deal_created,
        contact_created=result.contact_created,
    )


@api_view(["GET"])
def qualification_context(request, contact_id):
    """WF2: everything the AI needs to score a contact."""
    contact = contact_or_404(request, contact_id)
    deal = deal_for(request, contact, request.query_params.get("deal_id"))
    lead_message = (
        Activity.objects.filter(contact=contact, type=Activity.Type.LEAD_MESSAGE).order_by("-occurred_at").first()
    )
    company = contact.company
    ws = request.workspace
    latest = contact.latest_qualification
    return respond(
        request,
        200,
        "OK",
        contact={
            "id": str(contact.id),
            "name": contact.name,
            "email": contact.email,
            "phone": contact.phone,
            "source": contact.source,
            "created_at": iso(contact.created_at),
        },
        company=None
        if company is None
        else {
            "id": str(company.id),
            "name": company.name,
            "domain": company.domain,
            "website_title": company.website_title,
            "website_summary": company.website_summary,
        },
        deal=None
        if deal is None
        else {
            "id": str(deal.id),
            "title": deal.title,
            "stage": deal.stage,
            "value": str(deal.value) if deal.value is not None else None,
            "currency": deal.currency,
            "lead_id": deal.external_ref,
        },
        lead_message=lead_message.body if lead_message else "",
        latest_qualification=None
        if latest is None
        else {"tier": latest.tier, "score": latest.score, "created_at": iso(latest.created_at)},
        workspace={
            "name": ws.name,
            "price_currency": ws.price_currency,
            "price_min": str(ws.price_min) if ws.price_min is not None else None,
            "price_max": str(ws.price_max) if ws.price_max is not None else None,
            "ideal_customer_profile": ws.ideal_customer_profile,
        },
    )


@api_view(["PATCH"])
def contact_company(request, contact_id):
    """WF2: save what the website check found. Creates the company if the
    contact has none (named after the domain unless a name is given)."""
    contact = contact_or_404(request, contact_id)
    data = valid(s.CompanyInSerializer, request)
    company = contact.company
    created = company is None
    if created:
        domain = (data.get("domain") or "").strip().lower()
        name = (data.get("name") or domain).strip()
        if not name:
            return respond(request, 400, "Validation failed.", {"name": ["Give a name or a domain."]})
        company = (
            Company.objects.for_workspace(request.workspace).filter(domain=domain).first() if domain else None
        ) or Company(workspace=request.workspace, name=name)
    domain = (data.get("domain") or "").strip().lower()
    if domain:
        owner = Company.objects.for_workspace(request.workspace).filter(domain=domain).exclude(pk=company.pk).first()
        if owner and created:
            company = owner  # that domain's company already exists: link to it
        elif owner:
            data.pop("domain")  # another company owns the domain; keep this one's
    for field, value in data.items():
        if field == "name" and not value:
            continue
        setattr(company, field, value)
    company.save()
    if contact.company_id != company.id:
        contact.company = company
        contact.save(update_fields=["company", "updated_at"])
    return respond(request, 201 if created else 200, "Company saved.", company_id=str(company.id))


@api_view(["POST"])
def qualifications(request, contact_id):
    """WF2: save an AI score. The same request_id is saved only once."""
    contact = contact_or_404(request, contact_id)
    data = valid(s.QualificationInSerializer, request)
    if data["request_id"]:
        existing = AiQualification.objects.filter(
            workspace=request.workspace, request_id=data["request_id"]
        ).first()
        if existing:
            return respond(request, 200, "Already saved.", qualification_id=str(existing.id))
    deal = deal_for(request, contact, data.pop("deal_id"))
    q = AiQualification.objects.create(workspace=request.workspace, contact=contact, deal=deal, **data)
    return respond(request, 201, "Qualification saved.", qualification_id=str(q.id), tier=q.tier, score=q.score)


@api_view(["POST"])
def tasks(request):
    """WF3: add a follow-up task. An identical open task is not added twice."""
    data = valid(s.TaskInSerializer, request)
    contact = contact_or_404(request, data["contact_id"])
    deal = deal_for(request, contact, data["deal_id"])
    existing = Task.objects.open().filter(contact=contact, title=data["title"]).first()
    if existing:
        return respond(request, 200, "Task already exists.", task_id=str(existing.id))
    task = Task.objects.create(
        workspace=request.workspace, contact=contact, deal=deal, title=data["title"], due_at=data["due_at"]
    )
    return respond(request, 201, "Task created.", task_id=str(task.id))


@api_view(["POST"])
def events(request):
    """Any workflow: write to the event log."""
    data = valid(s.EventInSerializer, request)
    event = EventLog.objects.create(workspace=request.workspace, **data)
    return respond(request, 201, "Logged.", event_id=str(event.id))
