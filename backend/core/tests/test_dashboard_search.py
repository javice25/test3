from datetime import (
    date,
    datetime,
    timedelta,
    timezone as datetime_timezone,
)
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError as DjangoValidationError
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import (
    AIAnalysis,
    Approval,
    AuditEvent,
    FinancialScenario,
    Membership,
    Opportunity,
    OpportunityAssignment,
    Parcel,
    StageRecord,
    Task,
)

from .helpers import (
    parcel_payload,
    sell_scenario_payload,
    verified_user,
    workspace_for,
)


class StepEightTestMixin:
    def create_opportunity(
        self,
        *,
        name,
        code=None,
        parcel_name=None,
        target_date=None,
        owner=None,
        assigned=None,
        address="1250 Cedar Avenue",
        city="Austin",
        state="TX",
        county="Travis",
        parcel_number="PID-1001",
        asking_price="1450000.00",
    ):
        payload = parcel_payload(
            name=name,
            address=address,
            city=city,
            state=state,
            postal_code="78701",
        )
        payload["parcel"]["county"] = county
        payload["parcel"]["parcel_number"] = parcel_number
        payload["parcel"]["asking_price"] = asking_price
        if parcel_name is not None:
            payload["parcel"]["name"] = parcel_name
        if code is not None:
            payload["code"] = code
        if target_date is not None:
            payload["target_date"] = target_date.isoformat()
        if owner is not None:
            payload["owner"] = str(owner.pk)
        if assigned is not None:
            payload["assigned_members"] = [
                str(membership.pk) for membership in assigned
            ]
        response = self.client.post(
            reverse("opportunity-list"),
            payload,
            format="json",
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )
        return Opportunity.objects.get(pk=response.data["id"])

    @staticmethod
    def move_to_stage(opportunity, sequence):
        opportunity.stages.filter(
            status=StageRecord.Status.CURRENT
        ).update(
            status=StageRecord.Status.COMPLETED,
            completed_at=timezone.now(),
        )
        opportunity.stages.filter(sequence__lt=sequence).update(
            status=StageRecord.Status.COMPLETED,
            completed_at=timezone.now(),
        )
        opportunity.stages.filter(sequence=sequence).update(
            status=StageRecord.Status.CURRENT,
            reached_at=timezone.now(),
            completed_at=None,
        )
        opportunity.stages.filter(sequence__gt=sequence).update(
            status=StageRecord.Status.LOCKED,
            reached_at=None,
            completed_at=None,
        )
        opportunity.current_stage = sequence
        opportunity.status = Opportunity.Status.ACTIVE
        opportunity.save(
            update_fields=["current_stage", "status", "updated_at"]
        )

    def create_selected_sell_scenario(self, opportunity, *, approve=False):
        self.move_to_stage(opportunity, 4)
        created = self.client.post(
            reverse("financial-scenario-list"),
            sell_scenario_payload(opportunity.pk),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        scenario_id = created.data["id"]
        selected = self.client.post(
            reverse("financial-scenario-select", args=[scenario_id]),
            {},
            format="json",
        )
        self.assertEqual(selected.status_code, status.HTTP_200_OK, selected.data)
        if approve:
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
            approved = self.client.post(
                reverse("financial-scenario-approve", args=[scenario_id]),
                {"confirm_self_approval": True},
                format="json",
            )
            self.assertEqual(
                approved.status_code,
                status.HTTP_200_OK,
                approved.data,
            )
        return FinancialScenario.objects.get(pk=scenario_id)

    @staticmethod
    def create_pending_stage_approval(opportunity, actor):
        StepEightTestMixin.move_to_stage(opportunity, 3)
        stage = opportunity.stages.get(sequence=3)
        return Approval.objects.create(
            organization=opportunity.organization,
            opportunity=opportunity,
            stage_record=stage,
            attempt=1,
            material_digest="a" * 64,
            requested_by=actor,
        )

    @staticmethod
    def create_ai_usage(opportunity, actor, key):
        return AIAnalysis.objects.create(
            organization=opportunity.organization,
            opportunity=opportunity,
            version=1,
            idempotency_key=key,
            request_fingerprint="b" * 64,
            input_snapshot={},
            input_hash="c" * 64,
            provider="deterministic-fake",
            model_name="deterministic-fake-v1",
            prompt_version="paid-beta-ai-v1",
            schema_version="paid-beta-ai-v1",
            created_by=actor,
        )


class DashboardApiTests(StepEightTestMixin, APITestCase):
    def setUp(self):
        self.owner = verified_user("dashboard-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Dashboard Workspace",
        )
        self.owner_membership = self.owner.membership
        self.viewer = verified_user("dashboard-viewer@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.viewer,
            role=Membership.Role.VIEWER,
        )
        self.client.force_authenticate(self.owner)

    def test_empty_dashboard_has_safe_zero_values_and_nine_stages(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["summary"],
            {
                "total_opportunities": 0,
                "total_asking_price_pipeline": "0.00",
                "approved_project_cost": "0.00",
                "approved_projected_profit": "0.00",
                "pending_approval_count": 0,
                "overdue_task_count": 0,
                "ai_analyses_used": 0,
                "ai_allowance_remaining": 100,
            },
        )
        self.assertEqual(len(response.data["opportunities_by_stage"]), 9)
        self.assertTrue(
            all(
                bucket["count"] == 0
                for bucket in response.data["opportunities_by_stage"]
            )
        )
        self.assertEqual(response.data["pending_approvals"], [])
        self.assertEqual(response.data["overdue_tasks"], [])
        self.assertEqual(response.data["recent_activity"], [])

    def test_dashboard_totals_use_only_current_workspace_and_effective_finance(self):
        approved_opportunity = self.create_opportunity(name="Approved Deal")
        scenario = self.create_selected_sell_scenario(
            approved_opportunity,
            approve=True,
        )
        pending_opportunity = self.create_opportunity(name="Pending Deal")
        pending = self.create_pending_stage_approval(
            pending_opportunity,
            self.owner,
        )
        overdue = Task.objects.create(
            organization=self.organization,
            opportunity=pending_opportunity,
            title="Review acquisition package",
            created_by=self.owner,
            assignee=self.owner_membership,
            due_at=timezone.now() - timedelta(hours=1),
        )
        Task.objects.create(
            organization=self.organization,
            opportunity=pending_opportunity,
            title="Completed old task",
            status=Task.Status.COMPLETED,
            created_by=self.owner,
            due_at=timezone.now() - timedelta(days=1),
            completed_at=timezone.now(),
        )
        self.create_ai_usage(
            approved_opportunity,
            self.owner,
            "dashboard-usage-a",
        )

        completed = self.create_opportunity(
            name="Completed Deal",
            asking_price="0.00",
        )
        self.move_to_stage(completed, 9)
        completed.status = Opportunity.Status.COMPLETED
        completed.save(update_fields=["status", "updated_at"])

        archived = self.create_opportunity(
            name="Archived Secret",
            asking_price="999999999.00",
        )
        self.create_pending_stage_approval(archived, self.owner)
        Task.objects.create(
            organization=self.organization,
            opportunity=archived,
            title="Archived overdue task",
            created_by=self.owner,
            due_at=timezone.now() - timedelta(days=2),
        )
        archived.status = Opportunity.Status.ARCHIVED
        archived.save(update_fields=["status", "updated_at"])

        foreign_owner = verified_user("dashboard-foreign@example.com")
        foreign_org = workspace_for(foreign_owner, "Foreign Dashboard")
        foreign = Opportunity.objects.create(
            organization=foreign_org,
            name="Foreign Secret",
            created_by=foreign_owner,
            owner=foreign_owner.membership,
        )
        Parcel.objects.create(
            opportunity=foreign,
            address_line1="1 Foreign Street",
            city="Denver",
            state="CO",
            postal_code="80202",
            asking_price="888888888.00",
        )
        AuditEvent.objects.create(
            organization=foreign_org,
            actor=foreign_owner,
            event_type="opportunity.updated",
            object_type="core.opportunity",
            object_id=str(foreign.pk),
            description="Foreign activity must not leak.",
        )
        self.create_ai_usage(foreign, foreign_owner, "dashboard-usage-b")

        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        summary = response.data["summary"]
        self.assertEqual(summary["total_opportunities"], 3)
        self.assertEqual(summary["total_asking_price_pipeline"], "2900000.00")
        self.assertEqual(
            summary["approved_project_cost"],
            f"{scenario.total_project_cost:.2f}",
        )
        self.assertEqual(
            summary["approved_projected_profit"],
            f"{scenario.projected_profit:.2f}",
        )
        self.assertEqual(summary["pending_approval_count"], 1)
        self.assertEqual(summary["overdue_task_count"], 1)
        self.assertEqual(summary["ai_analyses_used"], 1)
        self.assertEqual(summary["ai_allowance_remaining"], 99)
        stage_counts = {
            bucket["sequence"]: bucket["count"]
            for bucket in response.data["opportunities_by_stage"]
        }
        self.assertEqual(stage_counts[3], 1)
        self.assertEqual(stage_counts[4], 1)
        self.assertEqual(stage_counts[9], 1)
        self.assertEqual(sum(stage_counts.values()), 3)
        status_counts = {
            bucket["status"]: bucket["count"]
            for bucket in response.data["opportunities_by_status"]
        }
        self.assertEqual(status_counts[Opportunity.Status.ACTIVE], 2)
        self.assertEqual(status_counts[Opportunity.Status.COMPLETED], 1)
        self.assertEqual(status_counts[Opportunity.Status.ARCHIVED], 0)
        self.assertEqual(
            response.data["pending_approvals"][0]["id"],
            str(pending.pk),
        )
        self.assertEqual(
            response.data["overdue_tasks"][0]["id"],
            str(overdue.pk),
        )
        self.assertTrue(response.data["recent_activity"])
        self.assertTrue(
            any(
                event["event_type"] == "opportunity.created"
                for event in response.data["recent_activity"]
            )
        )
        active_opportunity_ids = {
            str(approved_opportunity.pk),
            str(pending_opportunity.pk),
            str(completed.pk),
        }
        self.assertTrue(
            all(
                event["opportunity_id"] in active_opportunity_ids
                and event["opportunity_name"]
                for event in response.data["recent_activity"]
            )
        )
        serialized = str(response.data)
        self.assertNotIn("Archived Secret", serialized)
        self.assertNotIn("Foreign Secret", serialized)
        self.assertNotIn("Foreign activity must not leak", serialized)

    def test_stale_finance_approval_is_excluded_from_approved_totals(self):
        opportunity = self.create_opportunity(name="Stale Finance")
        scenario = self.create_selected_sell_scenario(opportunity, approve=True)
        approval = Approval.objects.get(financial_scenario=scenario)
        approval.stale_at = timezone.now()
        approval.staled_by = self.owner
        approval.stale_reason = "Assumptions changed."
        approval.save(
            update_fields=["stale_at", "staled_by", "stale_reason"]
        )

        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["summary"]["approved_project_cost"],
            "0.00",
        )
        self.assertEqual(
            response.data["summary"]["approved_projected_profit"],
            "0.00",
        )

    def test_finance_approval_with_material_digest_mismatch_is_excluded(self):
        opportunity = self.create_opportunity(name="Changed Finance Inputs")
        scenario = self.create_selected_sell_scenario(opportunity, approve=True)
        Parcel.objects.filter(opportunity=opportunity).update(
            asking_price="1750000.00"
        )

        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["summary"]["approved_project_cost"],
            "0.00",
        )
        self.assertEqual(
            response.data["summary"]["approved_projected_profit"],
            "0.00",
        )

    def test_only_latest_finance_approval_is_authoritative_for_totals(self):
        opportunity = self.create_opportunity(name="Resubmitted Finance")
        scenario = self.create_selected_sell_scenario(opportunity, approve=True)
        approved = Approval.objects.get(financial_scenario=scenario)
        Approval.objects.create(
            organization=self.organization,
            opportunity=opportunity,
            stage_record=approved.stage_record,
            financial_scenario=scenario,
            attempt=approved.attempt + 1,
            material_digest=approved.material_digest,
            requested_by=self.owner,
        )

        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["summary"]["approved_project_cost"],
            "0.00",
        )
        self.assertEqual(
            response.data["summary"]["approved_projected_profit"],
            "0.00",
        )

    def test_dashboard_excludes_malformed_cross_tenant_related_rows(self):
        local_opportunity = self.create_opportunity(name="Local Opportunity")
        self.move_to_stage(local_opportunity, 3)
        local_stage = local_opportunity.stages.get(sequence=3)

        foreign_owner = verified_user("malformed-foreign@example.com")
        foreign_org = workspace_for(foreign_owner, "Malformed Foreign")
        foreign_opportunity = Opportunity.objects.create(
            organization=foreign_org,
            name="Foreign Opportunity Secret",
            created_by=foreign_owner,
            owner=foreign_owner.membership,
        )
        self.move_to_stage(foreign_opportunity, 3)
        foreign_stage = foreign_opportunity.stages.get(sequence=3)
        StageRecord.objects.filter(pk=foreign_stage.pk).update(
            name="Foreign Stage Secret"
        )
        foreign_stage.refresh_from_db()

        Task.objects.bulk_create(
            [
                Task(
                    organization=self.organization,
                    opportunity=foreign_opportunity,
                    title="Foreign Opportunity Task Secret",
                    created_by=self.owner,
                    assignee=foreign_owner.membership,
                    due_at=timezone.now() - timedelta(hours=2),
                ),
                Task(
                    organization=self.organization,
                    opportunity=local_opportunity,
                    title="Foreign Assignee Task Secret",
                    created_by=self.owner,
                    assignee=foreign_owner.membership,
                    due_at=timezone.now() - timedelta(hours=1),
                ),
            ]
        )
        Approval.objects.bulk_create(
            [
                Approval(
                    organization=self.organization,
                    opportunity=foreign_opportunity,
                    stage_record=foreign_stage,
                    attempt=1,
                    material_digest="d" * 64,
                    requested_by=self.owner,
                ),
                Approval(
                    organization=self.organization,
                    opportunity=local_opportunity,
                    stage_record=local_stage,
                    attempt=1,
                    material_digest="e" * 64,
                    requested_by=foreign_owner,
                ),
            ]
        )

        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["summary"]["pending_approval_count"], 0)
        self.assertEqual(response.data["summary"]["overdue_task_count"], 0)
        self.assertEqual(response.data["pending_approvals"], [])
        self.assertEqual(response.data["overdue_tasks"], [])
        serialized = str(response.data)
        self.assertNotIn("Foreign Opportunity Secret", serialized)
        self.assertNotIn("Foreign Stage Secret", serialized)
        self.assertNotIn("Foreign Opportunity Task Secret", serialized)
        self.assertNotIn("Foreign Assignee Task Secret", serialized)
        self.assertNotIn(foreign_owner.email, serialized)

    def test_selected_draft_and_unselected_approved_scenarios_are_excluded(self):
        opportunity = self.create_opportunity(name="Scenario Basis")
        draft = self.create_selected_sell_scenario(opportunity)
        draft_response = self.client.get(reverse("dashboard"))
        self.assertEqual(
            draft_response.data["summary"]["approved_project_cost"],
            "0.00",
        )

        submitted = self.client.post(
            reverse("financial-scenario-submit", args=[draft.pk]),
            {},
            format="json",
        )
        self.assertEqual(submitted.status_code, status.HTTP_200_OK)
        approved = self.client.post(
            reverse("financial-scenario-approve", args=[draft.pk]),
            {"confirm_self_approval": True},
            format="json",
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK)
        included = self.client.get(reverse("dashboard"))
        self.assertNotEqual(
            included.data["summary"]["approved_project_cost"],
            "0.00",
        )

        Opportunity.objects.filter(pk=opportunity.pk).update(
            selected_financial_scenario=None
        )
        unselected = self.client.get(reverse("dashboard"))
        self.assertEqual(
            unselected.data["summary"]["approved_project_cost"],
            "0.00",
        )

    def test_viewer_can_read_dashboard(self):
        self.create_opportunity(name="Viewer Visible")
        self.client.force_authenticate(self.viewer)
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["summary"]["total_opportunities"], 1)


class OpportunitySearchApiTests(StepEightTestMixin, APITestCase):
    def setUp(self):
        self.owner = verified_user("search-owner@example.com")
        self.organization = workspace_for(self.owner, "Search Workspace")
        self.owner_membership = self.owner.membership
        self.team_user = verified_user(
            "assigned.analyst@example.com",
            first_name="Avery",
            last_name="Underwriter",
        )
        self.team_membership = Membership.objects.create(
            organization=self.organization,
            user=self.team_user,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.viewer = verified_user("search-viewer@example.com")
        self.viewer_membership = Membership.objects.create(
            organization=self.organization,
            user=self.viewer,
            role=Membership.Role.VIEWER,
        )
        self.foreign_owner = verified_user("foreign-search@example.com")
        self.foreign_org = workspace_for(
            self.foreign_owner,
            "Foreign Search",
        )
        self.client.force_authenticate(self.owner)
        self.target = self.create_opportunity(
            name="Alpha Opportunity",
            code="alpha-001",
            parcel_name="Prairie Parcel",
            target_date=date(2030, 6, 15),
            owner=self.team_membership,
            assigned=[self.team_membership],
            address="4800 Juniper Boulevard",
            city="Mesa",
            state="AZ",
            county="Maricopa",
            parcel_number="APN-ALPHA-77",
            asking_price="3000000.00",
        )
        self.scenario = self.create_selected_sell_scenario(self.target)
        self.decoy = self.create_opportunity(
            name="Beta Opportunity",
            code="BETA-002",
            parcel_name="Canyon Parcel",
            target_date=date(2031, 7, 20),
            address="20 Beta Street",
            city="Austin",
            state="TX",
            county="Travis",
            parcel_number="APN-BETA-88",
            asking_price="1000000.00",
        )

    def search(self, params=None, *, user=None):
        if user:
            self.client.force_authenticate(user)
        return self.client.get(
            reverse("opportunity-search"),
            params or {},
        )

    def result_ids(self, response):
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return {item["id"] for item in response.data["results"]}

    def test_search_matches_every_supported_text_field(self):
        searches = [
            "Alpha Opportunity",
            "alpha-001",
            "Prairie Parcel",
            "Juniper Boulevard",
            "APN-ALPHA-77",
            "Mesa",
            "Maricopa",
            "assigned.analyst",
            "Avery",
            "Underwriter",
            "Avery Underwriter",
        ]
        for term in searches:
            with self.subTest(term=term):
                response = self.search({"q": term})
                self.assertEqual(
                    self.result_ids(response),
                    {str(self.target.pk)},
                )

    def test_combined_filters_use_selected_strategy_and_member_ids(self):
        response = self.search(
            {
                "q": "Alpha",
                "stage": "4",
                "status": "active",
                "strategy": "sell",
                "state": "AZ",
                "county": "maricopa",
                "owner": str(self.team_membership.pk),
                "assigned": str(self.team_membership.pk),
                "approval_state": "editing",
                "target_from": "2030-01-01",
                "target_to": "2030-12-31",
                "archive_state": "active",
            }
        )
        self.assertEqual(self.result_ids(response), {str(self.target.pk)})
        result = response.data["results"][0]
        self.assertEqual(result["selected_strategy"], "sell")
        self.assertEqual(result["approval_state"], "editing")
        self.assertEqual(result["owner"], self.team_membership.pk)
        self.assertEqual(
            result["assigned_members"],
            [self.team_membership.pk],
        )

    def test_archived_records_require_an_explicit_archive_filter(self):
        self.decoy.status = Opportunity.Status.ARCHIVED
        self.decoy.save(update_fields=["status", "updated_at"])
        default = self.search({"q": "Beta"})
        self.assertEqual(default.data["count"], 0)
        archived = self.search(
            {"q": "Beta", "archive_state": "archived"}
        )
        self.assertEqual(
            self.result_ids(archived),
            {str(self.decoy.pk)},
        )
        included = self.search({"archive_state": "all"})
        self.assertIn(str(self.decoy.pk), self.result_ids(included))

    def test_created_and_target_date_ranges_are_inclusive_and_validated(self):
        Opportunity.objects.filter(pk=self.target.pk).update(
            created_at=timezone.now() - timedelta(days=10)
        )
        Opportunity.objects.filter(pk=self.decoy.pk).update(
            created_at=timezone.now() - timedelta(days=1)
        )
        target_day = (timezone.now() - timedelta(days=10)).date()
        response = self.search(
            {
                "created_from": target_day.isoformat(),
                "created_to": target_day.isoformat(),
            }
        )
        self.assertEqual(self.result_ids(response), {str(self.target.pk)})
        invalid = self.search(
            {
                "target_from": "2031-01-01",
                "target_to": "2030-01-01",
            }
        )
        self.assertEqual(invalid.status_code, status.HTTP_400_BAD_REQUEST)

    def test_created_date_filter_uses_workspace_local_calendar_boundaries(self):
        self.organization.timezone_name = "America/Los_Angeles"
        self.organization.save(update_fields=["timezone_name", "updated_at"])
        workspace_timezone = ZoneInfo("America/Los_Angeles")
        late_local = self.create_opportunity(name="Late Local Day")
        next_local_day = self.create_opportunity(name="Next Local Day")

        timestamps = {
            self.target.pk: datetime(
                2030,
                1,
                15,
                0,
                15,
                tzinfo=workspace_timezone,
            ).astimezone(datetime_timezone.utc),
            self.decoy.pk: datetime(
                2030,
                1,
                14,
                23,
                45,
                tzinfo=workspace_timezone,
            ).astimezone(datetime_timezone.utc),
            late_local.pk: datetime(
                2030,
                1,
                15,
                23,
                45,
                tzinfo=workspace_timezone,
            ).astimezone(datetime_timezone.utc),
            next_local_day.pk: datetime(
                2030,
                1,
                16,
                0,
                15,
                tzinfo=workspace_timezone,
            ).astimezone(datetime_timezone.utc),
        }
        for opportunity_id, created_at in timestamps.items():
            Opportunity.objects.filter(pk=opportunity_id).update(
                created_at=created_at
            )

        response = self.search(
            {
                "created_from": "2030-01-15",
                "created_to": "2030-01-15",
            }
        )
        self.assertEqual(
            self.result_ids(response),
            {str(self.target.pk), str(late_local.pk)},
        )

    def test_created_to_accepts_the_largest_supported_calendar_date(self):
        response = self.search({"created_to": "9999-12-31"})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            self.result_ids(response),
            {str(self.target.pk), str(self.decoy.pk)},
        )

    def test_allowed_ordering_is_deterministic_and_unsupported_is_rejected(self):
        for field in (
            "name",
            "asking_price",
            "created_at",
            "updated_at",
            "current_stage",
            "target_date",
        ):
            for prefix in ("", "-"):
                with self.subTest(ordering=f"{prefix}{field}"):
                    response = self.search(
                        {"ordering": f"{prefix}{field}"}
                    )
                    self.assertEqual(
                        response.status_code,
                        status.HTTP_200_OK,
                        response.data,
                    )
        ascending = self.search({"ordering": "asking_price"})
        self.assertEqual(
            [item["id"] for item in ascending.data["results"]],
            [str(self.decoy.pk), str(self.target.pk)],
        )
        null_values = self.create_opportunity(
            name="Null Sort Values",
            asking_price=None,
        )
        for ordering in (
            "asking_price",
            "-asking_price",
            "target_date",
            "-target_date",
        ):
            with self.subTest(nulls_last=ordering):
                ordered = self.search({"ordering": ordering})
                self.assertEqual(
                    ordered.data["results"][-1]["id"],
                    str(null_values.pk),
                )
        rejected = self.search({"ordering": "projected_profit"})
        self.assertEqual(rejected.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ordering", rejected.data)

    def test_pagination_uses_fixed_pages_without_duplicates_or_omissions(self):
        expected_ids = set()
        for index in range(25):
            opportunity = Opportunity.objects.create(
                organization=self.organization,
                name="Paged Opportunity",
                created_by=self.owner,
                owner=self.owner_membership,
            )
            Parcel.objects.create(
                opportunity=opportunity,
                address_line1=f"{index} Page Street",
                city="Austin",
                state="TX",
                postal_code="78701",
            )
            expected_ids.add(str(opportunity.pk))
        pages = [
            self.search({"q": "Paged", "ordering": "name", "page": page})
            for page in (1, 2, 3)
        ]
        self.assertEqual([page.data["page_size"] for page in pages], [12] * 3)
        self.assertEqual([len(page.data["results"]) for page in pages], [12, 12, 1])
        ids_by_page = [
            {item["id"] for item in page.data["results"]}
            for page in pages
        ]
        self.assertFalse(ids_by_page[0] & ids_by_page[1])
        self.assertFalse(ids_by_page[1] & ids_by_page[2])
        self.assertEqual(set().union(*ids_by_page), expected_ids)
        self.assertEqual(pages[0].data["next"], 2)
        self.assertIsNone(pages[0].data["previous"])
        self.assertEqual(pages[2].data["previous"], 2)
        self.assertIsNone(pages[2].data["next"])

    def test_current_stage_approval_state_filter(self):
        pending_opportunity = self.create_opportunity(name="Needs Approval")
        approval = self.create_pending_stage_approval(
            pending_opportunity,
            self.owner,
        )
        requested = self.search({"approval_state": "requested"})
        self.assertIn(str(pending_opportunity.pk), self.result_ids(requested))
        self.assertNotIn(str(self.target.pk), self.result_ids(requested))
        approval.stale_at = timezone.now()
        approval.staled_by = self.owner
        approval.stale_reason = "Inputs changed."
        approval.save(
            update_fields=["stale_at", "staled_by", "stale_reason"]
        )
        stale = self.search({"approval_state": "stale"})
        self.assertEqual(
            self.result_ids(stale),
            {str(pending_opportunity.pk)},
        )

    def test_ineffective_raw_ai_approval_is_reported_and_filtered_as_editing(self):
        opportunity = self.create_opportunity(name="Legacy AI Approval")
        self.move_to_stage(opportunity, 2)
        stage = opportunity.stages.get(sequence=2)
        Approval.objects.bulk_create(
            [
                Approval(
                    organization=self.organization,
                    opportunity=opportunity,
                    stage_record=stage,
                    attempt=1,
                    material_digest="f" * 64,
                    status=Approval.Status.APPROVED,
                    requested_by=self.owner,
                )
            ]
        )

        response = self.search({"q": "Legacy AI Approval"})
        self.assertEqual(self.result_ids(response), {str(opportunity.pk)})
        self.assertEqual(response.data["results"][0]["approval_state"], "editing")

        approved = self.search(
            {
                "q": "Legacy AI Approval",
                "approval_state": "approved",
            }
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK)
        self.assertEqual(approved.data["count"], 0)

        editing = self.search(
            {
                "q": "Legacy AI Approval",
                "approval_state": "editing",
            }
        )
        self.assertEqual(self.result_ids(editing), {str(opportunity.pk)})

    def test_finance_digest_mismatch_is_reported_and_filtered_as_editing(self):
        opportunity = self.create_opportunity(name="Changed Finance Search")
        self.create_selected_sell_scenario(opportunity, approve=True)
        Parcel.objects.filter(opportunity=opportunity).update(
            asking_price="1650000.00"
        )

        response = self.search({"q": "Changed Finance Search"})
        self.assertEqual(self.result_ids(response), {str(opportunity.pk)})
        self.assertEqual(response.data["results"][0]["approval_state"], "editing")

        approved = self.search(
            {
                "q": "Changed Finance Search",
                "approval_state": "approved",
            }
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK)
        self.assertEqual(approved.data["count"], 0)

        editing = self.search(
            {
                "q": "Changed Finance Search",
                "approval_state": "editing",
            }
        )
        self.assertEqual(self.result_ids(editing), {str(opportunity.pk)})

    def test_viewer_access_and_complete_workspace_isolation(self):
        foreign = Opportunity.objects.create(
            organization=self.foreign_org,
            name="Workspace B Confidential",
            created_by=self.foreign_owner,
            owner=self.foreign_owner.membership,
        )
        Parcel.objects.create(
            opportunity=foreign,
            name="Foreign Parcel",
            address_line1="99 Private Street",
            city="Boston",
            state="MA",
            postal_code="02108",
        )
        viewer_result = self.search(
            {"q": "Alpha"},
            user=self.viewer,
        )
        self.assertEqual(
            self.result_ids(viewer_result),
            {str(self.target.pk)},
        )
        no_leak = self.search(
            {"q": "Workspace B Confidential"},
            user=self.owner,
        )
        self.assertEqual(no_leak.data["count"], 0)
        self.assertNotIn("Workspace B Confidential", str(no_leak.data))

    def test_malformed_owner_assignment_and_scenario_links_fail_closed(self):
        foreign_membership = self.foreign_owner.membership
        Opportunity.objects.filter(pk=self.target.pk).update(
            owner=foreign_membership,
        )
        OpportunityAssignment.objects.bulk_create(
            [
                OpportunityAssignment(
                    organization=self.organization,
                    opportunity=self.target,
                    membership=foreign_membership,
                )
            ]
        )
        Opportunity.objects.filter(pk=self.decoy.pk).update(
            selected_financial_scenario=self.scenario,
        )

        target_response = self.search({"q": "Alpha Opportunity"})
        self.assertEqual(
            self.result_ids(target_response),
            {str(self.target.pk)},
        )
        target_result = target_response.data["results"][0]
        self.assertIsNone(target_result["owner"])
        self.assertIsNone(target_result["owner_details"])
        self.assertNotIn(
            foreign_membership.pk,
            target_result["assigned_members"],
        )
        self.assertNotIn(
            self.foreign_owner.email,
            str(target_result),
        )

        detail = self.client.get(
            reverse("opportunity-detail", args=[self.target.pk])
        )
        self.assertEqual(detail.status_code, status.HTTP_200_OK, detail.data)
        self.assertIsNone(detail.data["owner"])
        self.assertIsNone(detail.data["owner_details"])
        self.assertNotIn(
            foreign_membership.pk,
            detail.data["assigned_members"],
        )
        self.assertNotIn(self.foreign_owner.email, str(detail.data))

        decoy_response = self.search({"q": "Beta Opportunity"})
        self.assertEqual(
            self.result_ids(decoy_response),
            {str(self.decoy.pk)},
        )
        decoy_result = decoy_response.data["results"][0]
        self.assertIsNone(decoy_result["selected_financial_scenario"])
        self.assertIsNone(decoy_result["selected_strategy"])
        strategy_filter = self.search(
            {
                "q": "Beta Opportunity",
                "strategy": FinancialScenario.Strategy.SELL,
            }
        )
        self.assertEqual(strategy_filter.status_code, status.HTTP_200_OK)
        self.assertEqual(strategy_filter.data["count"], 0)

    def test_team_member_can_read_dashboard_and_search(self):
        self.client.force_authenticate(self.team_user)
        dashboard = self.client.get(reverse("dashboard"))
        self.assertEqual(dashboard.status_code, status.HTTP_200_OK)
        response = self.search({"q": "Alpha"})
        self.assertEqual(
            self.result_ids(response),
            {str(self.target.pk)},
        )

    def test_only_confirmed_cross_workspace_member_filters_are_audited(self):
        foreign_membership = self.foreign_owner.membership
        malformed = self.search({"owner": "not-a-uuid"})
        nonexistent = self.search(
            {"owner": "00000000-0000-0000-0000-000000000000"}
        )
        self.assertEqual(malformed.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(nonexistent.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(malformed.data, nonexistent.data)
        self.assertFalse(
            AuditEvent.objects.filter(
                organization=self.organization,
                event_type="opportunity.filter_blocked",
            ).exists()
        )

        foreign = self.search({"owner": str(foreign_membership.pk)})
        self.assertEqual(foreign.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(foreign.data, malformed.data)
        audits = list(
            AuditEvent.objects.filter(
                organization=self.organization,
                event_type="opportunity.filter_blocked",
            )
        )
        self.assertEqual(len(audits), 1)
        self.assertEqual(audits[0].object_id, "filter")
        self.assertNotIn("foreign", str(audits[0].metadata).lower())
        self.assertEqual(audits[0].metadata["filter"], "owner")

    def test_invalid_filters_and_pages_are_rejected(self):
        invalid_cases = [
            {"stage": "10"},
            {"status": "unknown"},
            {"strategy": "hold"},
            {"state": "ZZ"},
            {"approval_state": "pending"},
            {"archive_state": "hidden"},
            {"created_from": "not-a-date"},
            {"page": "0"},
            {"page": "999"},
        ]
        for params in invalid_cases:
            with self.subTest(params=params):
                response = self.search(params)
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                    response.data,
                )


class OpportunitySearchModelTests(StepEightTestMixin, APITestCase):
    def setUp(self):
        self.owner = verified_user("model-owner@example.com")
        self.organization = workspace_for(self.owner, "Model Workspace")
        self.owner_membership = self.owner.membership
        self.member_user = verified_user("model-member@example.com")
        self.member = Membership.objects.create(
            organization=self.organization,
            user=self.member_user,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.foreign_user = verified_user("model-foreign@example.com")
        self.foreign_org = workspace_for(self.foreign_user, "Model Foreign")
        self.client.force_authenticate(self.owner)

    def test_code_normalization_defaults_and_parcel_name_default(self):
        opportunity = self.create_opportunity(
            name="Default Metadata",
            code=" custom-code ",
        )
        self.assertEqual(opportunity.code, "CUSTOM-CODE")
        self.assertEqual(opportunity.owner, self.owner_membership)
        self.assertEqual(opportunity.parcel.name, opportunity.name)
        generated = self.create_opportunity(name="Generated Code")
        self.assertTrue(generated.code.startswith("OPP-"))
        self.assertEqual(generated.code, generated.code.upper())

    def test_database_code_collision_returns_safe_validation_error(self):
        self.create_opportunity(
            name="Existing Code",
            code="RACE-CODE",
        )
        payload = parcel_payload(name="Concurrent Code")
        payload["code"] = "RACE-CODE"
        with patch(
            "core.serializers.OpportunitySerializer.validate_code",
            return_value="RACE-CODE",
        ):
            response = self.client.post(
                reverse("opportunity-list"),
                payload,
                format="json",
            )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
            response.data,
        )
        self.assertEqual(
            response.data["code"][0],
            "Opportunity code is already in use.",
        )
        self.assertEqual(
            Opportunity.objects.filter(code="RACE-CODE").count(),
            1,
        )

    def test_cross_workspace_and_inactive_owner_or_assignment_are_rejected(self):
        opportunity = self.create_opportunity(name="Tenant Validation")
        opportunity.owner = self.foreign_user.membership
        with self.assertRaises(DjangoValidationError):
            opportunity.save()
        with self.assertRaises(DjangoValidationError):
            OpportunityAssignment.objects.create(
                organization=self.organization,
                opportunity=opportunity,
                membership=self.foreign_user.membership,
            )
        self.member_user.is_active = False
        self.member_user.save(update_fields=["is_active"])
        opportunity.owner = self.member
        with self.assertRaises(DjangoValidationError):
            opportunity.save()
        with self.assertRaises(DjangoValidationError):
            OpportunityAssignment.objects.create(
                organization=self.organization,
                opportunity=opportunity,
                membership=self.member,
            )

    def test_api_rejects_cross_workspace_owner_and_assignment(self):
        payload = parcel_payload(name="Cross Workspace API")
        payload["owner"] = str(self.foreign_user.membership.pk)
        owner_response = self.client.post(
            reverse("opportunity-list"),
            payload,
            format="json",
        )
        self.assertEqual(
            owner_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        payload.pop("owner")
        payload["assigned_members"] = [
            str(self.foreign_user.membership.pk)
        ]
        assignment_response = self.client.post(
            reverse("opportunity-list"),
            payload,
            format="json",
        )
        self.assertEqual(
            assignment_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertFalse(
            Opportunity.objects.filter(name="Cross Workspace API").exists()
        )

    def test_duplicate_assignment_ids_are_deduplicated_on_create_and_patch(self):
        payload = parcel_payload(name="Duplicate Create")
        payload["assigned_members"] = [
            str(self.member.pk),
            str(self.member.pk),
        ]
        created = self.client.post(
            reverse("opportunity-list"),
            payload,
            format="json",
        )
        self.assertEqual(
            created.status_code,
            status.HTTP_201_CREATED,
            created.data,
        )
        created_opportunity = Opportunity.objects.get(pk=created.data["id"])
        self.assertEqual(created_opportunity.member_assignments.count(), 1)

        patch_target = self.create_opportunity(name="Duplicate Patch")
        patched = self.client.patch(
            reverse("opportunity-detail", args=[patch_target.pk]),
            {
                "assigned_members": [
                    str(self.member.pk),
                    str(self.member.pk),
                ]
            },
            format="json",
        )
        self.assertEqual(
            patched.status_code,
            status.HTTP_200_OK,
            patched.data,
        )
        self.assertEqual(patch_target.member_assignments.count(), 1)
        self.assertEqual(
            patched.data["assigned_members"],
            [self.member.pk],
        )

    def test_inactive_unchanged_owner_does_not_freeze_opportunity_lifecycle(self):
        opportunity = self.create_opportunity(
            name="Deactivated Owner",
            owner=self.member,
        )
        self.member_user.is_active = False
        self.member_user.save(update_fields=["is_active"])

        updated = self.client.patch(
            reverse("opportunity-detail", args=[opportunity.pk]),
            {"name": "Still Editable"},
            format="json",
        )
        self.assertEqual(
            updated.status_code,
            status.HTTP_200_OK,
            updated.data,
        )
        advanced = self.client.post(
            reverse("opportunity-advance", args=[opportunity.pk]),
            {"from_stage": 1},
            format="json",
        )
        self.assertEqual(
            advanced.status_code,
            status.HTTP_200_OK,
            advanced.data,
        )
        archived = self.client.delete(
            reverse("opportunity-detail", args=[opportunity.pk])
        )
        self.assertEqual(
            archived.status_code,
            status.HTTP_204_NO_CONTENT,
        )
        opportunity.refresh_from_db()
        self.assertEqual(opportunity.status, Opportunity.Status.ARCHIVED)
        self.assertEqual(opportunity.owner_id, self.member.pk)

    def test_member_removal_cascades_assignment_and_clears_owner(self):
        opportunity = self.create_opportunity(
            name="Offboarding",
            owner=self.member,
            assigned=[self.member],
        )
        self.assertEqual(opportunity.member_assignments.count(), 1)
        self.member.delete()
        opportunity.refresh_from_db()
        self.assertIsNone(opportunity.owner_id)
        self.assertEqual(opportunity.member_assignments.count(), 0)
