import json
import os
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import unquote, urlparse

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
SETTINGS_MODULE = os.getenv("DJANGO_SETTINGS_MODULE", "").strip()

# Deployed settings must be configured exclusively by their environment.  In
# particular, never let a developer's root .env file leak into a staging or
# production process (or into a deployment validation command).
if SETTINGS_MODULE not in {
    "config.settings.staging",
    "config.settings.production",
}:
    load_dotenv(PROJECT_ROOT / ".env")


def env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default):
    value = os.getenv(name)
    if not value:
        return list(default)
    return [item.strip() for item in value.split(",") if item.strip()]


def env_json_object(name, default):
    value = os.getenv(name)
    if value is None:
        return dict(default)
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError) as exc:
        raise ImproperlyConfigured(f"{name} must be a JSON object.") from exc
    if not isinstance(parsed, dict):
        raise ImproperlyConfigured(f"{name} must be a JSON object.")
    return parsed


def env_int(name, default, *, minimum=None):
    raw_value = os.getenv(name, str(default))
    try:
        value = int(raw_value)
    except (TypeError, ValueError) as exc:
        raise ImproperlyConfigured(f"{name} must be an integer.") from exc
    if minimum is not None and value < minimum:
        raise ImproperlyConfigured(
            f"{name} must be greater than or equal to {minimum}."
        )
    return value


def env_decimal(name, default, *, minimum=None):
    raw_value = os.getenv(name, str(default))
    try:
        value = Decimal(raw_value)
    except InvalidOperation as exc:
        raise ImproperlyConfigured(f"{name} must be a decimal number.") from exc
    if not value.is_finite():
        raise ImproperlyConfigured(f"{name} must be finite.")
    if minimum is not None and value < Decimal(str(minimum)):
        raise ImproperlyConfigured(
            f"{name} must be greater than or equal to {minimum}."
        )
    return value


def database_from_url(value):
    parsed = urlparse(value)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise ImproperlyConfigured(
            "DATABASE_URL must use the postgres:// or postgresql:// scheme."
        )
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(parsed.path.lstrip("/")),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "",
        "PORT": str(parsed.port or 5432),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
    }


DEBUG = env_bool("DJANGO_DEBUG", True)
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "unsafe-development-only-change-me")
if not DEBUG and SECRET_KEY == "unsafe-development-only-change-me":
    raise ImproperlyConfigured("DJANGO_SECRET_KEY is required when DEBUG is false.")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1"])
BUILDSIGHT_STAGING = False
BUILDSIGHT_ALLOW_STAGING_COMMANDS_ON_TEST_DATABASE = False
DJANGO_ADMIN_ENABLED = env_bool("DJANGO_ADMIN_ENABLED", True)
SERVE_FRONTEND = env_bool("SERVE_FRONTEND", False)
ACCOUNT_REGISTRATION_ENABLED = env_bool(
    "ACCOUNT_REGISTRATION_ENABLED",
    True,
)
PASSWORD_RECOVERY_ENABLED = env_bool(
    "PASSWORD_RECOVERY_ENABLED",
    True,
)
ORGANIZATION_CREATION_ENABLED = env_bool(
    "ORGANIZATION_CREATION_ENABLED",
    True,
)
DATABASES = {
    "default": database_from_url(
        os.getenv(
            "DATABASE_URL",
            "postgresql://buildsight:buildsight@localhost:5432/buildsight",
        )
    )
}

# Product access remains server-authoritative without a schema change. Keys in
# the override map may be an organization UUID/slug or use an explicit
# ``uuid:``/``slug:`` prefix. Unknown configured modes fail closed at request
# time. New organizations use Cost Control unless deliberately overridden.
BUILDSIGHT_DEFAULT_PRODUCT_MODE = os.getenv(
    "BUILDSIGHT_DEFAULT_PRODUCT_MODE",
    "COST_CONTROL",
).strip().upper()
BUILDSIGHT_PRODUCT_MODE_OVERRIDES = env_json_object(
    "BUILDSIGHT_PRODUCT_MODE_OVERRIDES",
    {},
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "core.apps.CoreConfig",
    "cost_control.apps.CostControlConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

AUTH_USER_MODEL = "core.User"
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "UserAttributeSimilarityValidator"
        )
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation.MinimumLengthValidator"
        ),
        "OPTIONS": {"min_length": 12},
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation.CommonPasswordValidator"
        )
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation.NumericPasswordValidator"
        )
    },
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
    ],
    "EXCEPTION_HANDLER": "core.exceptions.api_exception_handler",
}

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = env_bool("SESSION_COOKIE_SECURE", not DEBUG)
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = env_bool("CSRF_COOKIE_SECURE", not DEBUG)
CSRF_TRUSTED_ORIGINS = env_list(
    "CSRF_TRUSTED_ORIGINS", ["http://localhost:5173"]
)
CSRF_FAILURE_VIEW = "core.exceptions.csrf_failure"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
)
DEFAULT_FROM_EMAIL = os.getenv(
    "DEFAULT_FROM_EMAIL", "BuildSight <no-reply@localhost>"
)
EMAIL_VERIFICATION_MAX_AGE_SECONDS = int(
    os.getenv("EMAIL_VERIFICATION_MAX_AGE_SECONDS", "86400")
)
PASSWORD_RESET_MAX_AGE_SECONDS = int(
    os.getenv("PASSWORD_RESET_MAX_AGE_SECONDS", "3600")
)
NOTIFICATION_EMAIL_ENABLED = env_bool(
    "NOTIFICATION_EMAIL_ENABLED",
    True,
)
NOTIFICATION_EMAIL_ADAPTER_CLASS = os.getenv(
    "NOTIFICATION_EMAIL_ADAPTER_CLASS",
    "core.notifications.email.DeterministicFakeEmailAdapter",
)
TASK_REMINDER_INTERVAL_SECONDS = env_int(
    "TASK_REMINDER_INTERVAL_SECONDS",
    900,
    minimum=60,
)

CELERY_BROKER_URL = os.getenv(
    "CELERY_BROKER_URL",
    "redis://127.0.0.1:6379/0",
)
CELERY_RESULT_BACKEND = os.getenv(
    "CELERY_RESULT_BACKEND",
    "redis://127.0.0.1:6379/1",
)
CELERY_TASK_DEFAULT_QUEUE = os.getenv(
    "CELERY_TASK_DEFAULT_QUEUE",
    "buildsight",
)
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TASK_TRACK_STARTED = False
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_RESULT_EXPIRES = env_int(
    "CELERY_RESULT_EXPIRES_SECONDS",
    86400,
    minimum=60,
)
CELERY_TASK_ALWAYS_EAGER = False
CELERY_TASK_SOFT_TIME_LIMIT = env_int(
    "CELERY_TASK_SOFT_TIME_LIMIT_SECONDS",
    270,
    minimum=1,
)
CELERY_TASK_TIME_LIMIT = env_int(
    "CELERY_TASK_TIME_LIMIT_SECONDS",
    300,
    minimum=1,
)
if CELERY_TASK_TIME_LIMIT <= CELERY_TASK_SOFT_TIME_LIMIT:
    raise ImproperlyConfigured(
        "CELERY_TASK_TIME_LIMIT_SECONDS must be greater than "
        "CELERY_TASK_SOFT_TIME_LIMIT_SECONDS."
    )

BACKGROUND_JOB_MAX_ATTEMPTS = env_int(
    "BACKGROUND_JOB_MAX_ATTEMPTS",
    3,
    minimum=1,
)
BACKGROUND_JOB_RETRY_BACKOFF_SECONDS = env_int(
    "BACKGROUND_JOB_RETRY_BACKOFF_SECONDS",
    5,
    minimum=1,
)
BACKGROUND_JOB_RETRY_BACKOFF_MAX_SECONDS = env_int(
    "BACKGROUND_JOB_RETRY_BACKOFF_MAX_SECONDS",
    300,
    minimum=1,
)
BACKGROUND_JOB_RETENTION_DAYS = env_int(
    "BACKGROUND_JOB_RETENTION_DAYS",
    30,
    minimum=1,
)
BACKGROUND_JOB_CLEANUP_BATCH_SIZE = env_int(
    "BACKGROUND_JOB_CLEANUP_BATCH_SIZE",
    1000,
    minimum=1,
)
BACKGROUND_JOB_HEALTH_TIMEOUT_SECONDS = env_int(
    "BACKGROUND_JOB_HEALTH_TIMEOUT_SECONDS",
    1,
    minimum=1,
)

DOCUMENT_MAX_UPLOAD_BYTES = env_int(
    "DOCUMENT_MAX_UPLOAD_BYTES",
    25 * 1024 * 1024,
    minimum=1,
)
if DOCUMENT_MAX_UPLOAD_BYTES > 25 * 1024 * 1024:
    raise ImproperlyConfigured(
        "DOCUMENT_MAX_UPLOAD_BYTES cannot exceed 25 MB."
    )
# Deployments without a reviewed production malware scanner should disable
# uploads rather than accept unscanned files; production.py defaults this
# to False until a real scanner adapter is configured.
DOCUMENT_UPLOADS_ENABLED = env_bool("DOCUMENT_UPLOADS_ENABLED", True)
DOCUMENT_STORAGE_ADAPTER_CLASS = os.getenv(
    "DOCUMENT_STORAGE_ADAPTER_CLASS",
    "core.documents.storage.LocalPrivateStorageAdapter",
)
_document_storage_root = Path(
    os.getenv(
        "DOCUMENT_LOCAL_STORAGE_ROOT",
        ".private-document-storage",
    )
)
if not _document_storage_root.is_absolute():
    _document_storage_root = PROJECT_ROOT / _document_storage_root
DOCUMENT_LOCAL_STORAGE_ROOT = str(_document_storage_root.resolve())
DOCUMENT_MALWARE_SCANNER_CLASS = os.getenv(
    "DOCUMENT_MALWARE_SCANNER_CLASS",
    "core.documents.scanners.DeterministicFakeMalwareScanner",
)
DOCUMENT_FAKE_SCANNER_INFECTED_MARKER = os.getenv(
    "DOCUMENT_FAKE_SCANNER_INFECTED_MARKER",
    "BUILDSIGHT_TEST_MALWARE",
)
if not DOCUMENT_FAKE_SCANNER_INFECTED_MARKER:
    raise ImproperlyConfigured(
        "DOCUMENT_FAKE_SCANNER_INFECTED_MARKER cannot be empty."
    )
# Reserved provider-neutral S3 configuration. No cloud credentials are read
# by the local adapter; production credentials must come from workload identity
# or an external secret manager when a reviewed S3 adapter is configured.
DOCUMENT_S3_BUCKET = os.getenv("DOCUMENT_S3_BUCKET", "")
DOCUMENT_S3_REGION = os.getenv("DOCUMENT_S3_REGION", "")
DOCUMENT_S3_ENDPOINT_URL = os.getenv("DOCUMENT_S3_ENDPOINT_URL", "")
DOCUMENT_S3_KEY_PREFIX = os.getenv(
    "DOCUMENT_S3_KEY_PREFIX",
    "buildsight-private-documents",
)

EXPORT_STORAGE_ADAPTER_CLASS = os.getenv(
    "EXPORT_STORAGE_ADAPTER_CLASS",
    "core.exports.storage.LocalExportStorageAdapter",
)
_export_storage_root = Path(
    os.getenv(
        "EXPORT_LOCAL_STORAGE_ROOT",
        ".private-export-storage",
    )
)
if not _export_storage_root.is_absolute():
    _export_storage_root = PROJECT_ROOT / _export_storage_root
EXPORT_LOCAL_STORAGE_ROOT = str(_export_storage_root.resolve())
EXPORT_RETENTION_DAYS = env_int(
    "EXPORT_RETENTION_DAYS",
    30,
    minimum=1,
)
EXPORT_CLEANUP_BATCH_SIZE = env_int(
    "EXPORT_CLEANUP_BATCH_SIZE",
    250,
    minimum=1,
)
EXPORT_MAX_CSV_ROWS = env_int(
    "EXPORT_MAX_CSV_ROWS",
    10000,
    minimum=1,
)
EXPORT_MAX_SNAPSHOT_BYTES = env_int(
    "EXPORT_MAX_SNAPSHOT_BYTES",
    10 * 1024 * 1024,
    minimum=1000,
)
EXPORT_MAX_FILE_BYTES = env_int(
    "EXPORT_MAX_FILE_BYTES",
    25 * 1024 * 1024,
    minimum=1024,
)
EXPORT_REPORT_VERSION = os.getenv(
    "EXPORT_REPORT_VERSION",
    "paid-beta-report-v1",
).strip()
if not EXPORT_REPORT_VERSION:
    raise ImproperlyConfigured("EXPORT_REPORT_VERSION cannot be empty.")
# Reserved provider-neutral S3-compatible configuration. The local adapter
# never reads cloud credentials.
EXPORT_S3_BUCKET = os.getenv("EXPORT_S3_BUCKET", "")
EXPORT_S3_REGION = os.getenv("EXPORT_S3_REGION", "")
EXPORT_S3_ENDPOINT_URL = os.getenv("EXPORT_S3_ENDPOINT_URL", "")
EXPORT_S3_KEY_PREFIX = os.getenv(
    "EXPORT_S3_KEY_PREFIX",
    "buildsight-private-exports",
)

CELERY_BEAT_SCHEDULE = {
    "cleanup-expired-background-jobs": {
        "task": "core.cleanup_expired_jobs",
        "schedule": 86400,
    },
    "process-task-reminders": {
        "task": "core.process_task_reminders",
        "schedule": TASK_REMINDER_INTERVAL_SECONDS,
    },
    "cleanup-expired-exports": {
        "task": "core.cleanup_expired_exports",
        "schedule": 86400,
    },
}

AI_ANALYSIS_PRODUCTION_PROVIDER_CLASS = (
    "core.ai.openai_provider.OpenAIResponsesProvider"
)
AI_ANALYSIS_ENABLED = env_bool("AI_ANALYSIS_ENABLED", True)
AI_ANALYSIS_ALLOW_TEST_PROVIDERS = False
AI_ANALYSIS_PROVIDER_CLASS = os.getenv(
    "AI_ANALYSIS_PROVIDER_CLASS",
    "",
).strip()
AI_ANALYSIS_MODEL_NAME = os.getenv(
    "AI_ANALYSIS_MODEL_NAME",
    "",
).strip()
AI_ANALYSIS_PROMPT_VERSION = os.getenv(
    "AI_ANALYSIS_PROMPT_VERSION",
    "paid-beta-ai-v1",
).strip()
AI_ANALYSIS_SCHEMA_VERSION = os.getenv(
    "AI_ANALYSIS_SCHEMA_VERSION",
    "paid-beta-ai-v1",
).strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_PROJECT_ID = os.getenv("OPENAI_PROJECT_ID", "").strip()
OPENAI_ORGANIZATION_ID = os.getenv(
    "OPENAI_ORGANIZATION_ID",
    "",
).strip()
_AUTOMATED_TEST_SETTINGS = (
    os.getenv("DJANGO_SETTINGS_MODULE", "").strip()
    == "config.settings.test"
)
if not _AUTOMATED_TEST_SETTINGS and AI_ANALYSIS_ENABLED:
    if not AI_ANALYSIS_PROVIDER_CLASS or not AI_ANALYSIS_MODEL_NAME:
        raise ImproperlyConfigured(
            "AI analysis provider and model configuration are required."
        )
    if (
        AI_ANALYSIS_PROVIDER_CLASS
        != AI_ANALYSIS_PRODUCTION_PROVIDER_CLASS
    ):
        raise ImproperlyConfigured(
            "AI_ANALYSIS_PROVIDER_CLASS must select the approved "
            "production provider."
        )
    if not OPENAI_API_KEY:
        raise ImproperlyConfigured(
            "OpenAI API credentials are required for AI analysis."
        )
    if AI_ANALYSIS_PROMPT_VERSION != "paid-beta-ai-v1":
        raise ImproperlyConfigured(
            "AI_ANALYSIS_PROMPT_VERSION is not supported."
        )
    if AI_ANALYSIS_SCHEMA_VERSION != "paid-beta-ai-v1":
        raise ImproperlyConfigured(
            "AI_ANALYSIS_SCHEMA_VERSION is not supported."
        )
AI_ANALYSIS_TIMEOUT_SECONDS = env_int(
    "AI_ANALYSIS_TIMEOUT_SECONDS",
    60,
    minimum=1,
)
AI_ANALYSIS_MONTHLY_RUN_LIMIT = env_int(
    "AI_ANALYSIS_MONTHLY_RUN_LIMIT",
    100,
    minimum=1,
)
AI_ANALYSIS_MONTHLY_ESTIMATED_COST_LIMIT_USD = env_decimal(
    "AI_ANALYSIS_MONTHLY_ESTIMATED_COST_LIMIT_USD",
    "100.000000",
    minimum=0,
)
AI_ANALYSIS_ESTIMATED_COST_PER_RUN_USD = env_decimal(
    "AI_ANALYSIS_ESTIMATED_COST_PER_RUN_USD",
    "0.000000",
    minimum=0,
)
AI_ANALYSIS_INPUT_COST_PER_MILLION_TOKENS_USD = env_decimal(
    "AI_ANALYSIS_INPUT_COST_PER_MILLION_TOKENS_USD",
    "0.000000",
    minimum=0,
)
AI_ANALYSIS_OUTPUT_COST_PER_MILLION_TOKENS_USD = env_decimal(
    "AI_ANALYSIS_OUTPUT_COST_PER_MILLION_TOKENS_USD",
    "0.000000",
    minimum=0,
)
AI_ANALYSIS_MAX_SNAPSHOT_BYTES = env_int(
    "AI_ANALYSIS_MAX_SNAPSHOT_BYTES",
    100000,
    minimum=1000,
)
