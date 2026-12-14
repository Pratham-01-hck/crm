"""Every API error uses WF1's shape: {status, code, request_id, message, errors?}."""

import uuid

from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_handler


def request_id_of(request):
    if request is None:
        return str(uuid.uuid4())
    cached = getattr(request, "_crm_request_id", None)
    if cached:
        return cached
    rid = request.headers.get("X-Request-Id", "")
    if not rid:
        try:
            data = request.data
            rid = data.get("request_id", "") if hasattr(data, "get") else ""
        except Exception:  # unparsable body
            rid = ""
    rid = str(rid)[:64] or str(uuid.uuid4())
    request._crm_request_id = rid
    return rid


def body(request, code, message, errors=None, **extra):
    payload = {
        "status": "error" if code >= 400 else "ok",
        "code": code,
        "request_id": request_id_of(request),
        "message": message,
        **extra,
    }
    if errors:
        payload["errors"] = errors
    return payload


def respond(request, code, message, errors=None, **extra):
    response = Response(body(request, code, message, errors, **extra), status=code)
    response["X-Request-Id"] = request_id_of(request)
    return response


def exception_handler(exc, context):
    request = context.get("request")
    response = drf_handler(exc, context)
    if response is None:
        return None  # real crash: Django's 500 handling
    if isinstance(exc, exceptions.ValidationError):
        message, errors = "Validation failed.", response.data
    else:
        detail = response.data.get("detail", "") if isinstance(response.data, dict) else response.data
        message, errors = str(detail), None
    response.data = body(request, response.status_code, message, errors)
    response["X-Request-Id"] = request_id_of(request)
    return response
