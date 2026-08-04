from decimal import Decimal, InvalidOperation, localcontext

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Sum
from django.utils import timezone

from core.models import Membership
from core.services import record_audit
from cost_control.models import (
    CommitmentLine,
    Project,
    ProjectCommitment,
    ProjectCostCode,
    Vendor,
)


EDIT_ROLES = {Membership.Role.OWNER, Membership.Role.TEAM_MEMBER}
MONEY_QUANTUM = Decimal("0.01")
ZERO_MONEY = Decimal("0.00")
MAX_REASON_LENGTH = 2000
ALLOWED_COMMITMENT_UPDATES = {
    "vendor",
    "commitment_number",
    "title",
    "commitment_type",
    "description",
    "executed_date",
    "start_date",
    "completion_date",
    "currency",
    "retention_percent",
    "payment_terms",
    "external_reference",
    "notes",
}
ALLOWED_LINE_UPDATES = {
    "project_cost_code",
    "line_number",
    "description",
    "quantity",
    "unit_cost",
    "notes",
}


class CommitmentConflict(Exception):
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
        raise PermissionDenied("This commitment is not available.")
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
            "Only an organization owner can change commitment lifecycle."
        )
    return membership


def _object_id(value):
    return getattr(value, "pk", value)


def _decimal_value(value, *, field_name, minimum=None, maximum=None):
    if value is None or isinstance(value, (bool, float)):
        raise ValidationError({field_name: "Enter a decimal value."})
    try:
        result = value if isinstance(value, Decimal) else Decimal(value)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError({field_name: "Enter a decimal value."}) from exc
    if not result.is_finite():
        raise ValidationError({field_name: "Value must be finite."})
    if minimum is not None and result < minimum:
        raise ValidationError(
            {field_name: f"Value must be at least {format(minimum, 'f')}."}
        )
    if maximum is not None and result > maximum:
        raise ValidationError(
            {field_name: f"Value cannot exceed {format(maximum, 'f')}."}
        )
    return result


def _reason_value(reason):
    normalized = str(reason or "").strip()
    if not normalized:
        raise ValidationError({"reason": "A void reason is required."})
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


def _commitment_snapshot(commitment):
    return {
        "project_id": str(commitment.project_id),
        "vendor_id": str(commitment.vendor_id),
        "commitment_number": commitment.commitment_number,
        "title": commitment.title,
        "commitment_type": commitment.commitment_type,
        "status": commitment.status,
        "description": commitment.description,
        "executed_date": (
            commitment.executed_date.isoformat()
            if commitment.executed_date
            else None
        ),
        "start_date": (
            commitment.start_date.isoformat() if commitment.start_date else None
        ),
        "completion_date": (
            commitment.completion_date.isoformat()
            if commitment.completion_date
            else None
        ),
        "original_amount": _decimal_text(commitment.original_amount),
        "current_amount": _decimal_text(commitment.current_amount),
        "currency": commitment.currency,
        "retention_percent": _decimal_text(commitment.retention_percent),
        "payment_terms": commitment.payment_terms,
        "external_reference": commitment.external_reference,
        "notes": commitment.notes,
        "void_reason": commitment.void_reason,
        "executed_by_id": (
            str(commitment.executed_by_id)
            if commitment.executed_by_id
            else None
        ),
        "executed_at": (
            commitment.executed_at.isoformat()
            if commitment.executed_at
            else None
        ),
        "voided_by_id": (
            str(commitment.voided_by_id)
            if commitment.voided_by_id
            else None
        ),
        "voided_at": (
            commitment.voided_at.isoformat()
            if commitment.voided_at
            else None
        ),
    }


def _line_snapshot(line):
    return {
        "commitment_id": str(line.commitment_id),
        "project_cost_code_id": str(line.project_cost_code_id),
        "line_number": line.line_number,
        "description": line.description,
        "quantity": _decimal_text(line.quantity),
        "unit_cost": _decimal_text(line.unit_cost),
        "amount": _decimal_text(line.amount),
        "notes": line.notes,
        "is_active": line.is_active,
    }


def _lock_project(*, organization, project):
    organization_id = _organization_id(organization)
    try:
        locked = (
            Project.objects.for_org(organization_id)
            .select_for_update()
            .filter(
                pk=_object_id(project),
                entity__organization_id=organization_id,
            )
            .first()
        )
    except (TypeError, ValueError, ValidationError):
        locked = None
    if locked is None:
        raise ValidationError(
            {"project": "Select a project in your organization."}
        )
    return locked


def _lock_vendor(*, organization, vendor, require_active):
    organization_id = _organization_id(organization)
    try:
        queryset = (
            Vendor.objects.for_org(organization_id)
            .select_for_update()
            .filter(pk=_object_id(vendor))
        )
        if require_active:
            queryset = queryset.filter(is_active=True)
        locked = queryset.first()
    except (TypeError, ValueError, ValidationError):
        locked = None
    if locked is None:
        message = (
            "Select an active vendor in your organization."
            if require_active
            else "Select a vendor in your organization."
        )
        raise ValidationError({"vendor": message})
    return locked


def _scoped_commitment_reference(*, organization, commitment):
    organization_id = _organization_id(organization)
    try:
        return (
            ProjectCommitment.objects.for_org(organization_id)
            .filter(
                pk=_object_id(commitment),
                project__organization_id=organization_id,
                project__entity__organization_id=organization_id,
                vendor__organization_id=organization_id,
            )
            .values("id", "project_id")
            .first()
        )
    except (TypeError, ValueError, ValidationError):
        return None


def _lock_commitment(*, organization, commitment):
    organization_id = _organization_id(organization)
    reference = _scoped_commitment_reference(
        organization=organization_id,
        commitment=commitment,
    )
    if reference is None:
        raise ValidationError(
            {"commitment": "Select a commitment in your organization."}
        )
    project = _lock_project(
        organization=organization_id,
        project=reference["project_id"],
    )
    return (
        ProjectCommitment.objects.for_org(organization_id)
        .select_for_update()
        .select_related("project", "vendor")
        .get(pk=reference["id"], project=project)
    )


def _lock_line(*, organization, line):
    organization_id = _organization_id(organization)
    try:
        reference = (
            CommitmentLine.objects.for_org(organization_id)
            .filter(
                pk=_object_id(line),
                commitment__organization_id=organization_id,
                commitment__project__organization_id=organization_id,
                project_cost_code__organization_id=organization_id,
            )
            .values("id", "commitment_id")
            .first()
        )
    except (TypeError, ValueError, ValidationError):
        reference = None
    if reference is None:
        raise ValidationError(
            {"line": "Select a commitment line in your organization."}
        )
    commitment = _lock_commitment(
        organization=organization_id,
        commitment=reference["commitment_id"],
    )
    locked = (
        CommitmentLine.objects.for_org(organization_id)
        .select_for_update()
        .select_related(
            "commitment",
            "project_cost_code__phase",
            "project_cost_code__cost_code",
        )
        .get(pk=reference["id"], commitment=commitment)
    )
    return locked, commitment


def _lock_assignment(
    *, organization, project, project_cost_code, require_active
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
                    "Select an active project cost code assigned to the "
                    "commitment project."
                )
            }
        )
    return assignment


def _ensure_draft(commitment, *, operation):
    if commitment.status != ProjectCommitment.Status.DRAFT:
        raise CommitmentConflict(
            "commitment_not_draft",
            f"Only a draft commitment can be {operation}.",
        )


def _locked_lines(commitment):
    lines = list(
        CommitmentLine._base_manager
        .select_for_update()
        .filter(commitment_id=commitment.pk)
        .order_by("id")
    )
    if any(
        line.organization_id != commitment.organization_id for line in lines
    ):
        raise ValidationError(
            {"lines": "Every line must belong to the commitment organization."}
        )
    return lines


def _sum_active_lines(lines):
    with localcontext() as context:
        context.prec = 50
        total = sum(
            (line.amount for line in lines if line.is_active),
            ZERO_MONEY,
        )
        return total.quantize(MONEY_QUANTUM)


def _recalculate_locked_commitment(*, commitment, actor, lines=None):
    lines = _locked_lines(commitment) if lines is None else lines
    total = _sum_active_lines(lines)
    if commitment.current_amount != total or commitment.updated_by_id != actor.pk:
        commitment.current_amount = total
        commitment.updated_by = actor
        commitment.save(
            update_fields=["current_amount", "updated_by", "updated_at"]
        )
    return total


@transaction.atomic
def create_draft_commitment(
    *,
    organization,
    actor,
    project,
    vendor,
    commitment_number,
    title,
    commitment_type,
    description="",
    executed_date=None,
    start_date=None,
    completion_date=None,
    currency=None,
    retention_percent=ZERO_MONEY,
    payment_terms="",
    external_reference="",
    notes="",
):
    _require_editor(organization=organization, actor=actor)
    organization_id = _organization_id(organization)
    locked_project = _lock_project(
        organization=organization_id,
        project=project,
    )
    locked_vendor = _lock_vendor(
        organization=organization_id,
        vendor=vendor,
        require_active=True,
    )
    normalized_number = str(commitment_number or "").strip().upper()
    if ProjectCommitment.objects.for_org(organization_id).filter(
        project=locked_project,
        commitment_number=normalized_number,
    ).exists():
        raise CommitmentConflict(
            "commitment_number_conflict",
            "This project already has the selected commitment number.",
        )
    commitment = ProjectCommitment(
        organization_id=organization_id,
        project=locked_project,
        vendor=locked_vendor,
        commitment_number=normalized_number,
        title=title,
        commitment_type=commitment_type,
        status=ProjectCommitment.Status.DRAFT,
        description=description,
        executed_date=executed_date,
        start_date=start_date,
        completion_date=completion_date,
        original_amount=ZERO_MONEY,
        current_amount=ZERO_MONEY,
        currency=(locked_project.currency if currency is None else currency),
        retention_percent=_decimal_value(
            retention_percent,
            field_name="retention_percent",
            minimum=Decimal("0.00"),
            maximum=Decimal("100.00"),
        ),
        payment_terms=payment_terms,
        external_reference=external_reference,
        notes=notes,
        created_by=actor,
        updated_by=actor,
    )
    try:
        commitment.save()
    except IntegrityError as exc:
        raise CommitmentConflict(
            "commitment_number_conflict",
            "This project already has the selected commitment number.",
        ) from exc
    record_audit(
        organization=commitment.organization,
        actor=actor,
        event_type="commitment.created",
        target=commitment,
        description="Draft project commitment created.",
        metadata={"after": _commitment_snapshot(commitment)},
    )
    return commitment


@transaction.atomic
def update_draft_commitment(*, organization, actor, commitment, **changes):
    _require_editor(organization=organization, actor=actor)
    unknown = set(changes) - ALLOWED_COMMITMENT_UPDATES
    if unknown:
        raise ValidationError(
            {
                field_name: "This field cannot be changed."
                for field_name in sorted(unknown)
            }
        )
    locked = _lock_commitment(
        organization=organization,
        commitment=commitment,
    )
    _ensure_draft(locked, operation="changed")
    before = _commitment_snapshot(locked)
    if "vendor" in changes:
        changes["vendor"] = _lock_vendor(
            organization=organization,
            vendor=changes["vendor"],
            require_active=True,
        )
    if "retention_percent" in changes:
        changes["retention_percent"] = _decimal_value(
            changes["retention_percent"],
            field_name="retention_percent",
            minimum=Decimal("0.00"),
            maximum=Decimal("100.00"),
        )
    if "commitment_number" in changes:
        normalized_number = str(changes["commitment_number"] or "").strip().upper()
        if ProjectCommitment.objects.for_org(locked.organization_id).filter(
            project=locked.project,
            commitment_number=normalized_number,
        ).exclude(pk=locked.pk).exists():
            raise CommitmentConflict(
                "commitment_number_conflict",
                "This project already has the selected commitment number.",
            )
        changes["commitment_number"] = normalized_number
    for field_name, value in changes.items():
        setattr(locked, field_name, value)
    locked.updated_by = actor
    try:
        locked.save()
    except IntegrityError as exc:
        raise CommitmentConflict(
            "commitment_number_conflict",
            "This project already has the selected commitment number.",
        ) from exc
    after = _commitment_snapshot(locked)
    if after != before:
        record_audit(
            organization=locked.organization,
            actor=actor,
            event_type="commitment.updated",
            target=locked,
            description="Draft project commitment updated.",
            metadata={"before": before, "after": after},
        )
    return locked


@transaction.atomic
def add_commitment_line(
    *,
    organization,
    actor,
    commitment,
    project_cost_code,
    line_number,
    description,
    quantity,
    unit_cost,
    notes="",
):
    _require_editor(organization=organization, actor=actor)
    locked_commitment = _lock_commitment(
        organization=organization,
        commitment=commitment,
    )
    _ensure_draft(locked_commitment, operation="given a line")
    assignment = _lock_assignment(
        organization=organization,
        project=locked_commitment.project,
        project_cost_code=project_cost_code,
        require_active=True,
    )
    if CommitmentLine.objects.for_org(locked_commitment.organization_id).filter(
        commitment=locked_commitment,
        line_number=line_number,
    ).exists():
        raise CommitmentConflict(
            "commitment_line_number_conflict",
            "This commitment already has the selected line number.",
        )
    line = CommitmentLine(
        organization=locked_commitment.organization,
        commitment=locked_commitment,
        project_cost_code=assignment,
        line_number=line_number,
        description=description,
        quantity=_decimal_value(
            quantity,
            field_name="quantity",
            minimum=Decimal("0.0001"),
        ),
        unit_cost=_decimal_value(
            unit_cost,
            field_name="unit_cost",
            minimum=Decimal("0.0000"),
        ),
        notes=notes,
        created_by=actor,
        updated_by=actor,
    )
    try:
        line.save()
    except IntegrityError as exc:
        raise CommitmentConflict(
            "commitment_line_number_conflict",
            "This commitment already has the selected line number.",
        ) from exc
    _recalculate_locked_commitment(
        commitment=locked_commitment,
        actor=actor,
    )
    record_audit(
        organization=line.organization,
        actor=actor,
        event_type="commitment_line.created",
        target=line,
        description="Draft commitment line added.",
        metadata={
            "commitment_id": str(line.commitment_id),
            "project_id": str(locked_commitment.project_id),
            "after": _line_snapshot(line),
        },
    )
    return line


@transaction.atomic
def update_commitment_line(*, organization, actor, line, **changes):
    _require_editor(organization=organization, actor=actor)
    unknown = set(changes) - ALLOWED_LINE_UPDATES
    if unknown:
        raise ValidationError(
            {
                field_name: "This field cannot be changed."
                for field_name in sorted(unknown)
            }
        )
    locked, commitment = _lock_line(organization=organization, line=line)
    _ensure_draft(commitment, operation="given a line change")
    before = _line_snapshot(locked)
    if "quantity" in changes:
        changes["quantity"] = _decimal_value(
            changes["quantity"],
            field_name="quantity",
            minimum=Decimal("0.0001"),
        )
    if "unit_cost" in changes:
        changes["unit_cost"] = _decimal_value(
            changes["unit_cost"],
            field_name="unit_cost",
            minimum=Decimal("0.0000"),
        )
    if "project_cost_code" in changes:
        changes["project_cost_code"] = _lock_assignment(
            organization=organization,
            project=commitment.project,
            project_cost_code=changes["project_cost_code"],
            require_active=True,
        )
    if "line_number" in changes:
        if CommitmentLine.objects.for_org(commitment.organization_id).filter(
            commitment=commitment,
            line_number=changes["line_number"],
        ).exclude(pk=locked.pk).exists():
            raise CommitmentConflict(
                "commitment_line_number_conflict",
                "This commitment already has the selected line number.",
            )
    for field_name, value in changes.items():
        setattr(locked, field_name, value)
    locked.updated_by = actor
    try:
        locked.save()
    except IntegrityError as exc:
        raise CommitmentConflict(
            "commitment_line_number_conflict",
            "This commitment already has the selected line number.",
        ) from exc
    _recalculate_locked_commitment(commitment=commitment, actor=actor)
    after = _line_snapshot(locked)
    if after != before:
        record_audit(
            organization=locked.organization,
            actor=actor,
            event_type="commitment_line.updated",
            target=locked,
            description="Draft commitment line updated.",
            metadata={
                "commitment_id": str(locked.commitment_id),
                "project_id": str(commitment.project_id),
                "before": before,
                "after": after,
            },
        )
    return locked


@transaction.atomic
def deactivate_commitment_line(*, organization, actor, line):
    _require_editor(organization=organization, actor=actor)
    locked, commitment = _lock_line(organization=organization, line=line)
    _ensure_draft(commitment, operation="given a line change")
    if not locked.is_active:
        return locked
    before = _line_snapshot(locked)
    locked.is_active = False
    locked.updated_by = actor
    locked.save(update_fields=["is_active", "updated_by", "updated_at"])
    _recalculate_locked_commitment(commitment=commitment, actor=actor)
    record_audit(
        organization=locked.organization,
        actor=actor,
        event_type="commitment_line.deactivated",
        target=locked,
        description="Draft commitment line deactivated without deletion.",
        metadata={
            "commitment_id": str(locked.commitment_id),
            "project_id": str(commitment.project_id),
            "before": before,
            "after": _line_snapshot(locked),
        },
    )
    return locked


@transaction.atomic
def recalculate_draft_commitment(*, organization, actor, commitment):
    _require_editor(organization=organization, actor=actor)
    locked = _lock_commitment(
        organization=organization,
        commitment=commitment,
    )
    _ensure_draft(locked, operation="recalculated")
    _recalculate_locked_commitment(commitment=locked, actor=actor)
    return locked


@transaction.atomic
def execute_commitment(*, organization, actor, commitment):
    _require_owner(organization=organization, actor=actor)
    locked = _lock_commitment(
        organization=organization,
        commitment=commitment,
    )
    if locked.status == ProjectCommitment.Status.EXECUTED:
        raise CommitmentConflict(
            "commitment_already_executed",
            "This commitment has already been executed.",
        )
    if locked.status != ProjectCommitment.Status.DRAFT:
        raise CommitmentConflict(
            "commitment_not_draft",
            "Only a draft commitment can be executed.",
        )
    _lock_vendor(
        organization=organization,
        vendor=locked.vendor_id,
        require_active=True,
    )
    lines = _locked_lines(locked)
    active_lines = [line for line in lines if line.is_active]
    if not active_lines:
        raise ValidationError(
            {"lines": "Add at least one active line before execution."}
        )

    assignments = {
        assignment.pk: assignment
        for assignment in (
            ProjectCostCode.objects.for_org(locked.organization_id)
            .select_for_update()
            .select_related("phase", "cost_code")
            .filter(
                pk__in={line.project_cost_code_id for line in lines},
                project=locked.project,
                project__organization_id=locked.organization_id,
                phase__organization_id=locked.organization_id,
                phase__project=F("project"),
                cost_code__organization_id=locked.organization_id,
            )
            .order_by("id")
        )
    }
    for line in lines:
        assignment = assignments.get(line.project_cost_code_id)
        if assignment is None:
            raise ValidationError(
                {
                    "lines": (
                        "Every line must use a cost code assigned to the "
                        "commitment project."
                    )
                }
            )
        if line.is_active and (
            not assignment.is_active or not assignment.cost_code.is_active
        ):
            raise ValidationError(
                {"lines": "Every active line must use an active cost code."}
            )
        calculated = CommitmentLine.calculate_amount(
            line.quantity,
            line.unit_cost,
        )
        if line.amount != calculated:
            line.amount = calculated
            line.updated_by = actor
            line.save(update_fields=["amount", "updated_by", "updated_at"])

    total = _sum_active_lines(lines)
    if total <= ZERO_MONEY:
        raise ValidationError(
            {"current_amount": "Commitment total must be greater than zero."}
        )
    before = _commitment_snapshot(locked)
    locked.status = ProjectCommitment.Status.EXECUTED
    locked.original_amount = total
    locked.current_amount = total
    locked.executed_by = actor
    locked.executed_at = timezone.now()
    locked.updated_by = actor
    locked.save(
        update_fields=[
            "status",
            "original_amount",
            "current_amount",
            "executed_by",
            "executed_at",
            "updated_by",
            "updated_at",
        ]
    )
    record_audit(
        organization=locked.organization,
        actor=actor,
        event_type="commitment.executed",
        target=locked,
        description="Project commitment executed and financial terms locked.",
        metadata={
            "active_line_count": len(active_lines),
            "before": before,
            "after": _commitment_snapshot(locked),
        },
    )
    return locked


@transaction.atomic
def void_commitment(*, organization, actor, commitment, reason):
    _require_owner(organization=organization, actor=actor)
    normalized_reason = _reason_value(reason)
    locked = _lock_commitment(
        organization=organization,
        commitment=commitment,
    )
    if locked.status == ProjectCommitment.Status.VOID:
        raise CommitmentConflict(
            "commitment_already_void",
            "This commitment has already been voided.",
        )
    if locked.status != ProjectCommitment.Status.EXECUTED:
        raise CommitmentConflict(
            "commitment_not_executed",
            "Only an executed commitment can be voided.",
        )
    before = _commitment_snapshot(locked)
    locked.status = ProjectCommitment.Status.VOID
    locked.void_reason = normalized_reason
    locked.voided_by = actor
    locked.voided_at = timezone.now()
    locked.updated_by = actor
    locked.save(
        update_fields=[
            "status",
            "void_reason",
            "voided_by",
            "voided_at",
            "updated_by",
            "updated_at",
        ]
    )
    record_audit(
        organization=locked.organization,
        actor=actor,
        event_type="commitment.voided",
        target=locked,
        description="Project commitment voided without deleting history.",
        metadata={
            "reason": normalized_reason,
            "before": before,
            "after": _commitment_snapshot(locked),
        },
    )
    return locked


def get_commitment_financial_summary(
    *, organization, actor, commitment
):
    _membership_for(organization=organization, actor=actor)
    organization_id = _organization_id(organization)
    reference = _scoped_commitment_reference(
        organization=organization_id,
        commitment=commitment,
    )
    if reference is None:
        raise ValidationError(
            {"commitment": "Select a commitment in your organization."}
        )
    scoped = (
        ProjectCommitment.objects.for_org(organization_id)
        .select_related("project", "vendor")
        .get(pk=reference["id"])
    )
    rows = list(
        CommitmentLine.objects.for_org(organization_id)
        .filter(
            commitment=scoped,
            commitment__project__organization_id=organization_id,
            project_cost_code__organization_id=organization_id,
            project_cost_code__project=scoped.project,
            project_cost_code__phase__organization_id=organization_id,
            project_cost_code__phase__project=scoped.project,
            project_cost_code__cost_code__organization_id=organization_id,
            is_active=True,
        )
        .values("project_cost_code_id")
        .annotate(amount=Sum("amount"), line_count=Count("id"))
        .order_by("project_cost_code_id")
    )
    active_total = sum(
        (row["amount"] for row in rows),
        ZERO_MONEY,
    ).quantize(MONEY_QUANTUM)
    committed_amount = (
        scoped.current_amount
        if scoped.status == ProjectCommitment.Status.EXECUTED
        else ZERO_MONEY
    )
    return {
        "commitment_id": scoped.pk,
        "project_id": scoped.project_id,
        "vendor_id": scoped.vendor_id,
        "status": scoped.status,
        "currency": scoped.currency,
        "original_amount": scoped.original_amount,
        "current_amount": scoped.current_amount,
        "active_line_total": active_total,
        "committed_amount": committed_amount,
        "active_line_count": sum(row["line_count"] for row in rows),
        "cost_codes": [
            {
                "project_cost_code_id": row["project_cost_code_id"],
                "amount": row["amount"].quantize(MONEY_QUANTUM),
            }
            for row in rows
        ],
    }
