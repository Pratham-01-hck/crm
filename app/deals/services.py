from dataclasses import dataclass

from django.db import IntegrityError, transaction

from activities.models import Activity
from contacts.models import Company, Contact, Source

from .models import Deal, Stage


@dataclass
class IntakeResult:
    contact: Contact
    deal: Deal
    contact_created: bool
    deal_created: bool
    replay: bool = False


def intake_lead(workspace, data, via=Activity.Via.N8N):
    """Save an incoming lead the way WF1 did: one contact per email; fill only
    missing details on a repeat; reuse the contact's open deal or open a new
    one in New; keep the lead's message on the timeline.

    Calling twice with the same lead_id returns the first result (replay)."""
    for attempt in range(2):
        try:
            with transaction.atomic():
                return _intake(workspace, data, via)
        except IntegrityError:
            if attempt:  # two requests raced to create the same contact twice
                raise


def _intake(workspace, data, via):
    lead_id = data.get("lead_id") or ""
    if lead_id:
        existing = Deal.objects.filter(workspace=workspace, external_ref=lead_id).select_related("contact").first()
        if existing:
            return IntakeResult(existing.contact, existing, False, False, replay=True)

    email = data["email"].strip().lower()
    source = data.get("source") or Source.API
    company_name = (data.get("company") or "").strip()

    contact = Contact.objects.select_for_update().filter(workspace=workspace, email=email).first()
    contact_created = contact is None
    if contact_created:
        contact = Contact(workspace=workspace, email=email, source=source)

    for field in ("name", "phone"):
        value = (data.get(field) or "").strip()
        if value and (contact_created or not getattr(contact, field)):
            setattr(contact, field, value)
    if company_name and contact.company_id is None:
        contact.company, _ = Company.objects.get_or_create(
            workspace=workspace, name=company_name, defaults={"domain": ""}
        )
    contact.save()

    deal = None if contact_created else Deal.objects.filter(contact=contact).open().order_by("-created_at").first()
    deal_created = deal is None
    if deal_created:
        deal = Deal.objects.create(
            workspace=workspace,
            contact=contact,
            title=company_name or contact.name or email,
            stage=Stage.NEW,
            source=source,
            currency=workspace.price_currency,
            external_ref=lead_id,
        )

    message = (data.get("message") or "").strip()
    if message:
        Activity.objects.create(
            workspace=workspace,
            contact=contact,
            deal=deal,
            type=Activity.Type.LEAD_MESSAGE,
            subject=f"New lead from {Source(source).label}",
            body=message,
            via=via,
        )
    return IntakeResult(contact, deal, contact_created, deal_created)
