from rest_framework.permissions import BasePermission, SAFE_METHODS

from .models import Membership


def request_membership(request):
    if not request.user or not request.user.is_authenticated:
        return None
    try:
        return request.user.membership
    except Membership.DoesNotExist:
        return None


class HasWorkspace(BasePermission):
    message = "Create or join an organization workspace first."

    def has_permission(self, request, view):
        return request_membership(request) is not None


class VerifiedUser(BasePermission):
    message = "Verify your email address before using a workspace."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.email_verified_at
        )


class OwnerOnly(BasePermission):
    message = "Only the organization owner can perform this action."

    def has_permission(self, request, view):
        membership = request_membership(request)
        return bool(membership and membership.role == Membership.Role.OWNER)


class OpportunityAccess(BasePermission):
    message = "Viewer accounts have read-only access."

    def has_permission(self, request, view):
        membership = request_membership(request)
        if not membership:
            return False
        if request.method in SAFE_METHODS:
            return True
        return membership.role in {
            Membership.Role.OWNER,
            Membership.Role.TEAM_MEMBER,
        }
