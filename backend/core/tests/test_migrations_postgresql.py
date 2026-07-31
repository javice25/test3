from collections import Counter
from datetime import timedelta
from unittest import skipUnless

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder
from django.test import TransactionTestCase
from django.utils import timezone


OLD_STAGE_DEFINITIONS = (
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


@skipUnless(
    connection.vendor == "postgresql",
    "PostgreSQL migration coverage requires a PostgreSQL test database.",
)
class PostgreSQLLifecycleMigrationTests(TransactionTestCase):
    migrate_from = [("core", "0012_acquisition_workspace")]
    migrate_to = [("core", "0013_corrected_development_lifecycle")]

    def setUp(self):
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        old_apps = executor.loader.project_state(self.migrate_from).apps
        self._seed_0012_data(old_apps)

        Opportunity = old_apps.get_model("core", "Opportunity")
        StageRecord = old_apps.get_model("core", "StageRecord")
        Approval = old_apps.get_model("core", "Approval")
        Acquisition = old_apps.get_model("core", "Acquisition")
        AcquisitionChecklistItem = old_apps.get_model(
            "core",
            "AcquisitionChecklistItem",
        )
        AcquisitionContact = old_apps.get_model(
            "core",
            "AcquisitionContact",
        )
        AcquisitionGateApproval = old_apps.get_model(
            "core",
            "AcquisitionGateApproval",
        )
        self.baseline_opportunity_ids = {
            str(value)
            for value in Opportunity.objects.values_list("id", flat=True)
        }
        self.baseline_stage_ids = {
            str(value)
            for value in StageRecord.objects.values_list("id", flat=True)
        }
        self.baseline_stage_state = {
            str(stage.pk): {
                "sequence": stage.sequence,
                "key": stage.key,
                "name": stage.name,
                "status": stage.status,
                "data": stage.data,
                "reached_at": stage.reached_at,
                "completed_at": stage.completed_at,
            }
            for stage in StageRecord.objects.all()
        }
        self.baseline_manage_stage_ids = {
            str(stage.pk)
            for stage in StageRecord.objects.filter(key="manage_assets")
        }
        self.baseline_approval_ids = {
            str(value)
            for value in Approval.objects.values_list("id", flat=True)
        }
        self.baseline_acquisition_ids = {
            str(value)
            for value in Acquisition.objects.values_list("id", flat=True)
        }
        self.baseline_checklist_ids = {
            str(value)
            for value in AcquisitionChecklistItem.objects.values_list(
                "id",
                flat=True,
            )
        }
        self.baseline_contact_ids = {
            str(value)
            for value in AcquisitionContact.objects.values_list(
                "id",
                flat=True,
            )
        }
        self.baseline_gate_ids = {
            str(value)
            for value in AcquisitionGateApproval.objects.values_list(
                "id",
                flat=True,
            )
        }

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)
        self.apps = executor.loader.project_state(self.migrate_to).apps

    def tearDown(self):
        MigrationExecutor(connection).migrate(self.migrate_to)
        super().tearDown()

    def _seed_0012_data(self, apps):
        Organization = apps.get_model("core", "Organization")
        User = apps.get_model("core", "User")
        Membership = apps.get_model("core", "Membership")
        Opportunity = apps.get_model("core", "Opportunity")
        StageRecord = apps.get_model("core", "StageRecord")
        Approval = apps.get_model("core", "Approval")
        Acquisition = apps.get_model("core", "Acquisition")
        AcquisitionChecklistItem = apps.get_model(
            "core",
            "AcquisitionChecklistItem",
        )
        AcquisitionContact = apps.get_model("core", "AcquisitionContact")
        AcquisitionGateApproval = apps.get_model(
            "core",
            "AcquisitionGateApproval",
        )

        self.original_current_stages = {}
        self.expected_current_stages = {}
        self.organization_by_opportunity = {}
        self.approval_digest_by_id = {}
        seeded = []
        for label, old_current_stage in (
            ("alpha", 6),
            ("bravo", 8),
        ):
            organization = Organization.objects.create(
                name=f"PostgreSQL Migration {label.title()}",
                slug=f"postgresql-migration-{label}",
            )
            user = User.objects.create(
                email=f"postgresql-{label}@example.com",
                password="not-used-by-migration-test",
                first_name="PostgreSQL",
                last_name=label.title(),
                email_verified_at=timezone.now(),
            )
            membership = Membership.objects.create(
                organization=organization,
                user=user,
                role="owner",
            )
            opportunity = Opportunity.objects.create(
                organization=organization,
                code=f"PG-{label.upper()}",
                name=f"PostgreSQL {label.title()} Opportunity",
                description="Seeded at migration 0012.",
                status="active",
                current_stage=old_current_stage,
                created_by=user,
                owner=membership,
            )
            reached_at = timezone.now() - timedelta(days=60)
            completed_at = timezone.now() - timedelta(days=30)
            stages = {}
            for sequence, key, name in OLD_STAGE_DEFINITIONS:
                if sequence < old_current_stage:
                    stage_status = "completed"
                elif sequence == old_current_stage:
                    stage_status = "current"
                else:
                    stage_status = "locked"
                stages[key] = StageRecord.objects.create(
                    opportunity=opportunity,
                    sequence=sequence,
                    key=key,
                    name=name,
                    status=stage_status,
                    data={
                        "tenant": label,
                        "legacy_sequence": sequence,
                    },
                    reached_at=(
                        reached_at
                        if sequence <= old_current_stage
                        else None
                    ),
                    completed_at=(
                        completed_at
                        if sequence < old_current_stage
                        else None
                    ),
                )

            material_digest = label[0] * 64
            approval = Approval.objects.create(
                organization=organization,
                opportunity=opportunity,
                stage_record=stages["analyze_with_ai"],
                attempt=1,
                material_digest=material_digest,
                status="approved",
                requested_by=user,
                decided_by=user,
                decided_at=completed_at,
                comment="Approved before migration 0013.",
                self_approval_confirmed=True,
                stale_reason="",
            )
            opportunity_id = str(opportunity.pk)
            self.original_current_stages[opportunity_id] = old_current_stage
            self.expected_current_stages[opportunity_id] = {
                6: 7,
                8: 8,
            }[old_current_stage]
            self.organization_by_opportunity[opportunity_id] = str(
                organization.pk
            )
            self.approval_digest_by_id[str(approval.pk)] = material_digest
            seeded.append(
                {
                    "organization": organization,
                    "user": user,
                    "opportunity": opportunity,
                    "stages": stages,
                    "completed_at": completed_at,
                }
            )

        primary = seeded[0]
        acquisition = Acquisition.objects.create(
            organization=primary["organization"],
            opportunity=primary["opportunity"],
            stage_record=primary["stages"]["acquire_land"],
            status="under_contract",
            notes="Preserve this acquisition.",
            special_terms="Preserve these terms.",
            created_by=primary["user"],
            updated_by=primary["user"],
        )
        AcquisitionChecklistItem.objects.create(
            organization=primary["organization"],
            opportunity=primary["opportunity"],
            acquisition=acquisition,
            item_type="title_report",
            status="complete",
            notes="Preserve this checklist item.",
            completed_by=primary["user"],
            completed_at=primary["completed_at"],
        )
        AcquisitionContact.objects.create(
            organization=primary["organization"],
            opportunity=primary["opportunity"],
            acquisition=acquisition,
            role="seller",
            name="Migration Seller",
            company="Migration Test",
            email="seller@example.com",
            phone="555-0100",
            notes="Preserve this contact.",
            created_by=primary["user"],
            updated_by=primary["user"],
        )
        AcquisitionGateApproval.objects.create(
            organization=primary["organization"],
            opportunity=primary["opportunity"],
            acquisition=acquisition,
            stage_record=primary["stages"]["acquire_land"],
            gate="offer",
            attempt=1,
            material_snapshot={"source": "migration-0012"},
            material_digest="c" * 64,
            status="approved",
            requested_by=primary["user"],
            request_comment="Seeded gate request.",
            decided_by=primary["user"],
            decided_at=primary["completed_at"],
            comment="Seeded gate decision.",
            self_approval_confirmed=True,
            stale_reason="",
        )

    def _column_names(self, table_name):
        with connection.cursor() as cursor:
            return {
                column.name
                for column in connection.introspection.get_table_description(
                    cursor,
                    table_name,
                )
            }

    def test_postgresql_forward_upgrade_preserves_and_maps_data(self):
        Opportunity = self.apps.get_model("core", "Opportunity")
        StageRecord = self.apps.get_model("core", "StageRecord")
        Approval = self.apps.get_model("core", "Approval")
        Acquisition = self.apps.get_model("core", "Acquisition")
        AcquisitionChecklistItem = self.apps.get_model(
            "core",
            "AcquisitionChecklistItem",
        )
        AcquisitionContact = self.apps.get_model(
            "core",
            "AcquisitionContact",
        )
        AcquisitionGateApproval = self.apps.get_model(
            "core",
            "AcquisitionGateApproval",
        )

        self.assertIn(
            "direct_owner_decision",
            self._column_names("core_approval"),
        )
        self.assertIn(
            "material_snapshot",
            self._column_names("core_approval"),
        )
        self.assertIn(
            "direct_owner_decision",
            self._column_names("core_acquisitiongateapproval"),
        )
        self.assertIn(
            "is_legacy",
            self._column_names("core_stagerecord"),
        )

        opportunity_ids = {
            str(value)
            for value in Opportunity.objects.values_list("id", flat=True)
        }
        stage_ids = {
            str(value)
            for value in StageRecord.objects.values_list("id", flat=True)
        }
        self.assertEqual(opportunity_ids, self.baseline_opportunity_ids)
        self.assertTrue(self.baseline_stage_ids.issubset(stage_ids))
        self.assertEqual(len(stage_ids - self.baseline_stage_ids), 2)

        entitlements = list(
            StageRecord.objects.filter(
                key="entitlements_design_approvals",
                is_legacy=False,
            )
        )
        self.assertEqual(len(entitlements), len(opportunity_ids))
        self.assertEqual(
            Counter(str(stage.opportunity_id) for stage in entitlements),
            Counter({opportunity_id: 1 for opportunity_id in opportunity_ids}),
        )
        self.assertEqual(
            {
                str(value)
                for value in StageRecord.objects.filter(
                    key="legacy_manage_assets",
                    sequence=80,
                    is_legacy=True,
                ).values_list("opportunity_id", flat=True)
            },
            opportunity_ids,
        )
        for stage_id in self.baseline_manage_stage_ids:
            legacy_manage = StageRecord.objects.get(pk=stage_id)
            self.assertEqual(legacy_manage.sequence, 80)
            self.assertEqual(legacy_manage.key, "legacy_manage_assets")
            self.assertEqual(legacy_manage.name, "Legacy Manage Assets")
            self.assertTrue(legacy_manage.is_legacy)
            self.assertEqual(
                legacy_manage.data,
                self.baseline_stage_state[stage_id]["data"],
            )

        for opportunity in Opportunity.objects.all():
            opportunity_id = str(opportunity.pk)
            self.assertEqual(
                opportunity.current_stage,
                self.expected_current_stages[opportunity_id],
            )
            current = StageRecord.objects.filter(
                opportunity=opportunity,
                status="current",
                is_legacy=False,
            )
            self.assertEqual(current.count(), 1)
            self.assertEqual(
                current.get().sequence,
                opportunity.current_stage,
            )
            self.assertEqual(
                str(opportunity.organization_id),
                self.organization_by_opportunity[opportunity_id],
            )

        self.assertEqual(
            {
                str(value)
                for value in Approval.objects.values_list("id", flat=True)
            },
            self.baseline_approval_ids,
        )
        for approval in Approval.objects.all():
            self.assertEqual(
                approval.material_snapshot["compatibility_version"],
                1,
            )
            self.assertEqual(
                approval.material_snapshot["legacy_material_digest"],
                self.approval_digest_by_id[str(approval.pk)],
            )
            self.assertFalse(approval.direct_owner_decision)
            self.assertEqual(
                approval.organization_id,
                approval.opportunity.organization_id,
            )
            self.assertEqual(
                approval.organization_id,
                approval.stage_record.opportunity.organization_id,
            )

        self.assertEqual(
            {
                str(value)
                for value in Acquisition.objects.values_list("id", flat=True)
            },
            self.baseline_acquisition_ids,
        )
        self.assertEqual(
            {
                str(value)
                for value in AcquisitionChecklistItem.objects.values_list(
                    "id",
                    flat=True,
                )
            },
            self.baseline_checklist_ids,
        )
        self.assertEqual(
            {
                str(value)
                for value in AcquisitionContact.objects.values_list(
                    "id",
                    flat=True,
                )
            },
            self.baseline_contact_ids,
        )
        self.assertEqual(
            {
                str(value)
                for value in AcquisitionGateApproval.objects.values_list(
                    "id",
                    flat=True,
                )
            },
            self.baseline_gate_ids,
        )
        acquisition = Acquisition.objects.get()
        self.assertEqual(
            acquisition.organization_id,
            acquisition.opportunity.organization_id,
        )
        self.assertEqual(
            acquisition.organization_id,
            acquisition.stage_record.opportunity.organization_id,
        )
        gate = AcquisitionGateApproval.objects.get()
        self.assertFalse(gate.direct_owner_decision)
        self.assertEqual(
            gate.material_snapshot,
            {"source": "migration-0012"},
        )
        self.assertEqual(gate.organization_id, acquisition.organization_id)
        self.assertEqual(gate.opportunity_id, acquisition.opportunity_id)
        self.assertEqual(gate.acquisition_id, acquisition.pk)
        self.assertEqual(gate.stage_record_id, acquisition.stage_record_id)
        checklist = AcquisitionChecklistItem.objects.get()
        self.assertEqual(
            checklist.organization_id,
            acquisition.organization_id,
        )
        self.assertEqual(
            checklist.opportunity_id,
            acquisition.opportunity_id,
        )
        self.assertEqual(checklist.acquisition_id, acquisition.pk)
        contact = AcquisitionContact.objects.get()
        self.assertEqual(contact.organization_id, acquisition.organization_id)
        self.assertEqual(contact.opportunity_id, acquisition.opportunity_id)
        self.assertEqual(contact.acquisition_id, acquisition.pk)

        executor = MigrationExecutor(connection)
        self.assertEqual(executor.migration_plan(self.migrate_to), [])
        before_repeat_stage_ids = stage_ids
        executor.migrate(self.migrate_to)
        repeated_apps = executor.loader.project_state(self.migrate_to).apps
        RepeatedStageRecord = repeated_apps.get_model(
            "core",
            "StageRecord",
        )
        self.assertEqual(
            {
                str(value)
                for value in RepeatedStageRecord.objects.values_list(
                    "id",
                    flat=True,
                )
            },
            before_repeat_stage_ids,
        )
        self.assertEqual(
            MigrationRecorder(connection)
            .migration_qs.filter(
                app="core",
                name="0013_corrected_development_lifecycle",
            )
            .count(),
            1,
        )

    def test_postgresql_immediate_reverse_restores_seeded_lifecycle(self):
        """Test a controlled immediate reverse, not an operational rollback.

        Reversing after post-0013 activity can delete entitlement-stage data or
        be blocked by protected references. Production rollback must use a
        separately reviewed forward recovery migration instead.
        """

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        apps = executor.loader.project_state(self.migrate_from).apps
        Opportunity = apps.get_model("core", "Opportunity")
        StageRecord = apps.get_model("core", "StageRecord")
        Approval = apps.get_model("core", "Approval")
        Acquisition = apps.get_model("core", "Acquisition")
        AcquisitionChecklistItem = apps.get_model(
            "core",
            "AcquisitionChecklistItem",
        )
        AcquisitionContact = apps.get_model("core", "AcquisitionContact")
        AcquisitionGateApproval = apps.get_model(
            "core",
            "AcquisitionGateApproval",
        )

        self.assertNotIn(
            "direct_owner_decision",
            self._column_names("core_approval"),
        )
        self.assertNotIn(
            "material_snapshot",
            self._column_names("core_approval"),
        )
        self.assertNotIn(
            "direct_owner_decision",
            self._column_names("core_acquisitiongateapproval"),
        )
        self.assertNotIn(
            "is_legacy",
            self._column_names("core_stagerecord"),
        )
        self.assertEqual(
            {
                str(value)
                for value in Opportunity.objects.values_list("id", flat=True)
            },
            self.baseline_opportunity_ids,
        )
        self.assertEqual(
            {
                str(value)
                for value in StageRecord.objects.values_list("id", flat=True)
            },
            self.baseline_stage_ids,
        )
        for stage in StageRecord.objects.all():
            expected = self.baseline_stage_state[str(stage.pk)]
            self.assertEqual(stage.sequence, expected["sequence"])
            self.assertEqual(stage.key, expected["key"])
            self.assertEqual(stage.name, expected["name"])
            self.assertEqual(stage.status, expected["status"])
            self.assertEqual(stage.data, expected["data"])
            self.assertEqual(stage.reached_at, expected["reached_at"])
            self.assertEqual(stage.completed_at, expected["completed_at"])
        self.assertFalse(
            StageRecord.objects.filter(
                key="entitlements_design_approvals",
            ).exists()
        )
        self.assertEqual(
            StageRecord.objects.filter(
                key="manage_assets",
                sequence=8,
            ).count(),
            len(self.baseline_opportunity_ids),
        )
        for opportunity in Opportunity.objects.all():
            opportunity_id = str(opportunity.pk)
            self.assertEqual(
                opportunity.current_stage,
                self.original_current_stages[opportunity_id],
            )
            current = StageRecord.objects.filter(
                opportunity=opportunity,
                status="current",
            )
            self.assertEqual(current.count(), 1)
            self.assertEqual(
                current.get().sequence,
                opportunity.current_stage,
            )
            self.assertEqual(
                str(opportunity.organization_id),
                self.organization_by_opportunity[opportunity_id],
            )
        self.assertEqual(
            {
                str(value)
                for value in Approval.objects.values_list("id", flat=True)
            },
            self.baseline_approval_ids,
        )
        self.assertEqual(
            {
                str(value)
                for value in Acquisition.objects.values_list("id", flat=True)
            },
            self.baseline_acquisition_ids,
        )
        self.assertEqual(
            {
                str(value)
                for value in AcquisitionChecklistItem.objects.values_list(
                    "id",
                    flat=True,
                )
            },
            self.baseline_checklist_ids,
        )
        self.assertEqual(
            {
                str(value)
                for value in AcquisitionContact.objects.values_list(
                    "id",
                    flat=True,
                )
            },
            self.baseline_contact_ids,
        )
        self.assertEqual(
            {
                str(value)
                for value in AcquisitionGateApproval.objects.values_list(
                    "id",
                    flat=True,
                )
            },
            self.baseline_gate_ids,
        )
        self.assertFalse(
            MigrationRecorder(connection)
            .migration_qs.filter(
                app="core",
                name="0013_corrected_development_lifecycle",
            )
            .exists()
        )
