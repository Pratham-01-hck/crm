"""Move rows from the old n8n `leads` data table into contacts, deals,
activities and AI qualifications.

Export the n8n table as JSON (a list of row objects), then:
    python manage.py import_leads leads.json --workspace <slug>

Safe to run twice: a lead whose lead_id already exists as a deal is skipped.
"""

import json
from datetime import datetime

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from activities.models import Activity
from contacts.models import Company, Contact, Source
from deals.models import Deal, Stage
from scoring.models import AiQualification, Tier
from workspaces.models import Workspace


def parse_time(value):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def clean(value):
    return (value or "").strip() if isinstance(value, str) or value is None else str(value)


class Command(BaseCommand):
    help = "Import leads exported from the n8n `leads` data table (JSON list)."

    def add_arguments(self, parser):
        parser.add_argument("path", help="JSON file with a list of lead rows")
        parser.add_argument("--workspace", help="Workspace slug (optional when there is only one)")
        parser.add_argument("--dry-run", action="store_true", help="Show what would happen, change nothing")

    def handle(self, path, workspace=None, dry_run=False, **options):
        ws = self.get_workspace(workspace)
        try:
            with open(path, encoding="utf-8") as f:
                rows = json.load(f)
        except (OSError, ValueError) as exc:
            raise CommandError(f"Cannot read {path}: {exc}")
        if not isinstance(rows, list):
            raise CommandError("Expected a JSON list of lead rows.")

        created = skipped = 0
        for row in rows:
            ref = clean(row.get("lead_id"))
            email = clean(row.get("email")).lower()
            if not ref or not email:
                self.stdout.write(self.style.WARNING(f"Skipping row without lead_id or email: {row.get('id')}"))
                skipped += 1
                continue
            if Deal.objects.filter(workspace=ws, external_ref=ref).exists():
                self.stdout.write(f"{ref}: already imported, skipped")
                skipped += 1
                continue
            if dry_run:
                self.stdout.write(f"{ref}: would import {email}")
                created += 1
                continue
            with transaction.atomic():
                self.import_row(ws, row, ref, email)
            self.stdout.write(self.style.SUCCESS(f"{ref}: imported {email}"))
            created += 1

        verb = "Would import" if dry_run else "Imported"
        self.stdout.write(self.style.SUCCESS(f"{verb} {created} lead(s), skipped {skipped}, into '{ws.name}'."))

    def get_workspace(self, slug):
        if slug:
            ws = Workspace.objects.filter(slug=slug).first()
            if not ws:
                raise CommandError(f"No workspace with slug '{slug}'.")
            return ws
        workspaces = list(Workspace.objects.all()[:2])
        if len(workspaces) != 1:
            raise CommandError("Pass --workspace <slug> (there is not exactly one workspace).")
        return workspaces[0]

    def import_row(self, ws, row, ref, email):
        created_at = parse_time(row.get("created_at"))
        source = clean(row.get("source"))
        source = source if source in Source.values else Source.API

        company = None
        company_name = clean(row.get("company"))
        if company_name:
            company, _ = Company.objects.get_or_create(workspace=ws, name=company_name, defaults={"domain": ""})

        contact = Contact.objects.filter(workspace=ws, email=email).first()
        if contact is None:
            contact = Contact.objects.create(
                workspace=ws,
                email=email,
                name=clean(row.get("name")),
                phone=clean(row.get("phone")),
                company=company,
                source=source,
            )
            if created_at:
                Contact.objects.filter(pk=contact.pk).update(created_at=created_at)
        else:  # fill only what is missing, like WF1's merge
            for field, value in (("name", clean(row.get("name"))), ("phone", clean(row.get("phone")))):
                if value and not getattr(contact, field):
                    setattr(contact, field, value)
            if company and not contact.company:
                contact.company = company
            contact.save()

        deal = Deal.objects.create(
            workspace=ws,
            contact=contact,
            title=company_name or contact.name or email,
            stage=Stage.NEW,
            source=source,
            currency=ws.price_currency,
            external_ref=ref,
            stage_changed_at=created_at or Deal._meta.get_field("stage_changed_at").default(),
        )
        if created_at:
            Deal.objects.filter(pk=deal.pk).update(created_at=created_at)

        message = clean(row.get("message"))
        if message:
            Activity.objects.create(
                workspace=ws,
                contact=contact,
                deal=deal,
                type=Activity.Type.LEAD_MESSAGE,
                subject=f"New lead from {Source(source).label}",
                body=message,
                occurred_at=created_at or deal.created_at,
                via=Activity.Via.IMPORT,
            )

        tier = clean(row.get("lead_tier")).lower()
        if tier or row.get("lead_score") is not None:
            raw_details = row.get("qualification_details") or "{}"
            try:
                details = json.loads(raw_details) if isinstance(raw_details, str) else dict(raw_details)
            except ValueError:
                details = {"raw": raw_details}
            score = row.get("lead_score")
            qualification = AiQualification.objects.create(
                workspace=ws,
                contact=contact,
                deal=deal,
                score=round(float(score)) if score is not None else None,
                tier=tier if tier in Tier.values else Tier.UNSCORED,
                recommended_action=clean(row.get("recommended_action")),
                summary=clean(row.get("qualification_summary")),
                details=details,
                model=details.get("model", "") if isinstance(details, dict) else "",
            )
            qualified_at = parse_time(row.get("qualified_at"))
            if qualified_at:
                AiQualification.objects.filter(pk=qualification.pk).update(created_at=qualified_at)
