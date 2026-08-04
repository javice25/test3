import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, login, logout, password_validation
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db import IntegrityError, transaction
from django.http import FileResponse
from django.db.models import Prefetch, Q, Subquery
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.csrf import csrf_protect
from django.middleware.csrf import get_token
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import (
    AuthenticationFailed,
    MethodNotAllowed,
    NotFound,
    PermissionDenied,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .approval_services import (
    approval_for_advance,
    approval_material_snapshot,
    approve_stage,
    direct_approve_stage,
    ensure_approval_material_current,
    latest_stage_approval,
    latest_requested_approval,
    material_changed_fields,
    reject_stage,
    stale_material_approvals,
    submit_stage_approval,
)
from .acquisition_services import (
    acquisition_advancement_metadata,
    create_acquisition,
    decide_acquisition_gate,
    ensure_acquisition_mutator,
    set_preclosing_finance_policy,
    stale_changed_acquisition_gates,
    submit_acquisition_gate,
    validate_status_transition,
)
from .ai_services import (
    AIAnalysisConflict,
    AIAnalysisLimitExceeded,
    ai_usage_summary,
    cancel_ai_analysis,
    create_ai_analysis,
    retry_ai_analysis,
)
from .exceptions import ApprovalConflict
from .financial_services import (
    approve_financial_scenario,
    duplicate_financial_scenario,
    ensure_finance_stage_current,
    finance_stage_for,
    reject_financial_scenario,
    revise_financial_scenario,
    select_financial_scenario,
    submit_financial_scenario,
)
from .job_services import (
    IdempotencyConflict,
    JobStateConflict,
    cancel_job,
    create_job,
    queue_health,
)
from .document_services import (
    DocumentConflict,
    archive_document,
    create_document,
    open_clean_document,
    replace_document,
)
from .report_services import (
    ExportConflict,
    approve_export,
    cancel_export,
    create_export,
    open_export,
    retry_export,
)
from .dashboard_services import dashboard_payload
from .collaboration_services import (
    CollaborationConflict,
    create_comment,
    create_task,
    edit_comment,
    reject_comment_deletion,
    reject_task_deletion,
    set_notification_read_state,
    update_task,
)
from .models import (
    AIAnalysis,
    Acquisition,
    AcquisitionChecklistItem,
    AcquisitionContact,
    AcquisitionGateApproval,
    Approval,
    AuditEvent,
    Comment,
    Document,
    ExportRecord,
    FinancialScenario,
    Invitation,
    Job,
    Membership,
    Notification,
    Opportunity,
    StageRecord,
    StageTransition,
    Task,
    UNAVAILABLE_STAGE_KEYS,
    User,
)
from .opportunity_search import opportunity_search_queryset
from .permissions import (
    HasWorkspace,
    OpportunityAccess,
    OwnerOnly,
    VerifiedUser,
    request_membership,
)
from .product_access import product_access_for_membership
from .serializers import (
    AIAnalysisCreateSerializer,
    AIAnalysisRetrySerializer,
    AIAnalysisSerializer,
    AcquisitionChecklistItemSerializer,
    AcquisitionChecklistUpdateSerializer,
    AcquisitionContactSerializer,
    AcquisitionContactUpdateSerializer,
    AcquisitionCreateSerializer,
    AcquisitionGateDecisionSerializer,
    AcquisitionGateSubmitSerializer,
    AcquisitionSerializer,
    AcquisitionUpdateSerializer,
    ApprovalApproveSerializer,
    ApprovalRejectSerializer,
    AuditEventSerializer,
    CommentCreateSerializer,
    CommentEditSerializer,
    CommentSerializer,
    DocumentReplaceSerializer,
    DocumentSerializer,
    DocumentUploadSerializer,
    ExportCreateSerializer,
    ExportRecordSerializer,
    ExportRetrySerializer,
    FinancialScenarioNameSerializer,
    FinancialScenarioSerializer,
    InvitationSerializer,
    JobCreateSerializer,
    JobSerializer,
    MembershipSerializer,
    NotificationSerializer,
    OpportunitySearchSerializer,
    OpportunitySerializer,
    OrganizationSerializer,
    PreclosingFinancePolicySerializer,
    RegisterSerializer,
    TaskSerializer,
    TaskWriteSerializer,
    UserSerializer,
)
from .services import (
    EMAIL_VERIFICATION_SALT,
    PASSWORD_RESET_SALT,
    invitation_token_hash,
    new_invitation_token,
    record_audit,
    send_invitation_email,
    send_password_reset_email,
    send_verification_email,
)


def session_payload(request):
    if not request.user.is_authenticated:
        return {
            "authenticated": False,
            "ai_analysis_enabled": settings.AI_ANALYSIS_ENABLED,
        }
    membership = request_membership(request)
    return {
        "authenticated": True,
        "user": UserSerializer(request.user).data,
        "organization": (
            OrganizationSerializer(membership.organization).data
            if membership
            else None
        ),
        "membership": (
            MembershipSerializer(membership).data if membership else None
        ),
        "product_access": product_access_for_membership(membership).as_dict(),
        "document_uploads_enabled": settings.DOCUMENT_UPLOADS_ENABLED,
        "ai_analysis_enabled": settings.AI_ANALYSIS_ENABLED,
    }


class CsrfView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class SessionView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(session_payload(request))


@method_decorator(csrf_protect, name="dispatch")
class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        if not settings.ACCOUNT_REGISTRATION_ENABLED:
            raise PermissionDenied(
                "Account registration is disabled in this environment."
            )
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = serializer.save()
        except IntegrityError:
            raise serializers.ValidationError(
                {"email": "An account with this email address already exists."}
            )
        send_verification_email(user)
        return Response(
            {
                "detail": "Account created. Check your email to verify it.",
                "email": user.email,
            },
            status=status.HTTP_201_CREATED,
        )


@method_decorator(csrf_protect, name="dispatch")
class VerifyEmailView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        token = request.data.get("token", "")
        if not token:
            raise serializers.ValidationError({"token": "This field is required."})
        try:
            payload = signing.loads(
                token,
                salt=EMAIL_VERIFICATION_SALT,
                max_age=settings.EMAIL_VERIFICATION_MAX_AGE_SECONDS,
            )
            user = User.objects.get(pk=payload["user_id"], email=payload["email"])
        except (
            signing.BadSignature,
            signing.SignatureExpired,
            KeyError,
            User.DoesNotExist,
        ):
            raise serializers.ValidationError(
                {"token": "This verification link is invalid or expired."}
            )
        if not user.email_verified_at:
            user.email_verified_at = timezone.now()
            user.save(update_fields=["email_verified_at"])
        return Response({"detail": "Email verified. You can now log in."})


@method_decorator(csrf_protect, name="dispatch")
class ResendVerificationView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        email = User.objects.normalize_email(request.data.get("email", "")).lower()
        if email:
            user = User.objects.filter(email__iexact=email, is_active=True).first()
            if user and not user.email_verified_at:
                send_verification_email(user)
        return Response(
            {
                "detail": (
                    "If an unverified account exists, a verification email was sent."
                )
            }
        )


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        email = User.objects.normalize_email(request.data.get("email", "")).lower()
        password = request.data.get("password", "")
        user = authenticate(request, username=email, password=password)
        if user is None:
            raise AuthenticationFailed("Invalid email or password.")
        if not user.email_verified_at:
            raise PermissionDenied(
                "Verify your email address before logging in.",
                code="email_unverified",
            )
        login(request, user)
        return Response(session_payload(request))


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)
        return Response({"detail": "Logged out."})


@method_decorator(csrf_protect, name="dispatch")
class ForgotPasswordView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        if not settings.PASSWORD_RECOVERY_ENABLED:
            raise PermissionDenied(
                "Password recovery is disabled in this environment."
            )
        email = User.objects.normalize_email(request.data.get("email", "")).lower()
        if email:
            user = User.objects.filter(
                email__iexact=email,
                is_active=True,
                email_verified_at__isnull=False,
            ).first()
            if user and user.has_usable_password():
                send_password_reset_email(user)
        return Response(
            {
                "detail": (
                    "If an eligible account exists, a password reset email was sent."
                )
            }
        )


@method_decorator(csrf_protect, name="dispatch")
class ResetPasswordView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        if not settings.PASSWORD_RECOVERY_ENABLED:
            raise PermissionDenied(
                "Password recovery is disabled in this environment."
            )
        signed_token = request.data.get("token", "")
        password = request.data.get("password", "")
        if not signed_token or not password:
            raise serializers.ValidationError(
                {
                    "token": "A reset token is required.",
                    "password": "A new password is required.",
                }
            )
        try:
            payload = signing.loads(
                signed_token,
                salt=PASSWORD_RESET_SALT,
                max_age=settings.PASSWORD_RESET_MAX_AGE_SECONDS,
            )
            user_id = force_str(urlsafe_base64_decode(payload["uid"]))
            user = User.objects.get(pk=user_id, is_active=True)
        except (
            signing.BadSignature,
            signing.SignatureExpired,
            KeyError,
            ValueError,
            TypeError,
            User.DoesNotExist,
        ):
            raise serializers.ValidationError(
                {"token": "This reset link is invalid or expired."}
            )
        if not default_token_generator.check_token(user, payload["token"]):
            raise serializers.ValidationError(
                {"token": "This reset link is invalid or has already been used."}
            )
        try:
            password_validation.validate_password(password, user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        user.set_password(password)
        user.save(update_fields=["password"])
        return Response({"detail": "Password reset. You can now log in."})


class OrganizationView(APIView):
    permission_classes = [IsAuthenticated, VerifiedUser]

    def get(self, request):
        membership = request_membership(request)
        if not membership:
            raise NotFound("No organization workspace exists for this account.")
        return Response(OrganizationSerializer(membership.organization).data)

    @transaction.atomic
    def post(self, request):
        if not settings.ORGANIZATION_CREATION_ENABLED:
            raise PermissionDenied(
                "Workspace creation is disabled in this environment."
            )
        if request_membership(request):
            raise serializers.ValidationError(
                {"organization": "This account already belongs to a workspace."}
            )
        serializer = OrganizationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        organization = serializer.save()
        Membership.objects.create(
            organization=organization,
            user=request.user,
            role=Membership.Role.OWNER,
        )
        record_audit(
            organization=organization,
            actor=request.user,
            event_type="organization.created",
            target=organization,
            description="Organization workspace created.",
        )
        return Response(
            OrganizationSerializer(organization).data,
            status=status.HTTP_201_CREATED,
        )

    def patch(self, request):
        membership = request_membership(request)
        if not membership:
            raise NotFound("No organization workspace exists for this account.")
        if membership.role != Membership.Role.OWNER:
            raise PermissionDenied("Only the organization owner can update the workspace.")
        serializer = OrganizationSerializer(
            membership.organization, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        organization = serializer.save()
        record_audit(
            organization=organization,
            actor=request.user,
            event_type="organization.updated",
            target=organization,
            description="Organization workspace updated.",
        )
        return Response(OrganizationSerializer(organization).data)


class DashboardView(APIView):
    permission_classes = [IsAuthenticated, VerifiedUser, HasWorkspace]

    def get(self, request):
        membership = request_membership(request)
        if not membership:
            raise NotFound("Workspace not found.")
        return Response(
            dashboard_payload(organization=membership.organization)
        )


class AcquisitionViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, VerifiedUser, OpportunityAccess]
    http_method_names = [
        "get",
        "post",
        "patch",
        "head",
        "options",
    ]

    def get_serializer_class(self):
        if self.action == "create":
            return AcquisitionCreateSerializer
        if self.action in {"update", "partial_update"}:
            return AcquisitionUpdateSerializer
        return AcquisitionSerializer

    def get_queryset(self):
        membership = request_membership(self.request)
        if not membership:
            return Acquisition.objects.none()
        queryset = (
            Acquisition.objects.filter(
                organization=membership.organization,
            )
            .select_related(
                "organization",
                "organization__preclosing_finance_approved_by",
                "opportunity",
                "opportunity__owner",
                "opportunity__owner__user",
                "stage_record",
                "created_by",
                "updated_by",
            )
            .prefetch_related(
                "contacts__updated_by",
                "checklist_items__completed_by",
                "gate_approvals__requested_by",
                "gate_approvals__decided_by",
                "gate_approvals__staled_by",
            )
        )
        opportunity_id = self.request.query_params.get("opportunity")
        if opportunity_id:
            queryset = queryset.filter(opportunity_id=opportunity_id)
        return queryset

    def _response(self, request, acquisition):
        refreshed = self.get_queryset().get(pk=acquisition.pk)
        return Response(
            AcquisitionSerializer(
                refreshed,
                context={"request": request},
            ).data
        )

    def _locked(self, pk):
        return get_object_or_404(
            self.get_queryset().select_for_update(of=("self",)),
            pk=pk,
        )

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = AcquisitionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = request.user.membership
        opportunity = get_object_or_404(
            Opportunity.objects.select_for_update(of=("self",)).filter(
                organization=membership.organization,
            ),
            pk=serializer.validated_data["opportunity"],
        )
        acquisition, created = create_acquisition(
            opportunity=opportunity,
            actor=request.user,
        )
        response = self._response(request, acquisition)
        response.status_code = (
            status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )
        return response

    @transaction.atomic
    def partial_update(self, request, *args, **kwargs):
        acquisition = self._locked(kwargs["pk"])
        ensure_acquisition_mutator(
            acquisition=acquisition,
            actor=request.user,
        )
        serializer = AcquisitionUpdateSerializer(
            acquisition,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        before_status = acquisition.status
        for field, value in serializer.validated_data.items():
            setattr(acquisition, field, value)
        validate_status_transition(
            acquisition,
            serializer.validated_data.get("status", before_status),
            current_status=before_status,
        )
        acquisition.updated_by = request.user
        acquisition.save()
        stale_changed_acquisition_gates(
            acquisition,
            actor=request.user,
        )
        changed_fields = sorted(serializer.validated_data)
        record_audit(
            organization=acquisition.organization,
            actor=request.user,
            event_type="acquisition.updated",
            target=acquisition,
            description="Acquisition details updated.",
            metadata={
                "changed_fields": changed_fields,
                "status_before": before_status,
                "status_after": acquisition.status,
            },
        )
        return self._response(request, acquisition)

    @action(
        detail=True,
        methods=["patch"],
        url_path=r"contacts/(?P<role>[a-z_]+)",
    )
    @transaction.atomic
    def contact(self, request, pk=None, role=None):
        acquisition = self._locked(pk)
        ensure_acquisition_mutator(
            acquisition=acquisition,
            actor=request.user,
        )
        if role not in AcquisitionContact.Role.values:
            raise serializers.ValidationError(
                {"role": "Select a valid transaction contact role."}
            )
        payload = AcquisitionContactUpdateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        contact, created = AcquisitionContact.objects.get_or_create(
            acquisition=acquisition,
            role=role,
            defaults={
                "organization": acquisition.organization,
                "opportunity": acquisition.opportunity,
                "created_by": request.user,
                "updated_by": request.user,
            },
        )
        for field, value in payload.validated_data.items():
            setattr(contact, field, value)
        contact.updated_by = request.user
        contact.save()
        stale_changed_acquisition_gates(
            acquisition,
            actor=request.user,
        )
        record_audit(
            organization=acquisition.organization,
            actor=request.user,
            event_type=(
                "acquisition.contact_created"
                if created
                else "acquisition.contact_updated"
            ),
            target=contact,
            description=f"{contact.get_role_display()} contact updated.",
            metadata={"acquisition_id": str(acquisition.pk), "role": role},
        )
        response = self._response(request, acquisition)
        response.status_code = (
            status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )
        return response

    @action(
        detail=True,
        methods=["patch"],
        url_path=r"checklist/(?P<item_type>[a-z_]+)",
    )
    @transaction.atomic
    def checklist(self, request, pk=None, item_type=None):
        acquisition = self._locked(pk)
        ensure_acquisition_mutator(
            acquisition=acquisition,
            actor=request.user,
        )
        payload = AcquisitionChecklistUpdateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        item = get_object_or_404(
            AcquisitionChecklistItem.objects.select_for_update().filter(
                organization=acquisition.organization,
                acquisition=acquisition,
            ),
            item_type=item_type,
        )
        item.status = payload.validated_data["status"]
        if "notes" in payload.validated_data:
            item.notes = payload.validated_data["notes"]
        if item.status in {
            AcquisitionChecklistItem.Status.COMPLETE,
            AcquisitionChecklistItem.Status.WAIVED,
        }:
            item.completed_by = request.user
            item.completed_at = timezone.now()
        else:
            item.completed_by = None
            item.completed_at = None
        item.save()
        stale_changed_acquisition_gates(
            acquisition,
            actor=request.user,
        )
        record_audit(
            organization=acquisition.organization,
            actor=request.user,
            event_type="acquisition.checklist_updated",
            target=item,
            description=f"{item.get_item_type_display()} checklist updated.",
            metadata={
                "acquisition_id": str(acquisition.pk),
                "item_type": item.item_type,
                "status": item.status,
            },
        )
        return self._response(request, acquisition)

    @action(
        detail=True,
        methods=["post"],
        url_path=r"gates/(?P<gate>[a-z_]+)/submit",
    )
    @transaction.atomic
    def submit_gate(self, request, pk=None, gate=None):
        payload = AcquisitionGateSubmitSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        acquisition = self._locked(pk)
        submit_acquisition_gate(
            acquisition=acquisition,
            gate=gate,
            actor=request.user,
            comment=payload.validated_data["comment"],
        )
        return self._response(request, acquisition)

    def _decide_gate(self, request, *, pk, gate, approved):
        payload = AcquisitionGateDecisionSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        acquisition = self._locked(pk)
        decide_acquisition_gate(
            acquisition=acquisition,
            gate=gate,
            actor=request.user,
            approved=approved,
            comment=payload.validated_data["comment"],
            confirm_self_approval=payload.validated_data[
                "confirm_self_approval"
            ],
        )
        return self._response(request, acquisition)

    @action(
        detail=True,
        methods=["post"],
        url_path=r"gates/(?P<gate>[a-z_]+)/approve",
        permission_classes=[
            IsAuthenticated,
            VerifiedUser,
            OwnerOnly,
        ],
    )
    @transaction.atomic
    def approve_gate(self, request, pk=None, gate=None):
        return self._decide_gate(
            request,
            pk=pk,
            gate=gate,
            approved=True,
        )

    @action(
        detail=True,
        methods=["post"],
        url_path=r"gates/(?P<gate>[a-z_]+)/reject",
        permission_classes=[
            IsAuthenticated,
            VerifiedUser,
            OwnerOnly,
        ],
    )
    @transaction.atomic
    def reject_gate(self, request, pk=None, gate=None):
        return self._decide_gate(
            request,
            pk=pk,
            gate=gate,
            approved=False,
        )

    @action(
        detail=True,
        methods=["post"],
        url_path="preclosing-finance-policy",
        permission_classes=[
            IsAuthenticated,
            VerifiedUser,
            OwnerOnly,
        ],
    )
    @transaction.atomic
    def preclosing_finance_policy(self, request, pk=None):
        payload = PreclosingFinancePolicySerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        acquisition = self._locked(pk)
        set_preclosing_finance_policy(
            acquisition=acquisition,
            actor=request.user,
            enabled=payload.validated_data["enabled"],
        )
        return self._response(request, acquisition)


class MembershipViewSet(viewsets.ModelViewSet):
    serializer_class = MembershipSerializer
    http_method_names = ["get", "patch", "post", "head", "options"]

    def get_permissions(self):
        if self.request.method in {"PATCH", "POST"}:
            return [IsAuthenticated(), VerifiedUser(), OwnerOnly()]
        return [IsAuthenticated(), VerifiedUser(), HasWorkspace()]

    def get_queryset(self):
        membership = request_membership(self.request)
        if not membership:
            return Membership.objects.none()
        return Membership.objects.filter(
            organization=membership.organization
        ).select_related("user")

    def create(self, request, *args, **kwargs):
        raise MethodNotAllowed("POST")

    def perform_update(self, serializer):
        target = serializer.instance
        if target.role == Membership.Role.OWNER:
            raise serializers.ValidationError(
                {"role": "The workspace owner role cannot be changed in Phase 1."}
            )
        updated = serializer.save()
        record_audit(
            organization=updated.organization,
            actor=self.request.user,
            event_type="membership.role_changed",
            target=updated,
            description=f"Member role changed to {updated.get_role_display()}.",
        )

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def deactivate(self, request, pk=None):
        instance = get_object_or_404(
            self.get_queryset().select_for_update(of=("self",)),
            pk=pk,
        )
        if instance.user_id == request.user.pk:
            raise serializers.ValidationError(
                {"membership": "You cannot deactivate your own access."}
            )
        if instance.role == Membership.Role.OWNER:
            raise serializers.ValidationError(
                {"membership": "The workspace owner cannot be deactivated."}
            )
        if instance.user.is_active:
            instance.user.is_active = False
            instance.user.save(update_fields=["is_active"])
            record_audit(
                organization=instance.organization,
                actor=request.user,
                event_type="membership.deactivated",
                target=instance,
                description=f"Access deactivated for {instance.user.email}.",
            )
        return Response(self.get_serializer(instance).data)


class InvitationViewSet(viewsets.ModelViewSet):
    serializer_class = InvitationSerializer
    permission_classes = [IsAuthenticated, VerifiedUser, OwnerOnly]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        membership = request_membership(self.request)
        if not membership:
            return Invitation.objects.none()
        return Invitation.objects.filter(
            organization=membership.organization
        ).select_related("invited_by")

    def get_serializer_context(self):
        context = super().get_serializer_context()
        membership = request_membership(self.request)
        if membership:
            context["organization"] = membership.organization
        return context

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        membership = request_membership(request)
        email = User.objects.normalize_email(request.data.get("email", "")).lower()
        if membership and email:
            Invitation.objects.filter(
                organization=membership.organization,
                email__iexact=email,
                accepted_at__isnull=True,
                revoked_at__isnull=True,
                expires_at__lte=timezone.now(),
            ).update(revoked_at=timezone.now())
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        membership = self.request.user.membership
        raw_token, token_hash = new_invitation_token()
        invitation = serializer.save(
            organization=membership.organization,
            invited_by=self.request.user,
            token_hash=token_hash,
            expires_at=timezone.now() + timedelta(days=7),
        )
        send_invitation_email(invitation, raw_token)
        record_audit(
            organization=membership.organization,
            actor=self.request.user,
            event_type="invitation.created",
            target=invitation,
            description=f"Invitation sent to {invitation.email}.",
            metadata={"role": invitation.role},
        )

    def perform_destroy(self, instance):
        if instance.accepted_at:
            raise serializers.ValidationError(
                {"invitation": "An accepted invitation cannot be revoked."}
            )
        if not instance.revoked_at:
            instance.revoked_at = timezone.now()
            instance.save(update_fields=["revoked_at"])
            record_audit(
                organization=instance.organization,
                actor=self.request.user,
                event_type="invitation.revoked",
                target=instance,
                description=f"Invitation for {instance.email} revoked.",
            )

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def resend(self, request, pk=None):
        invitation = get_object_or_404(
            self.get_queryset().select_for_update(of=("self",)),
            pk=pk,
        )
        if invitation.accepted_at:
            raise serializers.ValidationError(
                {"invitation": "An accepted invitation cannot be resent."}
            )
        if invitation.revoked_at:
            raise serializers.ValidationError(
                {"invitation": "A revoked invitation cannot be resent."}
            )
        raw_token, token_hash = new_invitation_token()
        invitation.token_hash = token_hash
        invitation.expires_at = timezone.now() + timedelta(days=7)
        invitation.save(update_fields=["token_hash", "expires_at"])
        send_invitation_email(invitation, raw_token)
        record_audit(
            organization=invitation.organization,
            actor=request.user,
            event_type="invitation.resent",
            target=invitation,
            description=f"Invitation resent to {invitation.email}.",
            metadata={"role": invitation.role},
        )
        return Response(self.get_serializer(invitation).data)


class AcceptInvitationView(APIView):
    permission_classes = [IsAuthenticated, VerifiedUser]

    @transaction.atomic
    def post(self, request):
        raw_token = request.data.get("token", "")
        if not raw_token:
            raise serializers.ValidationError({"token": "This field is required."})
        invitation = get_object_or_404(
            Invitation.objects.select_for_update(of=("self",)).select_related(
                "organization"
            ),
            token_hash=invitation_token_hash(raw_token),
        )
        invitation_status = invitation.status
        if invitation_status == "expired":
            raise serializers.ValidationError(
                {
                    "token": (
                        "This invitation has expired. Ask an organization "
                        "owner to resend it."
                    )
                }
            )
        if invitation_status == "accepted":
            raise serializers.ValidationError(
                {"token": "This invitation has already been used."}
            )
        if invitation_status == "revoked":
            raise serializers.ValidationError(
                {"token": "This invitation has been revoked."}
            )
        if request_membership(request):
            raise serializers.ValidationError(
                {"invitation": "This account already belongs to a workspace."}
            )
        if not secrets.compare_digest(
            invitation.email.lower(), request.user.email.lower()
        ):
            raise PermissionDenied(
                "Log in with the email address that received this invitation."
            )
        membership = Membership.objects.create(
            organization=invitation.organization,
            user=request.user,
            role=invitation.role,
        )
        invitation.accepted_at = timezone.now()
        invitation.save(update_fields=["accepted_at"])
        record_audit(
            organization=invitation.organization,
            actor=request.user,
            event_type="invitation.accepted",
            target=invitation,
            description=f"{request.user.email} joined the workspace.",
        )
        return Response(MembershipSerializer(membership).data)


class OpportunityViewSet(viewsets.ModelViewSet):
    serializer_class = OpportunitySerializer
    permission_classes = [IsAuthenticated, VerifiedUser, OpportunityAccess]
    http_method_names = [
        "get",
        "post",
        "put",
        "patch",
        "delete",
        "head",
        "options",
    ]

    def get_queryset(self):
        membership = request_membership(self.request)
        if not membership:
            return Opportunity.objects.none()
        approval_queryset = Approval.objects.select_related(
            "requested_by",
            "decided_by",
            "staled_by",
            "ai_analysis",
            "financial_scenario",
        ).order_by("-attempt", "-requested_at")
        stage_queryset = StageRecord.objects.filter(
            is_legacy=False,
        ).prefetch_related(
            Prefetch(
                "approvals",
                queryset=approval_queryset,
                to_attr="approval_history",
            )
        )
        workspace_assignments = Membership.objects.filter(
            organization=membership.organization,
        ).select_related("user")
        queryset = (
            Opportunity.objects.filter(organization=membership.organization)
            .select_related(
                "parcel",
                "created_by",
                "owner__user",
                "selected_ai_analysis",
                "selected_financial_scenario",
            )
            .prefetch_related(
                Prefetch("stages", queryset=stage_queryset),
                Prefetch(
                    "assigned_members",
                    queryset=workspace_assignments,
                    to_attr="workspace_assigned_members",
                ),
            )
        )
        if self.action in {"update", "partial_update"}:
            queryset = queryset.select_for_update(of=("self",))
        if self.action == "list" and self.request.query_params.get(
            "include_archived"
        ) != "true":
            queryset = queryset.exclude(status=Opportunity.Status.ARCHIVED)
        return queryset

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    def perform_create(self, serializer):
        opportunity = serializer.save()
        record_audit(
            organization=opportunity.organization,
            actor=self.request.user,
            event_type="opportunity.created",
            target=opportunity,
            description="Opportunity and manual parcel created.",
        )

    def perform_update(self, serializer):
        if serializer.instance.status == Opportunity.Status.ARCHIVED:
            raise serializers.ValidationError(
                {"opportunity": "Archived opportunities are read-only."}
            )
        current_stage = StageRecord.objects.select_for_update().get(
            opportunity=serializer.instance,
            sequence=serializer.instance.current_stage,
        )
        before_snapshot = approval_material_snapshot(
            serializer.instance,
            current_stage,
        )
        opportunity = serializer.save()
        after_snapshot = approval_material_snapshot(
            opportunity,
            current_stage,
        )
        changed_fields = material_changed_fields(
            before_snapshot,
            after_snapshot,
        )
        if changed_fields:
            stale_material_approvals(
                opportunity,
                actor=self.request.user,
                changed_fields=changed_fields,
            )
        record_audit(
            organization=opportunity.organization,
            actor=self.request.user,
            event_type="opportunity.updated",
            target=opportunity,
            description="Opportunity or parcel details updated.",
        )

    def perform_destroy(self, instance):
        if instance.status != Opportunity.Status.ARCHIVED:
            instance.status = Opportunity.Status.ARCHIVED
            instance.save(update_fields=["status", "updated_at"])
            record_audit(
                organization=instance.organization,
                actor=self.request.user,
                event_type="opportunity.archived",
                target=instance,
                description="Opportunity archived.",
            )

    @action(detail=True, methods=["get"])
    def stages(self, request, pk=None):
        opportunity = self.get_object()
        return Response(
            OpportunitySerializer(opportunity, context={"request": request}).data[
                "stages"
            ]
        )

    @action(detail=False, methods=["get"], url_path="search")
    def search(self, request):
        membership = request_membership(request)
        if not membership:
            raise NotFound("Workspace not found.")
        queryset = opportunity_search_queryset(
            organization=membership.organization,
            actor=request.user,
            params=request.query_params,
        )
        paginator = Paginator(queryset, 12)
        raw_page = request.query_params.get("page", "1")
        try:
            page = paginator.page(raw_page)
        except (EmptyPage, PageNotAnInteger):
            raise serializers.ValidationError(
                {"page": "Choose an available positive page number."}
            ) from None
        return Response(
            {
                "count": paginator.count,
                "page": page.number,
                "page_size": paginator.per_page,
                "total_pages": paginator.num_pages,
                "next": (
                    page.next_page_number() if page.has_next() else None
                ),
                "previous": (
                    page.previous_page_number()
                    if page.has_previous()
                    else None
                ),
                "results": OpportunitySearchSerializer(
                    page.object_list,
                    many=True,
                    context={"request": request},
                ).data,
            }
        )

    def _locked_opportunity_and_stage(self, request, pk, sequence):
        membership = request.user.membership
        opportunity = get_object_or_404(
            Opportunity.objects.select_for_update(of=("self",))
            .filter(organization=membership.organization)
            .select_related("parcel", "selected_ai_analysis"),
            pk=pk,
        )
        stage_record = get_object_or_404(
            StageRecord.objects.select_for_update().filter(is_legacy=False),
            opportunity=opportunity,
            sequence=int(sequence),
        )
        return opportunity, stage_record

    def _refreshed_response(self, request, opportunity):
        refreshed = self.get_queryset().get(pk=opportunity.pk)
        return Response(
            OpportunitySerializer(
                refreshed,
                context={"request": request},
            ).data
        )

    @action(
        detail=True,
        methods=["post"],
        url_path=r"stages/(?P<sequence>[1-9])/approval/submit",
        permission_classes=[
            IsAuthenticated,
            VerifiedUser,
            OpportunityAccess,
        ],
    )
    @transaction.atomic
    def submit_approval(self, request, pk=None, sequence=None):
        opportunity, stage_record = self._locked_opportunity_and_stage(
            request,
            pk,
            sequence,
        )
        if stage_record.key == "finance_project":
            raise ApprovalConflict(
                "financial_scenario_required",
                "Submit the selected financial scenario from the financial "
                "scenario workspace.",
            )
        ai_analysis = None
        if stage_record.key == "analyze_with_ai":
            ai_analysis = opportunity.selected_ai_analysis
            if ai_analysis:
                ai_analysis = AIAnalysis.objects.select_for_update().get(
                    pk=ai_analysis.pk
                )
                opportunity.selected_ai_analysis = ai_analysis
        submit_stage_approval(
            opportunity,
            stage_record,
            actor=request.user,
            ai_analysis=ai_analysis,
        )
        return self._refreshed_response(request, opportunity)

    @action(
        detail=True,
        methods=["post"],
        url_path=r"stages/(?P<sequence>[1-9])/approval/approve",
        permission_classes=[
            IsAuthenticated,
            VerifiedUser,
            OwnerOnly,
        ],
    )
    @transaction.atomic
    def approve_approval(self, request, pk=None, sequence=None):
        serializer = ApprovalApproveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        opportunity, stage_record = self._locked_opportunity_and_stage(
            request,
            pk,
            sequence,
        )
        if stage_record.key == "finance_project":
            raise ApprovalConflict(
                "financial_scenario_decision_required",
                "Approve the selected financial scenario from the financial "
                "scenario workspace.",
            )
        latest = latest_stage_approval(stage_record, for_update=True)
        if (
            stage_record.key == "analyze_with_ai"
            and (
                not latest
                or latest.status != Approval.Status.REQUESTED
            )
        ):
            analysis = opportunity.selected_ai_analysis
            direct_approve_stage(
                opportunity,
                stage_record,
                actor=request.user,
                comment=serializer.validated_data["comment"],
                confirm_self_approval=serializer.validated_data[
                    "confirm_self_approval"
                ],
                ai_analysis=analysis,
            )
        else:
            approval = latest_requested_approval(opportunity, stage_record)
            if not ensure_approval_material_current(
                approval,
                actor=request.user,
            ):
                return Response(
                    {
                        "code": "approval_stale",
                        "detail": (
                            "Material data changed. Submit a new approval request."
                        ),
                        "status": status.HTTP_409_CONFLICT,
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            approve_stage(
                approval,
                actor=request.user,
                comment=serializer.validated_data["comment"],
                confirm_self_approval=serializer.validated_data[
                    "confirm_self_approval"
                ],
            )
        return self._refreshed_response(request, opportunity)

    @action(
        detail=True,
        methods=["post"],
        url_path=r"stages/(?P<sequence>[1-9])/approval/reject",
        permission_classes=[
            IsAuthenticated,
            VerifiedUser,
            OwnerOnly,
        ],
    )
    @transaction.atomic
    def reject_approval(self, request, pk=None, sequence=None):
        serializer = ApprovalRejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        opportunity, stage_record = self._locked_opportunity_and_stage(
            request,
            pk,
            sequence,
        )
        if stage_record.key == "finance_project":
            raise ApprovalConflict(
                "financial_scenario_decision_required",
                "Reject the selected financial scenario from the financial "
                "scenario workspace.",
            )
        approval = latest_requested_approval(opportunity, stage_record)
        if not ensure_approval_material_current(
            approval,
            actor=request.user,
        ):
            return Response(
                {
                    "code": "approval_stale",
                    "detail": (
                        "Material data changed. Submit a new approval request."
                    ),
                    "status": status.HTTP_409_CONFLICT,
                },
                status=status.HTTP_409_CONFLICT,
            )
        reject_stage(
            approval,
            actor=request.user,
            comment=serializer.validated_data["comment"],
        )
        return self._refreshed_response(request, opportunity)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def advance(self, request, pk=None):
        membership = request.user.membership
        opportunity = get_object_or_404(
            Opportunity.objects.select_for_update().filter(
                organization=membership.organization
            ),
            pk=pk,
        )
        if opportunity.status != Opportunity.Status.ACTIVE:
            raise serializers.ValidationError(
                {"opportunity": "Only active opportunities can advance."}
            )
        try:
            from_sequence = int(request.data.get("from_stage"))
        except (TypeError, ValueError):
            raise serializers.ValidationError(
                {"from_stage": "Enter the current stage number."}
            )
        if from_sequence != opportunity.current_stage:
            raise serializers.ValidationError(
                {
                    "from_stage": (
                    f"Stage {opportunity.current_stage} is the only stage "
                    "that can advance."
                    )
                }
            )
        current = StageRecord.objects.select_for_update().get(
            opportunity=opportunity,
            sequence=from_sequence,
            is_legacy=False,
        )
        if current.status != StageRecord.Status.CURRENT:
            raise serializers.ValidationError(
                {"from_stage": "The selected stage is not currently active."}
            )
        if current.key in UNAVAILABLE_STAGE_KEYS:
            return Response(
                {
                    "code": "stage_unavailable",
                    "detail": (
                        f"{current.name} is planned but its customer workspace "
                        "is not implemented. Advancement is disabled so an "
                        "empty placeholder cannot be treated as completed."
                    ),
                    "status": status.HTTP_409_CONFLICT,
                },
                status=status.HTTP_409_CONFLICT,
            )
        transition_metadata = {}
        if current.key == "acquire_land":
            transition_metadata = acquisition_advancement_metadata(
                opportunity,
                actor=request.user,
            )
        approval, approval_conflict = approval_for_advance(
            opportunity,
            current,
            actor=request.user,
        )
        if approval_conflict:
            return Response(
                {
                    **approval_conflict,
                    "status": status.HTTP_409_CONFLICT,
                },
                status=status.HTTP_409_CONFLICT,
            )
        now = timezone.now()
        current.status = StageRecord.Status.COMPLETED
        current.completed_at = now
        current.save(update_fields=["status", "completed_at", "updated_at"])

        next_stage = None
        if from_sequence < 9:
            next_stage = StageRecord.objects.select_for_update().get(
                opportunity=opportunity,
                sequence=from_sequence + 1,
                is_legacy=False,
            )
            if next_stage.status != StageRecord.Status.LOCKED:
                raise serializers.ValidationError(
                    {"stage": "The next stage is not in the expected locked state."}
                )
            next_stage.status = StageRecord.Status.CURRENT
            next_stage.reached_at = now
            next_stage.save(update_fields=["status", "reached_at", "updated_at"])
            opportunity.current_stage = from_sequence + 1
            opportunity.save(update_fields=["current_stage", "updated_at"])
        else:
            opportunity.status = Opportunity.Status.COMPLETED
            opportunity.save(update_fields=["status", "updated_at"])

        StageTransition.objects.create(
            organization=opportunity.organization,
            opportunity=opportunity,
            from_stage=current,
            to_stage=next_stage,
            performed_by=request.user,
            approval=approval,
            metadata=transition_metadata,
        )
        record_audit(
            organization=opportunity.organization,
            actor=request.user,
            event_type="opportunity.stage_advanced",
            target=opportunity,
            description=(
                f"Opportunity advanced from {current.name}"
                + (f" to {next_stage.name}." if next_stage else " and completed.")
            ),
            metadata={
                "from_stage": from_sequence,
                "to_stage": next_stage.sequence if next_stage else None,
                "approval_id": str(approval.pk) if approval else None,
                "stage_key": current.key,
                **transition_metadata,
            },
        )
        return self._refreshed_response(request, opportunity)


class FinancialScenarioViewSet(viewsets.ModelViewSet):
    serializer_class = FinancialScenarioSerializer
    permission_classes = [IsAuthenticated, VerifiedUser, OpportunityAccess]
    http_method_names = [
        "get",
        "post",
        "patch",
        "head",
        "options",
    ]

    def get_queryset(self):
        membership = request_membership(self.request)
        if not membership:
            return FinancialScenario.objects.none()
        queryset = (
            FinancialScenario.objects.filter(
                organization=membership.organization,
            )
            .select_related(
                "opportunity",
                "opportunity__selected_financial_scenario",
                "created_by",
                "updated_by",
                "submitted_by",
                "decided_by",
                "revised_from",
            )
        )
        opportunity_id = self.request.query_params.get("opportunity")
        if opportunity_id:
            queryset = queryset.filter(opportunity_id=opportunity_id)
        if self.action in {
            "update",
            "partial_update",
            "duplicate",
            "revise",
            "select",
            "submit",
            "approve",
            "reject",
        }:
            queryset = queryset.select_for_update(of=("self",))
        return queryset

    def _response(self, request, scenario, *, status_code=status.HTTP_200_OK):
        refreshed = self.get_queryset().get(pk=scenario.pk)
        return Response(
            FinancialScenarioSerializer(
                refreshed,
                context={"request": request},
            ).data,
            status=status_code,
        )

    def _lock_opportunity_and_stage(self, request, scenario):
        membership = request.user.membership
        opportunity = get_object_or_404(
            Opportunity.objects.select_for_update().filter(
                organization=membership.organization,
            ),
            pk=scenario.opportunity_id,
        )
        stage_record = finance_stage_for(opportunity, for_update=True)
        scenario.opportunity = opportunity
        return opportunity, stage_record

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        opportunity = get_object_or_404(
            Opportunity.objects.select_for_update().filter(
                organization=request.user.membership.organization,
            ),
            pk=serializer.validated_data["opportunity"].pk,
        )
        ensure_finance_stage_current(opportunity)
        serializer.validated_data["opportunity"] = opportunity
        scenario = serializer.save()
        record_audit(
            organization=scenario.organization,
            actor=request.user,
            event_type="financial_scenario.created",
            target=scenario,
            description=f"{scenario.name} financial scenario created.",
            metadata={
                "opportunity_id": str(opportunity.pk),
                "strategy": scenario.strategy,
                "formula_version": scenario.formula_version,
                "calculation_hash": scenario.calculation_hash,
            },
        )
        return self._response(
            request,
            scenario,
            status_code=status.HTTP_201_CREATED,
        )

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        scenario = self.get_object()
        opportunity, _ = self._lock_opportunity_and_stage(
            request,
            scenario,
        )
        ensure_finance_stage_current(opportunity)
        before_hash = scenario.calculation_hash
        serializer = self.get_serializer(
            scenario,
            data=request.data,
            partial=partial,
        )
        serializer.is_valid(raise_exception=True)
        scenario = serializer.save()
        record_audit(
            organization=scenario.organization,
            actor=request.user,
            event_type="financial_scenario.updated",
            target=scenario,
            description=f"{scenario.name} assumptions recalculated.",
            metadata={
                "opportunity_id": str(opportunity.pk),
                "calculation_hash_before": before_hash,
                "calculation_hash_after": scenario.calculation_hash,
                "formula_version": scenario.formula_version,
            },
        )
        return self._response(request, scenario)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def duplicate(self, request, pk=None):
        name_serializer = FinancialScenarioNameSerializer(data=request.data)
        name_serializer.is_valid(raise_exception=True)
        scenario = self.get_object()
        opportunity, _ = self._lock_opportunity_and_stage(
            request,
            scenario,
        )
        ensure_finance_stage_current(opportunity)
        duplicated = duplicate_financial_scenario(
            scenario,
            actor=request.user,
            name=name_serializer.validated_data.get("name"),
        )
        return self._response(
            request,
            duplicated,
            status_code=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def revise(self, request, pk=None):
        name_serializer = FinancialScenarioNameSerializer(data=request.data)
        name_serializer.is_valid(raise_exception=True)
        scenario = self.get_object()
        _, stage_record = self._lock_opportunity_and_stage(
            request,
            scenario,
        )
        revision = revise_financial_scenario(
            scenario,
            actor=request.user,
            finance_stage=stage_record,
            name=name_serializer.validated_data.get("name"),
        )
        return self._response(
            request,
            revision,
            status_code=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def select(self, request, pk=None):
        scenario = self.get_object()
        opportunity, stage_record = self._lock_opportunity_and_stage(
            request,
            scenario,
        )
        select_financial_scenario(
            scenario,
            opportunity=opportunity,
            stage_record=stage_record,
            actor=request.user,
        )
        return self._response(request, scenario)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def submit(self, request, pk=None):
        scenario = self.get_object()
        opportunity, stage_record = self._lock_opportunity_and_stage(
            request,
            scenario,
        )
        submit_financial_scenario(
            scenario,
            opportunity=opportunity,
            stage_record=stage_record,
            actor=request.user,
        )
        return self._response(request, scenario)

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[IsAuthenticated, VerifiedUser, OwnerOnly],
    )
    @transaction.atomic
    def approve(self, request, pk=None):
        decision = ApprovalApproveSerializer(data=request.data)
        decision.is_valid(raise_exception=True)
        scenario = self.get_object()
        opportunity, stage_record = self._lock_opportunity_and_stage(
            request,
            scenario,
        )
        approve_financial_scenario(
            scenario,
            opportunity=opportunity,
            stage_record=stage_record,
            actor=request.user,
            comment=decision.validated_data["comment"],
            confirm_self_approval=decision.validated_data[
                "confirm_self_approval"
            ],
        )
        return self._response(request, scenario)

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[IsAuthenticated, VerifiedUser, OwnerOnly],
    )
    @transaction.atomic
    def reject(self, request, pk=None):
        decision = ApprovalRejectSerializer(data=request.data)
        decision.is_valid(raise_exception=True)
        scenario = self.get_object()
        opportunity, stage_record = self._lock_opportunity_and_stage(
            request,
            scenario,
        )
        reject_financial_scenario(
            scenario,
            opportunity=opportunity,
            stage_record=stage_record,
            actor=request.user,
            comment=decision.validated_data["comment"],
        )
        return self._response(request, scenario)


class AIAnalysisViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AIAnalysisSerializer
    permission_classes = [IsAuthenticated, VerifiedUser, HasWorkspace]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        membership = request_membership(self.request)
        if not membership:
            return AIAnalysis.objects.none()
        queryset = AIAnalysis.objects.filter(
            organization=membership.organization,
        ).select_related(
            "opportunity",
            "opportunity__selected_ai_analysis",
            "source_analysis",
            "job",
            "created_by",
            "reviewed_by",
        )
        opportunity_id = self.request.query_params.get("opportunity")
        if opportunity_id:
            opportunity_id = serializers.UUIDField().run_validation(
                opportunity_id
            )
            queryset = queryset.filter(opportunity_id=opportunity_id)
        return queryset

    def _response(
        self,
        request,
        analysis,
        *,
        status_code=status.HTTP_200_OK,
        idempotent_replay=None,
    ):
        analysis = self.get_queryset().get(pk=analysis.pk)
        response_data = AIAnalysisSerializer(
            analysis,
            context={"request": request},
        ).data
        if idempotent_replay is not None:
            response_data["idempotent_replay"] = idempotent_replay
        return Response(response_data, status=status_code)

    @staticmethod
    def _conflict_response(conflict, *, status_code):
        return Response(
            {
                "code": conflict.code,
                "detail": conflict.message,
                "status": status_code,
            },
            status=status_code,
        )

    def create(self, request, *args, **kwargs):
        membership = request_membership(request)
        if membership.role == Membership.Role.VIEWER:
            raise PermissionDenied("Viewer accounts have read-only access.")
        request_serializer = AIAnalysisCreateSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        opportunity = get_object_or_404(
            Opportunity.objects.filter(
                organization=membership.organization,
            ),
            pk=request_serializer.validated_data["opportunity"],
        )
        try:
            analysis, created = create_ai_analysis(
                opportunity=opportunity,
                actor=request.user,
                idempotency_key=request_serializer.validated_data[
                    "idempotency_key"
                ],
            )
        except AIAnalysisLimitExceeded as conflict:
            return self._conflict_response(
                conflict,
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        except AIAnalysisConflict as conflict:
            return self._conflict_response(
                conflict,
                status_code=status.HTTP_409_CONFLICT,
            )
        return self._response(
            request,
            analysis,
            status_code=(
                status.HTTP_201_CREATED if created else status.HTTP_200_OK
            ),
            idempotent_replay=not created,
        )

    @action(detail=True, methods=["post"])
    def retry(self, request, pk=None):
        membership = request_membership(request)
        if membership.role == Membership.Role.VIEWER:
            raise PermissionDenied("Viewer accounts have read-only access.")
        request_serializer = AIAnalysisRetrySerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        analysis = self.get_object()
        try:
            retried, created = retry_ai_analysis(
                analysis=analysis,
                actor=request.user,
                idempotency_key=request_serializer.validated_data[
                    "idempotency_key"
                ],
            )
        except AIAnalysisLimitExceeded as conflict:
            return self._conflict_response(
                conflict,
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        except AIAnalysisConflict as conflict:
            return self._conflict_response(
                conflict,
                status_code=status.HTTP_409_CONFLICT,
            )
        return self._response(
            request,
            retried,
            status_code=(
                status.HTTP_201_CREATED if created else status.HTTP_200_OK
            ),
            idempotent_replay=not created,
        )

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        membership = request_membership(request)
        if membership.role == Membership.Role.VIEWER:
            raise PermissionDenied("Viewer accounts have read-only access.")
        analysis = self.get_object()
        try:
            analysis = cancel_ai_analysis(
                analysis=analysis,
                actor=request.user,
            )
        except AIAnalysisConflict as conflict:
            return self._conflict_response(
                conflict,
                status_code=status.HTTP_409_CONFLICT,
            )
        return self._response(request, analysis)

    @action(detail=False, methods=["get"])
    def usage(self, request):
        membership = request_membership(request)
        return Response(
            ai_usage_summary(organization=membership.organization)
        )


class DocumentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated, VerifiedUser, HasWorkspace]
    http_method_names = ["get", "post", "head", "options"]
    upload_actions = {"create", "replace"}

    def initialize_request(self, request, *args, **kwargs):
        self._incoming_action = self.action_map.get(request.method.lower())
        return super().initialize_request(request, *args, **kwargs)

    def get_parsers(self):
        if getattr(self, "_incoming_action", None) in self.upload_actions:
            return [MultiPartParser(), FormParser()]
        return super().get_parsers()

    def _audit_access_blocked(
        self,
        request,
        *,
        action,
        object_id="unresolved",
        reason="access_denied",
    ):
        membership = request_membership(request)
        if not membership:
            return
        AuditEvent.objects.create(
            organization=membership.organization,
            actor=request.user,
            event_type="document.access_blocked",
            object_type="core.document",
            object_id=str(object_id or "unresolved")[:100],
            description=f"Blocked document {action} request.",
            metadata={
                "action": action,
                "reason": str(reason)[:100],
            },
        )

    def _audit_upload_rejected(
        self,
        request,
        *,
        action,
        uploaded_file=None,
        reason="invalid_document",
        object_id="unresolved",
    ):
        membership = request_membership(request)
        if not membership:
            return
        raw_filename = getattr(uploaded_file, "name", "") or ""
        leaf_filename = (
            str(raw_filename).replace("\\", "/").rsplit("/", 1)[-1][:255]
        )
        safe_filename = "".join(
            character
            for character in leaf_filename
            if ord(character) >= 32 and ord(character) != 127
        )
        size = getattr(uploaded_file, "size", None)
        AuditEvent.objects.create(
            organization=membership.organization,
            actor=request.user,
            event_type="document.upload_rejected",
            object_type="core.document",
            object_id=str(object_id or "unresolved")[:100],
            description="A document upload was rejected.",
            metadata={
                "action": action,
                "reason": str(reason)[:100],
                "filename": safe_filename,
                "size_bytes": size if isinstance(size, int) else None,
            },
        )

    @staticmethod
    def _first_serializer_error(errors):
        if isinstance(errors, dict):
            for value in errors.values():
                return DocumentViewSet._first_serializer_error(value)
        if isinstance(errors, (list, tuple)):
            for value in errors:
                return DocumentViewSet._first_serializer_error(value)
        code = getattr(errors, "code", None) or "invalid_document"
        return str(code), str(errors)

    @staticmethod
    def _django_validation_error(error):
        if getattr(error, "code", None) and getattr(
            error,
            "safe_message",
            None,
        ):
            return error.code, error.safe_message
        error_items = []
        if hasattr(error, "error_dict"):
            for values in error.error_dict.values():
                error_items.extend(values)
        elif hasattr(error, "error_list"):
            error_items.extend(error.error_list)
        if error_items:
            first = error_items[0]
            return (
                getattr(first, "code", None) or "invalid_document",
                str(first.message),
            )
        messages = getattr(error, "messages", None) or []
        return (
            getattr(error, "code", None) or "invalid_document",
            str(messages[0] if messages else "The document is invalid."),
        )

    @staticmethod
    def _validation_status(code):
        if code == "file_too_large":
            return status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
        return status.HTTP_400_BAD_REQUEST

    @staticmethod
    def _safe_error_response(code, detail, status_code):
        return Response(
            {
                "code": str(code)[:100],
                "detail": str(detail)[:500],
                "status": status_code,
            },
            status=status_code,
        )

    def _validate_request_serializer(
        self,
        request,
        serializer_class,
        *,
        action,
        object_id="unresolved",
    ):
        serializer = serializer_class(data=request.data)
        if serializer.is_valid():
            return serializer
        code, detail = self._first_serializer_error(serializer.errors)
        self._audit_upload_rejected(
            request,
            action=action,
            uploaded_file=request.FILES.get("file"),
            reason=code,
            object_id=object_id,
        )
        return self._safe_error_response(
            code,
            detail,
            status.HTTP_400_BAD_REQUEST,
        )

    def _related_object(self, request, model, object_id, **filters):
        audit_action = filters.pop("_audit_action", "upload")
        try:
            return model.objects.get(pk=object_id, **filters)
        except (model.DoesNotExist, DjangoValidationError, ValueError):
            self._audit_access_blocked(
                request,
                action=audit_action,
                object_id=object_id,
                reason="not_found",
            )
            raise NotFound("Document resource not found.") from None

    def get_queryset(self):
        membership = request_membership(self.request)
        if not membership:
            return Document.objects.none()
        queryset = Document.objects.filter(
            organization=membership.organization,
        ).select_related(
            "opportunity",
            "stage_record",
            "replaces",
            "scan_job",
            "created_by",
            "archived_by",
        )
        opportunity_id = self.request.query_params.get("opportunity")
        if opportunity_id:
            opportunity = self._related_object(
                self.request,
                Opportunity,
                opportunity_id,
                organization=membership.organization,
                _audit_action="list",
            )
            queryset = queryset.filter(opportunity=opportunity)
        stage_record_id = self.request.query_params.get("stage_record")
        if stage_record_id:
            stage_record = self._related_object(
                self.request,
                StageRecord,
                stage_record_id,
                opportunity__organization=membership.organization,
                _audit_action="list",
            )
            queryset = queryset.filter(stage_record=stage_record)
        scan_status = self.request.query_params.get("scan_status")
        if scan_status:
            valid_statuses = {choice for choice, _label in Document.ScanStatus.choices}
            if scan_status not in valid_statuses:
                self._audit_access_blocked(
                    self.request,
                    action="list",
                    reason="invalid_scan_status",
                )
                raise serializers.ValidationError(
                    {"scan_status": "Select a valid document scan status."}
                )
            queryset = queryset.filter(scan_status=scan_status)
        archived = self.request.query_params.get("archived")
        if archived:
            normalized = archived.lower()
            if normalized not in {"true", "false"}:
                self._audit_access_blocked(
                    self.request,
                    action="list",
                    reason="invalid_archived_filter",
                )
                raise serializers.ValidationError(
                    {"archived": "Use true or false."}
                )
            lookup = (
                {"archived_at__isnull": False}
                if normalized == "true"
                else {"archived_at__isnull": True}
            )
            queryset = queryset.filter(**lookup)
        return queryset

    def get_object(self):
        membership = request_membership(self.request)
        lookup_value = self.kwargs.get(self.lookup_field)
        try:
            document = (
                Document.objects.filter(
                    organization=membership.organization,
                )
                .select_related(
                    "opportunity",
                    "stage_record",
                    "replaces",
                    "scan_job",
                    "created_by",
                    "archived_by",
                )
                .get(pk=lookup_value)
            )
        except (Document.DoesNotExist, DjangoValidationError, ValueError):
            self._audit_access_blocked(
                self.request,
                action=getattr(self, "action", "retrieve"),
                object_id=lookup_value,
                reason="not_found",
            )
            raise NotFound("Document not found.") from None
        self.check_object_permissions(self.request, document)
        return document

    def _ensure_mutation_role(self, request, *, action, object_id="unresolved"):
        membership = request_membership(request)
        if membership.role == Membership.Role.VIEWER:
            self._audit_access_blocked(
                request,
                action=action,
                object_id=object_id,
                reason="read_only_role",
            )
            raise PermissionDenied("Viewer accounts have read-only access.")
        return membership

    def _response(self, request, document, *, status_code=status.HTTP_200_OK):
        document = self.get_queryset().get(pk=document.pk)
        return Response(
            DocumentSerializer(
                document,
                context={"request": request},
            ).data,
            status=status_code,
        )

    def create(self, request, *args, **kwargs):
        if not settings.DOCUMENT_UPLOADS_ENABLED:
            raise PermissionDenied(
                "Document uploads are not available in this environment."
            )
        membership = self._ensure_mutation_role(request, action="upload")
        request_serializer = self._validate_request_serializer(
            request,
            DocumentUploadSerializer,
            action="upload",
        )
        if isinstance(request_serializer, Response):
            return request_serializer
        data = request_serializer.validated_data
        opportunity = self._related_object(
            request,
            Opportunity,
            data["opportunity"],
            organization=membership.organization,
            _audit_action="upload",
        )
        stage_record = None
        if "stage_record" in data and data["stage_record"] is not None:
            stage_record = self._related_object(
                request,
                StageRecord,
                data["stage_record"],
                opportunity=opportunity,
                _audit_action="upload",
            )
        uploaded_file = data["file"]
        try:
            document = create_document(
                organization=membership.organization,
                actor=request.user,
                opportunity=opportunity,
                stage_record=stage_record,
                uploaded_file=uploaded_file,
            )
        except DjangoValidationError as error:
            code, detail = self._django_validation_error(error)
            self._audit_upload_rejected(
                request,
                action="upload",
                uploaded_file=uploaded_file,
                reason=code,
            )
            return self._safe_error_response(
                code,
                detail,
                self._validation_status(code),
            )
        except DjangoPermissionDenied:
            self._audit_access_blocked(
                request,
                action="upload",
                reason="access_denied",
            )
            raise PermissionDenied("Document access was denied.") from None
        except DocumentConflict as conflict:
            self._audit_upload_rejected(
                request,
                action="upload",
                uploaded_file=uploaded_file,
                reason=conflict.code,
            )
            return self._safe_error_response(
                conflict.code,
                conflict.message,
                status.HTTP_409_CONFLICT,
            )
        return self._response(
            request,
            document,
            status_code=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def replace(self, request, pk=None):
        if not settings.DOCUMENT_UPLOADS_ENABLED:
            raise PermissionDenied(
                "Document uploads are not available in this environment."
            )
        document = self.get_object()
        self._ensure_mutation_role(
            request,
            action="replace",
            object_id=document.pk,
        )
        request_serializer = self._validate_request_serializer(
            request,
            DocumentReplaceSerializer,
            action="replace",
            object_id=document.pk,
        )
        if isinstance(request_serializer, Response):
            return request_serializer
        uploaded_file = request_serializer.validated_data["file"]
        try:
            replacement = replace_document(
                document=document,
                actor=request.user,
                uploaded_file=uploaded_file,
            )
        except DjangoValidationError as error:
            code, detail = self._django_validation_error(error)
            self._audit_upload_rejected(
                request,
                action="replace",
                uploaded_file=uploaded_file,
                reason=code,
                object_id=document.pk,
            )
            return self._safe_error_response(
                code,
                detail,
                self._validation_status(code),
            )
        except DjangoPermissionDenied:
            self._audit_access_blocked(
                request,
                action="replace",
                object_id=document.pk,
                reason="access_denied",
            )
            raise PermissionDenied("Document access was denied.") from None
        except DocumentConflict as conflict:
            self._audit_upload_rejected(
                request,
                action="replace",
                uploaded_file=uploaded_file,
                reason=conflict.code,
                object_id=document.pk,
            )
            return self._safe_error_response(
                conflict.code,
                conflict.message,
                status.HTTP_409_CONFLICT,
            )
        return self._response(
            request,
            replacement,
            status_code=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        document = self.get_object()
        self._ensure_mutation_role(
            request,
            action="archive",
            object_id=document.pk,
        )
        try:
            archived = archive_document(document=document, actor=request.user)
        except DjangoPermissionDenied:
            self._audit_access_blocked(
                request,
                action="archive",
                object_id=document.pk,
                reason="access_denied",
            )
            raise PermissionDenied("Document access was denied.") from None
        except DocumentConflict as conflict:
            self._audit_access_blocked(
                request,
                action="archive",
                object_id=document.pk,
                reason=conflict.code,
            )
            return self._safe_error_response(
                conflict.code,
                conflict.message,
                status.HTTP_409_CONFLICT,
            )
        return self._response(request, archived)

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        document = self.get_object()
        try:
            download = open_clean_document(
                document=document,
                actor=request.user,
            )
        except DjangoPermissionDenied:
            self._audit_access_blocked(
                request,
                action="download",
                object_id=document.pk,
                reason="access_denied",
            )
            raise PermissionDenied("Document access was denied.") from None
        except DocumentConflict as conflict:
            self._audit_access_blocked(
                request,
                action="download",
                object_id=document.pk,
                reason=conflict.code,
            )
            return self._safe_error_response(
                conflict.code,
                conflict.message,
                status.HTTP_409_CONFLICT,
            )

        response = FileResponse(
            download.stream,
            as_attachment=True,
            filename=download.filename,
            content_type=download.content_type,
        )
        response["Content-Length"] = str(download.size_bytes)
        response["Cache-Control"] = "private, no-store"
        response["Pragma"] = "no-cache"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class ExportRecordViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ExportRecordSerializer
    permission_classes = [IsAuthenticated, VerifiedUser, HasWorkspace]
    http_method_names = ["get", "post", "head", "options"]

    def _membership(self):
        membership = request_membership(self.request)
        if not membership:
            raise NotFound("Workspace not found.")
        return membership

    def _audit_access_blocked(self, *, action, reason):
        membership = request_membership(self.request)
        if not membership:
            return
        AuditEvent.objects.create(
            organization=membership.organization,
            actor=self.request.user,
            event_type="export.access_blocked",
            object_type="core.exportrecord",
            object_id="unresolved",
            description=f"Blocked export {action} request.",
            metadata={
                "action": str(action)[:100],
                "reason": str(reason)[:100],
            },
        )

    def _base_queryset(self):
        membership = self._membership()
        organization = membership.organization
        queryset = ExportRecord.objects.filter(
            organization=organization,
        ).filter(
            Q(opportunity__isnull=True)
            | Q(opportunity__organization=organization),
            Q(job__isnull=True)
            | Q(job__organization=organization),
            Q(requested_by__membership__isnull=True)
            | Q(
                requested_by__membership__organization=organization,
            ),
            Q(job__isnull=True)
            | Q(job__created_by__membership__isnull=True)
            | Q(
                job__created_by__membership__organization=organization,
            ),
            Q(retry_of__isnull=True)
            | Q(retry_of__organization=organization),
            Q(approved_at__isnull=True, approved_by__isnull=True)
            | Q(
                approved_at__isnull=False,
                approved_by__membership__organization=organization,
                approved_by__membership__role=Membership.Role.OWNER,
            ),
        ).select_related(
            "opportunity",
            "requested_by",
            "approved_by",
            "job__created_by",
            "retry_of",
        )
        if membership.role == Membership.Role.VIEWER:
            queryset = queryset.filter(
                approved_at__isnull=False,
                status=ExportRecord.Status.COMPLETED,
                expires_at__gt=timezone.now(),
            )
        return queryset

    def get_queryset(self):
        queryset = self._base_queryset()
        opportunity_id = self.request.query_params.get("opportunity")
        if opportunity_id:
            membership = self._membership()
            try:
                opportunity = Opportunity.objects.get(
                    pk=opportunity_id,
                    organization=membership.organization,
                )
            except (
                Opportunity.DoesNotExist,
                DjangoValidationError,
                ValueError,
            ):
                self._audit_access_blocked(
                    action="list",
                    reason="opportunity_not_found",
                )
                raise NotFound("Export resource not found.") from None
            queryset = queryset.filter(opportunity=opportunity)

        export_type = self.request.query_params.get("export_type")
        if export_type:
            if export_type not in ExportRecord.Type.values:
                raise serializers.ValidationError(
                    {"export_type": "Select a valid export type."}
                )
            queryset = queryset.filter(export_type=export_type)

        export_status = self.request.query_params.get("status")
        if export_status:
            if export_status not in ExportRecord.Status.values:
                raise serializers.ValidationError(
                    {"status": "Select a valid export status."}
                )
            queryset = queryset.filter(status=export_status)
        return queryset

    def get_object(self):
        lookup_value = self.kwargs.get(self.lookup_field)
        try:
            export = self._base_queryset().get(pk=lookup_value)
        except (
            ExportRecord.DoesNotExist,
            DjangoValidationError,
            ValueError,
        ):
            self._audit_access_blocked(
                action=getattr(self, "action", "retrieve"),
                reason="not_found",
            )
            raise NotFound("Export not found.") from None
        self.check_object_permissions(self.request, export)
        return export

    def _ensure_mutation_role(self, *, action):
        membership = self._membership()
        if membership.role == Membership.Role.VIEWER:
            self._audit_access_blocked(
                action=action,
                reason="read_only_role",
            )
            raise PermissionDenied(
                "Viewer accounts cannot create or change exports."
            )
        return membership

    @staticmethod
    def _conflict_response(conflict):
        status_code = (
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
            if conflict.code in {
                "export_row_limit_exceeded",
                "export_snapshot_too_large",
            }
            else status.HTTP_409_CONFLICT
        )
        return Response(
            {
                "code": conflict.code,
                "detail": conflict.message,
                "status": status_code,
            },
            status=status_code,
        )

    def _response(
        self,
        export,
        *,
        status_code=status.HTTP_200_OK,
        idempotent_replay=None,
    ):
        export = self._base_queryset().get(pk=export.pk)
        data = ExportRecordSerializer(
            export,
            context={"request": self.request},
        ).data
        if idempotent_replay is not None:
            data["idempotent_replay"] = idempotent_replay
        return Response(data, status=status_code)

    def create(self, request, *args, **kwargs):
        membership = self._ensure_mutation_role(action="create")
        request_serializer = ExportCreateSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        data = request_serializer.validated_data
        try:
            export, created = create_export(
                organization=membership.organization,
                actor=request.user,
                export_type=data["export_type"],
                opportunity_id=data.get("opportunity"),
                filters=data.get("filters", {}),
                idempotency_key=data["idempotency_key"],
            )
        except IdempotencyConflict as conflict:
            return self._conflict_response(conflict)
        except ExportConflict as conflict:
            if conflict.code == "invalid_export_tenant_graph":
                self._audit_access_blocked(
                    action="create",
                    reason=conflict.code,
                )
            return self._conflict_response(conflict)
        except serializers.ValidationError:
            self._audit_access_blocked(
                action="create",
                reason="invalid_or_cross_workspace_request",
            )
            raise
        except DjangoPermissionDenied:
            self._audit_access_blocked(
                action="create",
                reason="access_denied",
            )
            raise PermissionDenied("Export access was denied.") from None
        return self._response(
            export,
            status_code=(
                status.HTTP_201_CREATED
                if created
                else status.HTTP_200_OK
            ),
            idempotent_replay=not created,
        )

    @action(detail=True, methods=["post"])
    def retry(self, request, pk=None):
        self._ensure_mutation_role(action="retry")
        export = self.get_object()
        request_serializer = ExportRetrySerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        try:
            retried, created = retry_export(
                export=export,
                actor=request.user,
                idempotency_key=request_serializer.validated_data[
                    "idempotency_key"
                ],
            )
        except IdempotencyConflict as conflict:
            return self._conflict_response(conflict)
        except ExportConflict as conflict:
            return self._conflict_response(conflict)
        except DjangoPermissionDenied:
            self._audit_access_blocked(
                action="retry",
                reason="access_denied",
            )
            raise PermissionDenied("Export access was denied.") from None
        return self._response(
            retried,
            status_code=(
                status.HTTP_201_CREATED
                if created
                else status.HTTP_200_OK
            ),
            idempotent_replay=not created,
        )

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        self._ensure_mutation_role(action="cancel")
        export = self.get_object()
        try:
            cancel_export(export=export, actor=request.user)
        except (ExportConflict, JobStateConflict) as conflict:
            return self._conflict_response(conflict)
        except DjangoPermissionDenied:
            self._audit_access_blocked(
                action="cancel",
                reason="access_denied",
            )
            raise PermissionDenied("Export access was denied.") from None
        return self._response(
            ExportRecord.objects.get(pk=export.pk)
        )

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        membership = self._ensure_mutation_role(action="approve")
        if membership.role != Membership.Role.OWNER:
            self._audit_access_blocked(
                action="approve",
                reason="owner_required",
            )
            raise PermissionDenied(
                "Only the workspace Owner can approve exports."
            )
        export = self.get_object()
        try:
            export, _created = approve_export(
                export=export,
                actor=request.user,
            )
        except ExportConflict as conflict:
            return self._conflict_response(conflict)
        except DjangoPermissionDenied:
            self._audit_access_blocked(
                action="approve",
                reason="access_denied",
            )
            raise PermissionDenied("Export access was denied.") from None
        return self._response(export)

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        export = self.get_object()
        try:
            download = open_export(
                export=export,
                actor=request.user,
            )
        except DjangoPermissionDenied:
            self._audit_access_blocked(
                action="download",
                reason="access_denied",
            )
            raise PermissionDenied("Export access was denied.") from None
        except ExportConflict as conflict:
            self._audit_access_blocked(
                action="download",
                reason=conflict.code,
            )
            return self._conflict_response(conflict)
        response = FileResponse(
            download.stream,
            as_attachment=True,
            filename=download.filename,
            content_type=download.content_type,
        )
        response["Content-Length"] = str(download.size_bytes)
        response["Cache-Control"] = "private, no-store"
        response["Pragma"] = "no-cache"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class CollaborationTenantMixin:
    resource_name = "collaboration"

    def _membership(self):
        membership = request_membership(self.request)
        if not membership:
            raise NotFound("Workspace not found.")
        return membership

    def _audit_blocked(
        self,
        *,
        action,
        object_id="unresolved",
        reason="access_denied",
    ):
        membership = request_membership(self.request)
        if not membership:
            return
        AuditEvent.objects.create(
            organization=membership.organization,
            actor=self.request.user,
            event_type=f"{self.resource_name}.access_blocked",
            object_type=f"core.{self.resource_name}",
            object_id=str(object_id or "unresolved")[:100],
            description=f"Blocked {self.resource_name} {action} request.",
            metadata={
                "action": str(action)[:100],
                "reason": str(reason)[:100],
            },
        )

    def _ensure_mutator(self, *, action, object_id="unresolved"):
        membership = self._membership()
        if membership.role == Membership.Role.VIEWER:
            self._audit_blocked(
                action=action,
                object_id=object_id,
                reason="read_only_role",
            )
            raise PermissionDenied("Viewer accounts have read-only access.")
        return membership

    def _tenant_lookup(
        self,
        queryset,
        object_id,
        *,
        action,
        reason="not_found",
        detail=None,
    ):
        try:
            return queryset.get(pk=object_id)
        except (
            queryset.model.DoesNotExist,
            DjangoValidationError,
            TypeError,
            ValueError,
        ):
            self._audit_blocked(
                action=action,
                object_id=object_id,
                reason=reason,
            )
            raise NotFound(
                detail or f"{self.resource_name.title()} not found."
            ) from None

    @staticmethod
    def _raise_validation(error):
        if hasattr(error, "message_dict"):
            raise serializers.ValidationError(error.message_dict) from None
        raise serializers.ValidationError(error.messages) from None

    @staticmethod
    def _conflict_response(conflict):
        return Response(
            {
                "code": conflict.code,
                "detail": conflict.message,
                "status": status.HTTP_409_CONFLICT,
            },
            status=status.HTTP_409_CONFLICT,
        )


class TaskViewSet(CollaborationTenantMixin, viewsets.ReadOnlyModelViewSet):
    resource_name = "task"
    serializer_class = TaskSerializer
    permission_classes = [IsAuthenticated, VerifiedUser, HasWorkspace]
    http_method_names = [
        "get",
        "post",
        "put",
        "patch",
        "delete",
        "head",
        "options",
    ]

    def _base_queryset(self):
        membership = self._membership()
        return Task.objects.filter(
            organization=membership.organization,
        ).select_related(
            "organization",
            "opportunity",
            "stage_record",
            "created_by",
            "assignee",
            "assignee__user",
        )

    def _opportunity(self, object_id, *, action):
        membership = self._membership()
        return self._tenant_lookup(
            Opportunity.objects.filter(organization=membership.organization),
            object_id,
            action=action,
            reason="opportunity_not_found",
            detail="Opportunity not found.",
        )

    def _stage_record(self, object_id, opportunity, *, action):
        if object_id is None:
            return None
        return self._tenant_lookup(
            StageRecord.objects.filter(opportunity=opportunity),
            object_id,
            action=action,
            reason="stage_not_found",
            detail="Workflow stage not found.",
        )

    def _assignee(self, object_id, *, action):
        if object_id is None:
            return None
        membership = self._membership()
        return self._tenant_lookup(
            Membership.objects.filter(
                organization=membership.organization,
                user__is_active=True,
            ).select_related("user"),
            object_id,
            action=action,
            reason="invalid_assignee",
            detail="Active workspace member not found.",
        )

    def get_queryset(self):
        queryset = self._base_queryset()
        params = self.request.query_params

        opportunity_id = params.get("opportunity")
        opportunity = None
        if opportunity_id:
            opportunity = self._opportunity(opportunity_id, action="list")
            queryset = queryset.filter(opportunity=opportunity)

        stage_id = params.get("stage_record")
        if stage_id:
            membership = self._membership()
            stage = self._tenant_lookup(
                StageRecord.objects.filter(
                    opportunity__organization=membership.organization,
                ),
                stage_id,
                action="list",
                reason="stage_not_found",
                detail="Workflow stage not found.",
            )
            if opportunity and stage.opportunity_id != opportunity.pk:
                self._audit_blocked(
                    action="list",
                    object_id=stage_id,
                    reason="stage_opportunity_mismatch",
                )
                raise NotFound("Workflow stage not found.")
            queryset = queryset.filter(stage_record=stage)

        task_status = params.get("status")
        if task_status:
            if task_status not in Task.Status.values:
                self._audit_blocked(action="list", reason="invalid_status")
                raise serializers.ValidationError(
                    {"status": "Select a valid task status."}
                )
            queryset = queryset.filter(status=task_status)

        priority = params.get("priority")
        if priority:
            if priority not in Task.Priority.values:
                self._audit_blocked(action="list", reason="invalid_priority")
                raise serializers.ValidationError(
                    {"priority": "Select a valid task priority."}
                )
            queryset = queryset.filter(priority=priority)

        assignee_id = params.get("assignee")
        if assignee_id:
            assignee = self._assignee(assignee_id, action="list")
            queryset = queryset.filter(assignee=assignee)

        overdue = params.get("overdue")
        if overdue:
            normalized = overdue.lower()
            if normalized not in {"true", "false"}:
                self._audit_blocked(action="list", reason="invalid_overdue_filter")
                raise serializers.ValidationError(
                    {"overdue": "Use true or false."}
                )
            overdue_queryset = queryset.filter(
                due_at__lt=timezone.now(),
            ).exclude(
                status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED],
            )
            if normalized == "true":
                queryset = overdue_queryset
            else:
                queryset = queryset.exclude(pk__in=overdue_queryset.values("pk"))

        due_filter = params.get("due")
        if due_filter:
            if due_filter != "upcoming":
                self._audit_blocked(action="list", reason="invalid_due_filter")
                raise serializers.ValidationError(
                    {"due": "Use upcoming or omit this filter."}
                )
            queryset = queryset.filter(
                due_at__gte=timezone.now(),
            ).exclude(
                status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED],
            )
        return queryset

    def get_object(self):
        task = self._tenant_lookup(
            self._base_queryset(),
            self.kwargs.get(self.lookup_field),
            action=getattr(self, "action", "retrieve"),
        )
        self.check_object_permissions(self.request, task)
        return task

    def _response(self, task, *, status_code=status.HTTP_200_OK):
        task = self._base_queryset().get(pk=task.pk)
        return Response(
            TaskSerializer(
                task,
                context={"request": self.request},
            ).data,
            status=status_code,
        )

    def create(self, request, *args, **kwargs):
        membership = self._ensure_mutator(action="create")
        request_serializer = TaskWriteSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        values = dict(request_serializer.validated_data)
        opportunity_id = values.pop("opportunity", None)
        if not opportunity_id:
            raise serializers.ValidationError(
                {"opportunity": "This field is required."}
            )
        opportunity = self._opportunity(opportunity_id, action="create")
        stage = self._stage_record(
            values.pop("stage_record", None),
            opportunity,
            action="create",
        )
        assignee = self._assignee(
            values.pop("assignee", None),
            action="assign",
        )
        if "title" not in values:
            raise serializers.ValidationError({"title": "This field is required."})
        try:
            task = create_task(
                organization=membership.organization,
                opportunity=opportunity,
                stage_record=stage,
                assignee=assignee,
                actor=request.user,
                **values,
            )
        except DjangoPermissionDenied:
            self._audit_blocked(action="create", reason="access_denied")
            raise PermissionDenied("Task access was denied.") from None
        except DjangoValidationError as error:
            self._raise_validation(error)
        except CollaborationConflict as conflict:
            return self._conflict_response(conflict)
        return self._response(task, status_code=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        task = self.get_object()
        self._ensure_mutator(action="update", object_id=task.pk)
        request_serializer = TaskWriteSerializer(
            data=request.data,
            partial=kwargs.get("partial", False),
        )
        request_serializer.is_valid(raise_exception=True)
        changes = dict(request_serializer.validated_data)
        opportunity_id = changes.pop("opportunity", None)
        if opportunity_id and opportunity_id != task.opportunity_id:
            self._audit_blocked(
                action="update",
                object_id=task.pk,
                reason="immutable_opportunity",
            )
            raise serializers.ValidationError(
                {"opportunity": "A task cannot be moved to another opportunity."}
            )
        if "stage_record" in changes:
            changes["stage_record"] = self._stage_record(
                changes["stage_record"],
                task.opportunity,
                action="update",
            )
        if "assignee" in changes:
            changes["assignee"] = self._assignee(
                changes["assignee"],
                action="assign",
            )
        try:
            updated = update_task(
                task=task,
                actor=request.user,
                changes=changes,
            )
        except DjangoPermissionDenied:
            self._audit_blocked(
                action="update",
                object_id=task.pk,
                reason="access_denied",
            )
            raise PermissionDenied("Task access was denied.") from None
        except DjangoValidationError as error:
            self._raise_validation(error)
        except CollaborationConflict as conflict:
            return self._conflict_response(conflict)
        return self._response(updated)

    def partial_update(self, request, *args, **kwargs):
        kwargs["partial"] = True
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        task = self.get_object()
        self._ensure_mutator(action="delete", object_id=task.pk)
        try:
            reject_task_deletion(task=task, actor=request.user)
        except DjangoPermissionDenied:
            self._audit_blocked(
                action="delete",
                object_id=task.pk,
                reason="access_denied",
            )
            raise PermissionDenied("Task access was denied.") from None
        except CollaborationConflict as conflict:
            return self._conflict_response(conflict)
        return Response(
            {
                "code": "task_deletion_not_allowed",
                "detail": "Tasks cannot be deleted through customer controls.",
                "status": status.HTTP_409_CONFLICT,
            },
            status=status.HTTP_409_CONFLICT,
        )


class CommentViewSet(CollaborationTenantMixin, viewsets.ReadOnlyModelViewSet):
    resource_name = "comment"
    serializer_class = CommentSerializer
    permission_classes = [IsAuthenticated, VerifiedUser, HasWorkspace]
    http_method_names = [
        "get",
        "post",
        "put",
        "patch",
        "delete",
        "head",
        "options",
    ]

    def _base_queryset(self):
        membership = self._membership()
        return Comment.objects.filter(
            organization=membership.organization,
        ).select_related(
            "organization",
            "opportunity",
            "task",
            "task__opportunity",
            "author",
        )

    def _opportunity(self, object_id, *, action):
        membership = self._membership()
        return self._tenant_lookup(
            Opportunity.objects.filter(organization=membership.organization),
            object_id,
            action=action,
            reason="opportunity_not_found",
            detail="Opportunity not found.",
        )

    def _task(self, object_id, *, action):
        membership = self._membership()
        return self._tenant_lookup(
            Task.objects.filter(organization=membership.organization),
            object_id,
            action=action,
            reason="task_not_found",
            detail="Task not found.",
        )

    def get_queryset(self):
        queryset = self._base_queryset()
        opportunity_id = self.request.query_params.get("opportunity")
        task_id = self.request.query_params.get("task")
        if opportunity_id and task_id:
            self._audit_blocked(action="list", reason="multiple_target_filters")
            raise serializers.ValidationError(
                "Filter by an opportunity or a task, not both."
            )
        if opportunity_id:
            opportunity = self._opportunity(opportunity_id, action="list")
            queryset = queryset.filter(opportunity=opportunity)
        if task_id:
            task = self._task(task_id, action="list")
            queryset = queryset.filter(task=task)
        return queryset

    def get_object(self):
        comment = self._tenant_lookup(
            self._base_queryset(),
            self.kwargs.get(self.lookup_field),
            action=getattr(self, "action", "retrieve"),
        )
        self.check_object_permissions(self.request, comment)
        return comment

    def _response(self, comment, *, status_code=status.HTTP_200_OK):
        comment = self._base_queryset().get(pk=comment.pk)
        return Response(
            CommentSerializer(
                comment,
                context={"request": self.request},
            ).data,
            status=status_code,
        )

    def create(self, request, *args, **kwargs):
        membership = self._ensure_mutator(action="create")
        request_serializer = CommentCreateSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        values = dict(request_serializer.validated_data)
        opportunity = (
            self._opportunity(values.pop("opportunity"), action="create")
            if "opportunity" in values
            else None
        )
        task = (
            self._task(values.pop("task"), action="create")
            if "task" in values
            else None
        )
        try:
            comment = create_comment(
                organization=membership.organization,
                actor=request.user,
                opportunity=opportunity,
                task=task,
                **values,
            )
        except DjangoPermissionDenied:
            self._audit_blocked(action="create", reason="access_denied")
            raise PermissionDenied("Comment access was denied.") from None
        except DjangoValidationError as error:
            self._raise_validation(error)
        except CollaborationConflict as conflict:
            return self._conflict_response(conflict)
        return self._response(comment, status_code=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        comment = self.get_object()
        self._ensure_mutator(action="update", object_id=comment.pk)
        request_serializer = CommentEditSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        if comment.author_id != request.user.pk:
            self._audit_blocked(
                action="update",
                object_id=comment.pk,
                reason="not_author",
            )
            raise PermissionDenied("Only the comment author may edit it.")
        try:
            edited = edit_comment(
                comment=comment,
                actor=request.user,
                body=request_serializer.validated_data["body"],
            )
        except DjangoPermissionDenied:
            self._audit_blocked(
                action="update",
                object_id=comment.pk,
                reason="access_denied",
            )
            raise PermissionDenied("Comment access was denied.") from None
        except DjangoValidationError as error:
            self._raise_validation(error)
        except CollaborationConflict as conflict:
            return self._conflict_response(conflict)
        return self._response(edited)

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        comment = self.get_object()
        self._ensure_mutator(action="delete", object_id=comment.pk)
        try:
            reject_comment_deletion(comment=comment, actor=request.user)
        except DjangoPermissionDenied:
            self._audit_blocked(
                action="delete",
                object_id=comment.pk,
                reason="access_denied",
            )
            raise PermissionDenied("Comment access was denied.") from None
        except CollaborationConflict as conflict:
            return self._conflict_response(conflict)
        return Response(
            {
                "code": "comment_deletion_not_allowed",
                "detail": "Comments cannot be deleted through customer controls.",
                "status": status.HTTP_409_CONFLICT,
            },
            status=status.HTTP_409_CONFLICT,
        )


class NotificationViewSet(
    CollaborationTenantMixin,
    viewsets.ReadOnlyModelViewSet,
):
    resource_name = "notification"
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated, VerifiedUser, HasWorkspace]
    http_method_names = ["get", "post", "head", "options"]

    def _base_queryset(self):
        membership = self._membership()
        return Notification.objects.filter(
            organization=membership.organization,
            recipient=self.request.user,
        ).select_related("organization", "recipient")

    def get_queryset(self):
        queryset = self._base_queryset()
        unread = self.request.query_params.get("unread")
        if unread:
            normalized = unread.lower()
            if normalized not in {"true", "false"}:
                self._audit_blocked(action="list", reason="invalid_unread_filter")
                raise serializers.ValidationError(
                    {"unread": "Use true or false."}
                )
            queryset = queryset.filter(
                read_at__isnull=normalized == "true",
            )

        notification_type = self.request.query_params.get("notification_type")
        if notification_type:
            if notification_type not in Notification.Type.values:
                self._audit_blocked(
                    action="list",
                    reason="invalid_notification_type",
                )
                raise serializers.ValidationError(
                    {
                        "notification_type": (
                            "Select a valid notification type."
                        )
                    }
                )
            queryset = queryset.filter(notification_type=notification_type)
        return queryset

    def get_object(self):
        notification = self._tenant_lookup(
            self._base_queryset(),
            self.kwargs.get(self.lookup_field),
            action=getattr(self, "action", "retrieve"),
        )
        self.check_object_permissions(self.request, notification)
        return notification

    def _response(self, notification):
        notification = self._base_queryset().get(pk=notification.pk)
        return Response(
            NotificationSerializer(
                notification,
                context={"request": self.request},
            ).data
        )

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        notification = self.get_object()
        try:
            notification = set_notification_read_state(
                notification=notification,
                actor=request.user,
                is_read=True,
            )
        except DjangoPermissionDenied:
            self._audit_blocked(
                action="read",
                object_id=notification.pk,
                reason="access_denied",
            )
            raise PermissionDenied("Notification access was denied.") from None
        except DjangoValidationError as error:
            self._raise_validation(error)
        except CollaborationConflict as conflict:
            return self._conflict_response(conflict)
        return self._response(notification)

    @action(detail=False, methods=["post"], url_path="mark-all-read")
    @transaction.atomic
    def mark_all_read(self, request):
        updated = 0
        for notification in self._base_queryset().filter(read_at__isnull=True):
            try:
                set_notification_read_state(
                    notification=notification,
                    actor=request.user,
                    is_read=True,
                )
            except DjangoPermissionDenied:
                self._audit_blocked(
                    action="mark_all_read",
                    object_id=notification.pk,
                    reason="access_denied",
                )
                raise PermissionDenied(
                    "Notification access was denied."
                ) from None
            updated += 1
        return Response({"updated": updated, "unread_count": 0})

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        return Response(
            {
                "count": self._base_queryset().filter(
                    read_at__isnull=True,
                ).count()
            }
        )


class JobViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = JobSerializer
    permission_classes = [IsAuthenticated, VerifiedUser, HasWorkspace]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        membership = request_membership(self.request)
        if not membership:
            return Job.objects.none()
        queryset = (
            Job.objects.filter(
                organization=membership.organization,
            )
            .filter(
                Q(created_by__membership__isnull=True)
                | Q(
                    created_by__membership__organization=(
                        membership.organization
                    ),
                )
            )
            .select_related("created_by")
        )
        if membership.role == Membership.Role.VIEWER:
            approved_export_job_ids = ExportRecord.objects.filter(
                Q(opportunity__isnull=True)
                | Q(opportunity__organization=membership.organization),
                Q(retry_of__isnull=True)
                | Q(retry_of__organization=membership.organization),
                Q(requested_by__membership__isnull=True)
                | Q(
                    requested_by__membership__organization=(
                        membership.organization
                    ),
                ),
                organization=membership.organization,
                approved_at__isnull=False,
                approved_by__membership__organization=(
                    membership.organization
                ),
                approved_by__membership__role=Membership.Role.OWNER,
                status=ExportRecord.Status.COMPLETED,
                expires_at__gt=timezone.now(),
                job_id__isnull=False,
                job__organization=membership.organization,
            ).values("job_id")
            queryset = queryset.filter(
                ~Q(related_resource_type="export")
                | Q(pk__in=Subquery(approved_export_job_ids))
            )
        return queryset

    def create(self, request, *args, **kwargs):
        membership = request_membership(request)
        if membership.role == Membership.Role.VIEWER:
            raise PermissionDenied("Viewer accounts have read-only access.")
        request_serializer = JobCreateSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        try:
            job, created = create_job(
                organization=membership.organization,
                actor=request.user,
                **request_serializer.validated_data,
            )
        except IdempotencyConflict as conflict:
            return Response(
                {
                    "code": conflict.code,
                    "detail": conflict.message,
                    "status": status.HTTP_409_CONFLICT,
                },
                status=status.HTTP_409_CONFLICT,
            )

        job = self.get_queryset().get(pk=job.pk)
        response_data = JobSerializer(
            job,
            context={"request": request},
        ).data
        response_data["idempotent_replay"] = not created
        return Response(
            response_data,
            status=(
                status.HTTP_201_CREATED if created else status.HTTP_200_OK
            ),
        )

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        membership = request_membership(request)
        if membership.role == Membership.Role.VIEWER:
            raise PermissionDenied("Viewer accounts have read-only access.")
        job = self.get_object()
        try:
            job = cancel_job(job=job, actor=request.user)
        except JobStateConflict as conflict:
            return Response(
                {
                    "code": conflict.code,
                    "detail": conflict.message,
                    "status": status.HTTP_409_CONFLICT,
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(
            JobSerializer(job, context={"request": request}).data
        )


class WorkerHealthView(APIView):
    permission_classes = [IsAuthenticated, VerifiedUser, HasWorkspace]

    def get(self, request):
        membership = request_membership(request)
        health = queue_health(organization=membership.organization)
        health_status = str(health.get("status", "")).lower()
        response_status = (
            status.HTTP_200_OK
            if health_status in {"healthy", "eager"}
            else status.HTTP_503_SERVICE_UNAVAILABLE
        )
        return Response(health, status=response_status)


class AuditEventViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditEventSerializer
    permission_classes = [IsAuthenticated, VerifiedUser, HasWorkspace]

    def get_queryset(self):
        membership = request_membership(self.request)
        if not membership:
            return AuditEvent.objects.none()
        return AuditEvent.objects.filter(
            organization=membership.organization
        ).select_related("actor")
