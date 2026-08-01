from rest_framework.permissions import BasePermission, SAFE_METHODS

from core.models import Membership
from core.permissions import request_membership


class CostControlAccess(BasePermission):
    """Apply the Phase 1A role matrix without trusting client-side controls."""

    message = "Your workspace role cannot perform this action."

    def has_permission(self, request, view):
        membership = request_membership(request)
        if not membership:
            return False
        if request.method in SAFE_METHODS:
            return True
        if getattr(view, "action", None) == "deactivate":
            return membership.role == Membership.Role.OWNER
        return membership.role in {
            Membership.Role.OWNER,
            Membership.Role.TEAM_MEMBER,
        }

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)
