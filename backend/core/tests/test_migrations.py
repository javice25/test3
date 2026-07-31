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
    migrate_to = [
        (
            "core",
            "0013_corrected_development_lifecycle",
        )
    ]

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
        Approval = apps.get_model("core", "Approval")
        AuditEvent = apps.get_model("core", "AuditEvent")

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
        legacy_approval = Approval.objects.create(
            organization=organization,
            opportunity_id=self.reset_opportunity_id,
            stage_record=reset_stages[2],
            attempt=1,
            material_digest="a" * 64,
            status="approved",
            requested_by=user,
            decided_by=user,
            decided_at=completed_at,
            comment="Legacy owner approval.",
            self_approval_confirmed=True,
        )
        self.legacy_approval_id = legacy_approval.pk
        legacy_audit = AuditEvent.objects.create(
            organization=organization,
            actor=user,
            event_type="approval.approved",
            object_type="core.approval",
            object_id=str(legacy_approval.pk),
            description="Legacy approval audit.",
            metadata={"legacy": True},
        )
        self.legacy_audit_id = legacy_audit.pk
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
        AIAnalysis = self.apps.get_model("core", "AIAnalysis")
        Document = self.apps.get_model("core", "Document")
        Comment = self.apps.get_model("core", "Comment")
        Notification = self.apps.get_model("core", "Notification")
        Task = self.apps.get_model("core", "Task")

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
            StageRecord.objects.filter(
                opportunity_id=opportunity.pk,
                is_legacy=False,
            ).order_by("sequence")
        )
        self.assertEqual(len(stages), 9)
        self.assertEqual(
            [stage.status for stage in stages],
            ["completed", "current", *["locked"] * 7],
        )
        for stage in stages:
            if stage.key == "entitlements_design_approvals":
                self.assertIn("lifecycle_compatibility", stage.data)
                continue
            snapshot = self.stage_snapshot[stage.pk]
            if stage.key == "sell_or_rent":
                active_data = dict(stage.data)
                self.assertIn("legacy_manage_assets", active_data)
                active_data.pop("legacy_manage_assets")
                self.assertEqual(active_data, snapshot["data"])
            else:
                self.assertEqual(stage.data, snapshot["data"])
        legacy_manage = StageRecord.objects.get(
            opportunity_id=opportunity.pk,
            is_legacy=True,
        )
        self.assertEqual(legacy_manage.key, "legacy_manage_assets")
        self.assertEqual(
            legacy_manage.data,
            self.stage_snapshot[legacy_manage.pk]["data"],
        )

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
        legacy_approval = Approval.objects.get(pk=self.legacy_approval_id)
        self.assertEqual(legacy_approval.opportunity_id, opportunity.pk)
        self.assertEqual(legacy_approval.stage_record.sequence, 2)
        self.assertEqual(legacy_approval.attempt, 1)
        self.assertEqual(legacy_approval.status, "approved")
        self.assertIsNone(legacy_approval.stale_at)
        self.assertIsNone(legacy_approval.ai_analysis_id)
        self.assertFalse(
            AIAnalysis.objects.filter(opportunity_id=opportunity.pk).exists()
        )
        self.assertFalse(Document.objects.exists())
        self.assertFalse(Task.objects.exists())
        self.assertFalse(Comment.objects.exists())
        self.assertFalse(Notification.objects.exists())
        self.assertEqual(opportunity.organization.timezone_name, "UTC")

    def test_document_migration_preserves_legacy_data_without_fabricating_rows(self):
        Opportunity = self.apps.get_model("core", "Opportunity")
        Parcel = self.apps.get_model("core", "Parcel")
        StageRecord = self.apps.get_model("core", "StageRecord")
        StageTransition = self.apps.get_model("core", "StageTransition")
        Approval = self.apps.get_model("core", "Approval")
        Document = self.apps.get_model("core", "Document")
        Comment = self.apps.get_model("core", "Comment")
        Notification = self.apps.get_model("core", "Notification")
        Task = self.apps.get_model("core", "Task")
        OpportunityAssignment = self.apps.get_model(
            "core",
            "OpportunityAssignment",
        )
        ExportRecord = self.apps.get_model("core", "ExportRecord")

        self.assertEqual(Opportunity.objects.count(), 4)
        self.assertEqual(Parcel.objects.count(), 4)
        self.assertEqual(StageRecord.objects.count(), 40)
        self.assertEqual(
            StageRecord.objects.filter(is_legacy=False).count(),
            36,
        )
        self.assertEqual(
            StageRecord.objects.filter(is_legacy=True).count(),
            4,
        )
        self.assertEqual(StageTransition.objects.count(), 2)
        self.assertEqual(Approval.objects.count(), 1)
        self.assertEqual(Document.objects.count(), 0)
        self.assertEqual(Task.objects.count(), 0)
        self.assertEqual(Comment.objects.count(), 0)
        self.assertEqual(Notification.objects.count(), 0)
        self.assertEqual(OpportunityAssignment.objects.count(), 0)
        self.assertEqual(ExportRecord.objects.count(), 0)

    def test_dashboard_search_migration_backfills_without_losing_records(self):
        Opportunity = self.apps.get_model("core", "Opportunity")
        Membership = self.apps.get_model("core", "Membership")
        Parcel = self.apps.get_model("core", "Parcel")
        AuditEvent = self.apps.get_model("core", "AuditEvent")

        opportunities = list(
            Opportunity.objects.order_by("organization_id", "id")
        )
        self.assertEqual(len(opportunities), 4)
        self.assertEqual(
            len({opportunity.code for opportunity in opportunities}),
            4,
        )
        owner = Membership.objects.get(
            organization_id=self.organization_id,
            user_id=self.user_id,
        )
        for opportunity in opportunities:
            self.assertTrue(opportunity.code.startswith("OPP-"))
            self.assertEqual(opportunity.code, opportunity.code.upper())
            self.assertEqual(opportunity.owner_id, owner.pk)
            self.assertIsNone(opportunity.target_date)
            parcel = Parcel.objects.get(opportunity_id=opportunity.pk)
            self.assertEqual(parcel.name, opportunity.name)
        audit = AuditEvent.objects.get(pk=self.legacy_audit_id)
        self.assertTrue(audit.metadata["legacy"])
        self.assertEqual(
            audit.metadata["opportunity_id"],
            str(self.reset_opportunity_id),
        )

    def test_report_export_migration_is_additive_and_fabricates_no_exports(self):
        Opportunity = self.apps.get_model("core", "Opportunity")
        StageRecord = self.apps.get_model("core", "StageRecord")
        StageTransition = self.apps.get_model("core", "StageTransition")
        Approval = self.apps.get_model("core", "Approval")
        AuditEvent = self.apps.get_model("core", "AuditEvent")
        ExportRecord = self.apps.get_model("core", "ExportRecord")
        Job = self.apps.get_model("core", "Job")

        self.assertEqual(ExportRecord.objects.count(), 0)
        self.assertEqual(Opportunity.objects.count(), 4)
        self.assertEqual(StageRecord.objects.count(), 40)
        self.assertEqual(StageTransition.objects.count(), 2)
        self.assertTrue(
            Approval.objects.filter(pk=self.legacy_approval_id).exists()
        )
        self.assertTrue(
            AuditEvent.objects.filter(pk=self.legacy_audit_id).exists()
        )
        job_type_choices = {
            value
            for value, _label in Job._meta.get_field("job_type").choices
        }
        self.assertIn("csv_export", job_type_choices)
        self.assertIn("pdf_generation", job_type_choices)

    def test_all_statuses_reset_but_status_and_stage_two_boundary_are_preserved(self):
        Opportunity = self.apps.get_model("core", "Opportunity")
        StageRecord = self.apps.get_model("core", "StageRecord")

        archived = Opportunity.objects.get(pk=self.archived_opportunity_id)
        self.assertEqual(archived.current_stage, 2)
        self.assertEqual(archived.status, "archived")
        self.assertEqual(
            list(
                StageRecord.objects.filter(
                    opportunity_id=archived.pk,
                    is_legacy=False,
                )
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
                StageRecord.objects.filter(
                    opportunity_id=completed.pk,
                    is_legacy=False,
                )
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
                StageRecord.objects.filter(
                    opportunity_id=boundary.pk,
                    is_legacy=False,
                )
                .order_by("sequence")
                .values_list("status", flat=True)
            ),
            ["completed", "current", *["locked"] * 7],
        )

    def test_migrated_opportunity_requires_approval_before_advancing_again(self):
        from core.ai_services import create_ai_analysis, execute_ai_analysis_job
        from core.job_services import begin_job_attempt, complete_job
        from core.models import (
            AIAnalysis,
            Approval,
            Opportunity,
            StageRecord,
            StageTransition,
            User,
        )

        client = APIClient()
        owner = User.objects.get(pk=self.user_id)
        client.force_authenticate(owner)
        opportunity = Opportunity.objects.get(pk=self.reset_opportunity_id)
        legacy_approval = Approval.objects.get(pk=self.legacy_approval_id)
        self.assertEqual(legacy_approval.status, Approval.Status.APPROVED)
        self.assertIsNone(legacy_approval.stale_at)
        self.assertIsNone(legacy_approval.ai_analysis_id)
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
        self.assertEqual(blocked.data["code"], "ai_analysis_required")
        self.assertFalse(
            AIAnalysis.objects.filter(opportunity=opportunity).exists()
        )

        blocked_submission = client.post(
            reverse(
                "opportunity-approve-approval",
                args=[self.reset_opportunity_id, 2],
            ),
            {"confirm_self_approval": True},
            format="json",
        )
        self.assertEqual(
            blocked_submission.status_code,
            status.HTTP_409_CONFLICT,
        )
        self.assertEqual(
            blocked_submission.data["code"],
            "ai_analysis_required",
        )

        analysis, created = create_ai_analysis(
            opportunity=opportunity,
            actor=owner,
            idempotency_key="legacy-reset-deterministic-analysis",
            enqueue=False,
        )
        self.assertTrue(created)
        job = begin_job_attempt(analysis.job_id)
        execute_ai_analysis_job(job)
        complete_job(job.pk)
        analysis.refresh_from_db()
        opportunity.refresh_from_db()
        self.assertEqual(analysis.status, AIAnalysis.Status.COMPLETED)
        self.assertEqual(opportunity.selected_ai_analysis_id, analysis.id)
        legacy_approval.refresh_from_db()
        self.assertEqual(legacy_approval.status, Approval.Status.APPROVED)
        self.assertIsNotNone(legacy_approval.stale_at)
        self.assertIsNone(legacy_approval.ai_analysis_id)

        blocked_for_new_attempt = client.post(
            advance_url,
            {"from_stage": 2},
            format="json",
        )
        self.assertEqual(
            blocked_for_new_attempt.status_code,
            status.HTTP_409_CONFLICT,
        )
        self.assertEqual(
            blocked_for_new_attempt.data["code"],
            "approval_stale",
        )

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
        replacement_approval = Approval.objects.get(
            stage_record__opportunity_id=self.reset_opportunity_id,
            stage_record__sequence=2,
            attempt=2,
        )
        self.assertEqual(replacement_approval.ai_analysis_id, analysis.id)
        self.assertTrue(replacement_approval.direct_owner_decision)
        self.assertTrue(replacement_approval.material_snapshot)
        self.assertEqual(
            Approval.objects.filter(
                stage_record__opportunity_id=self.reset_opportunity_id,
                stage_record__sequence=2,
            ).count(),
            2,
        )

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
