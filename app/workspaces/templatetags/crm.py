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
