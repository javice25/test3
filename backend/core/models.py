import uuid
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.html import strip_tags
from django.utils.text import slugify


def validate_iana_timezone(value):
    try:
        ZoneInfo(value)
    except (TypeError, ValueError, ZoneInfoNotFoundError) as exc:
        raise ValidationError("Enter a valid IANA time zone.") from exc


def generate_opportunity_code():
    return f"OPP-{uuid.uuid4().hex[:16].upper()}"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("email_verified_at", timezone.now())
        if extra_fields.get("is_staff") is not True:
            raise ValueError("A superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("A superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta:
        ordering = ["email"]

    def save(self, *args, **kwargs):
        self.email = self.__class__.objects.normalize_email(self.email).lower()
        super().save(*args, **kwargs)

    @property
    def email_verified(self):
        return self.email_verified_at is not None

    def __str__(self):
        return self.email


class Organization(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    timezone_name = models.CharField(
        max_length=64,
        default="UTC",
        validators=[validate_iana_timezone],
    )
    allow_preclosing_finance = models.BooleanField(default=False)
    preclosing_finance_approved_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="approved_preclosing_finance_policies",
    )
    preclosing_finance_approved_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]

    def save(self, *args, **kwargs):
        validate_iana_timezone(self.timezone_name)
        if not self.slug:
            stem = slugify(self.name)[:180] or "workspace"
            candidate = stem
            suffix = 2
            while Organization.objects.exclude(pk=self.pk).filter(
                slug=candidate
            ).exists():
                candidate = f"{stem}-{suffix}"
                suffix += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        TEAM_MEMBER = "team_member", "Team Member"
        VIEWER = "viewer", "Viewer"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="memberships"
    )
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="membership"
    )
    role = models.CharField(max_length=20, choices=Role.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "user"],
                name="unique_organization_user_membership",
            )
        ]

    def __str__(self):
        return f"{self.user.email} in {self.organization.name}"


class Invitation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="invitations"
    )
    email = models.EmailField()
    role = models.CharField(
        max_length=20,
        choices=[
            (
                Membership.Role.TEAM_MEMBER,
                Membership.Role.TEAM_MEMBER.label,
            ),
            (Membership.Role.VIEWER, Membership.Role.VIEWER.label),
        ],
    )
    token_hash = models.CharField(max_length=64, unique=True)
    invited_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="sent_invitations",
    )
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "email"],
                condition=models.Q(accepted_at__isnull=True, revoked_at__isnull=True),
                name="one_open_invitation_per_org_email",
            )
        ]

    @property
    def status(self):
        if self.accepted_at:
            return "accepted"
        if self.revoked_at:
            return "revoked"
        if self.expires_at <= timezone.now():
            return "expired"
        return "pending"

    def save(self, *args, **kwargs):
        self.email = User.objects.normalize_email(self.email).lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.email} invited to {self.organization.name}"


class Opportunity(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed"
        ARCHIVED = "archived", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="opportunities"
    )
    code = models.CharField(max_length=40, default=generate_opportunity_code)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.ACTIVE
    )
    current_stage = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(9)],
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_opportunities",
    )
    owner = models.ForeignKey(
        Membership,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owned_opportunities",
    )
    assigned_members = models.ManyToManyField(
        Membership,
        through="OpportunityAssignment",
        related_name="assigned_opportunities",
        blank=True,
    )
    target_date = models.DateField(null=True, blank=True)
    selected_financial_scenario = models.ForeignKey(
        "FinancialScenario",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="selected_for_opportunities",
    )
    selected_ai_analysis = models.ForeignKey(
        "AIAnalysis",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="selected_for_opportunities",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "code"],
                name="unique_opportunity_code_per_org",
            )
        ]
        indexes = [
            models.Index(
                fields=["organization", "status", "-updated_at"],
                name="opportunity_org_status_idx",
            ),
            models.Index(
                fields=["organization", "target_date"],
                name="opportunity_org_target_idx",
            ),
            models.Index(
                fields=["organization", "current_stage", "status"],
                name="opportunity_org_stage_idx",
            ),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.code = (self.code or generate_opportunity_code()).strip().upper()
        if self.owner_id:
            if self.owner.organization_id != self.organization_id:
                raise ValidationError(
                    "Opportunity owner must belong to the same organization."
                )
            owner_changed = self._state.adding
            if not owner_changed:
                original_owner_id = (
                    type(self)
                    .objects.filter(pk=self.pk)
                    .values_list("owner_id", flat=True)
                    .first()
                )
                owner_changed = original_owner_id != self.owner_id
            if owner_changed and not self.owner.user.is_active:
                raise ValidationError(
                    "Opportunity owner must be an active workspace member."
                )
        if self.selected_ai_analysis_id:
            analysis = self.selected_ai_analysis
            if analysis.organization_id != self.organization_id:
                raise ValidationError(
                    "Selected AI analysis must belong to the same organization."
                )
            if self.pk and analysis.opportunity_id != self.pk:
                raise ValidationError(
                    "Selected AI analysis must belong to this opportunity."
                )
            if analysis.status != analysis.Status.COMPLETED:
                raise ValidationError(
                    "Only a completed AI analysis can be selected."
                )
        if self.selected_financial_scenario_id:
            scenario = self.selected_financial_scenario
            if scenario.organization_id != self.organization_id:
                raise ValidationError(
                    "Selected scenario must belong to the same organization."
                )
            if self.pk and scenario.opportunity_id != self.pk:
                raise ValidationError(
                    "Selected scenario must belong to this opportunity."
                )
        super().save(*args, **kwargs)


class OpportunityAssignment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="opportunity_assignments",
    )
    opportunity = models.ForeignKey(
        Opportunity,
        on_delete=models.CASCADE,
        related_name="member_assignments",
    )
    membership = models.ForeignKey(
        Membership,
        on_delete=models.CASCADE,
        related_name="opportunity_assignments",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["opportunity", "membership"],
                name="unique_opportunity_member_assignment",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "opportunity"],
                name="opp_assign_org_opp_idx",
            ),
            models.Index(
                fields=["organization", "membership"],
                name="opp_assign_org_member_idx",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.opportunity.organization_id != self.organization_id:
            raise ValidationError(
                "Assignment organization must match its opportunity."
            )
        if self.membership.organization_id != self.organization_id:
            raise ValidationError(
                "Assigned member must belong to the same organization."
            )
        if not self.membership.user.is_active:
            raise ValidationError(
                "Assigned member must be an active workspace member."
            )
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.membership.user.email} assigned to "
            f"{self.opportunity.name}"
        )


class Parcel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    opportunity = models.OneToOneField(
        Opportunity, on_delete=models.CASCADE, related_name="parcel"
    )
    name = models.CharField(max_length=200, blank=True, default="")
    address_line1 = models.CharField(max_length=200)
    address_line2 = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=2)
    postal_code = models.CharField(max_length=10)
    county = models.CharField(max_length=100, blank=True)
    parcel_number = models.CharField(max_length=100, blank=True)
    country = models.CharField(max_length=2, default="US", editable=False)
    lot_size_acres = models.DecimalField(
        max_digits=12, decimal_places=4, null=True, blank=True
    )
    asking_price = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True
    )
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    zoning_code = models.CharField(max_length=50, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        self.name = (self.name or self.opportunity.name).strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.address_line1}, {self.city}, {self.state}"


STAGE_DEFINITIONS = (
    (1, "find_land", "Source & Screen Land"),
    (2, "analyze_with_ai", "Feasibility & Due Diligence"),
    (3, "acquire_land", "Site Control & Acquisition"),
    (
        4,
        "entitlements_design_approvals",
        "Entitlements, Design & Approvals",
    ),
    (5, "finance_project", "Capital Stack & Financing"),
    (6, "develop_infrastructure", "Horizontal Development"),
    (7, "build_homes", "Vertical Construction"),
    (8, "sell_or_rent", "Sell, Lease, or Operate"),
    (9, "reinvest_profits", "Exit, Distribute & Reinvest"),
)

UNAVAILABLE_STAGE_KEYS = frozenset(
    {
        "entitlements_design_approvals",
        "develop_infrastructure",
        "build_homes",
        "sell_or_rent",
        "reinvest_profits",
    }
)


class ProtectedStageQuerySet(models.QuerySet):
    def delete(self):
        raise ValidationError(
            "Stage records are lifecycle records and cannot be deleted directly."
        )


class StageRecord(models.Model):
    class Status(models.TextChoices):
        LOCKED = "locked", "Locked"
        CURRENT = "current", "Current"
        COMPLETED = "completed", "Completed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    opportunity = models.ForeignKey(
        Opportunity, on_delete=models.CASCADE, related_name="stages"
    )
    sequence = models.PositiveSmallIntegerField()
    key = models.CharField(max_length=40)
    name = models.CharField(max_length=100)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.LOCKED
    )
    data = models.JSONField(default=dict, blank=True)
    is_legacy = models.BooleanField(default=False)
    reached_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProtectedStageQuerySet.as_manager()

    class Meta:
        ordering = ["sequence"]
        constraints = [
            models.UniqueConstraint(
                fields=["opportunity", "sequence"],
                name="unique_opportunity_stage_sequence",
            ),
            models.UniqueConstraint(
                fields=["opportunity", "key"],
                name="unique_opportunity_stage_key",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        is_legacy=False,
                        sequence__gte=1,
                        sequence__lte=9,
                    )
                    | models.Q(is_legacy=True, sequence__gte=10)
                ),
                name="stage_sequence_between_1_and_9",
            ),
            models.UniqueConstraint(
                fields=["opportunity"],
                condition=models.Q(status="current", is_legacy=False),
                name="one_current_stage_per_opportunity",
            ),
        ]

    def __str__(self):
        return f"{self.opportunity.name}: {self.name}"

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Stage records are lifecycle records and cannot be deleted directly."
        )


class ImmutableApprovalQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Approval records cannot be updated in bulk.")

    def delete(self):
        raise ValidationError("Approval records cannot be deleted.")


class Approval(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="approvals",
    )
    opportunity = models.ForeignKey(
        Opportunity,
        on_delete=models.PROTECT,
        related_name="approvals",
    )
    stage_record = models.ForeignKey(
        StageRecord,
        on_delete=models.PROTECT,
        related_name="approvals",
    )
    financial_scenario = models.ForeignKey(
        "FinancialScenario",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stage_approvals",
    )
    ai_analysis = models.ForeignKey(
        "AIAnalysis",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stage_approvals",
    )
    attempt = models.PositiveSmallIntegerField()
    material_snapshot = models.JSONField(default=dict)
    material_digest = models.CharField(max_length=64)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.REQUESTED,
    )
    requested_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="requested_approvals",
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="decided_approvals",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    comment = models.TextField(blank=True)
    self_approval_confirmed = models.BooleanField(default=False)
    direct_owner_decision = models.BooleanField(default=False)
    stale_at = models.DateTimeField(null=True, blank=True)
    staled_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="staled_approvals",
    )
    stale_reason = models.CharField(max_length=500, blank=True)

    objects = ImmutableApprovalQuerySet.as_manager()

    class Meta:
        ordering = ["-attempt", "-requested_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["stage_record", "attempt"],
                name="unique_stage_approval_attempt",
            ),
            models.CheckConstraint(
                condition=models.Q(attempt__gte=1),
                name="approval_attempt_at_least_one",
            ),
            models.CheckConstraint(
                condition=~models.Q(
                    status="rejected",
                    comment="",
                ),
                name="rejected_approval_has_comment",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "opportunity", "stage_record", "-attempt"],
                name="approval_tenant_stage_idx",
            )
        ]

    @property
    def effective_state(self):
        return "stale" if self.stale_at else self.status

    def save(self, *args, **kwargs):
        if self._state.adding:
            if self.status != self.Status.REQUESTED:
                raise ValidationError("New approvals must begin as requested.")
            if self.opportunity.organization_id != self.organization_id:
                raise ValidationError(
                    "Approval organization must match the opportunity organization."
                )
            if self.stage_record.opportunity_id != self.opportunity_id:
                raise ValidationError(
                    "Approval stage must belong to the approval opportunity."
                )
            if self.stage_record.key == "finance_project":
                if not self.financial_scenario_id:
                    raise ValidationError(
                        "Capital Stack & Financing approvals require a financial scenario."
                    )
                if (
                    self.financial_scenario.organization_id
                    != self.organization_id
                ):
                    raise ValidationError(
                        "Approval scenario must belong to the same organization."
                    )
                if (
                    self.financial_scenario.opportunity_id
                    != self.opportunity_id
                ):
                    raise ValidationError(
                        "Approval scenario must belong to the same opportunity."
                    )
                if self.ai_analysis_id:
                    raise ValidationError(
                        "Capital Stack & Financing approvals cannot link an AI analysis."
                    )
            elif self.stage_record.key == "analyze_with_ai":
                if not self.ai_analysis_id:
                    raise ValidationError(
                        "Feasibility & Due Diligence approvals require an AI analysis."
                    )
                if self.financial_scenario_id:
                    raise ValidationError(
                        "Feasibility & Due Diligence approvals cannot link a financial scenario."
                    )
                if self.ai_analysis.organization_id != self.organization_id:
                    raise ValidationError(
                        "Approval analysis must belong to the same organization."
                    )
                if self.ai_analysis.opportunity_id != self.opportunity_id:
                    raise ValidationError(
                        "Approval analysis must belong to the same opportunity."
                    )
                if self.ai_analysis.status != self.ai_analysis.Status.COMPLETED:
                    raise ValidationError(
                        "Only a completed AI analysis can be submitted for approval."
                    )
            elif self.financial_scenario_id:
                raise ValidationError(
                    "Financial scenarios can only be linked to Capital Stack & Financing."
                )
            elif self.ai_analysis_id:
                raise ValidationError(
                    "AI analyses can only be linked to Feasibility & Due Diligence."
                )
            if any(
                [
                    self.decided_at,
                    self.decided_by_id,
                    self.comment,
                    self.self_approval_confirmed,
                    self.stale_at,
                    self.staled_by_id,
                    self.stale_reason,
                ]
            ):
                raise ValidationError(
                    "New approvals cannot contain decision or stale metadata."
                )
            return super().save(*args, **kwargs)

        original = type(self).objects.get(pk=self.pk)
        immutable_submission_fields = (
            "organization_id",
            "opportunity_id",
            "stage_record_id",
            "financial_scenario_id",
            "ai_analysis_id",
            "attempt",
            "material_snapshot",
            "material_digest",
            "requested_by_id",
            "requested_at",
            "direct_owner_decision",
        )
        if any(
            getattr(self, field) != getattr(original, field)
            for field in immutable_submission_fields
        ):
            raise ValidationError("Approval submission data is immutable.")

        decision_fields = (
            "status",
            "decided_by_id",
            "decided_at",
            "comment",
            "self_approval_confirmed",
        )
        decision_changed = any(
            getattr(self, field) != getattr(original, field)
            for field in decision_fields
        )
        stale_fields = ("stale_at", "staled_by_id", "stale_reason")
        stale_changed = any(
            getattr(self, field) != getattr(original, field)
            for field in stale_fields
        )

        if decision_changed:
            if stale_changed:
                raise ValidationError(
                    "An approval decision and stale metadata must be recorded "
                    "separately."
                )
            if original.status != self.Status.REQUESTED or original.stale_at:
                raise ValidationError("Approval decisions are immutable.")
            if self.status not in {self.Status.APPROVED, self.Status.REJECTED}:
                raise ValidationError("Approval decisions must approve or reject.")
            if not self.decided_by_id or not self.decided_at:
                raise ValidationError("Approval decisions require an owner and time.")
            if self.status == self.Status.REJECTED and not self.comment.strip():
                raise ValidationError("A rejection comment is required.")
            if (
                self.status == self.Status.APPROVED
                and self.decided_by_id == self.requested_by_id
                and not original.direct_owner_decision
                and not self.self_approval_confirmed
            ):
                raise ValidationError(
                    "Owners must explicitly confirm approval of their own request."
                )
            return super().save(*args, **kwargs)

        if stale_changed:
            if original.stale_at:
                raise ValidationError("Stale approval metadata is immutable.")
            if original.status not in {
                self.Status.REQUESTED,
                self.Status.APPROVED,
            }:
                raise ValidationError(
                    "Only requested or approved approvals can become stale."
                )
            if not self.stale_at or not self.stale_reason.strip():
                raise ValidationError("Stale approvals require a time and reason.")
            return super().save(*args, **kwargs)

        raise ValidationError("Approval records cannot be changed.")

    def delete(self, *args, **kwargs):
        raise ValidationError("Approval records cannot be deleted.")

    def __str__(self):
        return (
            f"{self.opportunity.name}: {self.stage_record.name} "
            f"attempt {self.attempt}"
        )


class Acquisition(models.Model):
    class Status(models.TextChoices):
        EVALUATING = "evaluating", "Evaluating"
        LOI_DRAFTED = "loi_drafted", "LOI drafted"
        OFFER_SUBMITTED = "offer_submitted", "Offer submitted"
        NEGOTIATING = "negotiating", "Negotiating"
        UNDER_CONTRACT = "under_contract", "Under contract"
        DUE_DILIGENCE = "due_diligence", "Due diligence"
        CLOSING_SCHEDULED = "closing_scheduled", "Closing scheduled"
        ACQUIRED = "acquired", "Acquired"
        TERMINATED = "terminated", "Terminated"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="acquisitions",
    )
    opportunity = models.OneToOneField(
        Opportunity,
        on_delete=models.PROTECT,
        related_name="acquisition",
    )
    stage_record = models.OneToOneField(
        StageRecord,
        on_delete=models.PROTECT,
        related_name="acquisition",
    )
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.EVALUATING,
    )
    initial_offer_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    accepted_purchase_price = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    earnest_money_deposit = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    option_extension_fees = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    financing_contingency = models.BooleanField(default=False)
    inspection_contingency = models.BooleanField(default=False)
    entitlement_contingency = models.BooleanField(default=False)
    notes = models.TextField(blank=True, max_length=10000)
    special_terms = models.TextField(blank=True, max_length=10000)
    loi_date = models.DateField(null=True, blank=True)
    contract_execution_date = models.DateField(null=True, blank=True)
    earnest_money_due_date = models.DateField(null=True, blank=True)
    due_diligence_deadline = models.DateField(null=True, blank=True)
    financing_deadline = models.DateField(null=True, blank=True)
    entitlement_deadline = models.DateField(null=True, blank=True)
    scheduled_closing_date = models.DateField(null=True, blank=True)
    actual_closing_date = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="created_acquisitions",
    )
    updated_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="updated_acquisitions",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(
                fields=["organization", "status", "-updated_at"],
                name="acquisition_tenant_status_idx",
            ),
        ]

    def clean(self):
        errors = {}
        if self.opportunity.organization_id != self.organization_id:
            errors["organization"] = (
                "Acquisition organization must match its opportunity."
            )
        if self.stage_record.opportunity_id != self.opportunity_id:
            errors["stage_record"] = (
                "Acquisition stage must belong to its opportunity."
            )
        if (
            self.stage_record.sequence != 3
            or self.stage_record.key != "acquire_land"
        ):
            errors["stage_record"] = (
                "Acquisitions must be linked to Site Control & Acquisition."
            )
        for field_name in ("notes", "special_terms"):
            value = getattr(self, field_name)
            if "\x00" in value or strip_tags(value) != value:
                errors[field_name] = "Enter plain text only."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Acquisition records cannot be deleted.")

    def __str__(self):
        return f"{self.opportunity.name}: {self.get_status_display()}"


class AcquisitionContact(models.Model):
    class Role(models.TextChoices):
        SELLER = "seller", "Seller"
        LISTING_BROKER = "listing_broker", "Listing broker"
        BUYER_BROKER = "buyer_broker", "Buyer broker"
        TITLE_ESCROW = "title_escrow", "Title or escrow company"
        ATTORNEY = "attorney", "Attorney"
        LENDER = "lender", "Lender"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="acquisition_contacts",
    )
    opportunity = models.ForeignKey(
        Opportunity,
        on_delete=models.PROTECT,
        related_name="acquisition_contacts",
    )
    acquisition = models.ForeignKey(
        Acquisition,
        on_delete=models.PROTECT,
        related_name="contacts",
    )
    role = models.CharField(max_length=30, choices=Role.choices)
    name = models.CharField(max_length=200, blank=True)
    company = models.CharField(max_length=200, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=50, blank=True)
    notes = models.TextField(blank=True, max_length=2000)
    created_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="created_acquisition_contacts",
    )
    updated_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="updated_acquisition_contacts",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["role"]
        constraints = [
            models.UniqueConstraint(
                fields=["acquisition", "role"],
                name="unique_acquisition_contact_role",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "opportunity", "role"],
                name="acq_contact_tenant_opp_idx",
            ),
        ]

    def clean(self):
        errors = {}
        if (
            self.acquisition.organization_id != self.organization_id
            or self.opportunity.organization_id != self.organization_id
        ):
            errors["organization"] = (
                "Contact organization must match the acquisition."
            )
        if self.acquisition.opportunity_id != self.opportunity_id:
            errors["opportunity"] = (
                "Contact opportunity must match the acquisition."
            )
        for field_name in ("name", "company", "phone", "notes"):
            value = getattr(self, field_name)
            if "\x00" in value or strip_tags(value) != value:
                errors[field_name] = "Enter plain text only."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Acquisition contacts cannot be deleted through customer controls."
        )


class AcquisitionChecklistItem(models.Model):
    class ItemType(models.TextChoices):
        TITLE_REPORT = "title_report", "Title report"
        SURVEY = "survey", "Survey"
        ZONING_VERIFICATION = "zoning_verification", "Zoning verification"
        ENVIRONMENTAL_REVIEW = "environmental_review", "Environmental review"
        UTILITIES = "utilities", "Utilities"
        LEGAL_PHYSICAL_ACCESS = (
            "legal_physical_access",
            "Legal and physical access",
        )
        APPRAISAL = "appraisal", "Appraisal"
        FINANCING = "financing", "Financing"
        PURCHASE_AGREEMENT_REVIEW = (
            "purchase_agreement_review",
            "Purchase agreement review",
        )
        CLOSING_DOCUMENTS = "closing_documents", "Closing documents"

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not started"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETE = "complete", "Complete"
        WAIVED = "waived", "Waived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="acquisition_checklist_items",
    )
    opportunity = models.ForeignKey(
        Opportunity,
        on_delete=models.PROTECT,
        related_name="acquisition_checklist_items",
    )
    acquisition = models.ForeignKey(
        Acquisition,
        on_delete=models.PROTECT,
        related_name="checklist_items",
    )
    item_type = models.CharField(max_length=40, choices=ItemType.choices)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NOT_STARTED,
    )
    notes = models.TextField(blank=True, max_length=2000)
    completed_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="completed_acquisition_checklist_items",
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["item_type"]
        constraints = [
            models.UniqueConstraint(
                fields=["acquisition", "item_type"],
                name="unique_acquisition_checklist_item",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "opportunity", "status"],
                name="acq_check_tenant_opp_idx",
            ),
        ]

    def clean(self):
        errors = {}
        if (
            self.acquisition.organization_id != self.organization_id
            or self.opportunity.organization_id != self.organization_id
        ):
            errors["organization"] = (
                "Checklist organization must match the acquisition."
            )
        if self.acquisition.opportunity_id != self.opportunity_id:
            errors["opportunity"] = (
                "Checklist opportunity must match the acquisition."
            )
        is_finished = self.status in {
            self.Status.COMPLETE,
            self.Status.WAIVED,
        }
        if is_finished != bool(self.completed_at and self.completed_by_id):
            errors["status"] = (
                "Completed or waived items require completion metadata."
            )
        if "\x00" in self.notes or strip_tags(self.notes) != self.notes:
            errors["notes"] = "Enter plain text only."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Acquisition checklist items cannot be deleted.")


class AcquisitionGateApproval(models.Model):
    class Gate(models.TextChoices):
        OFFER = "offer", "Approve offer"
        PURCHASE_AGREEMENT = (
            "purchase_agreement",
            "Approve executed purchase agreement",
        )
        CLOSING = "closing", "Approve closing"
        TERMINATION = "termination", "Terminate acquisition"

    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="acquisition_gate_approvals",
    )
    opportunity = models.ForeignKey(
        Opportunity,
        on_delete=models.PROTECT,
        related_name="acquisition_gate_approvals",
    )
    acquisition = models.ForeignKey(
        Acquisition,
        on_delete=models.PROTECT,
        related_name="gate_approvals",
    )
    stage_record = models.ForeignKey(
        StageRecord,
        on_delete=models.PROTECT,
        related_name="acquisition_gate_approvals",
    )
    gate = models.CharField(max_length=30, choices=Gate.choices)
    attempt = models.PositiveSmallIntegerField()
    material_snapshot = models.JSONField(default=dict)
    material_digest = models.CharField(max_length=64)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.REQUESTED,
    )
    requested_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="requested_acquisition_gate_approvals",
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    request_comment = models.TextField(blank=True, max_length=2000)
    decided_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="decided_acquisition_gate_approvals",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    comment = models.TextField(blank=True, max_length=2000)
    self_approval_confirmed = models.BooleanField(default=False)
    direct_owner_decision = models.BooleanField(default=False)
    stale_at = models.DateTimeField(null=True, blank=True)
    staled_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="staled_acquisition_gate_approvals",
    )
    stale_reason = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["gate", "-attempt", "-requested_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["acquisition", "gate", "attempt"],
                name="unique_acquisition_gate_attempt",
            ),
            models.CheckConstraint(
                condition=models.Q(attempt__gte=1),
                name="acquisition_gate_attempt_at_least_one",
            ),
        ]
        indexes = [
            models.Index(
                fields=[
                    "organization",
                    "opportunity",
                    "gate",
                    "-attempt",
                ],
                name="acq_gate_tenant_opp_idx",
            ),
        ]

    @property
    def effective_state(self):
        return "stale" if self.stale_at else self.status

    def clean(self):
        errors = {}
        if (
            self.opportunity.organization_id != self.organization_id
            or self.acquisition.organization_id != self.organization_id
        ):
            errors["organization"] = (
                "Gate organization must match the acquisition."
            )
        if (
            self.acquisition.opportunity_id != self.opportunity_id
            or self.stage_record.opportunity_id != self.opportunity_id
            or self.acquisition.stage_record_id != self.stage_record_id
        ):
            errors["opportunity"] = (
                "Gate opportunity and stage must match the acquisition."
            )
        for field_name in ("request_comment", "comment", "stale_reason"):
            value = getattr(self, field_name)
            if "\x00" in value or strip_tags(value) != value:
                errors[field_name] = "Enter plain text only."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.clean()
        if self._state.adding:
            if self.status != self.Status.REQUESTED:
                raise ValidationError("New acquisition gates must be requested.")
            if any(
                (
                    self.decided_by_id,
                    self.decided_at,
                    self.comment,
                    self.self_approval_confirmed,
                    self.stale_at,
                    self.staled_by_id,
                    self.stale_reason,
                )
            ):
                raise ValidationError(
                    "New acquisition gates cannot contain decision metadata."
                )
            return super().save(*args, **kwargs)

        original = type(self).objects.get(pk=self.pk)
        immutable_fields = (
            "organization_id",
            "opportunity_id",
            "acquisition_id",
            "stage_record_id",
            "gate",
            "attempt",
            "material_snapshot",
            "material_digest",
            "requested_by_id",
            "requested_at",
            "request_comment",
            "direct_owner_decision",
        )
        if any(
            getattr(self, field) != getattr(original, field)
            for field in immutable_fields
        ):
            raise ValidationError("Acquisition gate submission data is immutable.")
        decision_changed = any(
            getattr(self, field) != getattr(original, field)
            for field in (
                "status",
                "decided_by_id",
                "decided_at",
                "comment",
                "self_approval_confirmed",
            )
        )
        stale_changed = any(
            getattr(self, field) != getattr(original, field)
            for field in ("stale_at", "staled_by_id", "stale_reason")
        )
        if decision_changed:
            if stale_changed or original.status != self.Status.REQUESTED:
                raise ValidationError("Acquisition gate decisions are immutable.")
            if original.stale_at:
                raise ValidationError("A stale acquisition gate cannot be decided.")
            if self.status not in {
                self.Status.APPROVED,
                self.Status.REJECTED,
            }:
                raise ValidationError("A gate must be approved or rejected.")
            if not self.decided_by_id or not self.decided_at:
                raise ValidationError("A gate decision requires an owner and time.")
            if self.status == self.Status.REJECTED and not self.comment.strip():
                raise ValidationError("A rejection comment is required.")
            if (
                self.status == self.Status.APPROVED
                and self.decided_by_id == self.requested_by_id
                and not original.direct_owner_decision
                and not self.self_approval_confirmed
            ):
                raise ValidationError(
                    "Owners must explicitly confirm their own gate approval."
                )
            return super().save(*args, **kwargs)
        if stale_changed:
            if original.stale_at or not self.stale_at or not self.stale_reason:
                raise ValidationError("Invalid stale acquisition gate metadata.")
            return super().save(*args, **kwargs)
        raise ValidationError("Acquisition gate approvals cannot be changed.")

    def delete(self, *args, **kwargs):
        raise ValidationError("Acquisition gate approvals cannot be deleted.")


class ImmutableFinancialScenarioQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError(
            "Financial scenarios cannot be updated in bulk."
        )

    def delete(self):
        raise ValidationError("Financial scenarios cannot be deleted.")


class FinancialScenario(models.Model):
    class Strategy(models.TextChoices):
        RENT = "rent", "Rent"
        SELL = "sell", "Sell"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="financial_scenarios",
    )
    opportunity = models.ForeignKey(
        Opportunity,
        on_delete=models.PROTECT,
        related_name="financial_scenarios",
    )
    name = models.CharField(max_length=200)
    strategy = models.CharField(max_length=10, choices=Strategy.choices)
    lineage_id = models.UUIDField(default=uuid.uuid4, editable=False)
    version = models.PositiveIntegerField(default=1)
    revised_from = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="revisions",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    formula_version = models.CharField(max_length=50)
    calculation_hash = models.CharField(max_length=64)

    land_cost = models.DecimalField(max_digits=20, decimal_places=2)
    number_of_units = models.PositiveIntegerField()
    hard_cost_per_unit = models.DecimalField(max_digits=20, decimal_places=2)
    infrastructure_cost = models.DecimalField(max_digits=20, decimal_places=2)
    soft_cost_percentage = models.DecimalField(max_digits=7, decimal_places=4)
    other_project_costs = models.DecimalField(max_digits=20, decimal_places=2)

    monthly_rent_per_unit = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        null=True,
        blank=True,
    )
    vacancy_rate = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        null=True,
        blank=True,
    )
    operating_expense_percentage = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        null=True,
        blank=True,
    )
    cap_rate = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        null=True,
        blank=True,
    )
    loan_amount = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        null=True,
        blank=True,
    )
    interest_rate = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        null=True,
        blank=True,
    )
    amortization_months = models.PositiveIntegerField(null=True, blank=True)

    sale_price_per_unit = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        null=True,
        blank=True,
    )
    selling_cost_percentage = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        null=True,
        blank=True,
    )

    total_project_cost = models.DecimalField(max_digits=30, decimal_places=2)
    gross_annual_rent = models.DecimalField(
        max_digits=30,
        decimal_places=2,
        null=True,
        blank=True,
    )
    effective_gross_income = models.DecimalField(
        max_digits=30,
        decimal_places=2,
        null=True,
        blank=True,
    )
    noi = models.DecimalField(
        max_digits=30,
        decimal_places=2,
        null=True,
        blank=True,
    )
    stabilized_value = models.DecimalField(
        max_digits=30,
        decimal_places=2,
        null=True,
        blank=True,
    )
    annual_debt_service = models.DecimalField(
        max_digits=30,
        decimal_places=2,
        null=True,
        blank=True,
    )
    dscr = models.DecimalField(
        max_digits=24,
        decimal_places=4,
        null=True,
        blank=True,
    )
    projected_profit = models.DecimalField(max_digits=30, decimal_places=2)
    margin = models.DecimalField(
        max_digits=24,
        decimal_places=4,
        null=True,
        blank=True,
    )
    return_on_cost = models.DecimalField(
        max_digits=24,
        decimal_places=4,
        null=True,
        blank=True,
    )
    ltv = models.DecimalField(
        max_digits=24,
        decimal_places=4,
        null=True,
        blank=True,
    )
    ltc = models.DecimalField(
        max_digits=24,
        decimal_places=4,
        null=True,
        blank=True,
    )
    gross_sell_out = models.DecimalField(
        max_digits=30,
        decimal_places=2,
        null=True,
        blank=True,
    )
    net_sell_out = models.DecimalField(
        max_digits=30,
        decimal_places=2,
        null=True,
        blank=True,
    )

    created_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="created_financial_scenarios",
    )
    updated_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="updated_financial_scenarios",
    )
    submitted_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="submitted_financial_scenarios",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="decided_financial_scenarios",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ImmutableFinancialScenarioQuerySet.as_manager()

    class Meta:
        ordering = ["-updated_at", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "lineage_id", "version"],
                name="unique_financial_scenario_version",
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1),
                name="financial_scenario_version_at_least_one",
            ),
            models.CheckConstraint(
                condition=models.Q(number_of_units__gte=1),
                name="financial_scenario_units_at_least_one",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="rejected", decision_comment=""),
                name="rejected_financial_scenario_has_comment",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "opportunity", "-updated_at"],
                name="financial_scenario_tenant_idx",
            ),
            models.Index(
                fields=["organization", "lineage_id", "-version"],
                name="financial_scenario_lineage_idx",
            ),
        ]

    def save(self, *args, **kwargs):
        if self._state.adding:
            if self.status != self.Status.DRAFT:
                raise ValidationError("New financial scenarios must begin as drafts.")
            if self.opportunity.organization_id != self.organization_id:
                raise ValidationError(
                    "Scenario organization must match its opportunity."
                )
            if self.revised_from_id:
                if self.revised_from.organization_id != self.organization_id:
                    raise ValidationError(
                        "A revision must remain in the same organization."
                    )
                if self.revised_from.opportunity_id != self.opportunity_id:
                    raise ValidationError(
                        "A revision must remain with the same opportunity."
                    )
                if self.revised_from.lineage_id != self.lineage_id:
                    raise ValidationError(
                        "A revision must remain in the same lineage."
                    )
            return super().save(*args, **kwargs)

        original = type(self).objects.get(pk=self.pk)
        if original.status == self.Status.APPROVED:
            raise ValidationError(
                "Approved financial scenarios are immutable. Create a revision."
            )
        identity_fields = (
            "organization_id",
            "opportunity_id",
            "lineage_id",
            "version",
            "revised_from_id",
            "created_by_id",
            "created_at",
        )
        if any(
            getattr(self, field) != getattr(original, field)
            for field in identity_fields
        ):
            raise ValidationError("Scenario identity and authorship are immutable.")
        if original.status == self.Status.SUBMITTED:
            if self.status == self.Status.DRAFT:
                reopened_fields = {
                    "status",
                    "submitted_by_id",
                    "submitted_at",
                    "updated_by_id",
                    "updated_at",
                }
                changed_fields = {
                    field.attname
                    for field in self._meta.fields
                    if getattr(self, field.attname)
                    != getattr(original, field.attname)
                }
                if not changed_fields.issubset(reopened_fields):
                    raise ValidationError(
                        "A stale submission must reopen before assumptions change."
                    )
                if self.submitted_by_id or self.submitted_at:
                    raise ValidationError(
                        "A reopened submission cannot retain pending metadata."
                    )
                return super().save(*args, **kwargs)
            editable_decision_fields = {
                "status",
                "decided_by_id",
                "decided_at",
                "decision_comment",
                "updated_by_id",
                "updated_at",
            }
            changed_fields = {
                field.attname
                for field in self._meta.fields
                if getattr(self, field.attname) != getattr(original, field.attname)
            }
            if not changed_fields.issubset(editable_decision_fields):
                raise ValidationError(
                    "Submitted scenario assumptions and calculations are immutable."
                )
            if self.status not in {
                self.Status.APPROVED,
                self.Status.REJECTED,
            }:
                raise ValidationError(
                    "A submitted scenario can only be approved or rejected."
                )
            if not self.decided_by_id or not self.decided_at:
                raise ValidationError(
                    "A scenario decision requires an owner and timestamp."
                )
            if (
                self.status == self.Status.REJECTED
                and not self.decision_comment.strip()
            ):
                raise ValidationError("A rejection comment is required.")
        elif original.status in {
            self.Status.DRAFT,
            self.Status.REJECTED,
        }:
            if self.status not in {
                self.Status.DRAFT,
                self.Status.SUBMITTED,
            }:
                raise ValidationError(
                    "Editable scenarios must be submitted before a decision."
                )
            if self.status == self.Status.SUBMITTED and (
                not self.submitted_by_id or not self.submitted_at
            ):
                raise ValidationError(
                    "A submitted scenario requires an author and timestamp."
                )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Financial scenarios cannot be deleted.")

    def __str__(self):
        return f"{self.opportunity.name}: {self.name} v{self.version}"


class Job(models.Model):
    class Type(models.TextChoices):
        AI_ANALYSIS = "ai_analysis", "AI analysis"
        TRANSACTIONAL_EMAIL = "transactional_email", "Transactional email"
        MALWARE_SCANNING = "malware_scanning", "Malware scanning"
        PDF_GENERATION = "pdf_generation", "PDF generation"
        CSV_EXPORT = "csv_export", "CSV export"

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="jobs",
    )
    job_type = models.CharField(max_length=40, choices=Type.choices)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.QUEUED,
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="created_jobs",
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    progress = models.PositiveSmallIntegerField(default=0)
    safe_error_code = models.CharField(max_length=100, blank=True)
    safe_error_message = models.CharField(max_length=500, blank=True)
    idempotency_key = models.CharField(max_length=255)
    request_fingerprint = models.CharField(max_length=64)
    task_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    related_resource_type = models.CharField(max_length=100, blank=True)
    related_resource_id = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "idempotency_key"],
                name="unique_job_org_idempotency",
            ),
            models.CheckConstraint(
                condition=models.Q(progress__gte=0, progress__lte=100),
                name="job_progress_between_0_and_100",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "status", "-created_at"],
                name="job_org_status_created_idx",
            ),
            models.Index(
                fields=["organization", "job_type", "-created_at"],
                name="job_org_type_created_idx",
            ),
            models.Index(
                fields=["status", "expires_at"],
                name="job_status_expires_idx",
            ),
        ]

    def __str__(self):
        return f"{self.get_job_type_display()} ({self.status})"


class ProtectedAIAnalysisQuerySet(models.QuerySet):
    def update(self, **kwargs):
        if kwargs == {"job": None}:
            return super().update(**kwargs)
        raise ValidationError("AI analysis records cannot be updated in bulk.")

    def delete(self):
        raise ValidationError("AI analysis records cannot be deleted.")


class AIAnalysis(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        VALIDATING = "validating", "Validating"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    class ReviewStatus(models.TextChoices):
        UNREVIEWED = "unreviewed", "Unreviewed"
        PENDING_APPROVAL = "pending_approval", "Pending approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        STALE = "stale", "Stale"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="ai_analyses",
    )
    opportunity = models.ForeignKey(
        Opportunity,
        on_delete=models.PROTECT,
        related_name="ai_analyses",
    )
    job = models.OneToOneField(
        Job,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_analysis",
    )
    version = models.PositiveIntegerField()
    source_analysis = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="revisions",
    )
    idempotency_key = models.CharField(max_length=255)
    request_fingerprint = models.CharField(max_length=64)
    input_snapshot = models.JSONField()
    input_hash = models.CharField(max_length=64)
    provider = models.CharField(max_length=100)
    model_name = models.CharField(max_length=100)
    prompt_version = models.CharField(max_length=100)
    schema_version = models.CharField(max_length=100)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.QUEUED,
    )
    review_status = models.CharField(
        max_length=30,
        choices=ReviewStatus.choices,
        default=ReviewStatus.UNREVIEWED,
    )
    result = models.JSONField(null=True, blank=True)
    result_hash = models.CharField(max_length=64, blank=True)
    usage = models.JSONField(default=dict, blank=True)
    estimated_cost_usd = models.DecimalField(
        max_digits=14,
        decimal_places=6,
        default=Decimal("0"),
    )
    safe_error_code = models.CharField(max_length=100, blank=True)
    safe_error_message = models.CharField(max_length=500, blank=True)
    created_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="created_ai_analyses",
    )
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reviewed_ai_analyses",
    )
    review_comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    started_at = models.DateTimeField(null=True, blank=True)
    validating_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    objects = ProtectedAIAnalysisQuerySet.as_manager()

    class Meta:
        ordering = ["-version", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["opportunity", "version"],
                name="unique_ai_analysis_version",
            ),
            models.UniqueConstraint(
                fields=["organization", "idempotency_key"],
                name="unique_ai_analysis_org_idempotency",
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1),
                name="ai_analysis_version_at_least_one",
            ),
            models.CheckConstraint(
                condition=models.Q(estimated_cost_usd__gte=0),
                name="ai_analysis_cost_nonnegative",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "opportunity", "-version"],
                name="ai_analysis_tenant_version_idx",
            ),
            models.Index(
                fields=["organization", "status", "-created_at"],
                name="ai_analysis_tenant_status_idx",
            ),
            models.Index(
                fields=["organization", "review_status", "-created_at"],
                name="ai_analysis_review_status_idx",
            ),
        ]

    def _validate_tenant_links(self):
        if self.opportunity.organization_id != self.organization_id:
            raise ValidationError(
                "AI analysis organization must match its opportunity."
            )
        if self.job_id:
            if self.job.organization_id != self.organization_id:
                raise ValidationError(
                    "AI analysis job must belong to the same organization."
                )
            if self.job.job_type != Job.Type.AI_ANALYSIS:
                raise ValidationError(
                    "AI analysis must link to an AI analysis job."
                )
            if (
                self.job.related_resource_type != "ai_analysis"
                or self.job.related_resource_id != str(self.pk)
            ):
                raise ValidationError(
                    "AI analysis job must reference this analysis."
                )
        if self.source_analysis_id:
            if self.source_analysis.organization_id != self.organization_id:
                raise ValidationError(
                    "Source analysis must belong to the same organization."
                )
            if self.source_analysis.opportunity_id != self.opportunity_id:
                raise ValidationError(
                    "Source analysis must belong to the same opportunity."
                )
            if self.source_analysis.version >= self.version:
                raise ValidationError(
                    "Source analysis must be an earlier version."
                )

    def save(self, *args, **kwargs):
        self._validate_tenant_links()
        if self._state.adding:
            if self.status != self.Status.QUEUED:
                raise ValidationError("New AI analyses must begin queued.")
            if self.review_status != self.ReviewStatus.UNREVIEWED:
                raise ValidationError("New AI analyses must begin unreviewed.")
            if any(
                [
                    self.result is not None,
                    self.result_hash,
                    self.usage,
                    self.safe_error_code,
                    self.safe_error_message,
                    self.started_at,
                    self.validating_at,
                    self.completed_at,
                    self.failed_at,
                    self.cancelled_at,
                    self.reviewed_by_id,
                    self.reviewed_at,
                    self.review_comment,
                ]
            ):
                raise ValidationError(
                    "New AI analyses cannot contain execution or review results."
                )
            return super().save(*args, **kwargs)

        original = type(self).objects.get(pk=self.pk)
        immutable_fields = (
            "organization_id",
            "opportunity_id",
            "job_id",
            "version",
            "source_analysis_id",
            "idempotency_key",
            "request_fingerprint",
            "input_snapshot",
            "input_hash",
            "provider",
            "model_name",
            "prompt_version",
            "schema_version",
            "created_by_id",
            "created_at",
        )
        if any(
            getattr(self, field) != getattr(original, field)
            for field in immutable_fields
        ):
            raise ValidationError(
                "AI analysis identity, input, and configuration are immutable."
            )
        if original.result is not None and (
            self.result != original.result
            or self.result_hash != original.result_hash
            or self.usage != original.usage
            or self.estimated_cost_usd != original.estimated_cost_usd
        ):
            raise ValidationError("Completed AI analysis results are immutable.")

        status_transitions = {
            self.Status.QUEUED: {
                self.Status.RUNNING,
                self.Status.FAILED,
                self.Status.CANCELLED,
            },
            self.Status.RUNNING: {
                self.Status.QUEUED,
                self.Status.VALIDATING,
                self.Status.FAILED,
                self.Status.CANCELLED,
            },
            self.Status.VALIDATING: {
                self.Status.COMPLETED,
                self.Status.FAILED,
                self.Status.CANCELLED,
            },
            self.Status.COMPLETED: set(),
            self.Status.FAILED: set(),
            self.Status.CANCELLED: set(),
        }
        if (
            self.status != original.status
            and self.status not in status_transitions[original.status]
        ):
            raise ValidationError("Invalid AI analysis status transition.")

        review_transitions = {
            self.ReviewStatus.UNREVIEWED: {
                self.ReviewStatus.PENDING_APPROVAL,
            },
            self.ReviewStatus.PENDING_APPROVAL: {
                self.ReviewStatus.APPROVED,
                self.ReviewStatus.REJECTED,
                self.ReviewStatus.STALE,
            },
            self.ReviewStatus.APPROVED: {self.ReviewStatus.STALE},
            self.ReviewStatus.REJECTED: {
                self.ReviewStatus.PENDING_APPROVAL,
            },
            self.ReviewStatus.STALE: set(),
        }
        if (
            self.review_status != original.review_status
            and self.review_status
            not in review_transitions[original.review_status]
        ):
            raise ValidationError("Invalid AI analysis review transition.")
        if (
            self.review_status
            in {
                self.ReviewStatus.PENDING_APPROVAL,
                self.ReviewStatus.APPROVED,
                self.ReviewStatus.REJECTED,
            }
            and self.status != self.Status.COMPLETED
        ):
            raise ValidationError(
                "Only completed AI analyses can enter review."
            )
        if self.review_status in {
            self.ReviewStatus.APPROVED,
            self.ReviewStatus.REJECTED,
        } and (not self.reviewed_by_id or not self.reviewed_at):
            raise ValidationError(
                "AI analysis review decisions require an owner and timestamp."
            )
        if (
            self.review_status == self.ReviewStatus.REJECTED
            and not self.review_comment.strip()
        ):
            raise ValidationError("AI analysis rejection requires a comment.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("AI analysis records cannot be deleted.")

    def __str__(self):
        return f"{self.opportunity.name}: AI analysis v{self.version}"


class ProtectedDocumentQuerySet(models.QuerySet):
    def update(self, **kwargs):
        if kwargs == {"scan_job": None}:
            return super().update(**kwargs)
        raise ValidationError(
            "Document records cannot be updated in bulk."
        )

    def delete(self):
        raise ValidationError("Document records cannot be deleted.")


class Document(models.Model):
    class ScanStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        SCANNING = "scanning", "Scanning"
        CLEAN = "clean", "Clean"
        INFECTED = "infected", "Infected"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="documents",
    )
    opportunity = models.ForeignKey(
        Opportunity,
        on_delete=models.PROTECT,
        related_name="documents",
    )
    stage_record = models.ForeignKey(
        StageRecord,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="documents",
    )
    document_group_id = models.UUIDField(default=uuid.uuid4, editable=False)
    version = models.PositiveIntegerField(default=1)
    replaces = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="replacements",
    )
    is_current = models.BooleanField(default=True)
    original_filename = models.CharField(max_length=255)
    extension = models.CharField(max_length=10)
    reported_content_type = models.CharField(max_length=150)
    detected_content_type = models.CharField(max_length=150)
    size_bytes = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64)
    storage_key = models.CharField(max_length=500, unique=True)
    scan_status = models.CharField(
        max_length=20,
        choices=ScanStatus.choices,
        default=ScanStatus.PENDING,
    )
    scan_job = models.OneToOneField(
        Job,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="document_scan",
    )
    scanner_provider = models.CharField(max_length=100, blank=True)
    scanner_version = models.CharField(max_length=100, blank=True)
    safe_error_code = models.CharField(max_length=100, blank=True)
    safe_error_message = models.CharField(max_length=500, blank=True)
    created_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="created_documents",
    )
    archived_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="archived_documents",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    scan_started_at = models.DateTimeField(null=True, blank=True)
    scan_completed_at = models.DateTimeField(null=True, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)

    objects = ProtectedDocumentQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["document_group_id", "version"],
                name="unique_document_group_version",
            ),
            models.UniqueConstraint(
                fields=["document_group_id"],
                condition=models.Q(is_current=True),
                name="one_current_document_version",
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1),
                name="document_version_at_least_one",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    size_bytes__gte=1,
                    size_bytes__lte=26214400,
                ),
                name="document_size_valid",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "opportunity", "-created_at"],
                name="document_tenant_opp_idx",
            ),
            models.Index(
                fields=["organization", "scan_status", "-created_at"],
                name="document_tenant_scan_idx",
            ),
            models.Index(
                fields=["document_group_id", "-version"],
                name="document_group_version_idx",
            ),
        ]

    @property
    def is_archived(self):
        return self.archived_at is not None

    @property
    def is_quarantined(self):
        return self.scan_status != self.ScanStatus.CLEAN

    def _validate_tenant_links(self):
        if self.opportunity.organization_id != self.organization_id:
            raise ValidationError(
                "Document organization must match its opportunity."
            )
        if self.stage_record_id:
            if self.stage_record.opportunity_id != self.opportunity_id:
                raise ValidationError(
                    "Document stage must belong to its opportunity."
                )
        if self.scan_job_id:
            if self.scan_job.organization_id != self.organization_id:
                raise ValidationError(
                    "Document scan job must belong to the same organization."
                )
            if self.scan_job.job_type != Job.Type.MALWARE_SCANNING:
                raise ValidationError(
                    "Document must link to a malware scanning job."
                )
            if (
                self.scan_job.related_resource_type != "document"
                or self.scan_job.related_resource_id != str(self.pk)
            ):
                raise ValidationError(
                    "Document scan job must reference this document."
                )
        if self.replaces_id:
            if self.replaces.organization_id != self.organization_id:
                raise ValidationError(
                    "Replaced document must belong to the same organization."
                )
            if self.replaces.opportunity_id != self.opportunity_id:
                raise ValidationError(
                    "Replaced document must belong to the same opportunity."
                )
            if self.replaces.document_group_id != self.document_group_id:
                raise ValidationError(
                    "Replacement must remain in the same document lineage."
                )
            if self.replaces.version >= self.version:
                raise ValidationError(
                    "Replacement must have a later version."
                )

    def save(self, *args, **kwargs):
        self._validate_tenant_links()
        if self._state.adding:
            if not self.scan_job_id:
                raise ValidationError(
                    "New documents require a malware scanning job."
                )
            if self.scan_status != self.ScanStatus.PENDING:
                raise ValidationError("New documents must begin pending.")
            if self.version == 1 and self.replaces_id:
                raise ValidationError(
                    "The first document version cannot replace another version."
                )
            if self.version > 1 and not self.replaces_id:
                raise ValidationError(
                    "Later document versions must identify the version replaced."
                )
            if any(
                [
                    self.scanner_provider,
                    self.scanner_version,
                    self.safe_error_code,
                    self.safe_error_message,
                    self.scan_started_at,
                    self.scan_completed_at,
                    self.released_at,
                    self.failed_at,
                    self.archived_at,
                    self.archived_by_id,
                ]
            ):
                raise ValidationError(
                    "New documents cannot contain scan or archive results."
                )
            return super().save(*args, **kwargs)

        original = type(self).objects.get(pk=self.pk)
        immutable_fields = (
            "organization_id",
            "opportunity_id",
            "stage_record_id",
            "document_group_id",
            "version",
            "replaces_id",
            "original_filename",
            "extension",
            "reported_content_type",
            "detected_content_type",
            "size_bytes",
            "sha256",
            "storage_key",
            "scan_job_id",
            "created_by_id",
            "created_at",
        )
        if any(
            getattr(self, field) != getattr(original, field)
            for field in immutable_fields
        ):
            raise ValidationError(
                "Document identity and stored content are immutable."
            )
        if original.is_current is False and self.is_current is True:
            raise ValidationError(
                "A historical document version cannot become current again."
            )
        if original.archived_at and (
            self.archived_at != original.archived_at
            or self.archived_by_id != original.archived_by_id
        ):
            raise ValidationError("Archived documents cannot be restored.")
        if original.scan_status in {
            self.ScanStatus.CLEAN,
            self.ScanStatus.INFECTED,
            self.ScanStatus.FAILED,
        }:
            immutable_scan_fields = (
                "scan_status",
                "scanner_provider",
                "scanner_version",
                "safe_error_code",
                "safe_error_message",
                "scan_started_at",
                "scan_completed_at",
                "released_at",
                "failed_at",
            )
            if any(
                getattr(self, field) != getattr(original, field)
                for field in immutable_scan_fields
            ):
                raise ValidationError(
                    "Terminal document scan results are immutable."
                )

        status_transitions = {
            self.ScanStatus.PENDING: {
                self.ScanStatus.SCANNING,
                self.ScanStatus.FAILED,
            },
            self.ScanStatus.SCANNING: {
                self.ScanStatus.PENDING,
                self.ScanStatus.CLEAN,
                self.ScanStatus.INFECTED,
                self.ScanStatus.FAILED,
            },
            self.ScanStatus.CLEAN: set(),
            self.ScanStatus.INFECTED: set(),
            self.ScanStatus.FAILED: set(),
        }
        if (
            self.scan_status != original.scan_status
            and self.scan_status not in status_transitions[original.scan_status]
        ):
            raise ValidationError("Invalid document scan status transition.")
        if self.scan_status == self.ScanStatus.CLEAN and (
            not self.scan_completed_at or not self.released_at
        ):
            raise ValidationError(
                "Clean documents require scan and release timestamps."
            )
        if self.scan_status == self.ScanStatus.INFECTED and (
            not self.scan_completed_at or not self.safe_error_code
        ):
            raise ValidationError(
                "Infected documents require scan results."
            )
        if self.scan_status == self.ScanStatus.FAILED and (
            not self.failed_at or not self.safe_error_code
        ):
            raise ValidationError(
                "Failed documents require a safe error."
            )
        if bool(self.archived_at) != bool(self.archived_by_id):
            raise ValidationError(
                "Archived documents require an actor and timestamp."
            )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Document records cannot be deleted.")

    def __str__(self):
        return f"{self.original_filename} v{self.version}"


class ProtectedExportQuerySet(models.QuerySet):
    def update(self, **kwargs):
        if kwargs == {"job": None}:
            return super().update(**kwargs)
        raise ValidationError("Export records cannot be updated in bulk.")

    def delete(self):
        raise ValidationError("Export records cannot be deleted.")


class ExportRecord(models.Model):
    class Type(models.TextChoices):
        OPPORTUNITY_CSV = "opportunity_csv", "Opportunity CSV"
        OPPORTUNITY_SUMMARY = (
            "opportunity_summary",
            "Opportunity summary",
        )
        AI_ANALYSIS = "ai_analysis", "AI analysis"
        ACQUISITION_SUMMARY = (
            "acquisition_summary",
            "Acquisition summary",
        )
        APPROVED_FINANCIAL_SCENARIO = (
            "approved_financial_scenario",
            "Approved financial scenario",
        )
        PROJECT_STATUS = "project_status", "Project status"

    class FileFormat(models.TextChoices):
        CSV = "csv", "CSV"
        PDF = "pdf", "PDF"

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        EXPIRED = "expired", "Expired"

    PDF_TYPES = {
        Type.OPPORTUNITY_SUMMARY,
        Type.AI_ANALYSIS,
        Type.ACQUISITION_SUMMARY,
        Type.APPROVED_FINANCIAL_SCENARIO,
        Type.PROJECT_STATUS,
    }

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="exports",
    )
    opportunity = models.ForeignKey(
        Opportunity,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="exports",
    )
    job = models.OneToOneField(
        Job,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="export_record",
    )
    retry_of = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="retries",
    )
    export_type = models.CharField(max_length=50, choices=Type.choices)
    file_format = models.CharField(
        max_length=10,
        choices=FileFormat.choices,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.QUEUED,
    )
    requested_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="requested_exports",
    )
    approved_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="approved_exports",
    )
    idempotency_key = models.CharField(max_length=255)
    request_fingerprint = models.CharField(max_length=64)
    request_snapshot = models.JSONField(default=dict)
    report_version = models.CharField(max_length=100)
    filename = models.CharField(max_length=255, blank=True)
    content_type = models.CharField(max_length=100, blank=True)
    size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    sha256 = models.CharField(max_length=64, blank=True)
    storage_key = models.CharField(
        max_length=500,
        unique=True,
        null=True,
        blank=True,
    )
    safe_error_code = models.CharField(max_length=100, blank=True)
    safe_error_message = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    expired_at = models.DateTimeField(null=True, blank=True)
    last_downloaded_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    objects = ProtectedExportQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "idempotency_key"],
                name="unique_export_org_idempotency",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(size_bytes__isnull=True)
                    | models.Q(size_bytes__gte=1)
                ),
                name="export_size_positive_or_null",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        approved_by__isnull=True,
                        approved_at__isnull=True,
                    )
                    | models.Q(
                        approved_by__isnull=False,
                        approved_at__isnull=False,
                    )
                ),
                name="export_approval_actor_and_time",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        export_type="opportunity_csv",
                        file_format="csv",
                        opportunity__isnull=True,
                    )
                    | models.Q(
                        export_type__in=[
                            "opportunity_summary",
                            "ai_analysis",
                            "acquisition_summary",
                            "approved_financial_scenario",
                            "project_status",
                        ],
                        file_format="pdf",
                        opportunity__isnull=False,
                    )
                ),
                name="export_type_scope_and_format",
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(status="completed")
                    | models.Q(
                        completed_at__isnull=False,
                        expires_at__isnull=False,
                        size_bytes__isnull=False,
                        storage_key__isnull=False,
                    )
                    & ~models.Q(filename="")
                    & ~models.Q(content_type="")
                    & ~models.Q(sha256="")
                ),
                name="export_completed_has_file",
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(status="failed")
                    | models.Q(failed_at__isnull=False)
                    & ~models.Q(safe_error_code="")
                ),
                name="export_failed_has_error",
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(status="cancelled")
                    | models.Q(cancelled_at__isnull=False)
                ),
                name="export_cancelled_has_time",
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(status="expired")
                    | models.Q(
                        completed_at__isnull=False,
                        expires_at__isnull=False,
                        expired_at__isnull=False,
                        storage_key__isnull=True,
                    )
                ),
                name="export_expired_has_cleanup",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "-created_at", "-id"],
                name="export_org_created_id_idx",
            ),
            models.Index(
                fields=["organization", "status", "-created_at"],
                name="export_org_status_created_idx",
            ),
            models.Index(
                fields=["organization", "opportunity", "-created_at"],
                name="export_org_opp_created_idx",
            ),
            models.Index(
                fields=["status", "expires_at"],
                name="export_status_expires_idx",
            ),
            models.Index(
                fields=["organization", "approved_at", "-created_at"],
                name="export_org_approved_idx",
            ),
        ]

    @property
    def is_downloadable(self):
        return bool(
            self.status == self.Status.COMPLETED
            and self.storage_key
            and self.expires_at
            and self.expires_at > timezone.now()
        )

    @property
    def is_approved(self):
        return self.approved_at is not None

    @property
    def is_expired(self):
        return bool(
            self.status == self.Status.EXPIRED
            or (
                self.status == self.Status.COMPLETED
                and self.expires_at
                and self.expires_at <= timezone.now()
            )
        )

    def _validate_tenant_links(self):
        if (
            self.opportunity_id
            and self.opportunity.organization_id != self.organization_id
        ):
            raise ValidationError(
                "Export organization must match its opportunity."
            )
        if self.job_id:
            expected_job_type = (
                Job.Type.CSV_EXPORT
                if self.file_format == self.FileFormat.CSV
                else Job.Type.PDF_GENERATION
            )
            if self.job.organization_id != self.organization_id:
                raise ValidationError(
                    "Export job must belong to the same organization."
                )
            if self.job.job_type != expected_job_type:
                raise ValidationError(
                    "Export job type must match its file format."
                )
            if (
                self.job.related_resource_type != "export"
                or self.job.related_resource_id != str(self.pk)
            ):
                raise ValidationError(
                    "Export job must reference this export."
                )
        if self.retry_of_id:
            if self.retry_of.organization_id != self.organization_id:
                raise ValidationError(
                    "Retried export must belong to the same organization."
                )
            if self.retry_of.export_type != self.export_type:
                raise ValidationError(
                    "Retried export must use the same report type."
                )
            if self.retry_of.opportunity_id != self.opportunity_id:
                raise ValidationError(
                    "Retried export must keep the same opportunity."
                )

    def _validate_type_and_format(self):
        if self.export_type == self.Type.OPPORTUNITY_CSV:
            if (
                self.file_format != self.FileFormat.CSV
                or self.opportunity_id
            ):
                raise ValidationError(
                    "Opportunity CSV exports are workspace scoped CSV files."
                )
        elif self.export_type in self.PDF_TYPES:
            if (
                self.file_format != self.FileFormat.PDF
                or not self.opportunity_id
            ):
                raise ValidationError(
                    "PDF reports require an opportunity."
                )
        else:
            raise ValidationError("Select a valid export type.")

    def save(self, *args, **kwargs):
        self._validate_type_and_format()
        self._validate_tenant_links()
        if self._state.adding:
            if not self.job_id:
                raise ValidationError(
                    "New export records require a background job."
                )
            if self.status != self.Status.QUEUED:
                raise ValidationError("New exports must begin queued.")
            if any(
                [
                    self.filename,
                    self.content_type,
                    self.size_bytes is not None,
                    self.sha256,
                    self.storage_key,
                    self.safe_error_code,
                    self.safe_error_message,
                    self.started_at,
                    self.completed_at,
                    self.failed_at,
                    self.cancelled_at,
                    self.expires_at,
                    self.expired_at,
                    self.last_downloaded_at,
                    self.approved_by_id,
                    self.approved_at,
                ]
            ):
                raise ValidationError(
                    "New exports cannot contain lifecycle or file results."
                )
            return super().save(*args, **kwargs)

        original = type(self).objects.get(pk=self.pk)
        immutable_fields = (
            "organization_id",
            "opportunity_id",
            "retry_of_id",
            "export_type",
            "file_format",
            "requested_by_id",
            "idempotency_key",
            "request_fingerprint",
            "request_snapshot",
            "report_version",
            "created_at",
        )
        if any(
            getattr(self, field) != getattr(original, field)
            for field in immutable_fields
        ):
            raise ValidationError(
                "Export identity and request snapshot are immutable."
            )
        if self.job_id != original.job_id and self.job_id is not None:
            raise ValidationError("An export job cannot be replaced.")
        if original.approved_at and (
            self.approved_at != original.approved_at
            or self.approved_by_id != original.approved_by_id
        ):
            raise ValidationError("Export approval is immutable.")
        if bool(self.approved_at) != bool(self.approved_by_id):
            raise ValidationError(
                "Export approval requires an owner and timestamp."
            )
        if self.approved_at:
            try:
                approver_membership = self.approved_by.membership
            except Membership.DoesNotExist as exc:
                raise ValidationError(
                    "Export approval requires a workspace Owner."
                ) from exc
            if (
                approver_membership.organization_id
                != self.organization_id
                or approver_membership.role != Membership.Role.OWNER
            ):
                raise ValidationError(
                    "Export approval requires a workspace Owner."
                )
        if self.approved_at and self.status not in {
            self.Status.COMPLETED,
            self.Status.EXPIRED,
        }:
            raise ValidationError(
                "Only completed exports can be approved."
            )

        status_transitions = {
            self.Status.QUEUED: {
                self.Status.RUNNING,
                self.Status.FAILED,
                self.Status.CANCELLED,
            },
            self.Status.RUNNING: {
                self.Status.QUEUED,
                self.Status.COMPLETED,
                self.Status.FAILED,
                self.Status.CANCELLED,
            },
            self.Status.COMPLETED: {self.Status.EXPIRED},
            self.Status.FAILED: set(),
            self.Status.CANCELLED: set(),
            self.Status.EXPIRED: set(),
        }
        if (
            self.status != original.status
            and self.status not in status_transitions[original.status]
        ):
            raise ValidationError("Invalid export status transition.")

        if original.status == self.Status.COMPLETED:
            immutable_artifact_fields = (
                "filename",
                "content_type",
                "size_bytes",
                "sha256",
                "completed_at",
                "expires_at",
            )
            if any(
                getattr(self, field) != getattr(original, field)
                for field in immutable_artifact_fields
            ):
                raise ValidationError(
                    "Completed export file metadata is immutable."
                )
            if self.status == self.Status.COMPLETED and (
                self.storage_key != original.storage_key
            ):
                raise ValidationError(
                    "A completed export file cannot be replaced."
                )

        if self.status == self.Status.COMPLETED and not all(
            [
                self.filename,
                self.content_type,
                self.size_bytes,
                self.sha256,
                self.storage_key,
                self.completed_at,
                self.expires_at,
            ]
        ):
            raise ValidationError(
                "Completed exports require private file metadata."
            )
        if self.status == self.Status.FAILED and (
            not self.failed_at or not self.safe_error_code
        ):
            raise ValidationError("Failed exports require a safe error.")
        if self.status == self.Status.CANCELLED and not self.cancelled_at:
            raise ValidationError(
                "Cancelled exports require a cancellation timestamp."
            )
        if self.status == self.Status.EXPIRED and (
            not self.expired_at or self.storage_key
        ):
            raise ValidationError(
                "Expired exports require cleanup and an expiry timestamp."
            )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Export records cannot be deleted.")

    def __str__(self):
        return f"{self.get_export_type_display()} ({self.status})"


class ProtectedCollaborationQuerySet(models.QuerySet):
    def delete(self):
        raise ValidationError(
            "Collaboration records cannot be deleted through customer controls."
        )


class Task(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_PROGRESS = "in_progress", "In progress"
        BLOCKED = "blocked", "Blocked"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        NORMAL = "normal", "Normal"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="tasks",
    )
    opportunity = models.ForeignKey(
        Opportunity,
        on_delete=models.PROTECT,
        related_name="tasks",
    )
    stage_record = models.ForeignKey(
        StageRecord,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="tasks",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, max_length=5000)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
    )
    priority = models.CharField(
        max_length=20,
        choices=Priority.choices,
        default=Priority.NORMAL,
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="created_tasks",
    )
    assignee = models.ForeignKey(
        Membership,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_tasks",
    )
    due_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    assignment_version = models.PositiveIntegerField(default=0)
    due_version = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProtectedCollaborationQuerySet.as_manager()

    class Meta:
        ordering = ["status", "due_at", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(status="completed", completed_at__isnull=False)
                    | ~models.Q(status="completed")
                    & models.Q(completed_at__isnull=True)
                ),
                name="task_completed_timestamp_matches_status",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "opportunity", "status", "due_at"],
                name="task_tenant_opp_status_idx",
            ),
            models.Index(
                fields=["organization", "assignee", "status", "due_at"],
                name="task_tenant_assignee_idx",
            ),
        ]

    @property
    def is_overdue(self):
        return bool(
            self.due_at
            and self.due_at < timezone.now()
            and self.status
            not in {
                self.Status.COMPLETED,
                self.Status.CANCELLED,
            }
        )

    def _validate_relationships(self):
        if self.opportunity.organization_id != self.organization_id:
            raise ValidationError(
                "Task organization must match its opportunity."
            )
        if (
            self.stage_record_id
            and self.stage_record.opportunity_id != self.opportunity_id
        ):
            raise ValidationError(
                "Task stage must belong to its opportunity."
            )
        if self.assignee_id:
            is_active_member = (
                self.assignee.organization_id == self.organization_id
                and self.assignee.user.is_active
            )
            if not is_active_member:
                raise ValidationError(
                    {"assignee": "Assignee must be an active workspace member."}
                )
        if self.due_at and timezone.is_naive(self.due_at):
            raise ValidationError(
                {"due_at": "Due date and time must include a time zone."}
            )
        if self.status == self.Status.COMPLETED and not self.completed_at:
            raise ValidationError(
                {"completed_at": "Completed tasks require a completion time."}
            )
        if self.status != self.Status.COMPLETED and self.completed_at:
            raise ValidationError(
                {
                    "completed_at": (
                        "Only completed tasks may have a completion time."
                    )
                }
            )
        if not self.title.strip():
            raise ValidationError({"title": "Task title is required."})
        if "\x00" in self.title or strip_tags(self.title) != self.title:
            raise ValidationError(
                {"title": "Task titles must contain plain text only."}
            )
        if len(self.description) > 5000:
            raise ValidationError(
                {"description": "Description cannot exceed 5,000 characters."}
            )
        if "\x00" in self.description or strip_tags(self.description) != self.description:
            raise ValidationError(
                {"description": "Task descriptions must contain plain text only."}
            )

    def save(self, *args, **kwargs):
        self.title = self.title.strip()
        if self._state.adding:
            is_active_creator = (
                self.created_by.is_active
                and Membership.objects.filter(
                    organization_id=self.organization_id,
                    user_id=self.created_by_id,
                ).exists()
            )
            if not is_active_creator:
                raise ValidationError(
                    "Task creator must be an active workspace member."
                )
        else:
            original = Task.objects.get(pk=self.pk)
            immutable_fields = (
                "organization_id",
                "opportunity_id",
                "created_by_id",
                "created_at",
            )
            if any(
                getattr(self, field) != getattr(original, field)
                for field in immutable_fields
            ):
                raise ValidationError(
                    "Task workspace, opportunity, and creator are immutable."
                )
        self._validate_relationships()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Tasks cannot be deleted through customer controls."
        )

    def __str__(self):
        return self.title


class Comment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="comments",
    )
    opportunity = models.ForeignKey(
        Opportunity,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="comments",
    )
    task = models.ForeignKey(
        Task,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="comments",
    )
    body = models.TextField(max_length=10000)
    author = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="comments",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    edited_at = models.DateTimeField(null=True, blank=True)

    objects = ProtectedCollaborationQuerySet.as_manager()

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(opportunity__isnull=False, task__isnull=True)
                    | models.Q(opportunity__isnull=True, task__isnull=False)
                ),
                name="comment_has_exactly_one_target",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "opportunity", "created_at"],
                name="comment_tenant_opp_idx",
            ),
            models.Index(
                fields=["organization", "task", "created_at"],
                name="comment_tenant_task_idx",
            ),
        ]

    @property
    def is_edited(self):
        return self.edited_at is not None

    @property
    def target_opportunity(self):
        return self.opportunity if self.opportunity_id else self.task.opportunity

    def _validate_relationships(self):
        if bool(self.opportunity_id) == bool(self.task_id):
            raise ValidationError(
                "A comment must belong to exactly one opportunity or task."
            )
        if (
            self.opportunity_id
            and self.opportunity.organization_id != self.organization_id
        ):
            raise ValidationError(
                "Comment organization must match its opportunity."
            )
        if self.task_id and self.task.organization_id != self.organization_id:
            raise ValidationError(
                "Comment organization must match its task."
            )
        if not self.body.strip():
            raise ValidationError({"body": "Comment cannot be empty."})
        if len(self.body) > 10000:
            raise ValidationError(
                {"body": "Comment cannot exceed 10,000 characters."}
            )
        if "\x00" in self.body or strip_tags(self.body) != self.body:
            raise ValidationError(
                {"body": "Comments must contain plain text only."}
            )

    def save(self, *args, **kwargs):
        if self._state.adding:
            is_active_author = (
                self.author.is_active
                and Membership.objects.filter(
                    organization_id=self.organization_id,
                    user_id=self.author_id,
                ).exists()
            )
            if not is_active_author:
                raise ValidationError(
                    "Comment author must be an active workspace member."
                )
            if self.edited_at:
                raise ValidationError(
                    "A new comment cannot already be marked edited."
                )
        else:
            original = Comment.objects.get(pk=self.pk)
            immutable_fields = (
                "organization_id",
                "opportunity_id",
                "task_id",
                "author_id",
                "created_at",
            )
            if any(
                getattr(self, field) != getattr(original, field)
                for field in immutable_fields
            ):
                raise ValidationError(
                    "Comment workspace, target, and author are immutable."
                )
            if self.body != original.body and not self.edited_at:
                raise ValidationError(
                    "Edited comments require an edited timestamp."
                )
        self._validate_relationships()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Comments cannot be deleted through customer controls."
        )

    def __str__(self):
        return f"Comment by {self.author.email}"


class Notification(models.Model):
    class Type(models.TextChoices):
        TASK_ASSIGNMENT = "task_assignment", "Task assignment"
        TASK_DUE_SOON = "task_due_soon", "Task due soon"
        TASK_DUE = "task_due", "Task due"
        TASK_OVERDUE = "task_overdue", "Overdue task"
        COMMENT_MENTION = "comment_mention", "Comment mention"
        APPROVAL_REQUEST = "approval_request", "Approval request"
        APPROVAL_RESULT = "approval_result", "Approval result"
        AI_COMPLETION = "ai_completion", "AI completion"
        AI_FAILURE = "ai_failure", "AI failure"
        DOCUMENT_SCAN_RESULT = (
            "document_scan_result",
            "Document scan result",
        )

    class EmailStatus(models.TextChoices):
        NOT_QUEUED = "not_queued", "Not queued"
        QUEUED = "queued", "Queued"
        SIMULATED = "simulated", "Simulated"
        DELIVERED = "delivered", "Delivered"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="notifications",
    )
    recipient = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="notifications",
    )
    notification_type = models.CharField(max_length=40, choices=Type.choices)
    title = models.CharField(max_length=200)
    message = models.CharField(max_length=500)
    related_resource_type = models.CharField(max_length=100, blank=True)
    related_resource_id = models.CharField(max_length=100, blank=True)
    dedupe_key = models.CharField(max_length=255)
    read_at = models.DateTimeField(null=True, blank=True)
    email_status = models.CharField(
        max_length=20,
        choices=EmailStatus.choices,
        default=EmailStatus.NOT_QUEUED,
    )
    email_job = models.OneToOneField(
        Job,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notification_email",
    )
    email_attempted_at = models.DateTimeField(null=True, blank=True)
    email_safe_error_code = models.CharField(max_length=100, blank=True)
    email_safe_error_message = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProtectedCollaborationQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "recipient", "dedupe_key"],
                name="unique_notification_event_recipient",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "recipient", "read_at", "-created_at"],
                name="notification_tenant_read_idx",
            ),
            models.Index(
                fields=[
                    "organization",
                    "notification_type",
                    "-created_at",
                ],
                name="notification_tenant_type_idx",
            ),
        ]

    @property
    def is_read(self):
        return self.read_at is not None

    def save(self, *args, **kwargs):
        if self._state.adding:
            is_active_recipient = (
                self.recipient.is_active
                and Membership.objects.filter(
                    organization_id=self.organization_id,
                    user_id=self.recipient_id,
                ).exists()
            )
            if not is_active_recipient:
                raise ValidationError(
                    "Notification recipient must be an active workspace member."
                )
            if not self.dedupe_key.strip():
                raise ValidationError(
                    {"dedupe_key": "Notification event key is required."}
                )
            if bool(self.related_resource_type) != bool(
                self.related_resource_id
            ):
                raise ValidationError(
                    "Notification resource type and ID must be supplied together."
                )
            if self.email_job_id:
                raise ValidationError(
                    "A new notification cannot already have an email job."
                )
        else:
            original = Notification.objects.get(pk=self.pk)
            immutable_fields = (
                "organization_id",
                "recipient_id",
                "notification_type",
                "title",
                "message",
                "related_resource_type",
                "related_resource_id",
                "dedupe_key",
                "created_at",
            )
            if any(
                getattr(self, field) != getattr(original, field)
                for field in immutable_fields
            ):
                raise ValidationError(
                    "Notification event details are immutable."
                )
        if self.email_job_id:
            if self.email_job.organization_id != self.organization_id:
                raise ValidationError(
                    "Notification email job must belong to the same workspace."
                )
            if self.email_job.job_type != Job.Type.TRANSACTIONAL_EMAIL:
                raise ValidationError(
                    "Notification email job must be a transactional email job."
                )
            if (
                self.email_job.related_resource_type != "notification"
                or self.email_job.related_resource_id != str(self.pk)
            ):
                raise ValidationError(
                    "Notification email job must reference this notification."
                )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Notifications cannot be deleted through customer controls."
        )

    def __str__(self):
        return f"{self.get_notification_type_display()} for {self.recipient.email}"


class StageTransition(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="stage_transitions"
    )
    opportunity = models.ForeignKey(
        Opportunity, on_delete=models.CASCADE, related_name="transitions"
    )
    from_stage = models.ForeignKey(
        StageRecord, on_delete=models.PROTECT, related_name="transitions_from"
    )
    to_stage = models.ForeignKey(
        StageRecord,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="transitions_to",
    )
    performed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="stage_transitions",
    )
    approval = models.ForeignKey(
        Approval,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stage_transitions",
    )
    reason = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["occurred_at"]


class ImmutableAuditQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Audit events are append-only.")

    def delete(self):
        raise ValidationError("Audit events are append-only.")


class AuditEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="audit_events"
    )
    actor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_events",
    )
    event_type = models.CharField(max_length=100)
    object_type = models.CharField(max_length=100)
    object_id = models.CharField(max_length=100)
    description = models.CharField(max_length=500)
    metadata = models.JSONField(default=dict, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    objects = ImmutableAuditQuerySet.as_manager()

    class Meta:
        ordering = ["-occurred_at"]
        indexes = [
            models.Index(
                fields=["organization", "-occurred_at"],
                name="audit_org_occurred_idx",
            )
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Audit events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Audit events are append-only.")
