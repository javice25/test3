from rest_framework.routers import DefaultRouter

from .views import (
    CostCodeViewSet,
    EntityViewSet,
    PhaseViewSet,
    ProjectCostCodeViewSet,
    ProjectViewSet,
)


app_name = "cost_control"

router = DefaultRouter()
router.register("entities", EntityViewSet, basename="entity")
router.register("projects", ProjectViewSet, basename="project")
router.register("phases", PhaseViewSet, basename="phase")
router.register("cost-codes", CostCodeViewSet, basename="cost-code")
router.register(
    "project-cost-codes",
    ProjectCostCodeViewSet,
    basename="project-cost-code",
)

urlpatterns = router.urls
