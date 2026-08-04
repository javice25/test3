from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from core.models import Membership, Organization
from core.services import record_audit
from cost_control.models import Vendor, VendorContact
from cost_control.models.base import normalize_code


EDIT_ROLES = {Membership.Role.OWNER, Membership.Role.TEAM_MEMBER}
ALLOWED_VENDOR_UPDATES = {
    "vendor_code",
    "legal_name",
    "display_name",
    "vendor_type",
    "tax_id_last_four",
    "email",
    "phone",
    "website",
    "address_line_1",
    "address_line_2",
    "city",
    "state_or_region",
    "postal_code",
    "country",
    "notes",
}
ALLOWED_CONTACT_UPDATES = {
    "first_name",
    "last_name",
    "title",
    "email",
    "phone",
}


class VendorConflict(Exception):
    """A stable vendor business-state conflict suitable for HTTP 409."""

    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _organization_id(organization):
    organization_id = getattr(organization, "pk", organization)
    if not organization_id:
        raise PermissionDenied("Workspace access is required.")
    return organization_id


def _object_id(value):
    return getattr(value, "pk", value)


def _membership_for(*, organization, actor):
    if not actor or not actor.is_authenticated or not actor.is_active:
        raise PermissionDenied("Workspace access is required.")
    try:
        membership = actor.membership
    except Membership.DoesNotExist:
        raise PermissionDenied("Workspace access is required.") from None
    if membership.organization_id != _organization_id(organization):
        raise PermissionDenied("This vendor is not available.")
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
            "Only an organization owner can change vendor status."
        )
    return membership


def _lock_organization(organization):
    organization_id = _organization_id(organization)
    locked = (
        Organization.objects.select_for_update()
        .filter(pk=organization_id)
        .first()
    )
    if locked is None:
        raise PermissionDenied("Workspace access is required.")
    return locked


def _scoped_vendor_reference(*, organization, vendor):
    organization_id = _organization_id(organization)
    try:
        return (
            Vendor.objects.for_org(organization_id)
            .filter(pk=_object_id(vendor))
            .values("id")
            .first()
        )
    except (TypeError, ValueError, ValidationError):
        return None


def _lock_vendor(*, organization, vendor):
    locked_organization = _lock_organization(organization)
    reference = _scoped_vendor_reference(
        organization=locked_organization,
        vendor=vendor,
    )
    if reference is None:
        raise ValidationError(
            {"vendor": "Select a vendor in your organization."}
        )
    locked = (
        Vendor.objects.for_org(locked_organization.pk)
        .select_for_update()
        .get(pk=reference["id"])
    )
    return locked, locked_organization


def _scoped_contact_reference(*, organization, contact):
    organization_id = _organization_id(organization)
    try:
        return (
            VendorContact.objects.for_org(organization_id)
            .filter(
                pk=_object_id(contact),
                vendor__organization_id=organization_id,
            )
            .values("id", "vendor_id")
            .first()
        )
    except (TypeError, ValueError, ValidationError):
        return None


def _lock_contact(*, organization, contact):
    organization_id = _organization_id(organization)
    reference = _scoped_contact_reference(
        organization=organization_id,
        contact=contact,
    )
    if reference is None:
        raise ValidationError(
            {"contact": "Select a vendor contact in your organization."}
        )
    vendor, locked_organization = _lock_vendor(
        organization=organization_id,
        vendor=reference["vendor_id"],
    )
    locked = (
        VendorContact.objects.for_org(locked_organization.pk)
        .select_for_update()
        .select_related("vendor")
        .get(pk=reference["id"], vendor=vendor)
    )
    return locked, vendor, locked_organization


def _normalize_email(value):
    return str(value or "").strip().lower()


def _vendor_snapshot(vendor):
    # Deliberately omit tax-id digits and free-form notes from audit payloads.
    return {
        "vendor_code": vendor.vendor_code,
        "legal_name": vendor.legal_name,
        "display_name": vendor.display_name,
        "vendor_type": vendor.vendor_type,
        "email": vendor.email,
        "phone": vendor.phone,
        "website": vendor.website,
        "address_line_1": vendor.address_line_1,
        "address_line_2": vendor.address_line_2,
        "city": vendor.city,
        "state_or_region": vendor.state_or_region,
        "postal_code": vendor.postal_code,
        "country": vendor.country,
        "has_tax_id_last_four": bool(vendor.tax_id_last_four),
        "has_notes": bool(vendor.notes),
        "is_active": vendor.is_active,
    }


def _contact_snapshot(contact):
    return {
        "first_name": contact.first_name,
        "last_name": contact.last_name,
        "title": contact.title,
        "email": contact.email,
        "phone": contact.phone,
        "is_primary": contact.is_primary,
        "is_active": contact.is_active,
    }


def _vendor_code_exists(*, organization, vendor_code, exclude_id=None):
    queryset = Vendor.objects.for_org(organization).filter(
        vendor_code=normalize_code(vendor_code)
    )
    if exclude_id is not None:
        queryset = queryset.exclude(pk=exclude_id)
    return queryset.exists()


def _clear_primary_contacts(*, vendor, actor, exclude_id=None):
    queryset = (
        VendorContact.objects.for_org(vendor.organization_id)
        .select_for_update()
        .filter(vendor=vendor, is_active=True, is_primary=True)
        .order_by("id")
    )
    if exclude_id is not None:
        queryset = queryset.exclude(pk=exclude_id)
    previous_ids = []
    for previous in queryset:
        previous_ids.append(str(previous.pk))
        previous.is_primary = False
        previous.updated_by = actor
        previous.save(
            update_fields=["is_primary", "updated_by", "updated_at"]
        )
    return previous_ids


def _record_primary_change(
    *, vendor, actor, target, previous_ids, new_primary_id
):
    record_audit(
        organization=vendor.organization,
        actor=actor,
        event_type="vendor_contact.primary_changed",
        target=target,
        description="Vendor primary contact changed.",
        metadata={
            "vendor_id": str(vendor.pk),
            "previous_primary_contact_ids": previous_ids,
            "new_primary_contact_id": (
                str(new_primary_id) if new_primary_id else None
            ),
        },
    )


@transaction.atomic
def create_vendor(
    *,
    organization,
    actor,
    vendor_code,
    legal_name,
    vendor_type="other",
    display_name="",
    tax_id_last_four="",
    email="",
    phone="",
    website="",
    address_line_1="",
    address_line_2="",
    city="",
    state_or_region="",
    postal_code="",
    country="US",
    notes="",
):
    _require_editor(organization=organization, actor=actor)
    locked_organization = _lock_organization(organization)
    if _vendor_code_exists(
        organization=locked_organization,
        vendor_code=vendor_code,
    ):
        raise VendorConflict(
            "vendor_code_conflict",
            "This organization already has the selected vendor code.",
        )
    normalized_legal_name = str(legal_name or "").strip()
    vendor = Vendor(
        organization=locked_organization,
        vendor_code=vendor_code,
        legal_name=legal_name,
        display_name=(
            display_name
            if str(display_name or "").strip()
            else normalized_legal_name
        ),
        vendor_type=vendor_type,
        tax_id_last_four=tax_id_last_four,
        email=_normalize_email(email),
        phone=phone,
        website=website,
        address_line_1=address_line_1,
        address_line_2=address_line_2,
        city=city,
        state_or_region=state_or_region,
        postal_code=postal_code,
        country=country,
        notes=notes,
        created_by=actor,
        updated_by=actor,
    )
    try:
        vendor.save()
    except IntegrityError as exc:
        raise VendorConflict(
            "vendor_code_conflict",
            "This organization already has the selected vendor code.",
        ) from exc
    except ValidationError as exc:
        if _vendor_code_exists(
            organization=locked_organization,
            vendor_code=vendor_code,
        ):
            raise VendorConflict(
                "vendor_code_conflict",
                "This organization already has the selected vendor code.",
            ) from exc
        raise
    record_audit(
        organization=locked_organization,
        actor=actor,
        event_type="vendor.created",
        target=vendor,
        description="Vendor created.",
        metadata={"after": _vendor_snapshot(vendor)},
    )
    return vendor


@transaction.atomic
def update_vendor(*, organization, actor, vendor, **changes):
    _require_editor(organization=organization, actor=actor)
    unknown = set(changes) - ALLOWED_VENDOR_UPDATES
    if unknown:
        raise ValidationError(
            {
                field_name: "This field cannot be changed."
                for field_name in sorted(unknown)
            }
        )
    locked, locked_organization = _lock_vendor(
        organization=organization,
        vendor=vendor,
    )
    if "vendor_code" in changes and _vendor_code_exists(
        organization=locked_organization,
        vendor_code=changes["vendor_code"],
        exclude_id=locked.pk,
    ):
        raise VendorConflict(
            "vendor_code_conflict",
            "This organization already has the selected vendor code.",
        )
    before = _vendor_snapshot(locked)
    before_values = {
        field_name: getattr(locked, field_name) for field_name in changes
    }
    if "email" in changes:
        changes["email"] = _normalize_email(changes["email"])
    if "display_name" in changes and not str(
        changes["display_name"] or ""
    ).strip():
        changes["display_name"] = str(
            changes.get("legal_name", locked.legal_name) or ""
        ).strip()
    for field_name, value in changes.items():
        setattr(locked, field_name, value)
    locked.updated_by = actor
    try:
        locked.save()
    except IntegrityError as exc:
        raise VendorConflict(
            "vendor_code_conflict",
            "This organization already has the selected vendor code.",
        ) from exc
    except ValidationError as exc:
        if "vendor_code" in changes and _vendor_code_exists(
            organization=locked_organization,
            vendor_code=changes["vendor_code"],
            exclude_id=locked.pk,
        ):
            raise VendorConflict(
                "vendor_code_conflict",
                "This organization already has the selected vendor code.",
            ) from exc
        raise
    changed_fields = sorted(
        field_name
        for field_name, previous in before_values.items()
        if getattr(locked, field_name) != previous
    )
    if changed_fields:
        record_audit(
            organization=locked.organization,
            actor=actor,
            event_type="vendor.updated",
            target=locked,
            description="Vendor details updated.",
            metadata={
                "changed_fields": changed_fields,
                "before": before,
                "after": _vendor_snapshot(locked),
            },
        )
    return locked


@transaction.atomic
def deactivate_vendor(*, organization, actor, vendor):
    _require_owner(organization=organization, actor=actor)
    locked, _ = _lock_vendor(organization=organization, vendor=vendor)
    if not locked.is_active:
        return locked
    before = _vendor_snapshot(locked)
    locked.is_active = False
    locked.updated_by = actor
    locked.save(update_fields=["is_active", "updated_by", "updated_at"])
    record_audit(
        organization=locked.organization,
        actor=actor,
        event_type="vendor.deactivated",
        target=locked,
        description="Vendor deactivated without deletion.",
        metadata={"before": before, "after": _vendor_snapshot(locked)},
    )
    return locked


@transaction.atomic
def reactivate_vendor(*, organization, actor, vendor):
    _require_owner(organization=organization, actor=actor)
    locked, _ = _lock_vendor(organization=organization, vendor=vendor)
    if locked.is_active:
        return locked
    before = _vendor_snapshot(locked)
    locked.is_active = True
    locked.updated_by = actor
    locked.save(update_fields=["is_active", "updated_by", "updated_at"])
    record_audit(
        organization=locked.organization,
        actor=actor,
        event_type="vendor.reactivated",
        target=locked,
        description="Vendor reactivated.",
        metadata={"before": before, "after": _vendor_snapshot(locked)},
    )
    return locked


@transaction.atomic
def create_vendor_contact(
    *,
    organization,
    actor,
    vendor,
    first_name,
    last_name,
    title="",
    email="",
    phone="",
    is_primary=False,
):
    _require_editor(organization=organization, actor=actor)
    locked_vendor, _ = _lock_vendor(
        organization=organization,
        vendor=vendor,
    )
    previous_ids = []
    if is_primary:
        previous_ids = _clear_primary_contacts(
            vendor=locked_vendor,
            actor=actor,
        )
    contact = VendorContact(
        organization=locked_vendor.organization,
        vendor=locked_vendor,
        first_name=first_name,
        last_name=last_name,
        title=title,
        email=_normalize_email(email),
        phone=phone,
        is_primary=bool(is_primary),
        created_by=actor,
        updated_by=actor,
    )
    try:
        contact.save()
    except IntegrityError as exc:
        raise VendorConflict(
            "vendor_primary_contact_conflict",
            "This vendor's primary contact changed concurrently.",
        ) from exc
    record_audit(
        organization=locked_vendor.organization,
        actor=actor,
        event_type="vendor_contact.created",
        target=contact,
        description="Vendor contact created.",
        metadata={
            "vendor_id": str(locked_vendor.pk),
            "after": _contact_snapshot(contact),
        },
    )
    if contact.is_primary:
        _record_primary_change(
            vendor=locked_vendor,
            actor=actor,
            target=contact,
            previous_ids=previous_ids,
            new_primary_id=contact.pk,
        )
    return contact


@transaction.atomic
def update_vendor_contact(*, organization, actor, contact, **changes):
    _require_editor(organization=organization, actor=actor)
    unknown = set(changes) - ALLOWED_CONTACT_UPDATES
    if unknown:
        raise ValidationError(
            {
                field_name: "This field cannot be changed."
                for field_name in sorted(unknown)
            }
        )
    locked, vendor, _ = _lock_contact(
        organization=organization,
        contact=contact,
    )
    before = _contact_snapshot(locked)
    if "email" in changes:
        changes["email"] = _normalize_email(changes["email"])
    for field_name, value in changes.items():
        setattr(locked, field_name, value)
    locked.updated_by = actor
    locked.save()
    after = _contact_snapshot(locked)
    if after != before:
        record_audit(
            organization=vendor.organization,
            actor=actor,
            event_type="vendor_contact.updated",
            target=locked,
            description="Vendor contact details updated.",
            metadata={
                "vendor_id": str(vendor.pk),
                "before": before,
                "after": after,
            },
        )
    return locked


@transaction.atomic
def deactivate_vendor_contact(*, organization, actor, contact):
    _require_editor(organization=organization, actor=actor)
    locked, vendor, _ = _lock_contact(
        organization=organization,
        contact=contact,
    )
    if not locked.is_active:
        return locked
    before = _contact_snapshot(locked)
    was_primary = locked.is_primary
    locked.is_active = False
    locked.is_primary = False
    locked.updated_by = actor
    locked.save(
        update_fields=[
            "is_active",
            "is_primary",
            "updated_by",
            "updated_at",
        ]
    )
    record_audit(
        organization=vendor.organization,
        actor=actor,
        event_type="vendor_contact.deactivated",
        target=locked,
        description="Vendor contact deactivated without deletion.",
        metadata={
            "vendor_id": str(vendor.pk),
            "before": before,
            "after": _contact_snapshot(locked),
        },
    )
    if was_primary:
        _record_primary_change(
            vendor=vendor,
            actor=actor,
            target=locked,
            previous_ids=[str(locked.pk)],
            new_primary_id=None,
        )
    return locked


@transaction.atomic
def make_primary_vendor_contact(*, organization, actor, contact):
    _require_editor(organization=organization, actor=actor)
    locked, vendor, _ = _lock_contact(
        organization=organization,
        contact=contact,
    )
    if not locked.is_active:
        raise VendorConflict(
            "vendor_contact_inactive",
            "An inactive vendor contact cannot be made primary.",
        )
    if locked.is_primary:
        return locked
    previous_ids = _clear_primary_contacts(
        vendor=vendor,
        actor=actor,
        exclude_id=locked.pk,
    )
    locked.is_primary = True
    locked.updated_by = actor
    try:
        locked.save(
            update_fields=["is_primary", "updated_by", "updated_at"]
        )
    except IntegrityError as exc:
        raise VendorConflict(
            "vendor_primary_contact_conflict",
            "This vendor's primary contact changed concurrently.",
        ) from exc
    _record_primary_change(
        vendor=vendor,
        actor=actor,
        target=locked,
        previous_ids=previous_ids,
        new_primary_id=locked.pk,
    )
    return locked
