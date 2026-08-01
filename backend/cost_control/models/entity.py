from django.db import models

from .base import (
    OrganizationScopedModel,
    normalize_code,
    normalize_text,
)


class Entity(OrganizationScopedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"

    organization = models.ForeignKey(
        "core.Organization",
        on_delete=models.PROTECT,
        related_name="cost_control_entities",
    )
    code = models.CharField(max_length=64)
    legal_name = models.CharField(max_length=255)
    display_name = models.CharField(max_length=255, blank=True)
    entity_type = models.CharField(max_length=100)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    external_id = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["code", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "code"],
                name="cc_entity_org_code_uniq",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "status", "code"],
                name="cc_entity_org_status_idx",
            ),
        ]

    def _normalize_fields(self):
        self.code = normalize_code(self.code)
        self.legal_name = normalize_text(self.legal_name)
        self.display_name = normalize_text(self.display_name)
        self.entity_type = normalize_text(self.entity_type)
        self.status = normalize_text(self.status).lower()
        self.external_id = normalize_text(self.external_id)

    def __str__(self):
        return self.display_name or self.legal_name
