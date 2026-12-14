from django import template
from django.utils import timezone

register = template.Library()


@register.filter
def short_age(moment):
    """'3d', '5h', '12m' or 'now': how long ago, for compact cards."""
    if not moment:
        return ""
    seconds = max(0, int((timezone.now() - moment).total_seconds()))
    if seconds < 60:
        return "now"
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60)):
        if seconds >= size:
            return f"{seconds // size}{unit}"
    return "now"


SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "INR": "₹", "AUD": "A$", "CAD": "C$"}


def format_money(currency, amount):
    """'$1,200' for known currencies, 'CHF 1,200' otherwise."""
    symbol = SYMBOLS.get(currency)
    number = f"{amount:,.0f}"
    return f"{symbol}{number}" if symbol else f"{currency} {number}"


@register.simple_tag
def money(currency, amount):
    return "" if amount is None else format_money(currency, amount)


@register.filter
def due_state(task):
    """'done', 'overdue', 'today', 'later' or 'none': drives the due-date colour."""
    if task.done_at:
        return "done"
    if not task.due_at:
        return "none"
    if task.due_at < timezone.now():
        return "overdue"
    if timezone.localtime(task.due_at).date() == timezone.localdate():
        return "today"
    return "later"


@register.filter
def due_label(task):
    if not task.due_at:
        return "No due date"
    local = timezone.localtime(task.due_at)
    today = timezone.localdate()
    days = (local.date() - today).days
    if days == 0:
        return f"Today {local:%H:%M}"
    if days == 1:
        return "Tomorrow"
    if days == -1:
        return "Yesterday"
    if -7 < days < 0:
        return f"{-days} days ago"
    if 0 < days < 7:
        return local.strftime("%A")
    return local.strftime("%d %b")


@register.filter
def stage_label(code):
    from deals.models import Stage

    try:
        return Stage(code).label
    except ValueError:
        return code or ""


@register.filter
def action_label(code):
    from scoring.presenters import action_label as label

    return label(code)


ACTIVITY_ICONS = {
    "lead_message": "inbox", "note": "note", "email_in": "mail", "email_out": "send",
    "call": "phone", "meeting": "calendar", "stage_change": "arrow",
}


@register.filter
def activity_icon(activity_type):
    return ACTIVITY_ICONS.get(activity_type, "note")


@register.filter
def initial(value):
    text = str(value or "").strip()
    return text[:1].upper() or "?"


@register.filter
def pretty(code):
    """'needs_review' -> 'needs review'."""
    return str(code or "").replace("_", " ")
