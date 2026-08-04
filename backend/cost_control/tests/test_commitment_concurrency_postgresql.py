from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.db import connection, connections
from django.test import TransactionTestCase

from core.models import AuditEvent, Organization, User
from core.tests.helpers import verified_user, workspace_for
from cost_control.models import ProjectCommitment
from cost_control.services.commitments import (
    CommitmentConflict,
    add_commitment_line,
    create_draft_commitment,
    execute_commitment,
)
from cost_control.services.vendors import create_vendor

from .helpers import create_foundation_graph


@skipUnless(
    connection.vendor == "postgresql",
    "Concurrent commitment execution requires a PostgreSQL test database.",
)
class PostgreSQLCommitmentExecutionConcurrencyTests(TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.owner = verified_user("commitment-concurrency@example.com")
        self.organization = workspace_for(
            self.owner,
            "Commitment Concurrency Workspace",
        )
        graph = create_foundation_graph(
            self.organization,
            stem="COMMIT-CONCURRENCY",
        )
        vendor = create_vendor(
            organization=self.organization,
            actor=self.owner,
            vendor_code="CONCURRENT-VENDOR",
            legal_name="Concurrent Vendor LLC",
            vendor_type="subcontractor",
        )
        self.commitment = create_draft_commitment(
            organization=self.organization,
            actor=self.owner,
            project=graph["project"],
            vendor=vendor,
            commitment_number="SC-CONCURRENT",
            title="Concurrent execution",
            commitment_type=ProjectCommitment.Type.SUBCONTRACT,
        )
        add_commitment_line(
            organization=self.organization,
            actor=self.owner,
            commitment=self.commitment,
            project_cost_code=graph["assignment"],
            line_number=1,
            description="Concurrent line",
            quantity="2.0000",
            unit_cost="62.50",
        )

    @staticmethod
    def _execute(*, commitment_id, organization_id, actor_id, barrier):
        connections.close_all()
        try:
            commitment = ProjectCommitment.objects.get(pk=commitment_id)
            organization = Organization.objects.get(pk=organization_id)
            actor = User.objects.get(pk=actor_id)
            barrier.wait(timeout=10)
            try:
                executed = execute_commitment(
                    organization=organization,
                    actor=actor,
                    commitment=commitment,
                )
            except CommitmentConflict as error:
                return ("rejected", error.code)
            return ("executed", str(executed.pk))
        finally:
            connections.close_all()

    def test_concurrent_duplicate_execution_has_one_result_and_one_audit(self):
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(
                    self._execute,
                    commitment_id=self.commitment.pk,
                    organization_id=self.organization.pk,
                    actor_id=self.owner.pk,
                    barrier=barrier,
                )
                for _ in range(2)
            ]
            results = [future.result(timeout=20) for future in futures]

        self.assertEqual(
            sorted(result[0] for result in results),
            ["executed", "rejected"],
        )
        rejected = [result for result in results if result[0] == "rejected"]
        self.assertEqual(
            rejected,
            [("rejected", "commitment_already_executed")],
        )
        successful_ids = {
            result[1] for result in results if result[0] == "executed"
        }
        self.assertEqual(successful_ids, {str(self.commitment.pk)})

        self.commitment.refresh_from_db()
        self.assertEqual(
            self.commitment.status,
            ProjectCommitment.Status.EXECUTED,
        )
        self.assertEqual(str(self.commitment.current_amount), "125.00")
        self.assertEqual(
            AuditEvent.objects.filter(
                organization=self.organization,
                event_type="commitment.executed",
                object_id=str(self.commitment.pk),
            ).count(),
            1,
        )
