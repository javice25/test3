from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AcceptInvitationView,
    AuditEventViewSet,
    CsrfView,
    FinancialScenarioViewSet,
    ForgotPasswordView,
    InvitationViewSet,
    LoginView,
    LogoutView,
    MembershipViewSet,
    OpportunityViewSet,
    OrganizationView,
    RegisterView,
    ResendVerificationView,
    ResetPasswordView,
    SessionView,
    VerifyEmailView,
)

router = DefaultRouter()
router.register("memberships", MembershipViewSet, basename="membership")
router.register("invitations", InvitationViewSet, basename="invitation")
router.register("opportunities", OpportunityViewSet, basename="opportunity")
router.register(
    "financial-scenarios",
    FinancialScenarioViewSet,
    basename="financial-scenario",
)
router.register("audit-events", AuditEventViewSet, basename="audit-event")

urlpatterns = [
    path("auth/csrf/", CsrfView.as_view(), name="csrf"),
    path("auth/session/", SessionView.as_view(), name="session"),
    path("auth/register/", RegisterView.as_view(), name="register"),
    path("auth/verify-email/", VerifyEmailView.as_view(), name="verify-email"),
    path(
        "auth/resend-verification/",
        ResendVerificationView.as_view(),
        name="resend-verification",
    ),
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    path(
        "auth/forgot-password/",
        ForgotPasswordView.as_view(),
        name="forgot-password",
    ),
    path(
        "auth/reset-password/",
        ResetPasswordView.as_view(),
        name="reset-password",
    ),
    path("organizations/", OrganizationView.as_view(), name="organization"),
    path(
        "invitations/accept/",
        AcceptInvitationView.as_view(),
        name="invitation-accept",
    ),
    path("", include(router.urls)),
]
