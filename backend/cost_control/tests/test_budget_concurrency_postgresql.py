from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.db import connection, connections
from django.test import TransactionTestCase

from core.models import AuditEvent, Organization, User
from core.tests.helpers import verified_user, workspace_for
from cost_control.models import ProjectBudget
from cost_control.services.budget import BudgetConflict, activate_budget

from .helpers import (
    create_budget_line,
    create_foundation_graph,
    create_project_budget,
)


@skipUnless(
    connection.vendor == "postgresql",
    "Concurrent budget activation requires a PostgreSQL test database.",
)
class PostgreSQLBudgetActivationConcurrencyTests(TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.owner = verified_user("budget-concurrency@example.com")
        self.organization = workspace_for(
            self.owner,
            "Budget Concurrency Workspace",
        )
        graph = create_foundation_graph(
            self.organization,
            stem="BUDGET-CONCURRENCY",
        )
        self.first = create_project_budget(
            self.organization,
            graph["project"],
            name="Concurrent Budget 1",
            version_number=1,
        )
        self.second = create_project_budget(
            self.organization,
            graph["project"],
            name="Concurrent Budget 2",
            version_number=2,
        )
        create_budget_line(
            self.organization,
            self.first,
            graph["assignment"],
            original_amount="100.00",
        )
        create_budget_line(
            self.organization,
            self.second,
            graph["assignment"],
            original_amount="200.00",
        )

    @staticmethod
    def _activate(*, budget_id, organization_id, actor_id, barrier):
        connections.close_all()
        try:
            budget = ProjectBudget.objects.get(pk=budget_id)
            organization = Organization.objects.get(pk=organization_id)
            actor = User.objects.get(pk=actor_id)
            barrier.wait(timeout=10)
            try:
                activated = activate_budget(
                    organization=organization,
                    actor=actor,
                    budget=budget,
                )
            except BudgetConflict as error:
                return ("rejected", error.code)
            return ("activated", str(activated.pk))
        finally:
            connections.close_all()

    def test_concurrent_activation_commits_exactly_one_active_budget(self):
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(
                    self._activate,
                    budget_id=budget.pk,
                    organization_id=self.organization.pk,
                    actor_id=self.owner.pk,
                    barrier=barrier,
                )
                for budget in (self.first, self.second)
            ]
            results = [future.result(timeout=20) for future in futures]

        self.assertEqual(
            sorted(result[0] for result in results),
            ["activated", "rejected"],
        )
        active = ProjectBudget.objects.filter(
            project=self.first.project,
            status=ProjectBudget.Status.ACTIVE,
        )
        self.assertEqual(active.count(), 1)
        self.assertEqual(
            AuditEvent.objects.filter(
                organization=self.organization,
                event_type="budget.activated",
            ).count(),
            1,
        )
        self.assertIn(
            str(active.get().pk),
            {result[1] for result in results if result[0] == "activated"},
        )
