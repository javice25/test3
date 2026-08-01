from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from core.tests.helpers import verified_user, workspace_for
from cost_control.models import (
    CostCode,
    Entity,
    Phase,
    Project,
    ProjectCostCode,
)

from .helpers import (
    create_cost_code,
    create_entity,
    create_foundation_graph,
    create_phase,
    create_project,
    create_project_cost_code,
)


class CostControlFoundationModelTests(TestCase):
    def setUp(self):
        self.owner = verified_user("foundation-model-owner@example.com")
        self.organization = workspace_for(
            self.owner,
            "Foundation Model Workspace",
        )
        self.other_owner = verified_user(
            "foundation-model-foreign@example.com"
        )
        self.other_organization = workspace_for(
            self.other_owner,
            "Foreign Foundation Workspace",
        )

    def assert_model_rejected(self, callback):
        with self.assertRaises((ValidationError, IntegrityError)):
            with transaction.atomic():
                callback()

    def test_for_org_scopes_every_foundation_model(self):
        own = create_foundation_graph(self.organization, stem="OWN")
        foreign = create_foundation_graph(
            self.other_organization,
            stem="FOREIGN",
        )

        for model, own_object, foreign_object in (
            (Entity, own["entity"], foreign["entity"]),
            (Project, own["project"], foreign["project"]),
            (Phase, own["phase"], foreign["phase"]),
            (CostCode, own["cost_code"], foreign["cost_code"]),
            (
                ProjectCostCode,
                own["assignment"],
                foreign["assignment"],
            ),
        ):
            with self.subTest(model=model.__name__):
                scoped = model.objects.for_org(self.organization)
                self.assertEqual(
                    list(scoped.filter(pk=own_object.pk)),
                    [own_object],
                )
                self.assertFalse(
                    scoped.filter(pk=foreign_object.pk).exists()
                )

    def test_existing_records_cannot_move_to_another_organization(self):
        graph = create_foundation_graph(self.organization, stem="IMMUTABLE")

        for instance in graph.values():
            with self.subTest(model=type(instance).__name__):
                instance.organization = self.other_organization
                self.assert_model_rejected(instance.save)

    def test_detached_existing_record_cannot_bypass_organization_immutability(self):
        entity = create_entity(self.organization, code="DETACHED")
        detached = Entity(
            id=entity.pk,
            organization=self.other_organization,
            code=entity.code,
            legal_name=entity.legal_name,
            entity_type=entity.entity_type,
        )

        self.assert_model_rejected(
            lambda: detached.save(force_update=True)
        )
        entity.refresh_from_db()
        self.assertEqual(entity.organization, self.organization)

    def test_entity_types_and_project_types_are_extensible(self):
        entity = create_entity(
            self.organization,
            code="CUSTOM-ENTITY",
            entity_type="series_joint_venture_llc",
        )
        project = create_project(
            self.organization,
            entity,
            code="CUSTOM-PROJECT",
            project_type="adaptive_reuse_research_campus",
            currency="CAD",
            timezone="America/Toronto",
        )

        self.assertEqual(entity.entity_type, "series_joint_venture_llc")
        self.assertEqual(
            project.project_type,
            "adaptive_reuse_research_campus",
        )
        self.assertEqual(project.currency, "CAD")
        self.assertEqual(project.timezone, "America/Toronto")

    def test_entity_code_is_unique_per_organization(self):
        create_entity(self.organization, code="OWNER-LLC")

        self.assert_model_rejected(
            lambda: create_entity(self.organization, code="OWNER-LLC")
        )
        reusable = create_entity(
            self.other_organization,
            code="OWNER-LLC",
        )
        self.assertEqual(reusable.organization, self.other_organization)

    def test_project_code_and_entity_organization_are_enforced(self):
        entity = create_entity(self.organization, code="ENTITY-A")
        other_entity = create_entity(
            self.other_organization,
            code="ENTITY-B",
        )
        create_project(
            self.organization,
            entity,
            code="DEVELOPMENT-1",
        )

        self.assert_model_rejected(
            lambda: create_project(
                self.organization,
                entity,
                code="DEVELOPMENT-1",
            )
        )
        reusable = create_project(
            self.other_organization,
            other_entity,
            code="DEVELOPMENT-1",
        )
        self.assertEqual(reusable.organization, self.other_organization)
        self.assert_model_rejected(
            lambda: create_project(
                self.organization,
                other_entity,
                code="CROSS-TENANT-PROJECT",
            )
        )

    def test_phase_code_and_project_organization_are_enforced(self):
        entity = create_entity(self.organization, code="PHASE-ENTITY")
        project = create_project(
            self.organization,
            entity,
            code="PHASE-PROJECT-A",
        )
        second_project = create_project(
            self.organization,
            entity,
            code="PHASE-PROJECT-B",
        )
        other_graph = create_foundation_graph(
            self.other_organization,
            stem="PHASE-FOREIGN",
        )
        create_phase(
            self.organization,
            project,
            code="CUSTOM-PHASE",
        )

        self.assert_model_rejected(
            lambda: create_phase(
                self.organization,
                project,
                code="CUSTOM-PHASE",
            )
        )
        reusable = create_phase(
            self.organization,
            second_project,
            code="CUSTOM-PHASE",
        )
        self.assertEqual(reusable.project, second_project)
        self.assert_model_rejected(
            lambda: create_phase(
                self.other_organization,
                project,
                code="WRONG-ORG",
            )
        )
        self.assert_model_rejected(
            lambda: create_phase(
                self.organization,
                other_graph["project"],
                code="WRONG-PROJECT-ORG",
            )
        )

    def test_cost_code_code_and_parent_organization_are_enforced(self):
        parent = create_cost_code(
            self.organization,
            code="01",
        )
        create_cost_code(
            self.organization,
            code="01.10",
            parent=parent,
        )
        foreign_parent = create_cost_code(
            self.other_organization,
            code="FOREIGN-PARENT",
        )

        self.assert_model_rejected(
            lambda: create_cost_code(self.organization, code="01")
        )
        reusable = create_cost_code(
            self.other_organization,
            code="01",
        )
        self.assertEqual(reusable.organization, self.other_organization)
        self.assert_model_rejected(
            lambda: create_cost_code(
                self.organization,
                code="CROSS-PARENT",
                parent=foreign_parent,
            )
        )

    def test_cost_code_rejects_self_parent_and_hierarchy_cycles(self):
        root = create_cost_code(self.organization, code="ROOT")
        child = create_cost_code(
            self.organization,
            code="CHILD",
            parent=root,
        )
        grandchild = create_cost_code(
            self.organization,
            code="GRANDCHILD",
            parent=child,
        )

        root.parent = root
        self.assert_model_rejected(root.save)
        root.parent = None

        root.parent = child
        self.assert_model_rejected(root.save)
        root.parent = grandchild
        self.assert_model_rejected(root.save)

    def test_project_cost_code_requires_one_valid_tenant_graph(self):
        graph = create_foundation_graph(self.organization, stem="GRAPH")
        second_project = create_project(
            self.organization,
            graph["entity"],
            code="GRAPH-PROJECT-2",
        )
        second_phase = create_phase(
            self.organization,
            second_project,
            code="GRAPH-PHASE-2",
        )
        foreign = create_foundation_graph(
            self.other_organization,
            stem="GRAPH-FOREIGN",
        )

        invalid_values = (
            {
                "organization": self.other_organization,
                "project": graph["project"],
                "phase": graph["phase"],
                "cost_code": graph["cost_code"],
            },
            {
                "organization": self.organization,
                "project": foreign["project"],
                "phase": foreign["phase"],
                "cost_code": foreign["cost_code"],
            },
            {
                "organization": self.organization,
                "project": graph["project"],
                "phase": second_phase,
                "cost_code": graph["cost_code"],
            },
            {
                "organization": self.organization,
                "project": graph["project"],
                "phase": graph["phase"],
                "cost_code": foreign["cost_code"],
            },
        )
        for values in invalid_values:
            with self.subTest(values=values):
                self.assert_model_rejected(
                    lambda values=values: ProjectCostCode.objects.create(
                        **values
                    )
                )

    def test_project_cost_code_duplicate_is_rejected_but_catalog_is_reusable(self):
        graph = create_foundation_graph(self.organization, stem="REUSE")

        self.assert_model_rejected(
            lambda: create_project_cost_code(
                self.organization,
                graph["project"],
                graph["phase"],
                graph["cost_code"],
            )
        )

        second_project = create_project(
            self.organization,
            graph["entity"],
            code="REUSE-PROJECT-2",
        )
        second_phase = create_phase(
            self.organization,
            second_project,
            code="REUSE-PHASE-2",
        )
        reused = create_project_cost_code(
            self.organization,
            second_project,
            second_phase,
            graph["cost_code"],
        )
        self.assertEqual(reused.cost_code, graph["cost_code"])
