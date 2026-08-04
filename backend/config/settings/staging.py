"""Locked-down settings for the synthetic client-review environment."""

import ipaddress
import os
import re
from urllib.parse import urlparse

from django.core.exceptions import ImproperlyConfigured


def _required_environment(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"{name} is required for staging.")
    return value


# Opt-in switch for a client-evaluation deploy of this same locked-down
# environment: both products visible and real AI analysis working, for one
# owner-provisioned reviewer account to click through before a purchase
# decision. Defaults preserve the original Cost-Control-only, AI-off
# behavior for any existing deployment that does not set these.
_STAGING_ENABLE_AI = os.getenv("BUILDSIGHT_STAGING_ENABLE_AI", "false")

# Set safety-critical values before importing base because base evaluates its
# environment at import time.  These cannot be relaxed by a deployment secret.
_required_environment("DATABASE_URL")
_required_environment("DJANGO_SECRET_KEY")
os.environ["DJANGO_DEBUG"] = "false"
os.environ["SESSION_COOKIE_SECURE"] = "true"
os.environ["CSRF_COOKIE_SECURE"] = "true"
os.environ["DJANGO_ADMIN_ENABLED"] = "false"
os.environ["SERVE_FRONTEND"] = "true"
os.environ["ACCOUNT_REGISTRATION_ENABLED"] = "false"
os.environ["PASSWORD_RECOVERY_ENABLED"] = "false"
os.environ["ORGANIZATION_CREATION_ENABLED"] = "false"
os.environ["AI_ANALYSIS_ENABLED"] = _STAGING_ENABLE_AI
os.environ["NOTIFICATION_EMAIL_ENABLED"] = "false"
os.environ.setdefault("BUILDSIGHT_DEFAULT_PRODUCT_MODE", "COST_CONTROL")
os.environ.setdefault("BUILDSIGHT_PRODUCT_MODE_OVERRIDES", "{}")

from .base import *  # noqa: E402,F403


BUILDSIGHT_STAGING = True
BUILDSIGHT_ENVIRONMENT = "staging"
# BUILDSIGHT_DEFAULT_PRODUCT_MODE and BUILDSIGHT_PRODUCT_MODE_OVERRIDES are
# left as computed by base.py above (env-driven, defaulting to
# Cost-Control-only) rather than hardcoded, so a client-evaluation deploy
# can set BUILDSIGHT_DEFAULT_PRODUCT_MODE=BOTH without touching this file.

DEBUG = False
DJANGO_ADMIN_ENABLED = False
SERVE_FRONTEND = True
ACCOUNT_REGISTRATION_ENABLED = False
PASSWORD_RECOVERY_ENABLED = False
ORGANIZATION_CREATION_ENABLED = False
# No reviewed malware scanner exists in either mode of this environment;
# uploads stay off regardless of which products are visible.
DOCUMENT_UPLOADS_ENABLED = False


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


def _is_exact_staging_host(host):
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
        or not _is_exact_staging_host(parsed.hostname)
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
if "staging" not in str(database.get("NAME") or "").lower():
    raise ImproperlyConfigured(
        "The staging database name must contain 'staging'."
    )
if _is_loopback_or_local(database.get("HOST")):
    raise ImproperlyConfigured(
        "Staging must use a non-local PostgreSQL host."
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
    not _is_exact_staging_host(host) for host in ALLOWED_HOSTS
):
    raise ImproperlyConfigured(
        "DJANGO_ALLOWED_HOSTS must contain only exact, non-local staging hosts."
    )

configured_origins = env_list("CSRF_TRUSTED_ORIGINS", [])
if render_hostname:
    configured_origins.append(f"https://{render_hostname}")
CSRF_TRUSTED_ORIGINS = list(dict.fromkeys(configured_origins))
if not CSRF_TRUSTED_ORIGINS:
    raise ImproperlyConfigured(
        "CSRF_TRUSTED_ORIGINS requires the HTTPS staging origin."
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
# Review staging can use an owner-supplied domain or Render's shared parent
# domain, so it must not claim HTTPS control of every subdomain or preload the
# domain.  The remaining deployment security checks still run at WARNING.
SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_NAME = "buildsight_staging_sessionid"
CSRF_COOKIE_NAME = "buildsight_staging_csrftoken"

MIDDLEWARE.insert(0, "config.middleware.StagingSafetyHeadersMiddleware")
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

# Review staging intentionally has no real email delivery or paid-provider
# path. AI stays off by default too; a client-evaluation deploy that sets
# BUILDSIGHT_STAGING_ENABLE_AI=true keeps the real, already-validated
# AI_ANALYSIS_* values base.py computed above instead of clearing them here.
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
NOTIFICATION_EMAIL_ENABLED = False
if _STAGING_ENABLE_AI.strip().lower() not in {"1", "true", "yes", "on"}:
    AI_ANALYSIS_ENABLED = False
    AI_ANALYSIS_PROVIDER_CLASS = ""
    AI_ANALYSIS_MODEL_NAME = ""
    OPENAI_API_KEY = ""
    OPENAI_PROJECT_ID = ""
    OPENAI_ORGANIZATION_ID = ""

# This environment never runs a separate Celery worker or Beat scheduler,
# in either product mode. In-memory eager execution runs any job (including
# a real AI analysis call when enabled above) synchronously in the same
# request, which is acceptable for one reviewer clicking through the app but
# is not the real production job pipeline -- see config.settings.production.
CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TASK_STORE_EAGER_RESULT = False
