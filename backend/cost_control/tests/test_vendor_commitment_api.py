from django.contrib import admin
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import AuditEvent, Membership
from core.product_access import ProductMode
from core.tests.helpers import verified_user, workspace_for
from cost_control.models import (
    CommitmentLine,
    ProjectCommitment,
    Vendor,
    VendorContact,
)

from .helpers import (
    create_commitment_line,
    create_cost_code,
    create_foundation_graph,
    create_project_commitment,
    create_project_cost_code,
    create_vendor,
    create_vendor_contact,
)


class VendorCommitmentApiTests(APITestCase):
    def setUp(self):
        self.owner = verified_user("vendor-api-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Vendor Commitment API Workspace",
        )
        self.team = verified_user("vendor-api-team@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.team,
            role=Membership.Role.TEAM_MEMBER,
        )
        self.viewer = verified_user("vendor-api-viewer@example.com")
        Membership.objects.create(
            organization=self.organization,
            user=self.viewer,
            role=Membership.Role.VIEWER,
        )
        self.foreign_owner = verified_user("vendor-api-foreign@example.com")
        self.foreign_organization = workspace_for(
            self.foreign_owner,
            "Foreign Vendor Commitment Workspace",
        )
        self.graph = create_foundation_graph(
            self.organization,
            stem="VENDOR-API",
        )
        self.foreign_graph = create_foundation_graph(
            self.foreign_organization,
            stem="FOREIGN-VENDOR-API",
        )
        self.vendor = create_vendor(
            self.organization,
            self.owner,
            vendor_code="API-VENDOR",
        )
        self.inactive_vendor = create_vendor(
            self.organization,
            self.owner,
            vendor_code="API-INACTIVE",
            is_active=False,
        )
        self.primary_contact = create_vendor_contact(
            self.organization,
            self.vendor,
            self.owner,
            first_name="Primary",
            last_name="Contact",
            is_primary=True,
        )
        self.inactive_contact = create_vendor_contact(
            self.organization,
            self.vendor,
            self.owner,
            first_name="Inactive",
            last_name="Contact",
            is_active=False,
        )
        self.commitment = create_project_commitment(
            self.organization,
            self.graph["project"],
            self.vendor,
            self.owner,
            commitment_number="API-COMMITMENT",
        )
        self.line = create_commitment_line(
            self.organization,
            self.commitment,
            self.graph["assignment"],
            self.owner,
            quantity="1.2500",
            unit_cost="100.0000",
        )
        self.inactive_line = create_commitment_line(
            self.organization,
            self.commitment,
            self.graph["assignment"],
            self.owner,
            line_number=2,
            is_active=False,
        )
        self.foreign_vendor = create_vendor(
            self.foreign_organization,
            self.foreign_owner,
            vendor_code="FOREIGN-VENDOR",
        )
        self.foreign_contact = create_vendor_contact(
            self.foreign_organization,
            self.foreign_vendor,
            self.foreign_owner,
        )
        self.foreign_commitment = create_project_commitment(
            self.foreign_organization,
            self.foreign_graph["project"],
            self.foreign_vendor,
            self.foreign_owner,
            commitment_number="FOREIGN-COMMITMENT",
        )
        self.foreign_line = create_commitment_line(
            self.foreign_organization,
            self.foreign_commitment,
            self.foreign_graph["assignment"],
            self.foreign_owner,
        )
        self.client.force_authenticate(self.owner)

    @staticmethod
    def _results(response):
        if isinstance(response.data, dict) and "results" in response.data:
            return response.data["results"]
        return response.data

    @classmethod
    def _ids(cls, response):
        return {str(item["id"]) for item in cls._results(response)}

    @staticmethod
    def vendor_list_url():
        return reverse("cost_control:vendor-list")

    @staticmethod
    def vendor_detail_url(vendor):
        return reverse("cost_control:vendor-detail", args=[vendor.pk])

    @staticmethod
    def vendor_action_url(vendor, action):
        return reverse(
            f"cost_control:vendor-{action}",
            args=[vendor.pk],
        )

    @staticmethod
    def contact_list_url(vendor):
        return reverse(
            "cost_control:vendor-contact-list",
            args=[vendor.pk],
        )

    @staticmethod
    def contact_detail_url(contact):
        return reverse(
            "cost_control:vendor-contact-detail",
            args=[contact.pk],
        )

    @staticmethod
    def contact_action_url(contact, action):
        return reverse(
            f"cost_control:vendor-contact-{action}",
            args=[contact.pk],
        )

    @staticmethod
    def commitment_list_url(project):
        return reverse(
            "cost_control:project-commitment-list",
            args=[project.pk],
        )

    @staticmethod
    def commitment_detail_url(commitment):
        return reverse(
            "cost_control:commitment-detail",
            args=[commitment.pk],
        )

    @staticmethod
    def commitment_action_url(commitment, action):
        return reverse(
            f"cost_control:commitment-{action}",
            args=[commitment.pk],
        )

    @staticmethod
    def line_list_url(commitment):
        return reverse(
            "cost_control:commitment-line-list",
            args=[commitment.pk],
        )

    @staticmethod
    def line_detail_url(line):
        return reverse(
            "cost_control:commitment-line-detail",
            args=[line.pk],
        )

    @staticmethod
    def line_action_url(line, action):
        return reverse(
            f"cost_control:commitment-line-{action}",
            args=[line.pk],
        )

    def vendor_payload(self, *, vendor_code="API-NEW-VENDOR", **overrides):
        payload = {
            "vendor_code": vendor_code,
            "legal_name": f"{vendor_code} Legal LLC",
            "display_name": "",
            "vendor_type": Vendor.Type.SUBCONTRACTOR,
            "tax_id_last_four": "4321",
            "email": "ACCOUNTING@EXAMPLE.COM",
            "phone": "555-0100",
            "website": "https://example.com",
            "address_line_1": "100 Main Street",
            "address_line_2": "Suite 200",
            "city": "Los Angeles",
            "state_or_region": "CA",
            "postal_code": "90001",
            "country": "us",
            "notes": "API-created vendor.",
        }
        payload.update(overrides)
        return payload

    @staticmethod
    def contact_payload(**overrides):
        payload = {
            "first_name": "Jordan",
            "last_name": "Estimator",
            "title": "Chief Estimator",
            "email": "JORDAN@EXAMPLE.COM",
            "phone": "555-0101",
            "is_primary": False,
        }
        payload.update(overrides)
        return payload

    def commitment_payload(
        self,
        *,
        vendor=None,
        commitment_number="API-NEW-COMMITMENT",
        **overrides,
    ):
        payload = {
            "vendor": str((vendor or self.vendor).pk),
            "commitment_number": commitment_number,
            "title": "API New Commitment",
            "commitment_type": ProjectCommitment.Type.SUBCONTRACT,
            "description": "Created through the nested API.",
            "executed_date": None,
            "start_date": "2030-01-01",
            "completion_date": "2031-01-01",
            "currency": self.graph["project"].currency,
            "retention_percent": "10.00",
            "payment_terms": "Net 30",
            "external_reference": "EXT-100",
            "notes": "Draft commitment.",
        }
        payload.update(overrides)
        return payload

    def line_payload(
        self,
        *,
        assignment=None,
        line_number=10,
        **overrides,
    ):
        payload = {
            "project_cost_code": str(
                (assignment or self.graph["assignment"]).pk
            ),
            "line_number": line_number,
            "description": "API commitment line",
            "quantity": "2.5000",
            "unit_cost": "100.1250",
            "notes": "Server calculates amount.",
        }
        payload.update(overrides)
        return payload

    def test_owner_vendor_crud_status_and_default_inactive_visibility(self):
        created = self.client.post(
            self.vendor_list_url(),
            self.vendor_payload(),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        created_vendor = Vendor.objects.get(pk=created.data["id"])
        self.assertEqual(created_vendor.organization, self.organization)
        self.assertEqual(created_vendor.display_name, created_vendor.legal_name)
        self.assertEqual(created_vendor.email, "accounting@example.com")
        self.assertEqual(created.data["country"], "US")

        detail = self.client.get(self.vendor_detail_url(created_vendor))
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        updated = self.client.patch(
            self.vendor_detail_url(created_vendor),
            {"display_name": "Updated Vendor"},
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["display_name"], "Updated Vendor")

        deactivated = self.client.post(
            self.vendor_action_url(created_vendor, "deactivate"),
            {},
            format="json",
        )
        self.assertEqual(deactivated.status_code, status.HTTP_200_OK)
        self.assertFalse(deactivated.data["is_active"])
        default_list = self.client.get(self.vendor_list_url())
        self.assertNotIn(str(created_vendor.pk), self._ids(default_list))
        inclusive = self.client.get(
            self.vendor_list_url(),
            {"include_inactive": "true"},
        )
        self.assertIn(str(created_vendor.pk), self._ids(inclusive))

        reactivated = self.client.post(
            self.vendor_action_url(created_vendor, "reactivate"),
            {},
            format="json",
        )
        self.assertEqual(reactivated.status_code, status.HTTP_200_OK)
        self.assertTrue(reactivated.data["is_active"])
        self.assertTrue(
            {
                "vendor.created",
                "vendor.updated",
                "vendor.deactivated",
                "vendor.reactivated",
            }.issubset(
                set(
                    AuditEvent.objects.filter(
                        organization=self.organization,
                        object_id=str(created_vendor.pk),
                    ).values_list("event_type", flat=True)
                )
            )
        )
        created_audit = AuditEvent.objects.get(
            organization=self.organization,
            event_type="vendor.created",
            object_id=str(created_vendor.pk),
        )
        self.assertNotIn(
            "tax_id_last_four",
            created_audit.metadata["after"],
        )

        invalid_tax_id = self.client.post(
            self.vendor_list_url(),
            self.vendor_payload(
                vendor_code="INVALID-TAX-ID",
                tax_id_last_four="123456789",
            ),
            format="json",
        )
        self.assertEqual(
            invalid_tax_id.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_owner_contact_crud_primary_and_inactive_visibility(self):
        created = self.client.post(
            self.contact_list_url(self.vendor),
            self.contact_payload(is_primary=True),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        contact = VendorContact.objects.get(pk=created.data["id"])
        self.assertEqual(contact.organization, self.organization)
        self.assertEqual(contact.vendor, self.vendor)
        self.assertEqual(contact.email, "jordan@example.com")
        self.assertTrue(contact.is_primary)
        self.primary_contact.refresh_from_db()
        self.assertFalse(self.primary_contact.is_primary)

        updated = self.client.patch(
            self.contact_detail_url(contact),
            {"title": "Director of Estimating"},
            format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["title"], "Director of Estimating")

        made_primary = self.client.post(
            self.contact_action_url(self.primary_contact, "make-primary"),
            {},
            format="json",
        )
        self.assertEqual(made_primary.status_code, status.HTTP_200_OK)
        self.assertTrue(made_primary.data["is_primary"])
        contact.refresh_from_db()
        self.assertFalse(contact.is_primary)

        deactivated = self.client.post(
            self.contact_action_url(contact, "deactivate"),
            {},
            format="json",
        )
        self.assertEqual(deactivated.status_code, status.HTTP_200_OK)
        self.assertFalse(deactivated.data["is_active"])
        default_list = self.client.get(self.contact_list_url(self.vendor))
        self.assertNotIn(str(contact.pk), self._ids(default_list))
        inclusive = self.client.get(
            self.contact_list_url(self.vendor),
            {"include_inactive": "true"},
        )
        self.assertIn(str(contact.pk), self._ids(inclusive))
        self.assertTrue(
            {
                "vendor_contact.created",
                "vendor_contact.updated",
                "vendor_contact.deactivated",
                "vendor_contact.primary_changed",
            }.issubset(
                set(
                    AuditEvent.objects.filter(
                        organization=self.organization,
                        object_id=str(contact.pk),
                    ).values_list("event_type", flat=True)
                )
            )
        )

    def test_owner_commitment_and_line_end_to_end_lifecycle_and_history(self):
        created = self.client.post(
            self.commitment_list_url(self.graph["project"]),
            self.commitment_payload(),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        commitment = ProjectCommitment.objects.get(pk=created.data["id"])
        self.assertEqual(commitment.organization, self.organization)
        self.assertEqual(commitment.project, self.graph["project"])
        self.assertEqual(commitment.status, ProjectCommitment.Status.DRAFT)
        self.assertEqual(str(commitment.current_amount), "0.00")

        updated_commitment = self.client.patch(
            self.commitment_detail_url(commitment),
            {"title": "Updated Draft Commitment"},
            format="json",
        )
        self.assertEqual(updated_commitment.status_code, status.HTTP_200_OK)
        self.assertEqual(
            updated_commitment.data["title"],
            "Updated Draft Commitment",
        )

        created_line = self.client.post(
            self.line_list_url(commitment),
            self.line_payload(),
            format="json",
        )
        self.assertEqual(created_line.status_code, status.HTTP_201_CREATED)
        line = CommitmentLine.objects.get(pk=created_line.data["id"])
        self.assertEqual(created_line.data["amount"], "250.31")

        updated_line = self.client.patch(
            self.line_detail_url(line),
            {"quantity": "3.0000", "unit_cost": "100.1250"},
            format="json",
        )
        self.assertEqual(updated_line.status_code, status.HTTP_200_OK)
        self.assertEqual(updated_line.data["amount"], "300.38")

        draft_summary = self.client.get(
            self.commitment_action_url(commitment, "summary")
        )
        self.assertEqual(draft_summary.status_code, status.HTTP_200_OK)
        self.assertEqual(draft_summary.data["current_amount"], "300.38")
        self.assertEqual(draft_summary.data["committed_amount"], "0.00")

        executed = self.client.post(
            self.commitment_action_url(commitment, "execute"),
            {},
            format="json",
        )
        self.assertEqual(executed.status_code, status.HTTP_200_OK)
        self.assertEqual(executed.data["status"], "executed")
        self.assertEqual(executed.data["original_amount"], "300.38")
        self.assertEqual(executed.data["current_amount"], "300.38")
        committed_summary = self.client.get(
            self.commitment_action_url(commitment, "summary")
        )
        self.assertEqual(
            committed_summary.data["committed_amount"],
            "300.38",
        )

        immutable = self.client.patch(
            self.line_detail_url(line),
            {"unit_cost": "1.0000"},
            format="json",
        )
        self.assertEqual(immutable.status_code, status.HTTP_409_CONFLICT)
        duplicate_execute = self.client.post(
            self.commitment_action_url(commitment, "execute"),
            {},
            format="json",
        )
        self.assertEqual(
            duplicate_execute.status_code,
            status.HTTP_409_CONFLICT,
        )

        history = self.client.get(
            self.commitment_action_url(commitment, "history")
        )
        self.assertEqual(history.status_code, status.HTTP_200_OK)
        event_types = {
            item["event_type"] for item in self._results(history)
        }
        self.assertTrue(
            {
                "commitment.created",
                "commitment.updated",
                "commitment_line.created",
                "commitment_line.updated",
                "commitment.executed",
            }.issubset(event_types)
        )

        voided = self.client.post(
            self.commitment_action_url(commitment, "void"),
            {"reason": "Terminated by mutual agreement."},
            format="json",
        )
        self.assertEqual(voided.status_code, status.HTTP_200_OK)
        self.assertEqual(voided.data["status"], "void")
        self.assertEqual(voided.data["current_amount"], "300.38")
        void_summary = self.client.get(
            self.commitment_action_url(commitment, "summary")
        )
        self.assertEqual(void_summary.data["committed_amount"], "0.00")
        duplicate_void = self.client.post(
            self.commitment_action_url(commitment, "void"),
            {"reason": "Repeated void."},
            format="json",
        )
        self.assertEqual(duplicate_void.status_code, status.HTTP_409_CONFLICT)

    def test_owner_can_deactivate_a_draft_line(self):
        alternate_code = create_cost_code(
            self.organization,
            code="API-ALTERNATE-COST",
        )
        alternate_assignment = create_project_cost_code(
            self.organization,
            self.graph["project"],
            self.graph["phase"],
            alternate_code,
        )
        reassigned = self.client.patch(
            self.line_detail_url(self.line),
            {"project_cost_code": str(alternate_assignment.pk)},
            format="json",
        )
        self.assertEqual(reassigned.status_code, status.HTTP_200_OK)
        self.assertEqual(
            str(reassigned.data["project_cost_code"]),
            str(alternate_assignment.pk),
        )

        response = self.client.post(
            self.line_action_url(self.line, "deactivate"),
            {},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["is_active"])
        self.commitment.refresh_from_db()
        self.assertEqual(str(self.commitment.current_amount), "0.00")
        default_list = self.client.get(self.line_list_url(self.commitment))
        self.assertNotIn(str(self.line.pk), self._ids(default_list))
        inclusive = self.client.get(
            self.line_list_url(self.commitment),
            {"include_inactive": "true"},
        )
        self.assertIn(str(self.line.pk), self._ids(inclusive))

    def test_list_filters_search_ordering_pagination_and_scoping(self):
        alpha = create_vendor(
            self.organization,
            self.owner,
            vendor_code="FILTER-A",
            legal_name="Needle Alpha LLC",
        )
        beta = create_vendor(
            self.organization,
            self.owner,
            vendor_code="FILTER-B",
            legal_name="Needle Beta LLC",
        )
        create_vendor(
            self.foreign_organization,
            self.foreign_owner,
            vendor_code="FILTER-FOREIGN",
            legal_name="Needle Foreign LLC",
        )
        vendors = self.client.get(
            self.vendor_list_url(),
            {
                "search": "Needle",
                "vendor_type": Vendor.Type.SUBCONTRACTOR,
                "ordering": "vendor_code",
                "page_size": 1,
                "page": 2,
            },
        )
        self.assertEqual(vendors.status_code, status.HTTP_200_OK)
        self.assertEqual(vendors.data["count"], 2)
        self.assertEqual(vendors.data["results"][0]["id"], str(beta.pk))
        self.assertNotIn(str(self.foreign_vendor.pk), str(vendors.data))

        contacts = self.client.get(
            self.contact_list_url(self.vendor),
            {
                "search": "Contact",
                "is_primary": "true",
                "ordering": "last_name",
                "page_size": 1,
            },
        )
        self.assertEqual(contacts.status_code, status.HTTP_200_OK)
        self.assertEqual(contacts.data["count"], 1)
        self.assertEqual(
            contacts.data["results"][0]["id"],
            str(self.primary_contact.pk),
        )

        second = create_project_commitment(
            self.organization,
            self.graph["project"],
            alpha,
            self.owner,
            commitment_number="FILTER-COMMITMENT",
            title="Needle Commitment",
            commitment_type=ProjectCommitment.Type.PURCHASE_ORDER,
        )
        commitments = self.client.get(
            self.commitment_list_url(self.graph["project"]),
            {
                "search": "Needle",
                "status": ProjectCommitment.Status.DRAFT,
                "commitment_type": ProjectCommitment.Type.PURCHASE_ORDER,
                "vendor": str(alpha.pk),
                "ordering": "commitment_number",
                "page_size": 1,
            },
        )
        self.assertEqual(commitments.status_code, status.HTTP_200_OK)
        self.assertEqual(commitments.data["count"], 1)
        self.assertEqual(commitments.data["results"][0]["id"], str(second.pk))

        lines = self.client.get(
            self.line_list_url(self.commitment),
            {
                "search": "Commitment line",
                "ordering": "line_number",
                "page_size": 1,
            },
        )
        self.assertEqual(lines.status_code, status.HTTP_200_OK)
        self.assertEqual(lines.data["count"], 1)
        self.assertEqual(lines.data["results"][0]["id"], str(self.line.pk))

        invalid_ordering = self.client.get(
            self.vendor_list_url(),
            {"ordering": "organization__name"},
        )
        self.assertEqual(
            invalid_ordering.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        invalid_status = self.client.get(
            self.commitment_list_url(self.graph["project"]),
            {"status": "approved"},
        )
        self.assertEqual(
            invalid_status.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_foreign_nested_parents_details_and_actions_are_safe_not_found(self):
        requests = (
            ("get", self.vendor_detail_url(self.foreign_vendor), None),
            (
                "post",
                self.vendor_action_url(self.foreign_vendor, "deactivate"),
                {},
            ),
            ("get", self.contact_list_url(self.foreign_vendor), None),
            ("patch", self.contact_detail_url(self.foreign_contact), {}),
            (
                "post",
                self.contact_action_url(self.foreign_contact, "make-primary"),
                {},
            ),
            (
                "get",
                self.commitment_list_url(self.foreign_graph["project"]),
                None,
            ),
            (
                "get",
                self.commitment_detail_url(self.foreign_commitment),
                None,
            ),
            (
                "post",
                self.commitment_action_url(self.foreign_commitment, "execute"),
                {},
            ),
            (
                "get",
                self.commitment_action_url(self.foreign_commitment, "summary"),
                None,
            ),
            (
                "get",
                self.commitment_action_url(self.foreign_commitment, "history"),
                None,
            ),
            ("get", self.line_list_url(self.foreign_commitment), None),
            ("patch", self.line_detail_url(self.foreign_line), {}),
            (
                "post",
                self.line_action_url(self.foreign_line, "deactivate"),
                {},
            ),
        )
        for method, url, data in requests:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(
                    url,
                    data,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_404_NOT_FOUND,
                )

    def test_cross_tenant_relationship_ids_are_rejected(self):
        commitment = self.client.post(
            self.commitment_list_url(self.graph["project"]),
            self.commitment_payload(
                vendor=self.foreign_vendor,
                commitment_number="CROSS-TENANT-VENDOR",
            ),
            format="json",
        )
        self.assertEqual(commitment.status_code, status.HTTP_400_BAD_REQUEST)

        line = self.client.post(
            self.line_list_url(self.commitment),
            self.line_payload(
                assignment=self.foreign_graph["assignment"],
                line_number=50,
            ),
            format="json",
        )
        self.assertEqual(line.status_code, status.HTTP_400_BAD_REQUEST)

    def test_authority_and_calculated_fields_are_rejected(self):
        attempts = (
            (
                "post",
                self.vendor_list_url(),
                self.vendor_payload(
                    vendor_code="AUTHORITY-VENDOR",
                    organization=str(self.foreign_organization.pk),
                ),
            ),
            (
                "patch",
                self.vendor_detail_url(self.vendor),
                {"is_active": False, "created_by": str(self.foreign_owner.pk)},
            ),
            (
                "post",
                self.contact_list_url(self.vendor),
                self.contact_payload(vendor=str(self.foreign_vendor.pk)),
            ),
            (
                "patch",
                self.contact_detail_url(self.primary_contact),
                {"organization": str(self.foreign_organization.pk)},
            ),
            (
                "post",
                self.commitment_list_url(self.graph["project"]),
                self.commitment_payload(
                    commitment_number="PROTECTED-COMMITMENT",
                    project=str(self.foreign_graph["project"].pk),
                    status="executed",
                    original_amount="999999.00",
                    current_amount="999999.00",
                ),
            ),
            (
                "patch",
                self.commitment_detail_url(self.commitment),
                {
                    "status": "executed",
                    "original_amount": "1.00",
                    "executed_by": str(self.foreign_owner.pk),
                },
            ),
            (
                "post",
                self.line_list_url(self.commitment),
                self.line_payload(
                    line_number=60,
                    commitment=str(self.foreign_commitment.pk),
                    amount="0.01",
                    is_active=False,
                ),
            ),
            (
                "patch",
                self.line_detail_url(self.line),
                {
                    "project_cost_code": str(
                        self.foreign_graph["assignment"].pk
                    ),
                    "amount": "0.01",
                },
            ),
        )
        for method, url, payload in attempts:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(
                    url,
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
        self.vendor.refresh_from_db()
        self.commitment.refresh_from_db()
        self.line.refresh_from_db()
        self.assertTrue(self.vendor.is_active)
        self.assertEqual(self.commitment.status, ProjectCommitment.Status.DRAFT)
        self.assertEqual(str(self.commitment.original_amount), "0.00")
        self.assertEqual(str(self.line.amount), "125.00")

    def test_team_member_can_edit_drafts_but_not_vendor_or_commitment_lifecycle(self):
        self.client.force_authenticate(self.team)
        vendor_response = self.client.post(
            self.vendor_list_url(),
            self.vendor_payload(vendor_code="TEAM-VENDOR"),
            format="json",
        )
        self.assertEqual(vendor_response.status_code, status.HTTP_201_CREATED)
        team_vendor = Vendor.objects.get(pk=vendor_response.data["id"])
        vendor_update = self.client.patch(
            self.vendor_detail_url(team_vendor),
            {"display_name": "Team Updated Vendor"},
            format="json",
        )
        self.assertEqual(vendor_update.status_code, status.HTTP_200_OK)
        vendor_status = self.client.post(
            self.vendor_action_url(team_vendor, "deactivate"),
            {},
            format="json",
        )
        self.assertEqual(vendor_status.status_code, status.HTTP_403_FORBIDDEN)

        contact_response = self.client.post(
            self.contact_list_url(team_vendor),
            self.contact_payload(),
            format="json",
        )
        self.assertEqual(contact_response.status_code, status.HTTP_201_CREATED)
        team_contact = VendorContact.objects.get(pk=contact_response.data["id"])
        primary = self.client.post(
            self.contact_action_url(team_contact, "make-primary"),
            {},
            format="json",
        )
        self.assertEqual(primary.status_code, status.HTTP_200_OK)
        contact_deactivate = self.client.post(
            self.contact_action_url(team_contact, "deactivate"),
            {},
            format="json",
        )
        self.assertEqual(contact_deactivate.status_code, status.HTTP_200_OK)

        commitment_response = self.client.post(
            self.commitment_list_url(self.graph["project"]),
            self.commitment_payload(
                vendor=team_vendor,
                commitment_number="TEAM-COMMITMENT",
            ),
            format="json",
        )
        self.assertEqual(
            commitment_response.status_code,
            status.HTTP_201_CREATED,
        )
        team_commitment = ProjectCommitment.objects.get(
            pk=commitment_response.data["id"]
        )
        commitment_update = self.client.patch(
            self.commitment_detail_url(team_commitment),
            {"title": "Team Updated Commitment"},
            format="json",
        )
        self.assertEqual(commitment_update.status_code, status.HTTP_200_OK)
        line_response = self.client.post(
            self.line_list_url(team_commitment),
            self.line_payload(line_number=70),
            format="json",
        )
        self.assertEqual(line_response.status_code, status.HTTP_201_CREATED)
        team_line = CommitmentLine.objects.get(pk=line_response.data["id"])
        line_update = self.client.patch(
            self.line_detail_url(team_line),
            {"description": "Team updated line"},
            format="json",
        )
        self.assertEqual(line_update.status_code, status.HTTP_200_OK)
        line_deactivate = self.client.post(
            self.line_action_url(team_line, "deactivate"),
            {},
            format="json",
        )
        self.assertEqual(line_deactivate.status_code, status.HTTP_200_OK)

        for action, payload in (
            ("execute", {}),
            ("void", {"reason": "Not owner authorized."}),
        ):
            with self.subTest(action=action):
                denied = self.client.post(
                    self.commitment_action_url(team_commitment, action),
                    payload,
                    format="json",
                )
                self.assertEqual(
                    denied.status_code,
                    status.HTTP_403_FORBIDDEN,
                )

    def test_viewer_is_read_only_but_can_read_every_resource(self):
        self.client.force_authenticate(self.viewer)
        reads = (
            self.vendor_list_url(),
            self.vendor_detail_url(self.vendor),
            self.contact_list_url(self.vendor),
            self.commitment_list_url(self.graph["project"]),
            self.commitment_detail_url(self.commitment),
            self.commitment_action_url(self.commitment, "summary"),
            self.commitment_action_url(self.commitment, "history"),
            self.line_list_url(self.commitment),
        )
        for url in reads:
            with self.subTest(url=url):
                self.assertEqual(
                    self.client.get(url).status_code,
                    status.HTTP_200_OK,
                )

        writes = (
            ("post", self.vendor_list_url(), self.vendor_payload()),
            (
                "patch",
                self.vendor_detail_url(self.vendor),
                {"display_name": "Viewer edit"},
            ),
            (
                "post",
                self.vendor_action_url(self.vendor, "deactivate"),
                {},
            ),
            (
                "post",
                self.contact_list_url(self.vendor),
                self.contact_payload(),
            ),
            (
                "patch",
                self.contact_detail_url(self.primary_contact),
                {"title": "Viewer edit"},
            ),
            (
                "post",
                self.commitment_list_url(self.graph["project"]),
                self.commitment_payload(),
            ),
            (
                "patch",
                self.commitment_detail_url(self.commitment),
                {"title": "Viewer edit"},
            ),
            (
                "post",
                self.commitment_action_url(self.commitment, "execute"),
                {},
            ),
            (
                "post",
                self.line_list_url(self.commitment),
                self.line_payload(line_number=80),
            ),
            (
                "patch",
                self.line_detail_url(self.line),
                {"description": "Viewer edit"},
            ),
            (
                "post",
                self.line_action_url(self.line, "deactivate"),
                {},
            ),
        )
        for method, url, payload in writes:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(
                    url,
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_403_FORBIDDEN,
                )

    def test_unauthenticated_requests_are_denied(self):
        self.client.force_authenticate(user=None)
        requests = (
            ("get", self.vendor_list_url(), None),
            ("post", self.vendor_list_url(), self.vendor_payload()),
            ("get", self.contact_list_url(self.vendor), None),
            (
                "get",
                self.commitment_list_url(self.graph["project"]),
                None,
            ),
            ("get", self.commitment_detail_url(self.commitment), None),
            (
                "post",
                self.commitment_action_url(self.commitment, "execute"),
                {},
            ),
            ("get", self.line_list_url(self.commitment), None),
        )
        for method, url, payload in requests:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(
                    url,
                    payload,
                    format="json",
                )
                self.assertIn(
                    response.status_code,
                    {
                        status.HTTP_401_UNAUTHORIZED,
                        status.HTTP_403_FORBIDDEN,
                    },
                )

    @override_settings(
        BUILDSIGHT_DEFAULT_PRODUCT_MODE=ProductMode.LEGACY_OPPORTUNITIES,
        BUILDSIGHT_PRODUCT_MODE_OVERRIDES={},
    )
    def test_legacy_only_customer_cannot_access_vendor_commitment_apis(self):
        requests = (
            ("get", self.vendor_list_url(), None),
            ("post", self.vendor_list_url(), self.vendor_payload()),
            ("get", self.contact_list_url(self.vendor), None),
            (
                "get",
                self.commitment_list_url(self.graph["project"]),
                None,
            ),
            ("get", self.commitment_detail_url(self.commitment), None),
            ("get", self.line_list_url(self.commitment), None),
        )
        for method, url, payload in requests:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(
                    url,
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(response.data["code"], "product_access_denied")

    def test_history_is_tenant_scoped_and_contains_no_foreign_event(self):
        created = self.client.post(
            self.commitment_list_url(self.graph["project"]),
            self.commitment_payload(commitment_number="HISTORY-COMMITMENT"),
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        commitment = ProjectCommitment.objects.get(pk=created.data["id"])
        AuditEvent.objects.create(
            organization=self.foreign_organization,
            actor=self.foreign_owner,
            event_type="commitment.foreign_probe",
            object_type=commitment._meta.label_lower,
            object_id=str(commitment.pk),
            description="Foreign event must never be returned.",
            metadata={"secret_marker": "FOREIGN-HISTORY-MARKER"},
        )
        history = self.client.get(
            self.commitment_action_url(commitment, "history")
        )
        self.assertEqual(history.status_code, status.HTTP_200_OK)
        rendered = str(history.data)
        self.assertIn("commitment.created", rendered)
        self.assertNotIn("FOREIGN-HISTORY-MARKER", rendered)
        self.assertNotIn("commitment.foreign_probe", rendered)

    def test_put_and_delete_are_not_exposed(self):
        requests = (
            ("put", self.vendor_detail_url(self.vendor), {}),
            ("delete", self.vendor_detail_url(self.vendor), None),
            ("put", self.contact_detail_url(self.primary_contact), {}),
            ("delete", self.contact_detail_url(self.primary_contact), None),
            ("put", self.commitment_detail_url(self.commitment), {}),
            ("delete", self.commitment_detail_url(self.commitment), None),
            ("put", self.line_detail_url(self.line), {}),
            ("delete", self.line_detail_url(self.line), None),
        )
        for method, url, payload in requests:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(
                    url,
                    payload,
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_405_METHOD_NOT_ALLOWED,
                )


class VendorCommitmentAdminSafetyTests(TestCase):
    def test_new_cost_control_admins_are_completely_read_only(self):
        request = RequestFactory().get("/admin/")
        for model in (
            Vendor,
            VendorContact,
            ProjectCommitment,
            CommitmentLine,
        ):
            with self.subTest(model=model.__name__):
                model_admin = admin.site._registry[model]
                field_names = {
                    field.name for field in model._meta.fields
                }
                self.assertEqual(
                    set(model_admin.get_readonly_fields(request)),
                    field_names,
                )
                self.assertFalse(model_admin.has_add_permission(request))
                self.assertFalse(model_admin.has_change_permission(request))
                self.assertFalse(model_admin.has_delete_permission(request))
