from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import TemplateView

from .views import healthz, readyz, robots_txt

urlpatterns = [
    path("healthz/", healthz, name="healthz"),
    path("readyz/", readyz, name="readyz"),
    path("robots.txt", robots_txt, name="robots-txt"),
    path(
        "api/cost-control/",
        include("cost_control.api.urls", namespace="cost_control"),
    ),
    path("api/", include("core.urls")),
]

if settings.DJANGO_ADMIN_ENABLED:
    urlpatterns.insert(3, path("admin/", admin.site.urls))

if settings.SERVE_FRONTEND:
    urlpatterns.append(
        re_path(
            (
                r"^(?!api(?:/|$)|admin(?:/|$)|static(?:/|$)|"
                r"healthz/?$|readyz/?$|robots\.txt/?$).*$"
            ),
            TemplateView.as_view(template_name="index.html"),
            name="frontend-spa",
        )
    )
