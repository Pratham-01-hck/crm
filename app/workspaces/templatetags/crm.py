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
