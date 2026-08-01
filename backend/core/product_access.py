"""Central server-side product entitlement resolution.

Product access is configuration-backed until a reviewed persistent entitlement
model is introduced.  Organization identifiers come only from the authenticated
membership; request parameters and browser state are never consulted.
"""

from dataclasses import dataclass

from django.conf import settings


class ProductMode:
    COST_CONTROL = "COST_CONTROL"
    LEGACY_OPPORTUNITIES = "LEGACY_OPPORTUNITIES"
    BOTH = "BOTH"

    VALUES = frozenset({COST_CONTROL, LEGACY_OPPORTUNITIES, BOTH})


@dataclass(frozen=True)
class ProductAccess:
    mode: str | None
    can_access_cost_control: bool
    can_access_legacy_opportunities: bool
    default_path: str | None

    def as_dict(self):
        return {
            "mode": self.mode,
            "can_access_cost_control": self.can_access_cost_control,
            "can_access_legacy_opportunities": (
                self.can_access_legacy_opportunities
            ),
            "default_path": self.default_path,
        }


NO_PRODUCT_ACCESS = ProductAccess(
    mode=None,
    can_access_cost_control=False,
    can_access_legacy_opportunities=False,
    default_path=None,
)


_SHARED_API_PREFIXES = (
    "/api/auth/",
    "/api/organizations/",
    "/api/memberships/",
    "/api/invitations/",
)


def _normalized_mode(value):
    if not isinstance(value, str):
        return None
    candidate = value.strip().upper()
    return candidate if candidate in ProductMode.VALUES else None


def _organization_override(organization):
    overrides = getattr(settings, "BUILDSIGHT_PRODUCT_MODE_OVERRIDES", {})
    if not isinstance(overrides, dict):
        return None, False

    organization_id = str(organization.pk).lower()
    slug = str(organization.slug).strip().lower()
    normalized_overrides = {
        str(key).strip().lower(): value
        for key, value in overrides.items()
    }
    for key in (
        f"uuid:{organization_id}",
        organization_id,
        f"slug:{slug}",
        slug,
    ):
        if key in normalized_overrides:
            return normalized_overrides[key], True
    return None, False


def product_access_for_organization(organization):
    """Return a fail-closed entitlement for a trusted Organization instance."""

    if organization is None:
        return NO_PRODUCT_ACCESS

    configured_mode, has_override = _organization_override(organization)
    if not has_override:
        configured_mode = getattr(
            settings,
            "BUILDSIGHT_DEFAULT_PRODUCT_MODE",
            None,
        )
    mode = _normalized_mode(configured_mode)
    if mode is None:
        return NO_PRODUCT_ACCESS
    if mode == ProductMode.COST_CONTROL:
        return ProductAccess(mode, True, False, "/cost-control")
    if mode == ProductMode.LEGACY_OPPORTUNITIES:
        return ProductAccess(mode, False, True, "/")
    return ProductAccess(mode, True, True, "/cost-control")


def product_access_for_membership(membership):
    if membership is None:
        return NO_PRODUCT_ACCESS
    return product_access_for_organization(membership.organization)


def required_product_for_api_path(path):
    """Classify API namespaces, failing closed to the legacy product."""

    normalized_path = path or ""
    if normalized_path == "/api/cost-control" or normalized_path.startswith(
        "/api/cost-control/"
    ):
        return ProductMode.COST_CONTROL
    for prefix in _SHARED_API_PREFIXES:
        if normalized_path == prefix.rstrip("/") or normalized_path.startswith(
            prefix
        ):
            return None
    if normalized_path == "/api" or normalized_path.startswith("/api/"):
        return ProductMode.LEGACY_OPPORTUNITIES
    return None


def membership_has_product_access(membership, product):
    access = product_access_for_membership(membership)
    if product == ProductMode.COST_CONTROL:
        return access.can_access_cost_control
    if product == ProductMode.LEGACY_OPPORTUNITIES:
        return access.can_access_legacy_opportunities
    return False
