from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import Membership
from core.tests.helpers import verified_user, workspace_for
from cost_control.models import (
    CostCode,
    Entity,
    Phase,
    Project,
    ProjectCostCode,
)

from .helpers import (
    create_cost_code,
    create_foundation_graph,
    create_phase,
)


class CostControlFoundationApiTests(APITestCase):
    def setUp(self):
        self.owner = verified_user("foundation-api-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Foundation API Workspace",
        )
        self.team = verified_user("foundation-api-team@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.team,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.viewer = verified_user("foundation-api-viewer@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.viewer,
            role=Membership.Role.VIEWER,
        )
        self.foreign_owner = verified_user(
            "foundation-api-foreign@example.com"
        )
        self.foreign_organization = workspace_for(
            self.foreign_owner,
            "Foreign Foundation API Workspace",
        )
        self.graph = create_foundation_graph(
            self.organization,
            stem="API",
        )
        self.foreign = create_foundation_graph(
            self.foreign_organization,
            stem="FOREIGN-API",
        )
        self.client.force_authenticate(self.owner)

    @staticmethod
    def _results(response):
        if isinstance(response.data, dict) and "results" in response.data:
            return response.data["results"]
        return response.data

    @staticmethod
    def _id_set(response):
        return {
            str(item["id"])
            for item in CostControlFoundationApiTests._results(response)
        }

    def _list_url(self, basename):
        return reverse(f"cost_control:{basename}-list")

    def _detail_url(self, basename, object_id):
        return reverse(
            f"cost_control:{basename}-detail",
            args=[object_id],
        )

    def _deactivate_url(self, basename, object_id):
        return reverse(
            f"cost_control:{basename}-deactivate",
            args=[object_id],
        )

    def _assert_inactive_visibility(
        self,
        basename,
        object_id,
        *,
        params=None,
    ):
        params = dict(params or {})
        default_list = self.client.get(
            self._list_url(basename),
            params,
        )
        self.assertEqual(default_list.status_code, status.HTTP_200_OK)
        self.assertNotIn(str(object_id), self._id_set(default_list))
        params["include_inactive"] = "true"
        inclusive_list = self.client.get(
            self._list_url(basename),
            params,
        )
        self.assertEqual(inclusive_list.status_code, status.HTTP_200_OK)
        self.assertIn(str(object_id), self._id_set(inclusive_list))

    def _entity_payload(self, *, code="API-ENTITY-NEW"):
        return {
            "code": code,
            "legal_name": f"{code} Holdings LLC",
            "display_name": f"{code} Holdings",
            "entity_type": "custom_joint_venture",
            "external_id": f"EXT-{code}",
            "notes": "Customer-configured legal entity.",
        }

    def _project_payload(
        self,
        *,
        entity_id=None,
        code="API-PROJECT-NEW",
    ):
        return {
            "entity": str(entity_id or self.graph["entity"].pk),
            "code": code,
            "name": f"{code} Development",
            "description": "Customer-defined development project.",
            "project_type": "adaptive_reuse",
            "currency": "USD",
            "timezone": "America/Los_Angeles",
            "start_date": "2030-01-15",
            "target_completion_date": "2032-06-30",
            "external_id": f"EXT-{code}",
        }

    def _phase_payload(
        self,
        *,
        project_id=None,
        code="API-PHASE-NEW",
        sort_order=30,
    ):
        return {
            "project": str(project_id or self.graph["project"].pk),
            "code": code,
            "name": f"{code} Work",
            "description": "Customer-defined cost-control phase.",
            "sort_order": sort_order,
            "start_date": "2030-01-15",
            "target_end_date": "2031-01-15",
            "actual_end_date": None,
        }

    def _cost_code_payload(
        self,
        *,
        code="API-COST-NEW",
        parent_id=None,
    ):
        return {
            "parent": str(parent_id) if parent_id else None,
            "code": code,
            "name": f"{code} Cost",
            "description": "Customer-defined cost category.",
            "sort_order": 30,
            "external_id": f"EXT-{code}",
        }

    def _assignment_payload(
        self,
        *,
        project_id=None,
        phase_id=None,
        cost_code_id=None,
    ):
        return {
            "project": str(project_id or self.graph["project"].pk),
            "phase": str(phase_id or self.graph["phase"].pk),
            "cost_code": str(cost_code_id or self.graph["cost_code"].pk),
            "project_alias": "Project-specific cost",
            "description_override": "Project-specific description.",
            "sort_order": 30,
        }

    def test_unauthenticated_users_are_denied_every_foundation_endpoint(self):
        self.client.force_authenticate(user=None)
        requests = (
            (
                self._list_url("entity"),
                {},
            ),
            (
                self._list_url("project"),
                {},
            ),
            (
                self._list_url("phase"),
                {"project": str(self.graph["project"].pk)},
            ),
            (
                self._list_url("cost-code"),
                {},
            ),
            (
                self._list_url("project-cost-code"),
                {"project": str(self.graph["project"].pk)},
            ),
            (
                reverse("cost_control:cost-code-hierarchy"),
                {},
            ),
        )
        for url, params in requests:
            with self.subTest(url=url):
                response = self.client.get(url, params)
                self.assertIn(
                    response.status_code,
                    {
                        status.HTTP_401_UNAUTHORIZED,
                        status.HTTP_403_FORBIDDEN,
                    },
                )
        reorder = self.client.post(
            reverse("cost_control:phase-reorder"),
            {
                "project": str(self.graph["project"].pk),
                "ordered_phase_ids": [str(self.graph["phase"].pk)],
            },
            format="json",
        )
        self.assertIn(
            reorder.status_code,
            {
                status.HTTP_401_UNAUTHORIZED,
                status.HTTP_403_FORBIDDEN,
            },
        )

    def test_owner_can_create_update_and_deactivate_entity(self):
        created = self.client.post(
            self._list_url("entity"),
            self._entity_payload(),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            str(created.data["organization"]),
            str(self.organization.pk),
        )
        entity_id = created.data["id"]

        updated = self.client.patch(
            self._detail_url("entity", entity_id),
            {"display_name": "Updated Owner Entity"},
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["display_name"], "Updated Owner Entity")

        deactivated = self.client.post(
            self._deactivate_url("entity", entity_id),
            {},
            format="json",
        )
        self.assertEqual(deactivated.status_code, status.HTTP_200_OK)
        self.assertEqual(deactivated.data["status"], "inactive")
        repeated = self.client.post(
            self._deactivate_url("entity", entity_id),
            {},
            format="json",
        )
        self.assertEqual(repeated.status_code, status.HTTP_200_OK)
        self.assertEqual(repeated.data["status"], "inactive")
        self._assert_inactive_visibility("entity", entity_id)

    def test_owner_can_create_update_and_deactivate_project(self):
        created = self.client.post(
            self._list_url("project"),
            self._project_payload(),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        project_id = created.data["id"]
        updated = self.client.patch(
            self._detail_url("project", project_id),
            {"name": "Updated Owner Project", "currency": "CAD"},
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["name"], "Updated Owner Project")
        self.assertEqual(updated.data["currency"], "CAD")

        deactivated = self.client.post(
            self._deactivate_url("project", project_id),
            {},
            format="json",
        )
        self.assertEqual(deactivated.status_code, status.HTTP_200_OK)
        self.assertEqual(deactivated.data["status"], "inactive")
        self._assert_inactive_visibility("project", project_id)

    def test_owner_can_create_update_and_deactivate_phase(self):
        created = self.client.post(
            self._list_url("phase"),
            self._phase_payload(),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        phase_id = created.data["id"]
        updated = self.client.patch(
            self._detail_url("phase", phase_id),
            {"name": "Updated Owner Phase", "sort_order": 40},
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["name"], "Updated Owner Phase")

        deactivated = self.client.post(
            self._deactivate_url("phase", phase_id),
            {},
            format="json",
        )
        self.assertEqual(deactivated.status_code, status.HTTP_200_OK)
        self.assertEqual(deactivated.data["status"], "inactive")
        self._assert_inactive_visibility(
            "phase",
            phase_id,
            params={"project": str(self.graph["project"].pk)},
        )

    def test_owner_can_create_update_and_deactivate_cost_code(self):
        created = self.client.post(
            self._list_url("cost-code"),
            self._cost_code_payload(),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        cost_code_id = created.data["id"]
        updated = self.client.patch(
            self._detail_url("cost-code", cost_code_id),
            {"name": "Updated Owner Cost Code", "sort_order": 40},
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["name"], "Updated Owner Cost Code")

        deactivated = self.client.post(
            self._deactivate_url("cost-code", cost_code_id),
            {},
            format="json",
        )
        self.assertEqual(deactivated.status_code, status.HTTP_200_OK)
        self.assertFalse(deactivated.data["is_active"])
        self._assert_inactive_visibility("cost-code", cost_code_id)

    def test_owner_can_assign_update_and_deactivate_project_cost_code(self):
        phase = create_phase(
            self.organization,
            self.graph["project"],
            code="ASSIGNMENT-PHASE",
            sort_order=20,
        )
        created = self.client.post(
            self._list_url("project-cost-code"),
            self._assignment_payload(phase_id=phase.pk),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        assignment_id = created.data["id"]
        updated = self.client.patch(
            self._detail_url("project-cost-code", assignment_id),
            {
                "project_alias": "Updated project alias",
                "sort_order": 40,
            },
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(
            updated.data["project_alias"],
            "Updated project alias",
        )

        deactivated = self.client.post(
            self._deactivate_url(
                "project-cost-code",
                assignment_id,
            ),
            {},
            format="json",
        )
        self.assertEqual(deactivated.status_code, status.HTTP_200_OK)
        self.assertFalse(deactivated.data["is_active"])
        self._assert_inactive_visibility(
            "project-cost-code",
            assignment_id,
            params={"project": str(self.graph["project"].pk)},
        )

    def test_team_member_can_read_create_and_update_but_not_deactivate(self):
        self.client.force_authenticate(self.team)
        entity = self.client.post(
            self._list_url("entity"),
            self._entity_payload(code="TEAM-ENTITY"),
            format="json",
        )
        self.assertEqual(entity.status_code, status.HTTP_201_CREATED)
        project = self.client.post(
            self._list_url("project"),
            self._project_payload(
                entity_id=entity.data["id"],
                code="TEAM-PROJECT",
            ),
            format="json",
        )
        self.assertEqual(project.status_code, status.HTTP_201_CREATED)
        phase = self.client.post(
            self._list_url("phase"),
            self._phase_payload(
                project_id=project.data["id"],
                code="TEAM-PHASE",
            ),
            format="json",
        )
        self.assertEqual(phase.status_code, status.HTTP_201_CREATED)
        cost_code = self.client.post(
            self._list_url("cost-code"),
            self._cost_code_payload(code="TEAM-COST"),
            format="json",
        )
        self.assertEqual(cost_code.status_code, status.HTTP_201_CREATED)
        assignment = self.client.post(
            self._list_url("project-cost-code"),
            self._assignment_payload(
                project_id=project.data["id"],
                phase_id=phase.data["id"],
                cost_code_id=cost_code.data["id"],
            ),
            format="json",
        )
        self.assertEqual(assignment.status_code, status.HTTP_201_CREATED)
        reordered = self.client.post(
            reverse("cost_control:phase-reorder"),
            {
                "project": str(project.data["id"]),
                "ordered_phase_ids": [str(phase.data["id"])],
            },
            format="json",
        )
        self.assertEqual(reordered.status_code, status.HTTP_200_OK)

        resources = (
            ("entity", entity.data["id"], {"display_name": "Team Entity"}),
            ("project", project.data["id"], {"name": "Team Project"}),
            ("phase", phase.data["id"], {"name": "Team Phase"}),
            ("cost-code", cost_code.data["id"], {"name": "Team Cost"}),
            (
                "project-cost-code",
                assignment.data["id"],
                {"project_alias": "Team Alias"},
            ),
        )
        for basename, object_id, patch in resources:
            with self.subTest(basename=basename):
                retrieved = self.client.get(
                    self._detail_url(basename, object_id)
                )
                self.assertEqual(retrieved.status_code, status.HTTP_200_OK)
                updated = self.client.patch(
                    self._detail_url(basename, object_id),
                    patch,
                    format="json",
                )
                self.assertEqual(updated.status_code, status.HTTP_200_OK)
                denied = self.client.post(
                    self._deactivate_url(basename, object_id),
                    {},
                    format="json",
                )
                self.assertEqual(
                    denied.status_code,
                    status.HTTP_403_FORBIDDEN,
                )

    def test_viewer_is_read_only_for_every_foundation_resource(self):
        self.client.force_authenticate(self.viewer)
        resources = (
            ("entity", self.graph["entity"], self._entity_payload()),
            ("project", self.graph["project"], self._project_payload()),
            ("phase", self.graph["phase"], self._phase_payload()),
            (
                "cost-code",
                self.graph["cost_code"],
                self._cost_code_payload(),
            ),
            (
                "project-cost-code",
                self.graph["assignment"],
                self._assignment_payload(),
            ),
        )
        for basename, instance, payload in resources:
            with self.subTest(basename=basename):
                retrieved = self.client.get(
                    self._detail_url(basename, instance.pk)
                )
                self.assertEqual(retrieved.status_code, status.HTTP_200_OK)
                created = self.client.post(
                    self._list_url(basename),
                    payload,
                    format="json",
                )
                self.assertEqual(
                    created.status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                updated = self.client.patch(
                    self._detail_url(basename, instance.pk),
                    {"sort_order": 99},
                    format="json",
                )
                self.assertEqual(
                    updated.status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                deactivated = self.client.post(
                    self._deactivate_url(basename, instance.pk),
                    {},
                    format="json",
                )
                self.assertEqual(
                    deactivated.status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                deleted = self.client.delete(
                    self._detail_url(basename, instance.pk)
                )
                self.assertIn(
                    deleted.status_code,
                    {
                        status.HTTP_403_FORBIDDEN,
                        status.HTTP_405_METHOD_NOT_ALLOWED,
                    },
                )
        reorder = self.client.post(
            reverse("cost_control:phase-reorder"),
            {
                "project": str(self.graph["project"].pk),
                "ordered_phase_ids": [str(self.graph["phase"].pk)],
            },
            format="json",
        )
        self.assertEqual(reorder.status_code, status.HTTP_403_FORBIDDEN)

    def test_lists_and_details_are_strictly_organization_scoped(self):
        list_requests = (
            (
                "entity",
                {},
                self.graph["entity"],
                self.foreign["entity"],
            ),
            (
                "project",
                {},
                self.graph["project"],
                self.foreign["project"],
            ),
            (
                "phase",
                {"project": str(self.graph["project"].pk)},
                self.graph["phase"],
                self.foreign["phase"],
            ),
            (
                "cost-code",
                {},
                self.graph["cost_code"],
                self.foreign["cost_code"],
            ),
            (
                "project-cost-code",
                {"project": str(self.graph["project"].pk)},
                self.graph["assignment"],
                self.foreign["assignment"],
            ),
        )
        for basename, params, own, foreign in list_requests:
            with self.subTest(basename=basename):
                listed = self.client.get(self._list_url(basename), params)
                self.assertEqual(listed.status_code, status.HTTP_200_OK)
                self.assertIn(str(own.pk), self._id_set(listed))
                self.assertNotIn(str(foreign.pk), self._id_set(listed))
                hidden = self.client.get(
                    self._detail_url(basename, foreign.pk)
                )
                self.assertEqual(
                    hidden.status_code,
                    status.HTTP_404_NOT_FOUND,
                )

        foreign_filters = (
            (
                "phase",
                {"project": str(self.foreign["project"].pk)},
            ),
            (
                "project-cost-code",
                {"project": str(self.foreign["project"].pk)},
            ),
        )
        for basename, params in foreign_filters:
            with self.subTest(foreign_filter=basename):
                response = self.client.get(
                    self._list_url(basename),
                    params,
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_404_NOT_FOUND,
                )

    def test_cross_organization_relationship_ids_are_rejected(self):
        attempts = (
            (
                "project",
                self._project_payload(
                    entity_id=self.foreign["entity"].pk,
                    code="CROSS-ENTITY",
                ),
            ),
            (
                "phase",
                self._phase_payload(
                    project_id=self.foreign["project"].pk,
                    code="CROSS-PROJECT",
                ),
            ),
            (
                "cost-code",
                self._cost_code_payload(
                    code="CROSS-PARENT",
                    parent_id=self.foreign["cost_code"].pk,
                ),
            ),
            (
                "project-cost-code",
                self._assignment_payload(
                    cost_code_id=self.foreign["cost_code"].pk,
                ),
            ),
            (
                "project-cost-code",
                self._assignment_payload(
                    phase_id=self.foreign["phase"].pk,
                ),
            ),
        )
        for basename, payload in attempts:
            with self.subTest(basename=basename, payload=payload):
                response = self.client.post(
                    self._list_url(basename),
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

    def test_request_organization_id_never_selects_the_tenant(self):
        payload = self._entity_payload(code="SERVER-SCOPED")
        payload["organization"] = str(self.foreign_organization.pk)
        response = self.client.post(
            self._list_url("entity"),
            payload,
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created = Entity.objects.get(pk=response.data["id"])
        self.assertEqual(created.organization, self.organization)
        self.assertEqual(
            str(response.data["organization"]),
            str(self.organization.pk),
        )

    def test_filters_apply_only_inside_the_authorized_organization(self):
        second_entity = Entity.objects.create(
            organization=self.organization,
            code="FILTER-ENTITY",
            legal_name="Filter Entity LLC",
            entity_type="custom_filter_type",
        )
        second_project = Project.objects.create(
            organization=self.organization,
            entity=second_entity,
            code="FILTER-PROJECT",
            name="Filter Project",
            project_type="custom_filter_project",
            currency="USD",
            timezone="UTC",
        )
        second_phase = Phase.objects.create(
            organization=self.organization,
            project=second_project,
            code="FILTER-PHASE",
            name="Filter Phase",
            sort_order=20,
        )
        child_cost = CostCode.objects.create(
            organization=self.organization,
            parent=self.graph["cost_code"],
            code="FILTER-COST",
            name="Filter Cost",
            sort_order=20,
        )
        second_assignment = ProjectCostCode.objects.create(
            organization=self.organization,
            project=second_project,
            phase=second_phase,
            cost_code=child_cost,
            sort_order=20,
        )

        filters = (
            (
                "entity",
                {"entity_type": "custom_filter_type"},
                second_entity,
            ),
            (
                "project",
                {
                    "entity": str(second_entity.pk),
                    "project_type": "custom_filter_project",
                },
                second_project,
            ),
            (
                "phase",
                {"project": str(second_project.pk)},
                second_phase,
            ),
            (
                "cost-code",
                {"parent": str(self.graph["cost_code"].pk)},
                child_cost,
            ),
            (
                "project-cost-code",
                {
                    "project": str(second_project.pk),
                    "phase": str(second_phase.pk),
                },
                second_assignment,
            ),
        )
        for basename, params, expected in filters:
            with self.subTest(basename=basename):
                response = self.client.get(
                    self._list_url(basename),
                    params,
                )
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(self._id_set(response), {str(expected.pk)})

    def test_cost_code_search_active_filter_ordering_and_pagination(self):
        alpha = create_cost_code(
            self.organization,
            code="SEARCH-A",
            name="Needle Alpha",
            sort_order=30,
        )
        beta = create_cost_code(
            self.organization,
            code="SEARCH-B",
            name="Needle Beta",
            sort_order=40,
        )
        inactive = create_cost_code(
            self.organization,
            code="SEARCH-C",
            name="Needle Inactive",
            sort_order=50,
            is_active=False,
        )
        create_cost_code(
            self.foreign_organization,
            code="SEARCH-FOREIGN",
            name="Needle Foreign",
        )

        first_page = self.client.get(
            self._list_url("cost-code"),
            {
                "search": "Needle",
                "include_inactive": "true",
                "ordering": "code",
                "page_size": 1,
                "page": 1,
            },
        )
        self.assertEqual(first_page.status_code, status.HTTP_200_OK)
        self.assertEqual(first_page.data["count"], 3)
        self.assertEqual(first_page.data["page"], 1)
        self.assertEqual(first_page.data["page_size"], 1)
        self.assertEqual(first_page.data["total_pages"], 3)
        self.assertEqual(
            first_page.data["results"][0]["id"],
            str(alpha.pk),
        )
        second_page = self.client.get(
            self._list_url("cost-code"),
            {
                "search": "Needle",
                "include_inactive": "true",
                "ordering": "code",
                "page_size": 1,
                "page": 2,
            },
        )
        self.assertEqual(
            second_page.data["results"][0]["id"],
            str(beta.pk),
        )

        inactive_only = self.client.get(
            self._list_url("cost-code"),
            {"is_active": "false", "include_inactive": "true"},
        )
        self.assertEqual(
            self._id_set(inactive_only),
            {str(inactive.pk)},
        )
        invalid_ordering = self.client.get(
            self._list_url("cost-code"),
            {"ordering": "organization__name"},
        )
        self.assertEqual(
            invalid_ordering.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_cost_code_hierarchy_contains_only_scoped_descendants(self):
        root = create_cost_code(
            self.organization,
            code="HIERARCHY-ROOT",
            name="Hierarchy Root",
            sort_order=60,
        )
        child = create_cost_code(
            self.organization,
            code="HIERARCHY-CHILD",
            parent=root,
            name="Hierarchy Child",
            sort_order=70,
        )
        create_cost_code(
            self.foreign_organization,
            code="HIERARCHY-FOREIGN",
            name="Hierarchy Foreign",
        )
        response = self.client.get(
            reverse("cost_control:cost-code-hierarchy"),
            {"search": "Hierarchy"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        root_node = next(
            item
            for item in response.data["results"]
            if item["id"] == str(root.pk)
        )
        self.assertEqual(
            [item["id"] for item in root_node["children"]],
            [str(child.pk)],
        )
        self.assertNotIn(
            "HIERARCHY-FOREIGN",
            str(response.data),
        )

    def test_phase_reorder_requires_the_exact_scoped_project_phase_set(self):
        second = create_phase(
            self.organization,
            self.graph["project"],
            code="REORDER-2",
            sort_order=20,
        )
        third = create_phase(
            self.organization,
            self.graph["project"],
            code="REORDER-3",
            sort_order=30,
        )
        url = reverse("cost_control:phase-reorder")
        ordered_ids = [
            str(third.pk),
            str(self.graph["phase"].pk),
            str(second.pk),
        ]
        response = self.client.post(
            url,
            {
                "project": str(self.graph["project"].pk),
                "ordered_phase_ids": ordered_ids,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item["id"] for item in response.data],
            ordered_ids,
        )
        self.assertEqual(
            list(
                Phase.objects.filter(project=self.graph["project"])
                .order_by("sort_order")
                .values_list("id", flat=True)
            ),
            [third.pk, self.graph["phase"].pk, second.pk],
        )
        incomplete = self.client.post(
            url,
            {
                "project": str(self.graph["project"].pk),
                "ordered_phase_ids": [str(third.pk)],
            },
            format="json",
        )
        self.assertEqual(
            incomplete.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        foreign = self.client.post(
            url,
            {
                "project": str(self.foreign["project"].pk),
                "ordered_phase_ids": [str(self.foreign["phase"].pk)],
            },
            format="json",
        )
        self.assertEqual(foreign.status_code, status.HTTP_404_NOT_FOUND)

    def test_serialized_relationships_never_leak_foreign_records(self):
        responses = (
            self.client.get(self._list_url("entity")),
            self.client.get(self._list_url("project")),
            self.client.get(
                self._list_url("phase"),
                {"project": str(self.graph["project"].pk)},
            ),
            self.client.get(self._list_url("cost-code")),
            self.client.get(
                self._list_url("project-cost-code"),
                {"project": str(self.graph["project"].pk)},
            ),
        )
        rendered = " ".join(str(response.data) for response in responses)
        for response in responses:
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            for item in self._results(response):
                self.assertEqual(
                    str(item["organization"]),
                    str(self.organization.pk),
                )
        for foreign_value in (
            self.foreign_organization.pk,
            self.foreign["entity"].pk,
            self.foreign["project"].pk,
            self.foreign["phase"].pk,
            self.foreign["cost_code"].pk,
            self.foreign["assignment"].pk,
        ):
            self.assertNotIn(str(foreign_value), rendered)
