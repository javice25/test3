from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "api/cost-control/",
        include("cost_control.api.urls", namespace="cost_control"),
    ),
    path("api/", include("core.urls")),
]
