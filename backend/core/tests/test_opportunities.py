from django.core.exceptions import ValidationError as DjangoValidationError
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from core.ai_services import create_ai_analysis
from core.models import (
    AuditEvent,
    Membership,
    Opportunity,
    StageRecord,
    StageTransition,
)
from core.approval_services import APPROVAL_GATE_STAGE_KEYS
from core.tasks import execute_job

from .helpers import (
    parcel_payload,
    rent_scenario_payload,
    verified_user,
    workspace_for,
)


class OpportunityPersistenceTests(APITestCase):
    def setUp(self):
        self.owner = verified_user("owner@example.com")
        self.organization = workspace_for(self.owner, "Northstar Development")
        self.client.force_authenticate(self.owner)

    def create_opportunity(self, **kwargs):
        response = self.client.post(
            reverse("opportunity-list"),
            parcel_payload(**kwargs),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return response

    def test_manual_parcel_create_edit_and_exact_nine_stages(self):
        response = self.create_opportunity()
        self.assertEqual(response.data["current_stage"], 1)
        self.assertEqual(len(response.data["stages"]), 9)
        self.assertEqual(
            [item["sequence"] for item in response.data["stages"]],
            list(range(1, 10)),
        )
        self.assertEqual(response.data["stages"][0]["status"], "current")
        self.assertTrue(
            all(stage["status"] == "locked" for stage in response.data["stages"][1:])
        )
        opportunity = Opportunity.objects.get(pk=response.data["id"])
        self.assertEqual(opportunity.stages.count(), 9)
        self.assertEqual(opportunity.parcel.country, "US")

        edited = self.client.patch(
            reverse("opportunity-detail", args=[opportunity.pk]),
            {
                "name": "Cedar Ridge Revised",
                "parcel": {
                    "asking_price": "1500000.00",
                    "parcel_number": "PID-UPDATED",
                },
            },
            format="json",
        )
        self.assertEqual(edited.status_code, status.HTTP_200_OK, edited.data)
        self.assertEqual(edited.data["name"], "Cedar Ridge Revised")
        self.assertEqual(edited.data["parcel"]["asking_price"], "1500000.00")
        self.assertEqual(edited.data["parcel"]["parcel_number"], "PID-UPDATED")
        self.assertEqual(len(edited.data["stages"]), 9)

    def test_manual_parcel_rejects_non_us_state_and_invalid_zip(self):
        payload = parcel_payload()
        payload["parcel"]["state"] = "ZZ"
        payload["parcel"]["postal_code"] = "ABCDE"
        response = self.client.post(
            reverse("opportunity-list"), payload, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("state", response.data["parcel"])
        self.assertIn("postal_code", response.data["parcel"])

    def test_direct_model_creation_also_creates_nine_lifecycle_records(self):
        opportunity = Opportunity.objects.create(
            organization=self.organization,
            name="Direct Creation",
            created_by=self.owner,
        )
        self.assertEqual(opportunity.stages.count(), 9)
        with self.assertRaises(DjangoValidationError):
            opportunity.stages.get(sequence=9).delete()
        self.assertEqual(opportunity.stages.count(), 9)

    def test_future_stage_is_locked_and_advancement_is_single_step(self):
        created = self.create_opportunity()
        opportunity_id = created.data["id"]
        wrong = self.client.post(
            reverse("opportunity-advance", args=[opportunity_id]),
            {"from_stage": 2},
            format="json",
        )
        self.assertEqual(wrong.status_code, status.HTTP_400_BAD_REQUEST)

        advanced = self.client.post(
            reverse("opportunity-advance", args=[opportunity_id]),
            {"from_stage": 1},
            format="json",
        )
        self.assertEqual(advanced.status_code, status.HTTP_200_OK, advanced.data)
        self.assertEqual(advanced.data["current_stage"], 2)
        statuses = [stage["status"] for stage in advanced.data["stages"]]
        self.assertEqual(statuses[:3], ["completed", "current", "locked"])
        self.assertEqual(StageTransition.objects.count(), 1)

        stage_post = self.client.post(
            reverse("opportunity-stages", args=[opportunity_id]),
            {"sequence": 9},
            format="json",
        )
        self.assertEqual(stage_post.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_nine_forward_transitions_complete_the_opportunity(self):
        response = self.create_opportunity()
        opportunity_id = response.data["id"]
        for sequence in range(1, 10):
            stage = response.data["stages"][sequence - 1]
            if sequence == 4:
                created_scenario = self.client.post(
                    reverse("financial-scenario-list"),
                    rent_scenario_payload(opportunity_id),
                    format="json",
                )
                self.assertEqual(
                    created_scenario.status_code,
                    status.HTTP_201_CREATED,
                    created_scenario.data,
                )
                scenario_id = created_scenario.data["id"]
                selected = self.client.post(
                    reverse("financial-scenario-select", args=[scenario_id]),
                    {},
                    format="json",
                )
                self.assertEqual(
                    selected.status_code,
                    status.HTTP_200_OK,
                    selected.data,
                )
                submitted = self.client.post(
                    reverse("financial-scenario-submit", args=[scenario_id]),
                    {},
                    format="json",
                )
                self.assertEqual(
                    submitted.status_code,
                    status.HTTP_200_OK,
                    submitted.data,
                )
                response = self.client.post(
                    reverse("financial-scenario-approve", args=[scenario_id]),
                    {"confirm_self_approval": True},
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_200_OK,
                    response.data,
                )
            elif stage["key"] in APPROVAL_GATE_STAGE_KEYS:
                if sequence == 2:
                    opportunity = Opportunity.objects.get(pk=opportunity_id)
                    analysis, created = create_ai_analysis(
                        opportunity=opportunity,
                        actor=self.owner,
                        idempotency_key=f"workflow-ai-{opportunity_id}",
                        enqueue=False,
                    )
                    self.assertTrue(created)
                    result = execute_job.apply(
                        args=[str(analysis.job_id)],
                        throw=False,
                    )
                    self.assertTrue(result.successful(), result.result)
                submitted = self.client.post(
                    reverse(
                        "opportunity-submit-approval",
                        args=[opportunity_id, sequence],
                    ),
                    {},
                    format="json",
                )
                self.assertEqual(
                    submitted.status_code,
                    status.HTTP_200_OK,
                    submitted.data,
                )
                response = self.client.post(
                    reverse(
                        "opportunity-approve-approval",
                        args=[opportunity_id, sequence],
                    ),
                    {"confirm_self_approval": True},
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_200_OK,
                    response.data,
                )
            response = self.client.post(
                reverse("opportunity-advance", args=[opportunity_id]),
                {"from_stage": sequence},
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["status"], "completed")
        self.assertEqual(response.data["current_stage"], 9)
        self.assertEqual(
            [stage["status"] for stage in response.data["stages"]],
            ["completed"] * 9,
        )
        self.assertEqual(StageTransition.objects.count(), 9)
        repeat = self.client.post(
            reverse("opportunity-advance", args=[opportunity_id]),
            {"from_stage": 9},
            format="json",
        )
        self.assertEqual(repeat.status_code, status.HTTP_400_BAD_REQUEST)

    def test_archive_is_soft_delete_and_hidden_from_default_list(self):
        created = self.create_opportunity()
        opportunity_id = created.data["id"]
        deleted = self.client.delete(
            reverse("opportunity-detail", args=[opportunity_id])
        )
        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)
        opportunity = Opportunity.objects.get(pk=opportunity_id)
        self.assertEqual(opportunity.status, Opportunity.Status.ARCHIVED)
        self.assertEqual(self.client.get(reverse("opportunity-list")).data, [])
        included = self.client.get(
            reverse("opportunity-list"), {"include_archived": "true"}
        )
        self.assertEqual(len(included.data), 1)

    def test_audit_events_are_append_only(self):
        self.create_opportunity()
        event = AuditEvent.objects.get(event_type="opportunity.created")
        event.description = "Attempted edit"
        with self.assertRaises(DjangoValidationError):
            event.save()
        with self.assertRaises(DjangoValidationError):
            AuditEvent.objects.filter(pk=event.pk).update(description="edit")
        with self.assertRaises(DjangoValidationError):
            event.delete()


class TenantIsolationAndRoleTests(APITestCase):
    def setUp(self):
        self.owner_a = verified_user("owner-a@example.com")
        self.org_a = workspace_for(self.owner_a, "Workspace A")
        self.owner_b = verified_user("owner-b@example.com")
        self.org_b = workspace_for(self.owner_b, "Workspace B")

        self.client.force_authenticate(self.owner_a)
        response_a = self.client.post(
            reverse("opportunity-list"),
            parcel_payload(name="Opportunity A", address="10 A Street"),
            format="json",
        )
        self.assertEqual(response_a.status_code, status.HTTP_201_CREATED)
        self.opportunity_a_id = response_a.data["id"]

        self.client.force_authenticate(self.owner_b)
        response_b = self.client.post(
            reverse("opportunity-list"),
            parcel_payload(name="Opportunity B", address="20 B Street"),
            format="json",
        )
        self.assertEqual(response_b.status_code, status.HTTP_201_CREATED)
        self.opportunity_b_id = response_b.data["id"]

    def test_two_workspaces_are_isolated_for_list_detail_edit_and_advance(self):
        self.client.force_authenticate(self.owner_a)
        listed = self.client.get(reverse("opportunity-list"))
        self.assertEqual([item["id"] for item in listed.data], [self.opportunity_a_id])

        foreign_detail = reverse(
            "opportunity-detail", args=[self.opportunity_b_id]
        )
        self.assertEqual(
            self.client.get(foreign_detail).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.patch(
                foreign_detail, {"name": "Cross-tenant edit"}, format="json"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.post(
                reverse("opportunity-advance", args=[self.opportunity_b_id]),
                {"from_stage": 1},
                format="json",
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        audit = self.client.get(reverse("audit-event-list"))
        self.assertTrue(audit.data)
        self.assertTrue(
            all(
                event["object_id"] != self.opportunity_b_id
                for event in audit.data
            )
        )

    def test_viewer_is_read_only_and_team_member_can_edit(self):
        viewer = verified_user("viewer@example.com")
        Membership.objects.create(
            organization=self.org_a,
            user=viewer,
            role=Membership.Role.VIEWER,
        )
        self.client.force_authenticate(viewer)
        self.assertEqual(
            self.client.get(reverse("opportunity-list")).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.post(
                reverse("opportunity-list"),
                parcel_payload(name="Viewer Attempt"),
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(
                reverse("opportunity-detail", args=[self.opportunity_a_id]),
                {"name": "Viewer Edit"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(
                reverse("opportunity-advance", args=[self.opportunity_a_id]),
                {"from_stage": 1},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        team_member = verified_user("team@example.com")
        Membership.objects.create(
            organization=self.org_a,
            user=team_member,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.client.force_authenticate(team_member)
        edited = self.client.patch(
            reverse("opportunity-detail", args=[self.opportunity_a_id]),
            {"name": "Team Member Edit"},
            format="json",
        )
        self.assertEqual(edited.status_code, status.HTTP_200_OK)
        advanced = self.client.post(
            reverse("opportunity-advance", args=[self.opportunity_a_id]),
            {"from_stage": 1},
            format="json",
        )
        self.assertEqual(advanced.status_code, status.HTTP_200_OK)
