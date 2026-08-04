from django.urls import path
from rest_framework.routers import DefaultRouter

from .budget_views import BudgetLineViewSet, ProjectBudgetViewSet
from .views import (
    CostCodeViewSet,
    EntityViewSet,
    PhaseViewSet,
    ProjectCostCodeViewSet,
    ProjectViewSet,
)
from .vendor_commitment_views import (
    CommitmentLineViewSet,
    ProjectCommitmentViewSet,
    VendorContactViewSet,
    VendorViewSet,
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
router.register("budgets", ProjectBudgetViewSet, basename="budget")
router.register(
    "budget-lines",
    BudgetLineViewSet,
    basename="budget-line",
)

vendor_list = VendorViewSet.as_view({"get": "list", "post": "create"})
vendor_detail = VendorViewSet.as_view(
    {"get": "retrieve", "patch": "partial_update"}
)
vendor_deactivate = VendorViewSet.as_view({"post": "deactivate"})
vendor_reactivate = VendorViewSet.as_view({"post": "reactivate"})
vendor_contact_list = VendorContactViewSet.as_view(
    {"get": "list", "post": "create"}
)
vendor_contact_detail = VendorContactViewSet.as_view(
    {"patch": "partial_update"}
)
vendor_contact_deactivate = VendorContactViewSet.as_view(
    {"post": "deactivate"}
)
vendor_contact_make_primary = VendorContactViewSet.as_view(
    {"post": "make_primary"}
)
project_commitment_list = ProjectCommitmentViewSet.as_view(
    {"get": "list", "post": "create"}
)
commitment_detail = ProjectCommitmentViewSet.as_view(
    {"get": "retrieve", "patch": "partial_update"}
)
commitment_execute = ProjectCommitmentViewSet.as_view({"post": "execute"})
commitment_void = ProjectCommitmentViewSet.as_view({"post": "void"})
commitment_summary = ProjectCommitmentViewSet.as_view({"get": "summary"})
commitment_history = ProjectCommitmentViewSet.as_view({"get": "history"})
commitment_line_list = CommitmentLineViewSet.as_view(
    {"get": "list", "post": "create"}
)
commitment_line_detail = CommitmentLineViewSet.as_view(
    {"patch": "partial_update"}
)
commitment_line_deactivate = CommitmentLineViewSet.as_view(
    {"post": "deactivate"}
)

urlpatterns = [
    path("vendors/", vendor_list, name="vendor-list"),
    path("vendors/<uuid:pk>/", vendor_detail, name="vendor-detail"),
    path(
        "vendors/<uuid:pk>/deactivate/",
        vendor_deactivate,
        name="vendor-deactivate",
    ),
    path(
        "vendors/<uuid:pk>/reactivate/",
        vendor_reactivate,
        name="vendor-reactivate",
    ),
    path(
        "vendors/<uuid:vendor_id>/contacts/",
        vendor_contact_list,
        name="vendor-contact-list",
    ),
    path(
        "vendor-contacts/<uuid:pk>/",
        vendor_contact_detail,
        name="vendor-contact-detail",
    ),
    path(
        "vendor-contacts/<uuid:pk>/deactivate/",
        vendor_contact_deactivate,
        name="vendor-contact-deactivate",
    ),
    path(
        "vendor-contacts/<uuid:pk>/make-primary/",
        vendor_contact_make_primary,
        name="vendor-contact-make-primary",
    ),
    path(
        "projects/<uuid:project_id>/commitments/",
        project_commitment_list,
        name="project-commitment-list",
    ),
    path(
        "commitments/<uuid:pk>/",
        commitment_detail,
        name="commitment-detail",
    ),
    path(
        "commitments/<uuid:pk>/execute/",
        commitment_execute,
        name="commitment-execute",
    ),
    path(
        "commitments/<uuid:pk>/void/",
        commitment_void,
        name="commitment-void",
    ),
    path(
        "commitments/<uuid:pk>/summary/",
        commitment_summary,
        name="commitment-summary",
    ),
    path(
        "commitments/<uuid:pk>/history/",
        commitment_history,
        name="commitment-history",
    ),
    path(
        "commitments/<uuid:commitment_id>/lines/",
        commitment_line_list,
        name="commitment-line-list",
    ),
    path(
        "commitment-lines/<uuid:pk>/",
        commitment_line_detail,
        name="commitment-line-detail",
    ),
    path(
        "commitment-lines/<uuid:pk>/deactivate/",
        commitment_line_deactivate,
        name="commitment-line-deactivate",
    ),
    *router.urls,
]
