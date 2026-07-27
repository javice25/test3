from django.http import JsonResponse
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None and isinstance(response.data, dict):
        response.data.setdefault("status", response.status_code)
    return response


def csrf_failure(request, reason=""):
    return JsonResponse(
        {
            "detail": "CSRF validation failed. Refresh the page and try again.",
            "status": 403,
        },
        status=403,
    )
