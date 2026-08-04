"""Settings for the real, multi-tenant BuildSight AI production deployment.

Unlike ``staging.py`` (a locked-down single-reviewer demo that disables
registration, workspace creation, AI, real email, and Celery), this module
enables the real product for paying customers: self-registration, workspace
creation, both products (subject to ``BUILDSIGHT_DEFAULT_PRODUCT_MODE``),
real background jobs, and real email delivery. It keeps staging's
fail-closed validation habits (required secrets, HTTPS-only hosts/origins,
secure cookies) rather than its feature restrictions.
"""

import ipaddress
import os
import re
from urllib.parse import urlparse

from django.core.exceptions import ImproperlyConfigured


def _required_environment(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"{name} is required for production.")
    return value


# Set safety-critical values before importing base because base evaluates
# its environment at import time. These cannot be relaxed by a deployment
# secret left unset.
_required_environment("DATABASE_URL")
_required_environment("DJANGO_SECRET_KEY")
os.environ["DJANGO_DEBUG"] = "false"
os.environ["SESSION_COOKIE_SECURE"] = "true"
os.environ["CSRF_COOKIE_SECURE"] = "true"
os.environ.setdefault("DJANGO_ADMIN_ENABLED", "true")
os.environ["SERVE_FRONTEND"] = "true"
# Real customer signups: unlike staging, these stay enabled unless a
# deployment explicitly opts out.
os.environ.setdefault("ACCOUNT_REGISTRATION_ENABLED", "true")
os.environ.setdefault("PASSWORD_RECOVERY_ENABLED", "true")
os.environ.setdefault("ORGANIZATION_CREATION_ENABLED", "true")
os.environ.setdefault("BUILDSIGHT_DEFAULT_PRODUCT_MODE", "BOTH")

from .base import *  # noqa: E402,F403


BUILDSIGHT_STAGING = False
BUILDSIGHT_ENVIRONMENT = "production"

DEBUG = False
SERVE_FRONTEND = True


def _is_loopback_or_local(host):
    normalized = str(host or "").strip().strip("[]").lower()
    if not normalized or normalized == "localhost" or normalized.endswith(
        ".localhost"
    ):
        return True
    try:
        return ipaddress.ip_address(normalized).is_loopback
    except ValueError:
        return False


def _is_exact_production_host(host):
    """Allow an exact non-local IP or DNS hostname, never a wildcard."""

    normalized = str(host or "").strip().strip("[]").lower().rstrip(".")
    if _is_loopback_or_local(normalized) or normalized.startswith("."):
        return False
    try:
        address = ipaddress.ip_address(normalized)
    except ValueError:
        labels = normalized.split(".")
        return (
            len(labels) >= 2
            and len(normalized) <= 253
            and all(
                re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                for label in labels
            )
        )
    return not (
        address.is_loopback
        or address.is_unspecified
        or address.is_link_local
    )


def _https_origin(value):
    try:
        parsed = urlparse(value)
        parsed_port = parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or not _is_exact_production_host(parsed.hostname)
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.params
        or parsed.query
        or parsed.fragment
    ):
        return None
    default_port = "" if parsed_port in {None, 443} else f":{parsed_port}"
    normalized_host = parsed.hostname.lower()
    if ":" in normalized_host:
        normalized_host = f"[{normalized_host}]"
    return f"https://{normalized_host}{default_port}"


database = DATABASES["default"]
if _is_loopback_or_local(database.get("HOST")):
    raise ImproperlyConfigured(
        "Production must use a non-local PostgreSQL host."
    )

if len(SECRET_KEY) < 50 or "change_me" in SECRET_KEY.lower():
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY must be a unique value of at least 50 characters."
    )

render_hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip().lower()
configured_hosts = env_list("DJANGO_ALLOWED_HOSTS", [])
if render_hostname:
    configured_hosts.append(render_hostname)
ALLOWED_HOSTS = list(
    dict.fromkeys(
        str(host).strip().lower().rstrip(".")
        for host in configured_hosts
    )
)
if not ALLOWED_HOSTS or any(
    not _is_exact_production_host(host) for host in ALLOWED_HOSTS
):
    raise ImproperlyConfigured(
        "DJANGO_ALLOWED_HOSTS must contain only exact, non-local production hosts."
    )

configured_origins = env_list("CSRF_TRUSTED_ORIGINS", [])
if render_hostname:
    configured_origins.append(f"https://{render_hostname}")
CSRF_TRUSTED_ORIGINS = list(dict.fromkeys(configured_origins))
if not CSRF_TRUSTED_ORIGINS:
    raise ImproperlyConfigured(
        "CSRF_TRUSTED_ORIGINS requires at least one HTTPS production origin."
    )
normalized_origins = []
for origin in CSRF_TRUSTED_ORIGINS:
    normalized_origin = _https_origin(origin)
    if normalized_origin is None:
        raise ImproperlyConfigured(
            "CSRF_TRUSTED_ORIGINS must contain origin-only HTTPS URLs."
        )
    normalized_origins.append(normalized_origin)
CSRF_TRUSTED_ORIGINS = list(dict.fromkeys(normalized_origins))

FRONTEND_URL = os.getenv(
    "FRONTEND_URL",
    f"https://{render_hostname}" if render_hostname else CSRF_TRUSTED_ORIGINS[0],
).rstrip("/")
normalized_frontend_origin = _https_origin(FRONTEND_URL)
if normalized_frontend_origin is None:
    raise ImproperlyConfigured("FRONTEND_URL must be a non-local HTTPS URL.")
if normalized_frontend_origin not in CSRF_TRUSTED_ORIGINS:
    raise ImproperlyConfigured(
        "FRONTEND_URL must also appear in CSRF_TRUSTED_ORIGINS."
    )
FRONTEND_URL = normalized_frontend_origin

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
# Production can run on Render's shared parent domain (onrender.com) or a
# later custom domain, so it must not claim HTTPS control of every
# subdomain or preload the domain by default. Revisit once a dedicated
# apex domain is in place.
SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_NAME = "buildsight_sessionid"
CSRF_COOKIE_NAME = "buildsight_csrftoken"

MIDDLEWARE.insert(2, "whitenoise.middleware.WhiteNoiseMiddleware")

FRONTEND_DIST = PROJECT_ROOT / "dist"
TEMPLATES[0]["DIRS"] = [FRONTEND_DIST]
STATIC_URL = "/static/"
STATIC_ROOT = PROJECT_ROOT / "staticfiles"
STATICFILES_DIRS = [FRONTEND_DIST]
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": (
            "whitenoise.storage.CompressedManifestStaticFilesStorage"
        ),
    },
}

# Real customers means real email must actually go out. EMAIL_BACKEND
# defaults to Django's built-in SMTP backend; the operator supplies
# EMAIL_HOST/EMAIL_HOST_USER/EMAIL_HOST_PASSWORD/EMAIL_PORT/EMAIL_USE_TLS
# for whichever transactional provider was chosen. No new dependency is
# required for SMTP-only providers.
EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND",
    "django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = env_int("EMAIL_PORT", 587, minimum=1)
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
NOTIFICATION_EMAIL_ADAPTER_CLASS = os.getenv(
    "NOTIFICATION_EMAIL_ADAPTER_CLASS",
    "core.notifications.email.DjangoBackendEmailAdapter",
)

# Document uploads stay off until a real malware scanner is wired in.
# Enforced both server-side (upload/replace endpoints reject with a clean
# error) and reflected to the frontend via the session payload so the
# upload UI can explain itself instead of just failing.
DOCUMENT_UPLOADS_ENABLED = env_bool("DOCUMENT_UPLOADS_ENABLED", False)

# AI stays gated by base.py's existing hard validation: if
# AI_ANALYSIS_ENABLED is true, a real AI_ANALYSIS_PROVIDER_CLASS,
# AI_ANALYSIS_MODEL_NAME, and OPENAI_API_KEY are required or Django
# refuses to start. No override needed here beyond supplying real env vars.
