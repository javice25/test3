from decimal import Decimal
from unittest import skipUnless

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder
from django.test import TransactionTestCase

from .test_migrations_postgresql import (
    PostgreSQLCostControlInitialMigrationTests,
)


@skipUnless(
    connection.vendor == "postgresql",
    "Living-budget migration coverage requires a PostgreSQL test database.",
)
class PostgreSQLLivingBudgetMigrationTests(TransactionTestCase):
    target = ("cost_control", "0002_living_budget")
    previous = ("cost_control", "0001_initial")
    new_tables = {
        "cost_control_projectbudget",
        "cost_control_budgetline",
    }
    foundation_tables = {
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
            self.skipTest("cost_control.0002_living_budget is not generated yet.")

        executor.migrate([self.previous])
        executor = MigrationExecutor(connection)
        self.before_apps = executor.loader.project_state([self.previous]).apps
        PostgreSQLCostControlInitialMigrationTests._seed_core_records(
            self.before_apps
        )
        self._seed_foundation_records(self.before_apps)
        self.schema_before = self._preexisting_schema_snapshot()
        self.rows_before = self._preexisting_row_snapshot(self.before_apps)
        self.assertTrue(self.new_tables.isdisjoint(self._table_names()))

        executor = MigrationExecutor(connection)
        executor.migrate([self.target])
        self.apps = executor.loader.project_state([self.target]).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        if self.target in executor.loader.graph.nodes:
            executor.migrate(self.latest_targets)
        super().tearDown()

    @staticmethod
    def _normalize(value):
        if isinstance(value, dict):
            return tuple(
                (key, PostgreSQLLivingBudgetMigrationTests._normalize(item))
                for key, item in sorted(value.items())
            )
        if isinstance(value, (list, tuple, set, frozenset)):
            normalized = [
                PostgreSQLLivingBudgetMigrationTests._normalize(item)
                for item in value
            ]
            return tuple(sorted(normalized, key=repr))
        return str(value)

    @staticmethod
    def _table_names():
        with connection.cursor() as cursor:
            return set(connection.introspection.table_names(cursor))

    def _preexisting_schema_snapshot(self):
        snapshot = {}
        with connection.cursor() as cursor:
            tables = sorted(
                table
                for table in connection.introspection.table_names(cursor)
                if table.startswith("core_") or table in self.foundation_tables
            )
            for table in tables:
                snapshot[table] = {
                    "columns": tuple(
                        self._normalize(tuple(column))
                        for column in connection.introspection.get_table_description(
                            cursor,
                            table,
                        )
                    ),
                    "constraints": self._normalize(
                        connection.introspection.get_constraints(cursor, table)
                    ),
                }
        return snapshot

    def _preexisting_row_snapshot(self, apps):
        snapshot = {}
        model_names = {
            "entity",
            "project",
            "phase",
            "costcode",
            "projectcostcode",
        }
        for app_label in ("core", "cost_control"):
            for model in apps.get_app_config(app_label).get_models():
                if (
                    model._meta.proxy
                    or not model._meta.managed
                    or model._meta.auto_created
                ):
                    continue
                if (
                    app_label == "cost_control"
                    and model._meta.model_name not in model_names
                ):
                    continue
                rows = model.objects.order_by(model._meta.pk.attname).values()
                snapshot[model._meta.label_lower] = tuple(
                    self._normalize(row) for row in rows
                )
        return snapshot

    @staticmethod
    def _seed_foundation_records(apps):
        Organization = apps.get_model("core", "Organization")
        Entity = apps.get_model("cost_control", "Entity")
        Project = apps.get_model("cost_control", "Project")
        Phase = apps.get_model("cost_control", "Phase")
        CostCode = apps.get_model("cost_control", "CostCode")
        ProjectCostCode = apps.get_model("cost_control", "ProjectCostCode")

        organization = Organization.objects.get(
            slug="cost-control-migration-core"
        )
        entity = Entity.objects.create(
            organization=organization,
            code="PHASE2A-ENTITY",
            legal_name="Phase 2A Preserved Entity LLC",
            display_name="Phase 2A Entity",
            entity_type="limited_liability_company",
            status="active",
            external_id="MIGRATION-ENTITY",
            notes="Must remain byte-for-byte stable.",
        )
        project = Project.objects.create(
            organization=organization,
            entity=entity,
            code="PHASE2A-PROJECT",
            name="Phase 2A Preserved Project",
            description="Must not receive an automatic budget.",
            project_type="mixed_use",
            status="active",
            currency="USD",
            timezone="America/Los_Angeles",
            external_id="MIGRATION-PROJECT",
        )
        phase = Phase.objects.create(
            organization=organization,
            project=project,
            code="PHASE2A-PHASE",
            name="Phase 2A Preserved Phase",
            sort_order=10,
            status="active",
        )
        parent = CostCode.objects.create(
            organization=organization,
            code="01",
            name="Preserved Division",
            sort_order=10,
            is_active=True,
        )
        child = CostCode.objects.create(
            organization=organization,
            parent=parent,
            code="01.10",
            name="Preserved Cost Code",
            sort_order=20,
            is_active=True,
        )
        ProjectCostCode.objects.create(
            organization=organization,
            project=project,
            phase=phase,
            cost_code=child,
            project_alias="Preserved Assignment",
            sort_order=10,
            is_active=True,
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
            f"{table} lacks a unique index/constraint for {expected_columns}.",
        )

    def test_migration_is_additive_preserves_all_existing_records_and_schema(self):
        self.assertTrue(self.new_tables.issubset(self._table_names()))
        self.assertEqual(self._preexisting_schema_snapshot(), self.schema_before)
        self.assertEqual(
            self._preexisting_row_snapshot(self.apps),
            self.rows_before,
        )

        ProjectBudget = self.apps.get_model("cost_control", "ProjectBudget")
        BudgetLine = self.apps.get_model("cost_control", "BudgetLine")
        self.assertEqual(ProjectBudget.objects.count(), 0)
        self.assertEqual(BudgetLine.objects.count(), 0)

        operations = (
            MigrationExecutor(connection)
            .loader.disk_migrations[self.target]
            .operations
        )
        operation_names = {type(operation).__name__ for operation in operations}
        self.assertTrue(operation_names.issubset({
            "CreateModel",
            "AddIndex",
            "AddConstraint",
        }))
        self.assertTrue({"CreateModel"}.issubset(operation_names))
        self.assertTrue(
            {"RunPython", "RunSQL", "DeleteModel", "RemoveField"}.isdisjoint(
                operation_names
            )
        )

    def test_postgresql_constraints_indexes_and_foreign_keys_are_present(self):
        for table in self.new_tables:
            constraints = self._constraints(table)
            with self.subTest(primary_key=table):
                self.assertTrue(
                    any(details.get("primary_key") for details in constraints.values())
                )

        self.assert_unique_columns(
            "cost_control_projectbudget",
            {"project_id", "version_number"},
        )
        self.assert_unique_columns(
            "cost_control_budgetline",
            {"budget_id", "project_cost_code_id"},
        )

        expected_foreign_tables = {
            "cost_control_projectbudget": {
                "core_organization",
                "core_user",
                "cost_control_project",
            },
            "cost_control_budgetline": {
                "core_organization",
                "cost_control_projectbudget",
                "cost_control_projectcostcode",
            },
        }
        for table, expected_targets in expected_foreign_tables.items():
            constraints = self._constraints(table)
            targets = {
                details["foreign_key"][0]
                for details in constraints.values()
                if details.get("foreign_key")
            }
            with self.subTest(foreign_keys=table):
                self.assertTrue(expected_targets.issubset(targets))

        budget_checks = [
            details
            for details in self._constraints(
                "cost_control_projectbudget"
            ).values()
            if details.get("check")
        ]
        line_checks = [
            details
            for details in self._constraints(
                "cost_control_budgetline"
            ).values()
            if details.get("check")
        ]
        self.assertGreaterEqual(len(budget_checks), 1)
        self.assertGreaterEqual(len(line_checks), 2)

        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT indexdef
                FROM pg_indexes
                WHERE schemaname = current_schema()
                  AND tablename = 'cost_control_projectbudget'
                  AND indexdef ILIKE 'CREATE UNIQUE INDEX%'
                  AND indexdef ILIKE '%project_id%'
                  AND indexdef ILIKE '%WHERE%status%active%'
                """
            )
            partial_active_indexes = [row[0] for row in cursor.fetchall()]
        self.assertTrue(
            partial_active_indexes,
            "ProjectBudget lacks the PostgreSQL partial unique active index.",
        )

    def test_migration_records_once_and_reapplying_is_a_noop(self):
        executor = MigrationExecutor(connection)
        self.assertEqual(executor.migration_plan([self.target]), [])
        executor.migrate([self.target])
        self.assertEqual(
            MigrationRecorder(connection)
            .migration_qs.filter(
                app="cost_control",
                name="0002_living_budget",
            )
            .count(),
            1,
        )

    def test_postgresql_round_trips_large_budget_money_exactly(self):
        Organization = self.apps.get_model("core", "Organization")
        Project = self.apps.get_model("cost_control", "Project")
        ProjectCostCode = self.apps.get_model(
            "cost_control",
            "ProjectCostCode",
        )
        ProjectBudget = self.apps.get_model("cost_control", "ProjectBudget")
        BudgetLine = self.apps.get_model("cost_control", "BudgetLine")
        organization = Organization.objects.get(
            slug="cost-control-migration-core"
        )
        project = Project.objects.get(code="PHASE2A-PROJECT")
        assignment = ProjectCostCode.objects.get(
            project=project,
            project_alias="Preserved Assignment",
        )
        budget = ProjectBudget.objects.create(
            organization=organization,
            project=project,
            name="PostgreSQL Precision Budget",
            version_number=1,
            status="draft",
            currency="USD",
        )
        amount = Decimal("1234567890123456.78")
        line = BudgetLine.objects.create(
            organization=organization,
            budget=budget,
            project_cost_code=assignment,
            original_amount=amount,
            sort_order=10,
            is_active=True,
        )

        line.refresh_from_db()
        self.assertEqual(line.original_amount, amount)
        self.assertIsInstance(line.original_amount, Decimal)
