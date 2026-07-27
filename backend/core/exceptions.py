from django.http import JsonResponse
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler


class ApprovalConflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "approval_conflict"

    def __init__(self, code, detail):
        super().__init__({"code": code, "detail": detail}, code=code)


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
