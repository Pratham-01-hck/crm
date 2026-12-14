from django.conf import settings


def workspace(request):
    return {
        "workspace": getattr(request, "workspace", None),
        "allow_signup": settings.CRM_ALLOW_SIGNUP,
        "brand_name": settings.CRM_BRAND_NAME,
    }
