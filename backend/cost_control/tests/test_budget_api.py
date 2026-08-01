from decimal import Decimal

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import Membership
from core.tests.helpers import verified_user, workspace_for
from cost_control.models import BudgetLine, ProjectBudget
from cost_control.services.budget import activate_budget
from cost_control.services.calculations import build_budget_summary

from .helpers import (
    create_budget_line,
    create_cost_code,
    create_foundation_graph,
    create_project_budget,
    create_project_cost_code,
)


class LivingBudgetApiTests(APITestCase):
    def setUp(self):
        self.owner = verified_user("budget-api-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Budget API Workspace",
        )
        self.team = verified_user("budget-api-team@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.team,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.viewer = verified_user("budget-api-viewer@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.viewer,
            role=Membership.Role.VIEWER,
        )
        self.foreign_owner = verified_user("budget-api-foreign@example.com")
        self.foreign_organization = workspace_for(
            self.foreign_owner,
            "Foreign Budget API Workspace",
        )
        self.graph = create_foundation_graph(
            self.organization,
            stem="BUDGET-API",
        )
        self.foreign_graph = create_foundation_graph(
            self.foreign_organization,
            stem="FOREIGN-BUDGET-API",
        )
        self.budget = create_project_budget(
            self.organization,
            self.graph["project"],
            name="API Working Budget",
        )
        self.line = create_budget_line(
            self.organization,
            self.budget,
            self.graph["assignment"],
            original_amount="1000.00",
        )
        self.foreign_budget = create_project_budget(
            self.foreign_organization,
            self.foreign_graph["project"],
        )
        self.foreign_line = create_budget_line(
            self.foreign_organization,
            self.foreign_budget,
            self.foreign_graph["assignment"],
        )
        self.client.force_authenticate(self.owner)

    @staticmethod
    def _results(response):
        return (
            response.data["results"]
            if isinstance(response.data, dict) and "results" in response.data
            else response.data
        )

    @staticmethod
    def _ids(response):
        return {
            str(item["id"])
            for item in LivingBudgetApiTests._results(response)
        }

    @staticmethod
    def budget_list_url():
        return reverse("cost_control:budget-list")

    @staticmethod
    def budget_detail_url(budget):
        return reverse("cost_control:budget-detail", args=[budget.pk])

    @staticmethod
    def budget_action_url(budget, action):
        return reverse(
            f"cost_control:budget-{action}",
            args=[budget.pk],
        )

    @staticmethod
    def line_list_url():
        return reverse("cost_control:budget-line-list")

    @staticmethod
    def line_detail_url(line):
        return reverse("cost_control:budget-line-detail", args=[line.pk])

    @staticmethod
    def line_action_url(line, action):
        return reverse(
            f"cost_control:budget-line-{action}",
            args=[line.pk],
        )

    def budget_payload(self, *, version_number=2, **overrides):
        payload = {
            "project": str(self.graph["project"].pk),
            "name": f"API Budget Version {version_number}",
            "version_number": version_number,
            "currency": "USD",
            "notes": "Created by API test.",
        }
        payload.update(overrides)
        return payload

    def line_payload(self, *, budget=None, assignment=None, **overrides):
        payload = {
            "budget": str((budget or self.budget).pk),
            "project_cost_code": str(
                (assignment or self.graph["assignment"]).pk
            ),
            "original_amount": "250.25",
            "forecast_to_complete": None,
            "notes": "Created by API test.",
            "sort_order": 20,
        }
        payload.update(overrides)
        return payload

    def test_unauthenticated_user_is_denied_every_budget_endpoint(self):
        self.client.force_authenticate(user=None)
        requests = (
            ("get", self.budget_list_url(), {"project": self.graph["project"].pk}),
            ("get", self.budget_detail_url(self.budget), None),
            ("post", self.budget_list_url(), self.budget_payload()),
            ("post", self.budget_action_url(self.budget, "activate"), {}),
            (
                "post",
                self.budget_action_url(self.budget, "archive"),
                {"reason": "Not authorized."},
            ),
            ("get", self.budget_action_url(self.budget, "summary"), None),
            (
                "post",
                self.budget_action_url(self.budget, "lines-bulk-upsert"),
                {"lines": []},
            ),
            ("get", self.line_list_url(), {"budget": self.budget.pk}),
            ("get", self.line_detail_url(self.line), None),
            ("post", self.line_list_url(), self.line_payload()),
            ("post", self.line_action_url(self.line, "deactivate"), {}),
            (
                "post",
                self.line_action_url(self.line, "forecast"),
                {"forecast_to_complete": "1.00", "reason": "No access."},
            ),
        )
        for method, url, data in requests:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(url, data, format="json")
                self.assertIn(
                    response.status_code,
                    {status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN},
                )

    def test_lists_require_scoped_parent_and_never_cross_tenants(self):
        missing_project = self.client.get(self.budget_list_url())
        missing_budget = self.client.get(self.line_list_url())
        self.assertEqual(missing_project.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(missing_budget.status_code, status.HTTP_400_BAD_REQUEST)

        own_budgets = self.client.get(
            self.budget_list_url(),
            {"project": str(self.graph["project"].pk)},
        )
        own_lines = self.client.get(
            self.line_list_url(),
            {"budget": str(self.budget.pk)},
        )
        self.assertEqual(own_budgets.status_code, status.HTTP_200_OK)
        self.assertEqual(own_lines.status_code, status.HTTP_200_OK)
        self.assertEqual(self._ids(own_budgets), {str(self.budget.pk)})
        self.assertEqual(self._ids(own_lines), {str(self.line.pk)})

        foreign_project = self.client.get(
            self.budget_list_url(),
            {"project": str(self.foreign_graph["project"].pk)},
        )
        foreign_budget = self.client.get(
            self.line_list_url(),
            {"budget": str(self.foreign_budget.pk)},
        )
        self.assertEqual(foreign_project.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(foreign_budget.status_code, status.HTTP_404_NOT_FOUND)

    def test_owner_can_create_and_update_draft_budget_metadata(self):
        created = self.client.post(
            self.budget_list_url(),
            self.budget_payload(),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(created.data["status"], "draft")
        self.assertEqual(
            str(created.data["organization"]),
            str(self.organization.pk),
        )
        created_budget = ProjectBudget.objects.get(pk=created.data["id"])

        updated = self.client.patch(
            self.budget_detail_url(created_budget),
            {"name": "Renamed API Budget", "notes": "Metadata revision."},
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["name"], "Renamed API Budget")
        created_budget.refresh_from_db()
        self.assertEqual(created_budget.notes, "Metadata revision.")

    def test_budget_create_rejects_invalid_graph_version_currency_and_name(self):
        payloads = (
            self.budget_payload(project=str(self.foreign_graph["project"].pk)),
            self.budget_payload(version_number=0),
            self.budget_payload(version_number=-1),
            self.budget_payload(currency="EUR"),
            self.budget_payload(name=" "),
        )
        before = ProjectBudget.objects.count()
        for payload in payloads:
            with self.subTest(payload=payload):
                response = self.client.post(
                    self.budget_list_url(),
                    payload,
                    format="json",
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(ProjectBudget.objects.count(), before)

    def test_owner_can_create_update_and_soft_deactivate_draft_line(self):
        code = create_cost_code(self.organization, code="BUDGET-API-SECOND")
        assignment = create_project_cost_code(
            self.organization,
            self.graph["project"],
            self.graph["phase"],
            code,
            sort_order=20,
        )
        created = self.client.post(
            self.line_list_url(),
            self.line_payload(assignment=assignment),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        created_line = BudgetLine.objects.get(pk=created.data["id"])

        updated = self.client.patch(
            self.line_detail_url(created_line),
            {
                "original_amount": "300.75",
                "forecast_to_complete": "280.00",
                "notes": "Updated draft line.",
                "sort_order": 30,
            },
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["original_amount"], "300.75")

        deactivated = self.client.post(
            self.line_action_url(created_line, "deactivate"),
            {},
            format="json",
        )
        self.assertEqual(deactivated.status_code, status.HTTP_200_OK)
        created_line.refresh_from_db()
        self.assertFalse(created_line.is_active)
        self.assertTrue(BudgetLine.objects.filter(pk=created_line.pk).exists())

    def test_line_api_rejects_graph_errors_negative_and_nonfinite_money(self):
        invalid_payloads = (
            self.line_payload(assignment=self.foreign_graph["assignment"]),
            self.line_payload(budget=self.foreign_budget),
            self.line_payload(original_amount="-0.01"),
            self.line_payload(forecast_to_complete="-0.01"),
            self.line_payload(original_amount="NaN"),
            self.line_payload(original_amount="Infinity"),
            self.line_payload(forecast_to_complete="-Infinity"),
        )
        before = BudgetLine.objects.count()
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                response = self.client.post(
                    self.line_list_url(),
                    payload,
                    format="json",
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(BudgetLine.objects.count(), before)

    def test_new_lines_reject_inactive_catalog_codes(self):
        retired_code = create_cost_code(
            self.organization,
            code="BUDGET-API-RETIRED",
            is_active=False,
        )
        retired_assignment = create_project_cost_code(
            self.organization,
            self.graph["project"],
            self.graph["phase"],
            retired_code,
            sort_order=40,
        )
        before = BudgetLine.objects.count()

        single = self.client.post(
            self.line_list_url(),
            self.line_payload(assignment=retired_assignment),
            format="json",
        )
        bulk = self.client.post(
            self.budget_action_url(self.budget, "lines-bulk-upsert"),
            {
                "lines": [
                    {
                        "project_cost_code": str(retired_assignment.pk),
                        "original_amount": "100.00",
                    }
                ]
            },
            format="json",
        )

        self.assertEqual(single.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(bulk.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(BudgetLine.objects.count(), before)

    def test_owner_activation_archive_and_summary_follow_lifecycle(self):
        activated = self.client.post(
            self.budget_action_url(self.budget, "activate"),
            {},
            format="json",
        )
        self.assertEqual(activated.status_code, status.HTTP_200_OK)
        self.assertEqual(activated.data["status"], "active")
        self.assertIsNotNone(activated.data["activated_at"])

        summary = self.client.get(
            self.budget_action_url(self.budget, "summary")
        )
        self.assertEqual(summary.status_code, status.HTTP_200_OK)
        self.assertEqual(summary.data["currency"], "USD")
        self.assertEqual(summary.data["totals"]["original_budget"], "1000.00")
        self.assertEqual(len(summary.data["lines"]), 1)

        archived = self.client.post(
            self.budget_action_url(self.budget, "archive"),
            {"reason": "Historical approved budget."},
            format="json",
        )
        self.assertEqual(archived.status_code, status.HTTP_200_OK)
        self.assertEqual(archived.data["status"], "archived")
        self.assertIsNotNone(archived.data["archived_at"])

    def test_lifecycle_conflicts_are_clear_and_do_not_mutate_state(self):
        no_line = create_project_budget(
            self.organization,
            self.graph["project"],
            version_number=2,
        )
        activation = self.client.post(
            self.budget_action_url(no_line, "activate"),
            {},
            format="json",
        )
        self.assertEqual(activation.status_code, status.HTTP_409_CONFLICT)
        self.assertTrue(activation.data["code"])
        self.assertTrue(activation.data["detail"])

        archive = self.client.post(
            self.budget_action_url(no_line, "archive"),
            {"reason": "Draft cannot archive."},
            format="json",
        )
        self.assertEqual(archive.status_code, status.HTTP_409_CONFLICT)
        no_line.refresh_from_db()
        self.assertEqual(no_line.status, ProjectBudget.Status.DRAFT)

    def test_forecast_action_requires_active_budget_and_reason(self):
        draft = self.client.post(
            self.line_action_url(self.line, "forecast"),
            {
                "forecast_to_complete": "875.00",
                "reason": "Current estimate.",
            },
            format="json",
        )
        self.assertEqual(draft.status_code, status.HTTP_409_CONFLICT)

        activate_budget(
            organization=self.organization,
            actor=self.owner,
            budget=self.budget,
        )
        no_reason = self.client.post(
            self.line_action_url(self.line, "forecast"),
            {"forecast_to_complete": "875.00", "reason": " "},
            format="json",
        )
        self.assertEqual(no_reason.status_code, status.HTTP_400_BAD_REQUEST)

        updated = self.client.post(
            self.line_action_url(self.line, "forecast"),
            {
                "forecast_to_complete": "875.00",
                "reason": "Current subcontractor estimate.",
            },
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["forecast_to_complete"], "875.00")

    def test_archived_budget_is_read_only_through_customer_api(self):
        activate_budget(
            organization=self.organization,
            actor=self.owner,
            budget=self.budget,
        )
        archived = self.client.post(
            self.budget_action_url(self.budget, "archive"),
            {"reason": "Preserve history."},
            format="json",
        )
        self.assertEqual(archived.status_code, status.HTTP_200_OK)

        requests = (
            (
                "patch",
                self.budget_detail_url(self.budget),
                {"name": "Forbidden change"},
            ),
            (
                "patch",
                self.line_detail_url(self.line),
                {"original_amount": "1.00"},
            ),
            (
                "post",
                self.line_action_url(self.line, "forecast"),
                {"forecast_to_complete": "1.00", "reason": "No change."},
            ),
            ("post", self.budget_action_url(self.budget, "activate"), {}),
        )
        for method, url, data in requests:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(url, data, format="json")
                self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_team_member_can_create_and_edit_but_not_control_lifecycle(self):
        team_budget = create_project_budget(
            self.organization,
            self.graph["project"],
            version_number=2,
        )
        team_line = create_budget_line(
            self.organization,
            team_budget,
            self.graph["assignment"],
            original_amount="100.00",
        )
        self.client.force_authenticate(self.team)

        created_budget = self.client.post(
            self.budget_list_url(),
            self.budget_payload(version_number=3),
            format="json",
        )
        updated_budget = self.client.patch(
            self.budget_detail_url(team_budget),
            {"notes": "Team revision."},
            format="json",
        )
        updated_line = self.client.patch(
            self.line_detail_url(team_line),
            {"original_amount": "125.00"},
            format="json",
        )
        self.assertEqual(created_budget.status_code, status.HTTP_201_CREATED)
        self.assertEqual(updated_budget.status_code, status.HTTP_200_OK)
        self.assertEqual(updated_line.status_code, status.HTTP_200_OK)

        for url, payload in (
            (self.budget_action_url(team_budget, "activate"), {}),
            (
                self.budget_action_url(team_budget, "archive"),
                {"reason": "Team cannot archive."},
            ),
        ):
            with self.subTest(url=url):
                response = self.client.post(url, payload, format="json")
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        deactivated = self.client.post(
            self.line_action_url(team_line, "deactivate"),
            {},
            format="json",
        )
        self.assertEqual(deactivated.status_code, status.HTTP_200_OK)
        team_line.refresh_from_db()
        self.assertFalse(team_line.is_active)

        self.client.force_authenticate(self.owner)
        activate_budget(
            organization=self.organization,
            actor=self.owner,
            budget=self.budget,
        )
        self.client.force_authenticate(self.team)
        forecast = self.client.post(
            self.line_action_url(self.line, "forecast"),
            {
                "forecast_to_complete": "120.00",
                "reason": "Team forecast revision.",
            },
            format="json",
        )
        self.assertEqual(forecast.status_code, status.HTTP_200_OK)

    def test_viewer_is_read_only(self):
        self.client.force_authenticate(self.viewer)
        readable = (
            (
                self.budget_list_url(),
                {"project": str(self.graph["project"].pk)},
            ),
            (self.budget_detail_url(self.budget), None),
            (self.budget_action_url(self.budget, "summary"), None),
            (self.line_list_url(), {"budget": str(self.budget.pk)}),
            (self.line_detail_url(self.line), None),
        )
        for url, params in readable:
            with self.subTest(url=url):
                self.assertEqual(
                    self.client.get(url, params).status_code,
                    status.HTTP_200_OK,
                )

        writes = (
            ("post", self.budget_list_url(), self.budget_payload()),
            (
                "patch",
                self.budget_detail_url(self.budget),
                {"notes": "Viewer edit"},
            ),
            ("post", self.line_list_url(), self.line_payload()),
            (
                "patch",
                self.line_detail_url(self.line),
                {"notes": "Viewer edit"},
            ),
            ("post", self.budget_action_url(self.budget, "activate"), {}),
        )
        for method, url, data in writes:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(url, data, format="json")
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_foreign_details_and_actions_are_opaque(self):
        requests = (
            ("get", self.budget_detail_url(self.foreign_budget), None),
            ("get", self.budget_action_url(self.foreign_budget, "summary"), None),
            ("post", self.budget_action_url(self.foreign_budget, "activate"), {}),
            ("get", self.line_detail_url(self.foreign_line), None),
            ("post", self.line_action_url(self.foreign_line, "deactivate"), {}),
        )
        for method, url, data in requests:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(url, data, format="json")
                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_organization_id_in_payload_is_rejected_and_never_authoritative(self):
        budget_payload = self.budget_payload()
        budget_payload["organization"] = str(self.foreign_organization.pk)
        budget_response = self.client.post(
            self.budget_list_url(),
            budget_payload,
            format="json",
        )
        line_payload = self.line_payload()
        line_payload["organization"] = str(self.foreign_organization.pk)
        line_response = self.client.post(
            self.line_list_url(),
            line_payload,
            format="json",
        )

        self.assertEqual(budget_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(line_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(
            ProjectBudget.objects.filter(name="API Budget Version 2").exists()
        )

    def test_bulk_upsert_creates_and_updates_all_lines_atomically(self):
        second_code = create_cost_code(self.organization, code="BULK-SECOND")
        second_assignment = create_project_cost_code(
            self.organization,
            self.graph["project"],
            self.graph["phase"],
            second_code,
            sort_order=20,
        )
        response = self.client.post(
            self.budget_action_url(self.budget, "lines-bulk-upsert"),
            {
                "lines": [
                    {
                        "project_cost_code": str(self.graph["assignment"].pk),
                        "original_amount": "1100.00",
                        "notes": "Updated atomically.",
                        "sort_order": 10,
                    },
                    {
                        "project_cost_code": str(second_assignment.pk),
                        "original_amount": "200.00",
                        "forecast_to_complete": "175.00",
                        "sort_order": 20,
                    },
                ]
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(response.data["created_count"], 1)
        self.assertEqual(response.data["updated_count"], 1)
        self.assertEqual(BudgetLine.objects.filter(budget=self.budget).count(), 2)
        self.line.refresh_from_db()
        self.assertEqual(self.line.original_amount, Decimal("1100.00"))

    def test_bulk_upsert_rejects_duplicate_ids_with_index_aligned_errors(self):
        payload_line = {
            "project_cost_code": str(self.graph["assignment"].pk),
            "original_amount": "1200.00",
        }
        original = self.line.original_amount
        response = self.client.post(
            self.budget_action_url(self.budget, "lines-bulk-upsert"),
            {"lines": [payload_line, payload_line]},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("lines", response.data)
        self.assertEqual(len(response.data["lines"]), 2)
        self.assertIn("project_cost_code", response.data["lines"][1])
        self.line.refresh_from_db()
        self.assertEqual(self.line.original_amount, original)

    def test_bulk_upsert_rolls_back_every_change_when_one_line_is_invalid(self):
        original = self.line.original_amount
        before = BudgetLine.objects.filter(budget=self.budget).count()
        response = self.client.post(
            self.budget_action_url(self.budget, "lines-bulk-upsert"),
            {
                "lines": [
                    {
                        "project_cost_code": str(self.graph["assignment"].pk),
                        "original_amount": "1500.00",
                    },
                    {
                        "project_cost_code": str(
                            self.foreign_graph["assignment"].pk
                        ),
                        "original_amount": "-1.00",
                    },
                ]
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("lines", response.data)
        self.assertIn("original_amount", response.data["lines"][1])
        self.line.refresh_from_db()
        self.assertEqual(self.line.original_amount, original)
        self.assertEqual(
            BudgetLine.objects.filter(budget=self.budget).count(),
            before,
        )

    def test_bulk_upsert_is_rejected_after_activation(self):
        activate_budget(
            organization=self.organization,
            actor=self.owner,
            budget=self.budget,
        )
        response = self.client.post(
            self.budget_action_url(self.budget, "lines-bulk-upsert"),
            {
                "lines": [
                    {
                        "project_cost_code": str(self.graph["assignment"].pk),
                        "original_amount": "9999.00",
                    }
                ]
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.line.refresh_from_db()
        self.assertEqual(self.line.original_amount, Decimal("1000.00"))

    def test_bulk_upsert_rejects_organization_and_budget_authority_fields(self):
        original = self.line.original_amount
        attempts = (
            {
                "organization": str(self.foreign_organization.pk),
                "lines": [
                    {
                        "project_cost_code": str(self.graph["assignment"].pk),
                        "original_amount": "4000.00",
                    }
                ],
            },
            {
                "budget": str(self.foreign_budget.pk),
                "lines": [
                    {
                        "project_cost_code": str(self.graph["assignment"].pk),
                        "original_amount": "4000.00",
                    }
                ],
            },
            {
                "lines": [
                    {
                        "organization": str(self.foreign_organization.pk),
                        "project_cost_code": str(self.graph["assignment"].pk),
                        "original_amount": "4000.00",
                    }
                ],
            },
        )
        for payload in attempts:
            with self.subTest(payload=payload):
                response = self.client.post(
                    self.budget_action_url(self.budget, "lines-bulk-upsert"),
                    payload,
                    format="json",
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.line.refresh_from_db()
        self.assertEqual(self.line.original_amount, original)

    def test_budget_and_line_filters_ordering_search_and_pagination(self):
        second = create_project_budget(
            self.organization,
            self.graph["project"],
            name="Searchable Alpha Budget",
            version_number=2,
        )
        response = self.client.get(
            self.budget_list_url(),
            {
                "project": str(self.graph["project"].pk),
                "search": "Searchable Alpha",
                "ordering": "-version_number",
                "page_size": 1,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], str(second.pk))

        line_response = self.client.get(
            self.line_list_url(),
            {
                "budget": str(self.budget.pk),
                "search": self.graph["cost_code"].code,
                "ordering": "sort_order",
                "page_size": 1,
            },
        )
        self.assertEqual(line_response.status_code, status.HTTP_200_OK)
        self.assertEqual(line_response.data["count"], 1)

    def test_put_and_delete_are_not_exposed(self):
        requests = (
            ("put", self.budget_detail_url(self.budget), {"name": "No PUT"}),
            ("delete", self.budget_detail_url(self.budget), None),
            (
                "put",
                self.line_detail_url(self.line),
                {"original_amount": "1.00"},
            ),
            ("delete", self.line_detail_url(self.line), None),
        )
        for method, url, data in requests:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(url, data, format="json")
                self.assertEqual(
                    response.status_code,
                    status.HTTP_405_METHOD_NOT_ALLOWED,
                )

    def test_project_currency_patch_is_rejected_after_budget_creation(self):
        summary_before = build_budget_summary(self.budget)
        response = self.client.patch(
            reverse(
                "cost_control:project-detail",
                args=[self.graph["project"].pk],
            ),
            {"currency": "CAD"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("currency", response.data)
        self.graph["project"].refresh_from_db()
        self.budget.refresh_from_db()
        self.assertEqual(self.graph["project"].currency, "USD")
        self.assertEqual(self.budget.currency, "USD")
        self.assertEqual(build_budget_summary(self.budget), summary_before)
