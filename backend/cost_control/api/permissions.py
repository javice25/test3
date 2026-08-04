from rest_framework.permissions import BasePermission, SAFE_METHODS

from core.models import Membership
from core.permissions import enforce_product_access, request_membership
from core.product_access import ProductMode


class CostControlCapability:
    """Central capability names for cost-control API authorization."""

    VIEW = "view"
    EDIT_FOUNDATION = "edit_foundation"
    DEACTIVATE_FOUNDATION = "deactivate_foundation"
    MANAGE_BUDGET_DRAFT = "manage_budget_draft"
    MANAGE_BUDGET_LIFECYCLE = "manage_budget_lifecycle"
    UPDATE_BUDGET_FORECAST = "update_budget_forecast"
    MANAGE_VENDORS = "manage_vendors"
    MANAGE_VENDOR_STATUS = "manage_vendor_status"
    MANAGE_COMMITMENT_DRAFT = "manage_commitment_draft"
    MANAGE_COMMITMENT_LIFECYCLE = "manage_commitment_lifecycle"


_ROLE_CAPABILITIES = {
    Membership.Role.OWNER: {
        CostControlCapability.VIEW,
        CostControlCapability.EDIT_FOUNDATION,
        CostControlCapability.DEACTIVATE_FOUNDATION,
        CostControlCapability.MANAGE_BUDGET_DRAFT,
        CostControlCapability.MANAGE_BUDGET_LIFECYCLE,
        CostControlCapability.UPDATE_BUDGET_FORECAST,
        CostControlCapability.MANAGE_VENDORS,
        CostControlCapability.MANAGE_VENDOR_STATUS,
        CostControlCapability.MANAGE_COMMITMENT_DRAFT,
        CostControlCapability.MANAGE_COMMITMENT_LIFECYCLE,
    },
    Membership.Role.TEAM_MEMBER: {
        CostControlCapability.VIEW,
        CostControlCapability.EDIT_FOUNDATION,
        CostControlCapability.MANAGE_BUDGET_DRAFT,
        CostControlCapability.UPDATE_BUDGET_FORECAST,
        CostControlCapability.MANAGE_VENDORS,
        CostControlCapability.MANAGE_COMMITMENT_DRAFT,
    },
    Membership.Role.VIEWER: {
        CostControlCapability.VIEW,
    },
}


def membership_has_cost_control_capability(membership, capability):
    """Fail closed for missing memberships, roles, and capabilities."""

    if membership is None:
        return False
    return capability in _ROLE_CAPABILITIES.get(membership.role, set())


class CostControlAccess(BasePermission):
    """Apply centralized role capabilities without trusting the client."""

    message = "Your workspace role cannot perform this action."

    def has_permission(self, request, view):
        membership = request_membership(request)
        if membership is not None:
            enforce_product_access(
                request,
                membership,
                product=ProductMode.COST_CONTROL,
            )
        action = getattr(view, "action", None)
        capability_map = getattr(view, "cost_control_capabilities", {})
        capability = capability_map.get(action)
        if capability is None:
            if request.method in SAFE_METHODS:
                capability = CostControlCapability.VIEW
            elif action == "deactivate":
                capability = CostControlCapability.DEACTIVATE_FOUNDATION
            else:
                capability = CostControlCapability.EDIT_FOUNDATION
        return membership_has_cost_control_capability(
            membership,
            capability,
        )

    def has_object_permission(self, request, view, obj):
        membership = request_membership(request)
        if not self.has_permission(request, view) or membership is None:
            return False
        organization_id = getattr(obj, "organization_id", None)
        return organization_id == membership.organization_id
