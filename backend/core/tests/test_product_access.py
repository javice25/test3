from types import SimpleNamespace

from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APITestCase

from core.permissions import enforce_product_access
from core.product_access import ProductMode, required_product_for_api_path

from .helpers import verified_user, workspace_for


class ProductAccessTests(APITestCase):
    def setUp(self):
        self.owner = verified_user("product-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Product Access Workspace",
        )
        self.client.force_authenticate(self.owner)

    def _session_access(self):
        response = self.client.get(reverse("session"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.data["product_access"]

    @override_settings(
        BUILDSIGHT_DEFAULT_PRODUCT_MODE=ProductMode.COST_CONTROL,
        BUILDSIGHT_PRODUCT_MODE_OVERRIDES={},
    )
    def test_new_workspace_defaults_to_cost_control_and_denies_legacy(self):
        self.assertEqual(
            self._session_access(),
            {
                "mode": ProductMode.COST_CONTROL,
                "can_access_cost_control": True,
                "can_access_legacy_opportunities": False,
                "default_path": "/cost-control",
            },
        )
        self.assertEqual(
            self.client.get(reverse("cost_control:entity-list")).status_code,
            status.HTTP_200_OK,
        )
        denied = self.client.get(reverse("opportunity-list"))
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(denied.data["code"], "product_access_denied")

    def test_slug_override_selects_legacy_and_denies_cost_control(self):
        with override_settings(
            BUILDSIGHT_DEFAULT_PRODUCT_MODE=ProductMode.COST_CONTROL,
            BUILDSIGHT_PRODUCT_MODE_OVERRIDES={
                f"slug:{self.organization.slug}": (
                    ProductMode.LEGACY_OPPORTUNITIES
                )
            },
        ):
            access = self._session_access()
            self.assertEqual(access["mode"], ProductMode.LEGACY_OPPORTUNITIES)
            self.assertEqual(access["default_path"], "/")
            self.assertEqual(
                self.client.get(reverse("opportunity-list")).status_code,
                status.HTTP_200_OK,
            )
            denied = self.client.get(reverse("cost_control:entity-list"))
            self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)
            self.assertEqual(denied.data["code"], "product_access_denied")

    def test_uuid_override_supports_both_products(self):
        with override_settings(
            BUILDSIGHT_DEFAULT_PRODUCT_MODE=ProductMode.COST_CONTROL,
            BUILDSIGHT_PRODUCT_MODE_OVERRIDES={
                f"uuid:{self.organization.pk}": ProductMode.BOTH
            },
        ):
            access = self._session_access()
            self.assertEqual(access["mode"], ProductMode.BOTH)
            self.assertTrue(access["can_access_cost_control"])
            self.assertTrue(access["can_access_legacy_opportunities"])
            self.assertEqual(
                self.client.get(reverse("opportunity-list")).status_code,
                status.HTTP_200_OK,
            )
            self.assertEqual(
                self.client.get(reverse("cost_control:entity-list")).status_code,
                status.HTTP_200_OK,
            )

    def test_unknown_or_missing_mode_fails_closed(self):
        for default_mode, overrides in (
            (None, {}),
            (
                ProductMode.COST_CONTROL,
                {self.organization.slug: "UNRECOGNIZED_PRODUCT"},
            ),
        ):
            with self.subTest(default_mode=default_mode, overrides=overrides):
                with override_settings(
                    BUILDSIGHT_DEFAULT_PRODUCT_MODE=default_mode,
                    BUILDSIGHT_PRODUCT_MODE_OVERRIDES=overrides,
                ):
                    self.assertEqual(
                        self._session_access(),
                        {
                            "mode": None,
                            "can_access_cost_control": False,
                            "can_access_legacy_opportunities": False,
                            "default_path": None,
                        },
                    )
                    self.assertEqual(
                        self.client.get(
                            reverse("cost_control:entity-list")
                        ).status_code,
                        status.HTTP_403_FORBIDDEN,
                    )
                    self.assertEqual(
                        self.client.get(reverse("opportunity-list")).status_code,
                        status.HTTP_403_FORBIDDEN,
                    )

    @override_settings(
        BUILDSIGHT_DEFAULT_PRODUCT_MODE=ProductMode.COST_CONTROL,
        BUILDSIGHT_PRODUCT_MODE_OVERRIDES={},
    )
    def test_every_legacy_domain_api_is_denied_but_shared_apis_remain_open(self):
        legacy_routes = (
            "dashboard",
            "opportunity-list",
            "acquisition-list",
            "financial-scenario-list",
            "ai-analysis-list",
            "document-list",
            "export-list",
            "task-list",
            "comment-list",
            "notification-list",
            "job-list",
            "worker-health",
            "audit-event-list",
        )
        for route_name in legacy_routes:
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(
                    response.status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(response.data["code"], "product_access_denied")

        for route_name in (
            "session",
            "organization",
            "membership-list",
            "invitation-list",
        ):
            with self.subTest(route_name=route_name):
                self.assertEqual(
                    self.client.get(reverse(route_name)).status_code,
                    status.HTTP_200_OK,
                )

    def test_authenticated_user_without_membership_has_no_product_access(self):
        user = verified_user("no-workspace@example.com")
        self.client.force_authenticate(user)
        self.assertEqual(
            self._session_access(),
            {
                "mode": None,
                "can_access_cost_control": False,
                "can_access_legacy_opportunities": False,
                "default_path": None,
            },
        )

    @override_settings(
        BUILDSIGHT_DEFAULT_PRODUCT_MODE=ProductMode.COST_CONTROL,
        BUILDSIGHT_PRODUCT_MODE_OVERRIDES={},
    )
    def test_script_prefix_uses_path_info_and_unknown_api_routes_fail_closed(self):
        prefixed_legacy_request = SimpleNamespace(
            path="/buildsight/api/documents/",
            path_info="/api/documents/",
        )
        with self.assertRaises(PermissionDenied):
            enforce_product_access(
                prefixed_legacy_request,
                self.owner.membership,
            )

        unknown_api_request = SimpleNamespace(
            path="/buildsight/api/future-legacy-domain/",
            path_info="/api/future-legacy-domain/",
        )
        self.assertEqual(
            required_product_for_api_path(unknown_api_request.path_info),
            ProductMode.LEGACY_OPPORTUNITIES,
        )
        with self.assertRaises(PermissionDenied):
            enforce_product_access(
                unknown_api_request,
                self.owner.membership,
            )

    def test_only_explicit_shared_api_prefixes_bypass_product_classification(self):
        for path in (
            "/api/auth/session/",
            "/api/organizations/",
            "/api/memberships/",
            "/api/invitations/accept/",
        ):
            with self.subTest(path=path):
                self.assertIsNone(required_product_for_api_path(path))

        self.assertEqual(
            required_product_for_api_path("/api/cost-control/entities/"),
            ProductMode.COST_CONTROL,
        )
        self.assertEqual(
            required_product_for_api_path("/api/authentication-future/"),
            ProductMode.LEGACY_OPPORTUNITIES,
        )
