from django.contrib.auth.base_user import BaseUserManager
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models

from .base import (
    OrganizationScopedModel,
    normalize_code,
    normalize_text,
)


def _actor_belongs_to_organization(*, instance, field_name, errors):
    actor_id = getattr(instance, f"{field_name}_id")
    if not actor_id or not instance.organization_id:
        return
    actor_model = instance._meta.get_field(field_name).remote_field.model
    if not (
        actor_model.objects.using(instance._database_alias())
        .filter(
            pk=actor_id,
            membership__organization_id=instance.organization_id,
        )
        .exists()
    ):
        errors[field_name] = "User must belong to the organization."


class Vendor(OrganizationScopedModel):
    class Type(models.TextChoices):
        GENERAL_CONTRACTOR = "general_contractor", "General Contractor"
        SUBCONTRACTOR = "subcontractor", "Subcontractor"
        SUPPLIER = "supplier", "Supplier"
        CONSULTANT = "consultant", "Consultant"
        ARCHITECT_ENGINEER = "architect_engineer", "Architect / Engineer"
        PROFESSIONAL_SERVICES = (
            "professional_services",
            "Professional Services",
        )
        UTILITY = "utility", "Utility"
        GOVERNMENT_AGENCY = "government_agency", "Government Agency"
        OTHER = "other", "Other"

    organization = models.ForeignKey(
        "core.Organization",
        on_delete=models.PROTECT,
        related_name="vendors",
    )
    vendor_code = models.CharField(max_length=64)
    legal_name = models.CharField(max_length=255)
    display_name = models.CharField(max_length=255, blank=True)
    vendor_type = models.CharField(
        max_length=32,
        choices=Type.choices,
        default=Type.OTHER,
    )
    tax_id_last_four = models.CharField(
        max_length=4,
        blank=True,
        validators=[
            RegexValidator(
                regex=r"^\d{4}$",
                message="Enter exactly four digits.",
            )
        ],
    )
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=50, blank=True)
    website = models.URLField(max_length=500, blank=True)
    address_line_1 = models.CharField(max_length=255, blank=True)
    address_line_2 = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100, blank=True)
    state_or_region = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=32, blank=True)
    country = models.CharField(
        max_length=2,
        default="US",
        validators=[
            RegexValidator(
                regex=r"^[A-Za-z]{2}$",
                message="Enter a two-letter country code.",
            )
        ],
    )
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="created_cost_control_vendors",
    )
    updated_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="updated_cost_control_vendors",
    )

    class Meta:
        ordering = ["vendor_code", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "vendor_code"],
                name="cc_vendor_org_code_uniq",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(tax_id_last_four="")
                    | models.Q(tax_id_last_four__regex=r"^\d{4}$")
                ),
                name="cc_vendor_tax_last4_valid",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "is_active", "display_name"],
                name="cc_vendor_org_active_name",
            ),
            models.Index(
                fields=["organization", "vendor_type", "is_active"],
                name="cc_vendor_org_type_active",
            ),
        ]

    def _normalize_fields(self):
        self.vendor_code = normalize_code(self.vendor_code)
        self.legal_name = normalize_text(self.legal_name)
        self.display_name = normalize_text(self.display_name) or self.legal_name
        self.vendor_type = normalize_text(self.vendor_type).lower()
        self.tax_id_last_four = normalize_text(self.tax_id_last_four)
        self.email = BaseUserManager.normalize_email(
            normalize_text(self.email)
        ).lower()
        self.phone = normalize_text(self.phone)
        self.website = normalize_text(self.website)
        self.address_line_1 = normalize_text(self.address_line_1)
        self.address_line_2 = normalize_text(self.address_line_2)
        self.city = normalize_text(self.city)
        self.state_or_region = normalize_text(self.state_or_region)
        self.postal_code = normalize_text(self.postal_code)
        self.country = normalize_text(self.country).upper()

    def clean(self):
        super().clean()
        errors = {}
        if not self.vendor_code:
            errors["vendor_code"] = "Vendor code is required."
        if not self.legal_name:
            errors["legal_name"] = "Legal name is required."
        if not self.display_name:
            errors["display_name"] = "Display name is required."
        for field_name in ("created_by", "updated_by"):
            _actor_belongs_to_organization(
                instance=self,
                field_name=field_name,
                errors=errors,
            )
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.vendor_code} - {self.display_name}"


class VendorContact(OrganizationScopedModel):
    organization = models.ForeignKey(
        "core.Organization",
        on_delete=models.PROTECT,
        related_name="vendor_contacts",
    )
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.PROTECT,
        related_name="contacts",
    )
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    title = models.CharField(max_length=150, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=50, blank=True)
    is_primary = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="created_vendor_contacts",
    )
    updated_by = models.ForeignKey(
        "core.User",
        on_delete=models.PROTECT,
        related_name="updated_vendor_contacts",
    )

    class Meta:
        ordering = ["vendor_id", "last_name", "first_name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["vendor"],
                condition=(
                    models.Q(is_active=True) & models.Q(is_primary=True)
                ),
                name="cc_vcontact_one_primary",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(is_primary=False) | models.Q(is_active=True)
                ),
                name="cc_vcontact_primary_active",
            ),
        ]
        indexes = [
            models.Index(
                fields=[
                    "organization",
                    "vendor",
                    "is_active",
                    "last_name",
                ],
                name="cc_vcontact_org_vendor",
            ),
        ]

    def _normalize_fields(self):
        self.first_name = normalize_text(self.first_name)
        self.last_name = normalize_text(self.last_name)
        self.title = normalize_text(self.title)
        self.email = BaseUserManager.normalize_email(
            normalize_text(self.email)
        ).lower()
        self.phone = normalize_text(self.phone)

    def clean(self):
        super().clean()
        errors = {}
        database_alias = self._database_alias()
        if not self.first_name:
            errors["first_name"] = "First name is required."
        if not self.last_name:
            errors["last_name"] = "Last name is required."
        if self.organization_id and self.vendor_id:
            if not (
                Vendor.objects.using(database_alias)
                .for_org(self.organization_id)
                .filter(pk=self.vendor_id)
                .exists()
            ):
                errors["vendor"] = (
                    "Vendor must belong to the same organization."
                )
        if self.is_primary and not self.is_active:
            errors["is_primary"] = "A primary contact must be active."
        if self.pk:
            original_vendor_id = (
                type(self)
                ._base_manager.using(database_alias)
                .filter(pk=self.pk)
                .values_list("vendor_id", flat=True)
                .first()
            )
            if (
                original_vendor_id is not None
                and original_vendor_id != self.vendor_id
            ):
                errors["vendor"] = (
                    "A vendor contact cannot be moved to another vendor."
                )
        for field_name in ("created_by", "updated_by"):
            _actor_belongs_to_organization(
                instance=self,
                field_name=field_name,
                errors=errors,
            )
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.vendor})"
