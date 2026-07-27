from datetime import timedelta

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient


STAGE_DEFINITIONS = (
    (1, "find_land", "Find Land"),
    (2, "analyze_with_ai", "Analyze with AI"),
    (3, "acquire_land", "Acquire Land"),
    (4, "finance_project", "Finance Project"),
    (5, "develop_infrastructure", "Develop Infrastructure"),
    (6, "build_homes", "Build Homes"),
    (7, "sell_or_rent", "Sell or Rent"),
    (8, "manage_assets", "Manage Assets"),
    (9, "reinvest_profits", "Reinvest Profits"),
)


class ApprovalWorkflowMigrationTests(TransactionTestCase):
    migrate_from = [("core", "0003_stage_approval_workflow")]
    migrate_to = [("core", "0004_reset_pre_beta_opportunities")]

    def setUp(self):
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        old_apps = executor.loader.project_state(self.migrate_from).apps
        self.seed_pre_migration_data(old_apps)

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)
        self.apps = executor.loader.project_state(self.migrate_to).apps

    def tearDown(self):
        MigrationExecutor(connection).migrate(self.migrate_to)
        super().tearDown()

    def seed_pre_migration_data(self, apps):
        Organization = apps.get_model("core", "Organization")
        User = apps.get_model("core", "User")
        Membership = apps.get_model("core", "Membership")
        Opportunity = apps.get_model("core", "Opportunity")
        Parcel = apps.get_model("core", "Parcel")
        StageRecord = apps.get_model("core", "StageRecord")
        StageTransition = apps.get_model("core", "StageTransition")

        organization = Organization.objects.create(
            name="Legacy Development",
            slug="legacy-development",
        )
        self.organization_id = organization.pk
        user = User.objects.create(
            email="legacy-owner@example.com",
            password="not-used-by-migration-test",
            email_verified_at=timezone.now(),
        )
        self.user_id = user.pk
        Membership.objects.create(
            organization=organization,
            user=user,
            role="owner",
        )
        reached_at = timezone.now() - timedelta(days=60)
        completed_at = timezone.now() - timedelta(days=30)

        self.reset_opportunity_id = self.create_legacy_opportunity(
            Opportunity=Opportunity,
            Parcel=Parcel,
            StageRecord=StageRecord,
            organization=organization,
            user=user,
            current_stage=6,
            status="active",
            reached_at=reached_at,
            completed_at=completed_at,
            name="Legacy Active Opportunity",
        )
        self.archived_opportunity_id = self.create_legacy_opportunity(
            Opportunity=Opportunity,
            Parcel=Parcel,
            StageRecord=StageRecord,
            organization=organization,
            user=user,
            current_stage=5,
            status="archived",
            reached_at=reached_at,
            completed_at=completed_at,
            name="Legacy Archived Opportunity",
        )
        self.completed_opportunity_id = self.create_legacy_opportunity(
            Opportunity=Opportunity,
            Parcel=Parcel,
            StageRecord=StageRecord,
            organization=organization,
            user=user,
            current_stage=9,
            status="completed",
            reached_at=reached_at,
            completed_at=completed_at,
            name="Legacy Completed Opportunity",
        )
        self.boundary_opportunity_id = self.create_legacy_opportunity(
            Opportunity=Opportunity,
            Parcel=Parcel,
            StageRecord=StageRecord,
            organization=organization,
            user=user,
            current_stage=2,
            status="active",
            reached_at=reached_at,
            completed_at=completed_at,
            name="Stage Two Opportunity",
        )

        reset_stages = {
            stage.sequence: stage
            for stage in StageRecord.objects.filter(
                opportunity_id=self.reset_opportunity_id
            )
        }
        transitions = [
            StageTransition.objects.create(
                organization=organization,
                opportunity_id=self.reset_opportunity_id,
                from_stage=reset_stages[1],
                to_stage=reset_stages[2],
                performed_by=user,
                reason="Legacy forward transition",
                metadata={"source": "pre_beta", "sequence": 1},
            ),
            StageTransition.objects.create(
                organization=organization,
                opportunity_id=self.reset_opportunity_id,
                from_stage=reset_stages[2],
                to_stage=reset_stages[3],
                performed_by=user,
                reason="Legacy forward transition",
                metadata={"source": "pre_beta", "sequence": 2},
            ),
        ]
        self.transition_ids = [transition.pk for transition in transitions]
        self.stage_snapshot = {
            stage.pk: {
                "data": stage.data,
                "reached_at": stage.reached_at,
                "completed_at": stage.completed_at,
            }
            for stage in reset_stages.values()
        }

    def create_legacy_opportunity(
        self,
        *,
        Opportunity,
        Parcel,
        StageRecord,
        organization,
        user,
        current_stage,
        status,
        reached_at,
        completed_at,
        name,
    ):
        opportunity = Opportunity.objects.create(
            organization=organization,
            name=name,
            description="Preserve this legacy description.",
            status=status,
            current_stage=current_stage,
            created_by=user,
        )
        Parcel.objects.create(
            opportunity=opportunity,
            address_line1="100 Legacy Avenue",
            city="Austin",
            state="TX",
            postal_code="78701",
            parcel_number=f"LEGACY-{current_stage}",
            lot_size_acres="4.2500",
            asking_price="875000.00",
            notes="Preserve this parcel record.",
        )
        for sequence, key, stage_name in STAGE_DEFINITIONS:
            if sequence < current_stage:
                stage_status = "completed"
            elif sequence == current_stage:
                stage_status = "current"
            else:
                stage_status = "locked"
            StageRecord.objects.create(
                opportunity=opportunity,
                sequence=sequence,
                key=key,
                name=stage_name,
                status=stage_status,
                data={
                    "legacy_sequence": sequence,
                    "preserve": f"stage-{sequence}-payload",
                },
                reached_at=reached_at if sequence <= current_stage else None,
                completed_at=completed_at if sequence < current_stage else None,
            )
        return opportunity.pk

    def test_pre_beta_progress_resets_without_deleting_existing_data(self):
        Opportunity = self.apps.get_model("core", "Opportunity")
        Parcel = self.apps.get_model("core", "Parcel")
        StageRecord = self.apps.get_model("core", "StageRecord")
        StageTransition = self.apps.get_model("core", "StageTransition")
        Approval = self.apps.get_model("core", "Approval")

        opportunity = Opportunity.objects.get(pk=self.reset_opportunity_id)
        self.assertEqual(opportunity.current_stage, 2)
        self.assertEqual(opportunity.status, "active")
        self.assertEqual(
            opportunity.description,
            "Preserve this legacy description.",
        )

        parcel = Parcel.objects.get(opportunity_id=opportunity.pk)
        self.assertEqual(parcel.parcel_number, "LEGACY-6")
        self.assertEqual(parcel.notes, "Preserve this parcel record.")
        self.assertEqual(str(parcel.asking_price), "875000.00")

        stages = list(
            StageRecord.objects.filter(opportunity_id=opportunity.pk).order_by(
                "sequence"
            )
        )
        self.assertEqual(len(stages), 9)
        self.assertEqual(
            [stage.status for stage in stages],
            ["completed", "current", *["locked"] * 7],
        )
        for stage in stages:
            snapshot = self.stage_snapshot[stage.pk]
            self.assertEqual(stage.data, snapshot["data"])
            self.assertEqual(stage.reached_at, snapshot["reached_at"])
            self.assertEqual(stage.completed_at, snapshot["completed_at"])

        transitions = StageTransition.objects.filter(
            pk__in=self.transition_ids
        ).order_by("occurred_at")
        self.assertEqual(transitions.count(), 2)
        self.assertEqual(
            [transition.metadata["sequence"] for transition in transitions],
            [1, 2],
        )
        self.assertTrue(
            all(transition.approval_id is None for transition in transitions)
        )
        self.assertFalse(
            Approval.objects.filter(opportunity_id=opportunity.pk).exists()
        )

    def test_all_statuses_reset_but_status_and_stage_two_boundary_are_preserved(self):
        Opportunity = self.apps.get_model("core", "Opportunity")
        StageRecord = self.apps.get_model("core", "StageRecord")

        archived = Opportunity.objects.get(pk=self.archived_opportunity_id)
        self.assertEqual(archived.current_stage, 2)
        self.assertEqual(archived.status, "archived")
        self.assertEqual(
            list(
                StageRecord.objects.filter(opportunity_id=archived.pk)
                .order_by("sequence")
                .values_list("status", flat=True)
            ),
            ["completed", "current", *["locked"] * 7],
        )

        completed = Opportunity.objects.get(pk=self.completed_opportunity_id)
        self.assertEqual(completed.current_stage, 2)
        self.assertEqual(completed.status, "active")
        self.assertEqual(
            list(
                StageRecord.objects.filter(opportunity_id=completed.pk)
                .order_by("sequence")
                .values_list("status", flat=True)
            ),
            ["completed", "current", *["locked"] * 7],
        )

        boundary = Opportunity.objects.get(pk=self.boundary_opportunity_id)
        self.assertEqual(boundary.current_stage, 2)
        self.assertEqual(boundary.status, "active")
        self.assertEqual(
            list(
                StageRecord.objects.filter(opportunity_id=boundary.pk)
                .order_by("sequence")
                .values_list("status", flat=True)
            ),
            ["completed", "current", *["locked"] * 7],
        )

    def test_migrated_opportunity_requires_approval_before_advancing_again(self):
        from core.models import Opportunity, StageRecord, StageTransition, User

        client = APIClient()
        client.force_authenticate(User.objects.get(pk=self.user_id))
        advance_url = reverse(
            "opportunity-advance",
            args=[self.reset_opportunity_id],
        )

        blocked = client.post(
            advance_url,
            {"from_stage": 2},
            format="json",
        )
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(blocked.data["code"], "approval_required")

        submitted = client.post(
            reverse(
                "opportunity-submit-approval",
                args=[self.reset_opportunity_id, 2],
            ),
            {},
            format="json",
        )
        self.assertEqual(submitted.status_code, status.HTTP_200_OK)
        self.assertEqual(submitted.data["stages"][1]["approval_state"], "requested")

        approved = client.post(
            reverse(
                "opportunity-approve-approval",
                args=[self.reset_opportunity_id, 2],
            ),
            {"confirm_self_approval": True},
            format="json",
        )
        self.assertEqual(approved.status_code, status.HTTP_200_OK)
        self.assertEqual(approved.data["stages"][1]["approval_state"], "approved")

        advanced = client.post(
            advance_url,
            {"from_stage": 2},
            format="json",
        )
        self.assertEqual(advanced.status_code, status.HTTP_200_OK)

        opportunity = Opportunity.objects.get(pk=self.reset_opportunity_id)
        self.assertEqual(opportunity.current_stage, 3)
        stage_two = StageRecord.objects.get(
            opportunity=opportunity,
            sequence=2,
        )
        transitions = StageTransition.objects.filter(
            opportunity=opportunity,
            from_stage=stage_two,
        )
        self.assertEqual(transitions.count(), 2)
        self.assertTrue(
            transitions.filter(pk__in=self.transition_ids).exists()
        )
        self.assertTrue(
            transitions.exclude(pk__in=self.transition_ids)
            .filter(approval__isnull=False)
            .exists()
        )
