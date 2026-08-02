from django.db import DatabaseError, connection
from django.http import HttpResponse, JsonResponse


def healthz(request):
    """Cheap unauthenticated liveness probe for the web process."""

    return JsonResponse({"status": "ok"})


def readyz(request):
    """Sanitized readiness probe that verifies the staging database."""

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ready"})


def robots_txt(request):
    return HttpResponse(
        "User-agent: *\nDisallow: /\n",
        content_type="text/plain; charset=utf-8",
    )
