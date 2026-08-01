from decimal import Decimal, InvalidOperation

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from core.models import Membership
from core.services import record_audit
from cost_control.models import BudgetLine, Project, ProjectBudget, ProjectCostCode


EDIT_ROLES = {Membership.Role.OWNER, Membership.Role.TEAM_MEMBER}
ALLOWED_BUDGET_UPDATES = {"name", "version_number", "currency", "notes"}
ALLOWED_LINE_UPDATES = {
    "original_amount",
    "forecast_to_complete",
    "notes",
    "sort_order",
}
MAX_REASON_LENGTH = 2000


class BudgetConflict(Exception):
    """A stable business-state conflict suitable for an HTTP 409 response."""

    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _organization_id(organization):
    organization_id = getattr(organization, "pk", organization)
    if not organization_id:
        raise PermissionDenied("Workspace access is required.")
    return organization_id


def _membership_for(*, organization, actor):
    if not actor or not actor.is_authenticated or not actor.is_active:
        raise PermissionDenied("Workspace access is required.")
    try:
        membership = actor.membership
    except Membership.DoesNotExist:
        raise PermissionDenied("Workspace access is required.") from None
    if membership.organization_id != _organization_id(organization):
        raise PermissionDenied("This budget is not available.")
    return membership


def _require_editor(*, organization, actor):
    membership = _membership_for(organization=organization, actor=actor)
    if membership.role not in EDIT_ROLES:
        raise PermissionDenied("Viewer accounts have read-only access.")
    return membership


def _require_owner(*, organization, actor):
    membership = _membership_for(organization=organization, actor=actor)
    if membership.role != Membership.Role.OWNER:
        raise PermissionDenied(
            "Only an organization owner can change the budget lifecycle."
        )
    return membership


def _object_id(value):
    return getattr(value, "pk", value)


def _money_value(value, *, field_name, allow_none=False):
    if value is None and allow_none:
        return None
    if value is None:
        raise ValidationError({field_name: "This field is required."})
    if isinstance(value, (bool, float)):
        raise ValidationError(
            {field_name: "Enter a decimal monetary amount."}
        )
    try:
        result = value if isinstance(value, Decimal) else Decimal(value)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError(
            {field_name: "Enter a valid monetary amount."}
        ) from exc
    if not result.is_finite():
        raise ValidationError(
            {field_name: "Monetary amounts must be finite."}
        )
    if result < Decimal("0.00"):
        raise ValidationError(
            {field_name: "Monetary amounts cannot be negative."}
        )
    return result


def _reason_value(reason):
    normalized = str(reason or "").strip()
    if not normalized:
        raise ValidationError({"reason": "A reason is required."})
    if len(normalized) > MAX_REASON_LENGTH:
        raise ValidationError(
            {
                "reason": (
                    f"Ensure this value has at most {MAX_REASON_LENGTH} "
                    "characters."
                )
            }
        )
    return normalized


def _decimal_text(value):
    return format(value, "f") if value is not None else None


def _budget_snapshot(budget):
    return {
        "name": budget.name,
        "version_number": budget.version_number,
        "status": budget.status,
        "currency": budget.currency,
        "notes": budget.notes,
    }


def _line_snapshot(line):
    return {
        "project_cost_code_id": str(line.project_cost_code_id),
        "original_amount": _decimal_text(line.original_amount),
        "forecast_to_complete": _decimal_text(line.forecast_to_complete),
        "notes": line.notes,
        "sort_order": line.sort_order,
        "is_active": line.is_active,
    }


def _scoped_budget_reference(*, organization, budget):
    organization_id = _organization_id(organization)
    try:
        return (
            ProjectBudget.objects.for_org(organization_id)
            .filter(
                pk=_object_id(budget),
                project__organization_id=organization_id,
            )
            .values("id", "project_id")
            .first()
        )
    except (TypeError, ValueError, ValidationError):
        return None


def _lock_budget(*, organization, budget):
    organization_id = _organization_id(organization)
    reference = _scoped_budget_reference(
        organization=organization_id,
        budget=budget,
    )
    if reference is None:
        raise ValidationError(
            {"budget": "Select a budget in your organization."}
        )
    project = (
        Project.objects.for_org(organization_id)
        .select_for_update()
        .filter(pk=reference["project_id"])
        .first()
    )
    if project is None:
        raise ValidationError(
            {"budget": "Select a budget in your organization."}
        )
    locked = (
        ProjectBudget.objects.for_org(organization_id)
        .select_for_update()
        .select_related("project")
        .get(pk=reference["id"], project=project)
    )
    return locked


def _lock_line(*, organization, line):
    organization_id = _organization_id(organization)
    try:
        reference = (
            BudgetLine.objects.for_org(organization_id)
            .filter(
                pk=_object_id(line),
                budget__organization_id=organization_id,
                budget__project__organization_id=organization_id,
            )
            .values("id", "budget_id")
            .first()
        )
    except (TypeError, ValueError, ValidationError):
        reference = None
    if reference is None:
        raise ValidationError(
            {"line": "Select a budget line in your organization."}
        )
    budget = _lock_budget(
        organization=organization_id,
        budget=reference["budget_id"],
    )
    locked = (
        BudgetLine.objects.for_org(organization_id)
        .select_for_update()
        .select_related(
            "budget",
            "project_cost_code__phase",
            "project_cost_code__cost_code",
        )
        .get(pk=reference["id"], budget=budget)
    )
    return locked, budget


def _locked_assignment(
    *,
    organization,
    project,
    project_cost_code,
    require_active,
):
    organization_id = _organization_id(organization)
    try:
        queryset = (
            ProjectCostCode.objects.for_org(organization_id)
            .select_for_update()
            .filter(
                pk=_object_id(project_cost_code),
                project=project,
                project__organization_id=organization_id,
                phase__organization_id=organization_id,
                phase__project=F("project"),
                cost_code__organization_id=organization_id,
            )
            .select_related("project", "phase", "cost_code")
        )
        if require_active:
            queryset = queryset.filter(
                is_active=True,
                cost_code__is_active=True,
            )
        assignment = queryset.first()
    except (TypeError, ValueError, ValidationError):
        assignment = None
    if assignment is None:
        raise ValidationError(
            {
                "project_cost_code": (
                    "Select an active project cost code assigned to this "
                    "budget project."
                )
            }
        )
    return assignment


@transaction.atomic
def create_budget(
    *,
    organization,
    actor,
    project,
    name,
    version_number,
    currency=None,
    notes="",
):
    _require_editor(organization=organization, actor=actor)
    organization_id = _organization_id(organization)
    try:
        locked_project = (
            Project.objects.for_org(organization_id)
            .select_for_update()
            .filter(
                pk=_object_id(project),
                entity__organization_id=organization_id,
            )
            .first()
        )
    except (TypeError, ValueError, ValidationError):
        locked_project = None
    if locked_project is None:
        raise ValidationError(
            {"project": "Select a project in your organization."}
        )
    budget = ProjectBudget(
        organization_id=organization_id,
        project=locked_project,
        name=name,
        version_number=version_number,
        status=ProjectBudget.Status.DRAFT,
        currency=(locked_project.currency if currency is None else currency),
        notes=notes,
    )
    try:
        budget.save()
    except IntegrityError as exc:
        raise BudgetConflict(
            "budget_version_conflict",
            "This project already has the selected budget version.",
        ) from exc
    record_audit(
        organization=budget.organization,
        actor=actor,
        event_type="budget.created",
        target=budget,
        description="Draft project budget created.",
        metadata={
            "project_id": str(budget.project_id),
            "after": _budget_snapshot(budget),
        },
    )
    return budget


@transaction.atomic
def update_draft_budget(*, organization, actor, budget, **changes):
    _require_editor(organization=organization, actor=actor)
    unknown = set(changes) - ALLOWED_BUDGET_UPDATES
    if unknown:
        raise ValidationError(
            {
                field_name: "This field cannot be changed."
                for field_name in sorted(unknown)
            }
        )
    locked = _lock_budget(organization=organization, budget=budget)
    if locked.status != ProjectBudget.Status.DRAFT:
        raise BudgetConflict(
            "budget_not_draft",
            "Only draft budget metadata can be changed.",
        )
    before = _budget_snapshot(locked)
    for field_name, value in changes.items():
        setattr(locked, field_name, value)
    try:
        locked.save()
    except IntegrityError as exc:
        raise BudgetConflict(
            "budget_version_conflict",
            "This project already has the selected budget version.",
        ) from exc
    after = _budget_snapshot(locked)
    if after != before:
        record_audit(
            organization=locked.organization,
            actor=actor,
            event_type="budget.updated",
            target=locked,
            description="Draft project budget metadata updated.",
            metadata={
                "project_id": str(locked.project_id),
                "before": before,
                "after": after,
            },
        )
    return locked


@transaction.atomic
def create_budget_line(
    *,
    organization,
    actor,
    budget,
    project_cost_code,
    original_amount,
    forecast_to_complete=None,
    notes="",
    sort_order=0,
):
    _require_editor(organization=organization, actor=actor)
    locked_budget = _lock_budget(organization=organization, budget=budget)
    if locked_budget.status != ProjectBudget.Status.DRAFT:
        raise BudgetConflict(
            "budget_not_draft",
            "Budget lines can only be added to a draft budget.",
        )
    assignment = _locked_assignment(
        organization=organization,
        project=locked_budget.project,
        project_cost_code=project_cost_code,
        require_active=True,
    )
    line = BudgetLine(
        organization=locked_budget.organization,
        budget=locked_budget,
        project_cost_code=assignment,
        original_amount=_money_value(
            original_amount,
            field_name="original_amount",
        ),
        forecast_to_complete=_money_value(
            forecast_to_complete,
            field_name="forecast_to_complete",
            allow_none=True,
        ),
        notes=notes,
        sort_order=sort_order,
    )
    try:
        line.save()
    except IntegrityError as exc:
        raise BudgetConflict(
            "budget_line_duplicate",
            "This project cost code already has a line in the budget.",
        ) from exc
    record_audit(
        organization=line.organization,
        actor=actor,
        event_type="budget_line.created",
        target=line,
        description="Draft budget line created.",
        metadata={
            "budget_id": str(line.budget_id),
            "after": _line_snapshot(line),
        },
    )
    return line


@transaction.atomic
def update_draft_budget_line(*, organization, actor, line, **changes):
    _require_editor(organization=organization, actor=actor)
    unknown = set(changes) - ALLOWED_LINE_UPDATES
    if unknown:
        raise ValidationError(
            {
                field_name: "This field cannot be changed."
                for field_name in sorted(unknown)
            }
        )
    locked, budget = _lock_line(organization=organization, line=line)
    if budget.status != ProjectBudget.Status.DRAFT:
        raise BudgetConflict(
            "budget_not_draft",
            "Budget lines can only be edited while the budget is a draft.",
        )
    before = _line_snapshot(locked)
    if "original_amount" in changes:
        changes["original_amount"] = _money_value(
            changes["original_amount"],
            field_name="original_amount",
        )
    if "forecast_to_complete" in changes:
        changes["forecast_to_complete"] = _money_value(
            changes["forecast_to_complete"],
            field_name="forecast_to_complete",
            allow_none=True,
        )
    for field_name, value in changes.items():
        setattr(locked, field_name, value)
    locked.save()
    after = _line_snapshot(locked)
    if after != before:
        amount_changed = (
            before["original_amount"] != after["original_amount"]
        )
        record_audit(
            organization=locked.organization,
            actor=actor,
            event_type=(
                "budget_line.original_amount_changed"
                if amount_changed
                else "budget_line.updated"
            ),
            target=locked,
            description=(
                "Draft budget original amount changed."
                if amount_changed
                else "Draft budget line updated."
            ),
            metadata={
                "budget_id": str(locked.budget_id),
                "before": before,
                "after": after,
            },
        )
    return locked


@transaction.atomic
def deactivate_budget_line(*, organization, actor, line):
    _require_editor(organization=organization, actor=actor)
    locked, budget = _lock_line(organization=organization, line=line)
    if budget.status != ProjectBudget.Status.DRAFT:
        raise BudgetConflict(
            "budget_not_draft",
            "Budget lines can only be deactivated while the budget is a draft.",
        )
    if not locked.is_active:
        return locked
    before = _line_snapshot(locked)
    locked.is_active = False
    locked.save(update_fields=["is_active", "updated_at"])
    record_audit(
        organization=locked.organization,
        actor=actor,
        event_type="budget_line.deactivated",
        target=locked,
        description="Draft budget line deactivated without deletion.",
        metadata={
            "budget_id": str(locked.budget_id),
            "before": before,
            "after": _line_snapshot(locked),
        },
    )
    return locked


@transaction.atomic
def activate_budget(*, organization, actor, budget):
    _require_owner(organization=organization, actor=actor)
    locked = _lock_budget(organization=organization, budget=budget)
    project_budgets = list(
        ProjectBudget.objects.for_org(locked.organization_id)
        .select_for_update()
        .filter(project=locked.project)
        .order_by("id")
    )
    locked = next(item for item in project_budgets if item.pk == locked.pk)
    if locked.status != ProjectBudget.Status.DRAFT:
        raise BudgetConflict(
            "budget_not_draft",
            "Only a draft budget can be activated.",
        )
    if any(
        item.status == ProjectBudget.Status.ACTIVE
        for item in project_budgets
        if item.pk != locked.pk
    ):
        raise BudgetConflict(
            "active_budget_exists",
            "This project already has an active budget.",
        )
    active_lines = list(
        BudgetLine.objects.for_org(locked.organization_id)
        .select_for_update()
        .filter(budget=locked, is_active=True)
        .order_by("id")
    )
    if not active_lines:
        raise BudgetConflict(
            "budget_has_no_active_lines",
            "Add at least one active budget line before activation.",
        )
    before = _budget_snapshot(locked)
    locked.status = ProjectBudget.Status.ACTIVE
    locked.activated_at = timezone.now()
    locked.activated_by = actor
    try:
        locked.save(
            update_fields=[
                "status",
                "activated_at",
                "activated_by",
                "updated_at",
            ]
        )
    except IntegrityError as exc:
        raise BudgetConflict(
            "active_budget_exists",
            "This project already has an active budget.",
        ) from exc
    record_audit(
        organization=locked.organization,
        actor=actor,
        event_type="budget.activated",
        target=locked,
        description="Project budget activated and original amounts locked.",
        metadata={
            "project_id": str(locked.project_id),
            "active_line_count": len(active_lines),
            "before": before,
            "after": _budget_snapshot(locked),
        },
    )
    return locked


@transaction.atomic
def archive_budget(*, organization, actor, budget, reason):
    _require_owner(organization=organization, actor=actor)
    reason = _reason_value(reason)
    locked = _lock_budget(organization=organization, budget=budget)
    if locked.status != ProjectBudget.Status.ACTIVE:
        raise BudgetConflict(
            "budget_not_active",
            "Only an active budget can be archived.",
        )
    before = _budget_snapshot(locked)
    locked.status = ProjectBudget.Status.ARCHIVED
    locked.archived_at = timezone.now()
    locked.archived_by = actor
    locked.save(
        update_fields=[
            "status",
            "archived_at",
            "archived_by",
            "updated_at",
        ]
    )
    record_audit(
        organization=locked.organization,
        actor=actor,
        event_type="budget.archived",
        target=locked,
        description="Project budget archived without deletion.",
        metadata={
            "project_id": str(locked.project_id),
            "reason": reason,
            "before": before,
            "after": _budget_snapshot(locked),
        },
    )
    return locked


@transaction.atomic
def update_budget_line_forecast(
    *,
    organization,
    actor,
    line,
    forecast_to_complete,
    reason,
):
    _require_editor(organization=organization, actor=actor)
    reason = _reason_value(reason)
    amount = _money_value(
        forecast_to_complete,
        field_name="forecast_to_complete",
        allow_none=True,
    )
    locked, budget = _lock_line(organization=organization, line=line)
    if budget.status != ProjectBudget.Status.ACTIVE:
        raise BudgetConflict(
            "budget_not_active",
            "Forecasts can only be changed on an active budget.",
        )
    if not locked.is_active:
        raise BudgetConflict(
            "budget_line_inactive",
            "Forecasts cannot be changed on an inactive budget line.",
        )
    before = _line_snapshot(locked)
    if locked.forecast_to_complete == amount:
        return locked
    locked.forecast_to_complete = amount
    locked.save(update_fields=["forecast_to_complete", "updated_at"])
    record_audit(
        organization=locked.organization,
        actor=actor,
        event_type="budget_line.forecast_changed",
        target=locked,
        description="Active-budget forecast to complete changed.",
        metadata={
            "budget_id": str(locked.budget_id),
            "reason": reason,
            "before": before,
            "after": _line_snapshot(locked),
        },
    )
    return locked


def _bulk_error(index, field_name, message):
    raise ValidationError({f"lines.{index}.{field_name}": message})


@transaction.atomic
def bulk_upsert_budget_lines(*, organization, actor, budget, lines):
    _require_editor(organization=organization, actor=actor)
    locked_budget = _lock_budget(organization=organization, budget=budget)
    if locked_budget.status != ProjectBudget.Status.DRAFT:
        raise BudgetConflict(
            "budget_not_draft",
            "Bulk budget entry is only available for draft budgets.",
        )
    if not isinstance(lines, (list, tuple)) or not lines:
        raise ValidationError(
            {"lines": "Provide at least one draft budget line."}
        )

    normalized = []
    seen_assignment_ids = set()
    for index, raw in enumerate(lines):
        if not isinstance(raw, dict):
            _bulk_error(index, "detail", "Each line must be an object.")
        unknown = set(raw) - ({"project_cost_code"} | ALLOWED_LINE_UPDATES)
        if unknown:
            field_name = sorted(unknown)[0]
            _bulk_error(index, field_name, "This field is not accepted.")
        if "project_cost_code" not in raw:
            _bulk_error(index, "project_cost_code", "This field is required.")
        assignment_id = _object_id(raw["project_cost_code"])
        if assignment_id in seen_assignment_ids:
            _bulk_error(
                index,
                "project_cost_code",
                "Each project cost code may appear only once.",
            )
        seen_assignment_ids.add(assignment_id)
        values = dict(raw)
        values["project_cost_code_id"] = assignment_id
        if "original_amount" in values:
            try:
                values["original_amount"] = _money_value(
                    values["original_amount"],
                    field_name="original_amount",
                )
            except ValidationError as error:
                message = error.message_dict["original_amount"][0]
                _bulk_error(index, "original_amount", message)
        if "forecast_to_complete" in values:
            try:
                values["forecast_to_complete"] = _money_value(
                    values["forecast_to_complete"],
                    field_name="forecast_to_complete",
                    allow_none=True,
                )
            except ValidationError as error:
                message = error.message_dict["forecast_to_complete"][0]
                _bulk_error(index, "forecast_to_complete", message)
        normalized.append(values)

    existing = {
        item.project_cost_code_id: item
        for item in (
            BudgetLine.objects.for_org(locked_budget.organization_id)
            .select_for_update()
            .filter(budget=locked_budget)
            .order_by("id")
        )
    }
    assignments = {}
    for index, values in enumerate(normalized):
        assignment_id = values["project_cost_code_id"]
        try:
            assignments[assignment_id] = _locked_assignment(
                organization=organization,
                project=locked_budget.project,
                project_cost_code=assignment_id,
                require_active=assignment_id not in existing,
            )
        except ValidationError:
            _bulk_error(
                index,
                "project_cost_code",
                (
                    "Select an active project cost code assigned to this "
                    "budget project."
                ),
            )

    results = []
    created_count = 0
    updated_count = 0
    for index, values in enumerate(normalized):
        assignment_id = values.pop("project_cost_code_id")
        values.pop("project_cost_code", None)
        line = existing.get(assignment_id)
        if line is None:
            if "original_amount" not in values:
                _bulk_error(index, "original_amount", "This field is required.")
            line = BudgetLine(
                organization=locked_budget.organization,
                budget=locked_budget,
                project_cost_code=assignments[assignment_id],
                original_amount=values.pop("original_amount"),
                forecast_to_complete=values.pop(
                    "forecast_to_complete",
                    None,
                ),
                notes=values.pop("notes", ""),
                sort_order=values.pop("sort_order", 0),
            )
            try:
                line.save()
            except ValidationError as error:
                field_name = next(iter(error.message_dict), "detail")
                _bulk_error(
                    index,
                    field_name,
                    error.message_dict[field_name][0],
                )
            record_audit(
                organization=line.organization,
                actor=actor,
                event_type="budget_line.created",
                target=line,
                description="Draft budget line created through bulk entry.",
                metadata={
                    "budget_id": str(line.budget_id),
                    "after": _line_snapshot(line),
                    "bulk": True,
                },
            )
            created_count += 1
        else:
            before = _line_snapshot(line)
            for field_name, value in values.items():
                setattr(line, field_name, value)
            try:
                line.save()
            except ValidationError as error:
                field_name = next(iter(error.message_dict), "detail")
                _bulk_error(
                    index,
                    field_name,
                    error.message_dict[field_name][0],
                )
            after = _line_snapshot(line)
            if after != before:
                updated_count += 1
                amount_changed = (
                    before["original_amount"] != after["original_amount"]
                )
                record_audit(
                    organization=line.organization,
                    actor=actor,
                    event_type=(
                        "budget_line.original_amount_changed"
                        if amount_changed
                        else "budget_line.updated"
                    ),
                    target=line,
                    description=(
                        "Draft budget original amount changed through bulk entry."
                        if amount_changed
                        else "Draft budget line updated through bulk entry."
                    ),
                    metadata={
                        "budget_id": str(line.budget_id),
                        "before": before,
                        "after": after,
                        "bulk": True,
                    },
                )
        results.append(line)
    return {
        "results": results,
        "created_count": created_count,
        "updated_count": updated_count,
    }
