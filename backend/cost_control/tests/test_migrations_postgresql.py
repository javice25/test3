from unittest import skipUnless

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder
from django.test import TransactionTestCase
from django.utils import timezone


@skipUnless(
    connection.vendor == "postgresql",
    "Cost-control migration coverage requires a PostgreSQL test database.",
)
class PostgreSQLCostControlInitialMigrationTests(TransactionTestCase):
    target = ("cost_control", "0001_initial")
    expected_tables = {
        "cost_control_entity",
        "cost_control_project",
        "cost_control_phase",
        "cost_control_costcode",
        "cost_control_projectcostcode",
    }

    def setUp(self):
        super().setUp()
        executor = MigrationExecutor(connection)
        self.latest_targets = executor.loader.graph.leaf_nodes()
        if self.target not in executor.loader.graph.nodes:
            self.skipTest(
                "cost_control.0001_initial has not been generated yet."
            )

        executor.migrate([("cost_control", None)])
        self.core_schema_before = self._core_schema_snapshot()
        core_apps = executor.loader.project_state(
            [("core", "0013_corrected_development_lifecycle")]
        ).apps
        self._seed_core_records(core_apps)
        self.core_pks_before = self._core_pk_snapshot(core_apps)

        executor = MigrationExecutor(connection)
        executor.migrate([self.target])
        self.apps = executor.loader.project_state([self.target]).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        if self.target in executor.loader.graph.nodes:
            # This test predates later cost-control migrations. Restore every
            # app to its current leaf so subsequent tests never inherit the
            # deliberately historical 0001 schema.
            executor.migrate(self.latest_targets)
        super().tearDown()

    @staticmethod
    def _normalize(value):
        if isinstance(value, dict):
            return tuple(
                (key, PostgreSQLCostControlInitialMigrationTests._normalize(item))
                for key, item in sorted(value.items())
            )
        if isinstance(value, (list, tuple, set, frozenset)):
            normalized = [
                PostgreSQLCostControlInitialMigrationTests._normalize(item)
                for item in value
            ]
            return tuple(sorted(normalized, key=repr))
        return str(value)

    def _core_schema_snapshot(self):
        snapshot = {}
        with connection.cursor() as cursor:
            tables = sorted(
                table
                for table in connection.introspection.table_names(cursor)
                if table.startswith("core_")
            )
            for table in tables:
                columns = tuple(
                    self._normalize(tuple(column))
                    for column in connection.introspection.get_table_description(
                        cursor,
                        table,
                    )
                )
                constraints = self._normalize(
                    connection.introspection.get_constraints(cursor, table)
                )
                snapshot[table] = {
                    "columns": columns,
                    "constraints": constraints,
                }
        return snapshot

    @staticmethod
    def _core_pk_snapshot(apps):
        snapshot = {}
        for model in apps.get_app_config("core").get_models():
            if (
                model._meta.proxy
                or not model._meta.managed
                or model._meta.auto_created
            ):
                continue
            snapshot[model._meta.label_lower] = tuple(
                sorted(
                    str(value)
                    for value in model.objects.values_list(
                        model._meta.pk.attname,
                        flat=True,
                    )
                )
            )
        return snapshot

    @staticmethod
    def _seed_core_records(apps):
        Organization = apps.get_model("core", "Organization")
        User = apps.get_model("core", "User")
        Membership = apps.get_model("core", "Membership")
        Opportunity = apps.get_model("core", "Opportunity")
        StageRecord = apps.get_model("core", "StageRecord")
        Approval = apps.get_model("core", "Approval")

        organization = Organization.objects.create(
            name="Cost Control Migration Core",
            slug="cost-control-migration-core",
        )
        user = User.objects.create(
            email="cost-control-migration@example.com",
            password="not-used-by-migration-test",
            email_verified_at=timezone.now(),
        )
        Membership.objects.create(
            organization=organization,
            user=user,
            role="owner",
        )
        opportunity = Opportunity.objects.create(
            organization=organization,
            code="CC-MIGRATION-OPPORTUNITY",
            name="Preserved Core Opportunity",
            description="Must not create a Project or change during 0001.",
            status="active",
            current_stage=1,
            created_by=user,
        )
        stage = StageRecord.objects.create(
            opportunity=opportunity,
            sequence=1,
            key="find_land",
            name="Source & Screen Land",
            status="current",
            data={"preserve": True},
            is_legacy=False,
            reached_at=timezone.now(),
        )
        Approval.objects.create(
            organization=organization,
            opportunity=opportunity,
            stage_record=stage,
            attempt=1,
            material_snapshot={"preserve": True},
            material_digest="a" * 64,
            status="approved",
            requested_by=user,
            decided_by=user,
            decided_at=timezone.now(),
            self_approval_confirmed=True,
            direct_owner_decision=False,
        )

    def _constraints(self, table):
        with connection.cursor() as cursor:
            return connection.introspection.get_constraints(cursor, table)

    def assert_unique_columns(self, table, expected_columns):
        constraints = self._constraints(table)
        matching = [
            details
            for details in constraints.values()
            if details.get("unique")
            and set(details.get("columns") or ()) == set(expected_columns)
        ]
        self.assertTrue(
            matching,
            f"{table} lacks unique constraint for {expected_columns}.",
        )

    def test_postgresql_initial_migration_is_additive_and_preserves_core(self):
        tables = set(connection.introspection.table_names())
        self.assertTrue(self.expected_tables.issubset(tables))

        for table in self.expected_tables:
            with self.subTest(primary_key=table):
                constraints = self._constraints(table)
                self.assertTrue(
                    any(
                        details.get("primary_key")
                        for details in constraints.values()
                    )
                )

        self.assert_unique_columns(
            "cost_control_entity",
            {"organization_id", "code"},
        )
        self.assert_unique_columns(
            "cost_control_project",
            {"organization_id", "code"},
        )
        self.assert_unique_columns(
            "cost_control_phase",
            {"project_id", "code"},
        )
        self.assert_unique_columns(
            "cost_control_costcode",
            {"organization_id", "code"},
        )
        self.assert_unique_columns(
            "cost_control_projectcostcode",
            {"project_id", "phase_id", "cost_code_id"},
        )
        cost_code_constraints = self._constraints(
            "cost_control_costcode"
        )
        self.assertIn(
            "cc_costcode_not_self_parent",
            cost_code_constraints,
        )
        self.assertTrue(
            cost_code_constraints["cc_costcode_not_self_parent"].get(
                "check"
            )
        )

        expected_foreign_tables = {
            "cost_control_entity": {"core_organization"},
            "cost_control_project": {
                "core_organization",
                "cost_control_entity",
            },
            "cost_control_phase": {
                "core_organization",
                "cost_control_project",
            },
            "cost_control_costcode": {
                "core_organization",
                "cost_control_costcode",
            },
            "cost_control_projectcostcode": {
                "core_organization",
                "cost_control_project",
                "cost_control_phase",
                "cost_control_costcode",
            },
        }
        for table, expected_targets in expected_foreign_tables.items():
            constraints = self._constraints(table)
            actual_targets = {
                details["foreign_key"][0]
                for details in constraints.values()
                if details.get("foreign_key")
            }
            with self.subTest(foreign_keys=table):
                self.assertTrue(expected_targets.issubset(actual_targets))

        self.assertEqual(
            self._core_schema_snapshot(),
            self.core_schema_before,
        )
        self.assertEqual(
            self._core_pk_snapshot(self.apps),
            self.core_pks_before,
        )

        Project = self.apps.get_model("cost_control", "Project")
        self.assertEqual(Project.objects.count(), 0)

        executor = MigrationExecutor(connection)
        self.assertEqual(executor.migration_plan([self.target]), [])
        executor.migrate([self.target])
        self.assertEqual(
            MigrationRecorder(connection)
            .migration_qs.filter(
                app="cost_control",
                name="0001_initial",
            )
            .count(),
            1,
        )
