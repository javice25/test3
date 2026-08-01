from cost_control.models import (
    CostCode,
    Entity,
    Phase,
    Project,
    ProjectCostCode,
)


def create_entity(organization, *, code="ENTITY-1", **overrides):
    values = {
        "organization": organization,
        "code": code,
        "legal_name": f"{code} Legal Entity LLC",
        "display_name": f"{code} Entity",
        "entity_type": "limited_liability_company",
        "external_id": "",
        "notes": "",
    }
    values.update(overrides)
    return Entity.objects.create(**values)


def create_project(
    organization,
    entity,
    *,
    code="PROJECT-1",
    **overrides,
):
    values = {
        "organization": organization,
        "entity": entity,
        "code": code,
        "name": f"{code} Project",
        "description": "",
        "project_type": "mixed_use",
        "currency": "USD",
        "timezone": "America/Los_Angeles",
        "external_id": "",
    }
    values.update(overrides)
    return Project.objects.create(**values)


def create_phase(
    organization,
    project,
    *,
    code="PHASE-1",
    sort_order=10,
    **overrides,
):
    values = {
        "organization": organization,
        "project": project,
        "code": code,
        "name": f"{code} Phase",
        "description": "",
        "sort_order": sort_order,
    }
    values.update(overrides)
    return Phase.objects.create(**values)


def create_cost_code(
    organization,
    *,
    code="COST-1",
    parent=None,
    sort_order=10,
    **overrides,
):
    values = {
        "organization": organization,
        "parent": parent,
        "code": code,
        "name": f"{code} Cost",
        "description": "",
        "sort_order": sort_order,
        "external_id": "",
    }
    values.update(overrides)
    return CostCode.objects.create(**values)


def create_project_cost_code(
    organization,
    project,
    phase,
    cost_code,
    *,
    sort_order=10,
    **overrides,
):
    values = {
        "organization": organization,
        "project": project,
        "phase": phase,
        "cost_code": cost_code,
        "project_alias": "",
        "description_override": "",
        "sort_order": sort_order,
    }
    values.update(overrides)
    return ProjectCostCode.objects.create(**values)


def create_foundation_graph(organization, *, stem="PRIMARY"):
    entity = create_entity(organization, code=f"{stem}-ENTITY")
    project = create_project(
        organization,
        entity,
        code=f"{stem}-PROJECT",
    )
    phase = create_phase(
        organization,
        project,
        code=f"{stem}-PHASE",
    )
    cost_code = create_cost_code(
        organization,
        code=f"{stem}-COST",
    )
    assignment = create_project_cost_code(
        organization,
        project,
        phase,
        cost_code,
    )
    return {
        "entity": entity,
        "project": project,
        "phase": phase,
        "cost_code": cost_code,
        "assignment": assignment,
    }
