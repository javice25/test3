import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, login, logout, password_validation
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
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
    NotFound,
    PermissionDenied,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    AuditEvent,
    Invitation,
    Membership,
    Opportunity,
    StageRecord,
    StageTransition,
    User,
)
from .permissions import (
    HasWorkspace,
    OpportunityAccess,
    OwnerOnly,
    VerifiedUser,
    request_membership,
)
from .serializers import (
    AuditEventSerializer,
    InvitationSerializer,
    MembershipSerializer,
    OpportunitySerializer,
    OrganizationSerializer,
    RegisterSerializer,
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
        return {"authenticated": False}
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


class MembershipViewSet(viewsets.ModelViewSet):
    serializer_class = MembershipSerializer
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_permissions(self):
        if self.request.method in {"PATCH", "DELETE"}:
            return [IsAuthenticated(), VerifiedUser(), OwnerOnly()]
        return [IsAuthenticated(), VerifiedUser(), HasWorkspace()]

    def get_queryset(self):
        membership = request_membership(self.request)
        if not membership:
            return Membership.objects.none()
        return Membership.objects.filter(
            organization=membership.organization
        ).select_related("user")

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

    def perform_destroy(self, instance):
        if instance.role == Membership.Role.OWNER:
            raise serializers.ValidationError(
                {"membership": "The workspace owner cannot be removed."}
            )
        organization = instance.organization
        target_id = str(instance.pk)
        user_email = instance.user.email
        instance.delete()
        AuditEvent.objects.create(
            organization=organization,
            actor=self.request.user,
            event_type="membership.removed",
            object_type="core.membership",
            object_id=target_id,
            description=f"{user_email} was removed from the workspace.",
        )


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


class AcceptInvitationView(APIView):
    permission_classes = [IsAuthenticated, VerifiedUser]

    @transaction.atomic
    def post(self, request):
        if request_membership(request):
            raise serializers.ValidationError(
                {"invitation": "This account already belongs to a workspace."}
            )
        raw_token = request.data.get("token", "")
        if not raw_token:
            raise serializers.ValidationError({"token": "This field is required."})
        invitation = get_object_or_404(
            Invitation.objects.select_for_update().select_related("organization"),
            token_hash=invitation_token_hash(raw_token),
        )
        if invitation.status != "pending":
            raise serializers.ValidationError(
                {"token": "This invitation is no longer available."}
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
        queryset = (
            Opportunity.objects.filter(organization=membership.organization)
            .select_related("parcel", "created_by")
            .prefetch_related("stages")
        )
        if self.action == "list" and self.request.query_params.get(
            "include_archived"
        ) != "true":
            queryset = queryset.exclude(status=Opportunity.Status.ARCHIVED)
        return queryset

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
        opportunity = serializer.save()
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
            opportunity=opportunity, sequence=from_sequence
        )
        if current.status != StageRecord.Status.CURRENT:
            raise serializers.ValidationError(
                {"from_stage": "The selected stage is not currently active."}
            )
        now = timezone.now()
        current.status = StageRecord.Status.COMPLETED
        current.completed_at = now
        current.save(update_fields=["status", "completed_at", "updated_at"])

        next_stage = None
        if from_sequence < 9:
            next_stage = StageRecord.objects.select_for_update().get(
                opportunity=opportunity, sequence=from_sequence + 1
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
            },
        )
        refreshed = (
            Opportunity.objects.filter(pk=opportunity.pk)
            .select_related("parcel", "created_by")
            .prefetch_related("stages")
            .get()
        )
        return Response(
            OpportunitySerializer(refreshed, context={"request": request}).data
        )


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
