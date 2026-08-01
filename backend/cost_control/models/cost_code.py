from django.core.exceptions import ValidationError
from django.db import models

from .base import (
    OrganizationScopedModel,
    normalize_code,
    normalize_text,
)


class CostCode(OrganizationScopedModel):
    organization = models.ForeignKey(
        "core.Organization",
        on_delete=models.PROTECT,
        related_name="cost_codes",
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
    )
    code = models.CharField(max_length=64)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    external_id = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["sort_order", "code", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "code"],
                name="cc_costcode_org_code_uniq",
            ),
            models.CheckConstraint(
                condition=~models.Q(parent=models.F("id")),
                name="cc_costcode_not_self_parent",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "is_active", "sort_order"],
                name="cc_costcode_org_active_idx",
            ),
            models.Index(
                fields=["organization", "parent", "sort_order"],
                name="cc_costcode_org_parent_idx",
            ),
        ]

    def _normalize_fields(self):
        self.code = normalize_code(self.code)
        self.name = normalize_text(self.name)
        self.external_id = normalize_text(self.external_id)

    def clean(self):
        super().clean()
        if not self.parent_id:
            return
        if self.parent_id == self.pk:
            raise ValidationError(
                {"parent": "A cost code cannot be its own parent."}
            )
        if not self.organization_id:
            return

        cost_codes = (
            type(self)
            .objects.using(self._database_alias())
            .for_org(self.organization_id)
        )
        seen = {self.pk} if self.pk else set()
        ancestor_id = self.parent_id

        while ancestor_id:
            if ancestor_id in seen:
                raise ValidationError(
                    {"parent": "Cost code hierarchy cannot contain a cycle."}
                )
            seen.add(ancestor_id)
            ancestor = (
                cost_codes.filter(pk=ancestor_id)
                .values("parent_id")
                .first()
            )
            if ancestor is None:
                raise ValidationError(
                    {
                        "parent": (
                            "Parent cost code must belong to the same "
                            "organization."
                        )
                    }
                )
            ancestor_id = ancestor["parent_id"]

    def __str__(self):
        return f"{self.code} - {self.name}"
