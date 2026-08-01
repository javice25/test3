from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.core.exceptions import ValidationError
from django.db import connection, connections
from django.test import TransactionTestCase

from core.tests.helpers import verified_user, workspace_for
from cost_control.models import CostCode
from cost_control.services.foundation import save_cost_code_record

from .helpers import create_cost_code


@skipUnless(
    connection.vendor == "postgresql",
    "Cost-code concurrency coverage requires a PostgreSQL test database.",
)
class PostgreSQLCostCodeConcurrencyTests(TransactionTestCase):
    def setUp(self):
        super().setUp()
        owner = verified_user("cost-code-concurrency@example.com")
        self.organization = workspace_for(
            owner,
            "Cost Code Concurrency Workspace",
        )
        self.first = create_cost_code(self.organization, code="FIRST")
        self.second = create_cost_code(self.organization, code="SECOND")

    @staticmethod
    def _reparent(*, instance_id, parent_id, barrier):
        connections.close_all()
        try:
            instance = CostCode.objects.get(pk=instance_id)
            instance.parent = CostCode.objects.get(pk=parent_id)
            barrier.wait(timeout=10)
            try:
                save_cost_code_record(instance)
            except ValidationError:
                return "rejected"
            return "saved"
        finally:
            connections.close_all()

    def test_concurrent_reparents_cannot_commit_a_cycle(self):
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(
                    self._reparent,
                    instance_id=self.first.pk,
                    parent_id=self.second.pk,
                    barrier=barrier,
                ),
                executor.submit(
                    self._reparent,
                    instance_id=self.second.pk,
                    parent_id=self.first.pk,
                    barrier=barrier,
                ),
            ]
            results = [future.result(timeout=20) for future in futures]

        self.assertCountEqual(results, ["saved", "rejected"])
        self.first.refresh_from_db()
        self.second.refresh_from_db()
        self.assertFalse(
            self.first.parent_id == self.second.pk
            and self.second.parent_id == self.first.pk
        )
