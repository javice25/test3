import uuid
from decimal import Decimal

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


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
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]

    def save(self, *args, **kwargs):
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
        indexes = [
            models.Index(
                fields=["organization", "status", "-updated_at"],
                name="opportunity_org_status_idx",
            )
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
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


class Parcel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    opportunity = models.OneToOneField(
        Opportunity, on_delete=models.CASCADE, related_name="parcel"
    )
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

    def __str__(self):
        return f"{self.address_line1}, {self.city}, {self.state}"


STAGE_DEFINITIONS = (
    (1, "find_land", "Find Land"),
    (2, "analyze_with_ai", "Analyze with AI"),
    (3, "acquire_land", "Acquire Land"),
    (4, "finance_project", "Finance Project"),
    (5, "develop_infrastructure", "Develop Infrastructure"),
    (6, "build_homes", "Build Homes"),
    (7, "sell_or_rent", "Sell or Rent"),
    (8, "manage_assets", "Manage Assets"),
    (9, "reinvest_profits", "Reinvest Profits"),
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
                condition=models.Q(sequence__gte=1, sequence__lte=9),
                name="stage_sequence_between_1_and_9",
            ),
            models.UniqueConstraint(
                fields=["opportunity"],
                condition=models.Q(status="current"),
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
                        "Finance Project approvals require a financial scenario."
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
                        "Finance Project approvals cannot link an AI analysis."
                    )
            elif self.stage_record.key == "analyze_with_ai":
                if not self.ai_analysis_id:
                    raise ValidationError(
                        "Analyze with AI approvals require an AI analysis."
                    )
                if self.financial_scenario_id:
                    raise ValidationError(
                        "Analyze with AI approvals cannot link a financial scenario."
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
                    "Financial scenarios can only be linked to Finance Project."
                )
            elif self.ai_analysis_id:
                raise ValidationError(
                    "AI analyses can only be linked to Analyze with AI."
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
            "material_digest",
            "requested_by_id",
            "requested_at",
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
