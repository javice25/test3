from decimal import Decimal
from unittest import skipUnless

from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder
from django.test import TransactionTestCase
from django.utils import timezone

from . import test_budget_migrations_postgresql as budget_migration_tests
from . import test_migrations_postgresql as foundation_migration_tests


@skipUnless(
    connection.vendor == "postgresql",
    "Vendor and commitment migration coverage requires PostgreSQL.",
)
class PostgreSQLVendorCommitmentMigrationTests(TransactionTestCase):
    target = ("cost_control", "0003_vendors_commitments")
    previous = ("cost_control", "0002_living_budget")
    new_tables = {
        "cost_control_vendor",
        "cost_control_vendorcontact",
        "cost_control_projectcommitment",
        "cost_control_commitmentline",
    }
    existing_cost_control_tables = {
        "cost_control_entity",
        "cost_control_project",
        "cost_control_phase",
        "cost_control_costcode",
        "cost_control_projectcostcode",
        "cost_control_projectbudget",
        "cost_control_budgetline",
    }
    preserved_models = (
        ("core", "Opportunity"),
        ("cost_control", "Entity"),
        ("cost_control", "Project"),
        ("cost_control", "Phase"),
        ("cost_control", "CostCode"),
        ("cost_control", "ProjectCostCode"),
        ("cost_control", "ProjectBudget"),
        ("cost_control", "BudgetLine"),
    )

    def setUp(self):
        super().setUp()
        executor = MigrationExecutor(connection)
        self.latest_targets = executor.loader.graph.leaf_nodes()
        if self.target not in executor.loader.graph.nodes:
            self.skipTest(
                "cost_control.0003_vendors_commitments is not generated yet."
            )

        executor.migrate([self.previous])
        executor = MigrationExecutor(connection)
        self.before_apps = executor.loader.project_state([self.previous]).apps
        initial_migration_test = (
            foundation_migration_tests.PostgreSQLCostControlInitialMigrationTests
        )
        budget_migration_test = (
            budget_migration_tests.PostgreSQLLivingBudgetMigrationTests
        )
        initial_migration_test._seed_core_records(self.before_apps)
        budget_migration_test._seed_foundation_records(self.before_apps)
        self._seed_budget_records(self.before_apps)
        self.schema_before = self._preexisting_schema_snapshot()
        self.rows_before = self._preserved_row_snapshot(self.before_apps)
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
                (
                    key,
                    PostgreSQLVendorCommitmentMigrationTests._normalize(item),
                )
                for key, item in sorted(value.items())
            )
        if isinstance(value, (list, tuple, set, frozenset)):
            normalized = [
                PostgreSQLVendorCommitmentMigrationTests._normalize(item)
                for item in value
            ]
            return tuple(sorted(normalized, key=repr))
        return str(value)

    @staticmethod
    def _table_names():
        with connection.cursor() as cursor:
            return set(connection.introspection.table_names(cursor))

    @staticmethod
    def _seed_budget_records(apps):
        Organization = apps.get_model("core", "Organization")
        Project = apps.get_model("cost_control", "Project")
        ProjectCostCode = apps.get_model(
            "cost_control",
            "ProjectCostCode",
        )
        ProjectBudget = apps.get_model("cost_control", "ProjectBudget")
        BudgetLine = apps.get_model("cost_control", "BudgetLine")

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
            name="Preserved Phase 3A Budget",
            version_number=1,
            status="draft",
            currency="USD",
            notes="Must survive the vendor and commitment migration.",
        )
        BudgetLine.objects.create(
            organization=organization,
            budget=budget,
            project_cost_code=assignment,
            original_amount=Decimal("1234567890.12"),
            forecast_to_complete=Decimal("1100000000.01"),
            notes="Preserved budget line",
            sort_order=10,
            is_active=True,
        )

    def _preexisting_schema_snapshot(self):
        snapshot = {}
        with connection.cursor() as cursor:
            tables = sorted(
                table
                for table in connection.introspection.table_names(cursor)
                if table.startswith("core_")
                or table in self.existing_cost_control_tables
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

    def _preserved_row_snapshot(self, apps):
        snapshot = {}
        for app_label, model_name in self.preserved_models:
            model = apps.get_model(app_label, model_name)
            rows = model.objects.order_by(model._meta.pk.attname).values()
            snapshot[model._meta.label_lower] = tuple(
                self._normalize(row) for row in rows
            )
        return snapshot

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
            f"{table} lacks a unique constraint for {expected_columns}.",
        )

    def test_migration_is_additive_and_preserves_budget_and_opportunity_data(self):
        self.assertTrue(self.new_tables.issubset(self._table_names()))
        self.assertEqual(self._preexisting_schema_snapshot(), self.schema_before)
        self.assertEqual(
            self._preserved_row_snapshot(self.apps),
            self.rows_before,
        )

        Opportunity = self.apps.get_model("core", "Opportunity")
        opportunity = Opportunity.objects.get(
            code="CC-MIGRATION-OPPORTUNITY"
        )
        self.assertEqual(opportunity.name, "Preserved Core Opportunity")
        self.assertEqual(opportunity.current_stage, 1)

        ProjectBudget = self.apps.get_model("cost_control", "ProjectBudget")
        BudgetLine = self.apps.get_model("cost_control", "BudgetLine")
        budget = ProjectBudget.objects.get(name="Preserved Phase 3A Budget")
        line = BudgetLine.objects.get(budget=budget)
        self.assertEqual(line.original_amount, Decimal("1234567890.12"))
        self.assertEqual(
            line.forecast_to_complete,
            Decimal("1100000000.01"),
        )

        for model_name in (
            "Vendor",
            "VendorContact",
            "ProjectCommitment",
            "CommitmentLine",
        ):
            with self.subTest(empty_model=model_name):
                self.assertEqual(
                    self.apps.get_model("cost_control", model_name).objects.count(),
                    0,
                )

        operations = (
            MigrationExecutor(connection)
            .loader.disk_migrations[self.target]
            .operations
        )
        operation_names = {type(operation).__name__ for operation in operations}
        self.assertTrue(
            operation_names.issubset(
                {"CreateModel", "AddIndex", "AddConstraint"}
            )
        )
        self.assertIn("CreateModel", operation_names)
        self.assertTrue(
            {
                "RunPython",
                "RunSQL",
                "DeleteModel",
                "RemoveField",
                "AlterField",
                "RenameField",
                "RenameModel",
            }.isdisjoint(operation_names)
        )

    def test_new_tables_have_expected_database_constraints(self):
        for table in self.new_tables:
            constraints = self._constraints(table)
            with self.subTest(primary_key=table):
                self.assertTrue(
                    any(
                        details.get("primary_key")
                        for details in constraints.values()
                    )
                )

        self.assert_unique_columns(
            "cost_control_vendor",
            {"organization_id", "vendor_code"},
        )
        self.assert_unique_columns(
            "cost_control_projectcommitment",
            {"project_id", "commitment_number"},
        )
        self.assert_unique_columns(
            "cost_control_commitmentline",
            {"commitment_id", "line_number"},
        )

        named_checks = {
            "cost_control_vendor": {"cc_vendor_tax_last4_valid"},
            "cost_control_vendorcontact": {
                "cc_vcontact_primary_active",
            },
            "cost_control_projectcommitment": {
                "cc_commit_original_range",
                "cc_commit_current_range",
                "cc_commit_retention_range",
                "cc_commit_lifecycle_valid",
            },
            "cost_control_commitmentline": {
                "cc_cline_number_positive",
                "cc_cline_quantity_range",
                "cc_cline_unit_cost_range",
                "cc_cline_amount_range",
            },
        }
        for table, expected_names in named_checks.items():
            constraints = self._constraints(table)
            with self.subTest(checks=table):
                self.assertTrue(expected_names.issubset(constraints))
                self.assertTrue(
                    all(
                        constraints[name].get("check")
                        for name in expected_names
                    )
                )

        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT indexdef
                FROM pg_indexes
                WHERE schemaname = current_schema()
                  AND tablename = 'cost_control_vendorcontact'
                  AND indexname = 'cc_vcontact_one_primary'
                """
            )
            primary_index = cursor.fetchone()
        self.assertIsNotNone(primary_index)
        index_sql = primary_index[0].lower()
        self.assertIn("unique", index_sql)
        self.assertIn("where", index_sql)
        self.assertIn("is_active", index_sql)
        self.assertIn("is_primary", index_sql)

    def test_postgresql_enforces_tenant_and_lifecycle_constraints(self):
        Organization = self.apps.get_model("core", "Organization")
        User = self.apps.get_model("core", "User")
        Membership = self.apps.get_model("core", "Membership")
        Project = self.apps.get_model("cost_control", "Project")
        Vendor = self.apps.get_model("cost_control", "Vendor")
        VendorContact = self.apps.get_model("cost_control", "VendorContact")
        ProjectCommitment = self.apps.get_model(
            "cost_control",
            "ProjectCommitment",
        )

        organization = Organization.objects.get(
            slug="cost-control-migration-core"
        )
        owner = User.objects.get(email="cost-control-migration@example.com")
        project = Project.objects.get(code="PHASE2A-PROJECT")
        second_organization = Organization.objects.create(
            name="Second Migration Tenant",
            slug="second-migration-tenant",
        )
        second_owner = User.objects.create(
            email="second-migration-owner@example.com",
            password="not-used-by-migration-test",
            email_verified_at=timezone.now(),
        )
        Membership.objects.create(
            organization=second_organization,
            user=second_owner,
            role="owner",
        )

        vendor_values = {
            "vendor_code": "SHARED-CODE",
            "legal_name": "Scoped Vendor LLC",
            "display_name": "Scoped Vendor",
            "vendor_type": "subcontractor",
            "country": "US",
            "created_by": owner,
            "updated_by": owner,
        }
        vendor = Vendor.objects.create(
            organization=organization,
            **vendor_values,
        )
        other_vendor = Vendor.objects.create(
            organization=second_organization,
            **{
                **vendor_values,
                "legal_name": "Other Tenant Vendor LLC",
                "created_by": second_owner,
                "updated_by": second_owner,
            },
        )
        self.assertEqual(vendor.vendor_code, other_vendor.vendor_code)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Vendor.objects.create(
                organization=organization,
                **{
                    **vendor_values,
                    "legal_name": "Duplicate Vendor LLC",
                },
            )

        VendorContact.objects.create(
            organization=organization,
            vendor=vendor,
            first_name="First",
            last_name="Primary",
            is_primary=True,
            is_active=True,
            created_by=owner,
            updated_by=owner,
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            VendorContact.objects.create(
                organization=organization,
                vendor=vendor,
                first_name="Second",
                last_name="Primary",
                is_primary=True,
                is_active=True,
                created_by=owner,
                updated_by=owner,
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            VendorContact.objects.create(
                organization=second_organization,
                vendor=other_vendor,
                first_name="Inactive",
                last_name="Primary",
                is_primary=True,
                is_active=False,
                created_by=second_owner,
                updated_by=second_owner,
            )

        commitment_values = {
            "organization": organization,
            "project": project,
            "vendor": vendor,
            "title": "Historical-model constraint test",
            "commitment_type": "subcontract",
            "status": "draft",
            "original_amount": Decimal("0.00"),
            "current_amount": Decimal("0.00"),
            "currency": "USD",
            "retention_percent": Decimal("0.00"),
            "created_by": owner,
            "updated_by": owner,
        }
        valid = ProjectCommitment.objects.create(
            commitment_number="SC-VALID",
            **commitment_values,
        )
        self.assertEqual(valid.status, "draft")
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProjectCommitment.objects.create(
                commitment_number="SC-INVALID-DRAFT",
                **{
                    **commitment_values,
                    "original_amount": Decimal("1.00"),
                },
            )

    def test_migration_records_once_and_reapplying_is_a_noop(self):
        executor = MigrationExecutor(connection)
        self.assertEqual(executor.migration_plan([self.target]), [])
        executor.migrate([self.target])
        self.assertEqual(
            MigrationRecorder(connection)
            .migration_qs.filter(
                app="cost_control",
                name="0003_vendors_commitments",
            )
            .count(),
            1,
        )
