from cost_control.models import (
    BudgetLine,
    CommitmentLine,
    CostCode,
    Entity,
    Phase,
    Project,
    ProjectBudget,
    ProjectCommitment,
    ProjectCostCode,
    Vendor,
    VendorContact,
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


def create_project_budget(
    organization,
    project,
    *,
    name="Working Budget",
    version_number=1,
    **overrides,
):
    values = {
        "organization": organization,
        "project": project,
        "name": name,
        "version_number": version_number,
        "status": ProjectBudget.Status.DRAFT,
        "currency": project.currency,
        "notes": "",
    }
    values.update(overrides)
    return ProjectBudget.objects.create(**values)


def create_budget_line(
    organization,
    budget,
    project_cost_code,
    *,
    original_amount="0.00",
    forecast_to_complete=None,
    sort_order=10,
    **overrides,
):
    values = {
        "organization": organization,
        "budget": budget,
        "project_cost_code": project_cost_code,
        "original_amount": original_amount,
        "forecast_to_complete": forecast_to_complete,
        "notes": "",
        "sort_order": sort_order,
        "is_active": True,
    }
    values.update(overrides)
    return BudgetLine.objects.create(**values)


def create_vendor(
    organization,
    actor,
    *,
    vendor_code="VENDOR-1",
    **overrides,
):
    values = {
        "organization": organization,
        "vendor_code": vendor_code,
        "legal_name": f"{vendor_code} Legal Name LLC",
        "display_name": f"{vendor_code} Vendor",
        "vendor_type": Vendor.Type.SUBCONTRACTOR,
        "tax_id_last_four": "",
        "email": "",
        "phone": "",
        "website": "",
        "address_line_1": "",
        "address_line_2": "",
        "city": "",
        "state_or_region": "",
        "postal_code": "",
        "country": "US",
        "notes": "",
        "is_active": True,
        "created_by": actor,
        "updated_by": actor,
    }
    values.update(overrides)
    return Vendor.objects.create(**values)


def create_vendor_contact(
    organization,
    vendor,
    actor,
    *,
    first_name="Alex",
    last_name="Builder",
    **overrides,
):
    values = {
        "organization": organization,
        "vendor": vendor,
        "first_name": first_name,
        "last_name": last_name,
        "title": "",
        "email": "",
        "phone": "",
        "is_primary": False,
        "is_active": True,
        "created_by": actor,
        "updated_by": actor,
    }
    values.update(overrides)
    return VendorContact.objects.create(**values)


def create_project_commitment(
    organization,
    project,
    vendor,
    actor,
    *,
    commitment_number="COMMITMENT-1",
    **overrides,
):
    values = {
        "organization": organization,
        "project": project,
        "vendor": vendor,
        "commitment_number": commitment_number,
        "title": f"{commitment_number} Commitment",
        "commitment_type": ProjectCommitment.Type.SUBCONTRACT,
        "status": ProjectCommitment.Status.DRAFT,
        "description": "",
        "original_amount": "0.00",
        "current_amount": "0.00",
        "currency": project.currency,
        "retention_percent": "0.00",
        "payment_terms": "",
        "external_reference": "",
        "notes": "",
        "void_reason": "",
        "created_by": actor,
        "updated_by": actor,
    }
    values.update(overrides)
    return ProjectCommitment.objects.create(**values)


def create_commitment_line(
    organization,
    commitment,
    project_cost_code,
    actor,
    *,
    line_number=1,
    quantity="1.0000",
    unit_cost="100.0000",
    sync_commitment_total=True,
    **overrides,
):
    values = {
        "organization": organization,
        "commitment": commitment,
        "project_cost_code": project_cost_code,
        "line_number": line_number,
        "description": f"Commitment line {line_number}",
        "quantity": quantity,
        "unit_cost": unit_cost,
        "notes": "",
        "is_active": True,
        "created_by": actor,
        "updated_by": actor,
    }
    values.update(overrides)
    line = CommitmentLine.objects.create(**values)
    if sync_commitment_total:
        commitment.refresh_from_db(
            fields=["current_amount", "updated_at", "updated_by"]
        )
    return line
