from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission, SAFE_METHODS

from .models import Membership
from .product_access import (
    ProductMode,
    membership_has_product_access,
    required_product_for_api_path,
)


def request_membership(request):
    if not request.user or not request.user.is_authenticated:
        return None
    try:
        return request.user.membership
    except Membership.DoesNotExist:
        return None


def enforce_product_access(request, membership, *, product=None):
    """Enforce the server-resolved product for protected API namespaces."""

    required_product = product or required_product_for_api_path(
        request.path_info
    )
    if required_product is None:
        return True
    if not membership_has_product_access(membership, required_product):
        raise PermissionDenied(
            {
                "code": "product_access_denied",
                "detail": "This product is not available for your organization.",
            },
            code="product_access_denied",
        )
    return True


class HasWorkspace(BasePermission):
    message = "Create or join an organization workspace first."

    def has_permission(self, request, view):
        membership = request_membership(request)
        if membership is None:
            return False
        return enforce_product_access(request, membership)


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
        if not membership or membership.role != Membership.Role.OWNER:
            return False
        return enforce_product_access(request, membership)


class OpportunityAccess(BasePermission):
    message = "Viewer accounts have read-only access."

    def has_permission(self, request, view):
        membership = request_membership(request)
        if not membership:
            return False
        enforce_product_access(
            request,
            membership,
            product=ProductMode.LEGACY_OPPORTUNITIES,
        )
        if request.method in SAFE_METHODS:
            return True
        return membership.role in {
            Membership.Role.OWNER,
            Membership.Role.TEAM_MEMBER,
        }
