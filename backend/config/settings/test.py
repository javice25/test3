import os
from decimal import Decimal

from .base import *


TEST_RUNNER = "config.test_runner.BackendDiscoverRunner"

# SQLite remains the fast default. PostgreSQL migration tests opt in with a
# process-scoped URL so they exercise the real database backend safely.
_postgresql_test_database_url = os.getenv(
    "TEST_DATABASE_URL",
    "",
).strip()
if _postgresql_test_database_url:
    DATABASES = {
        "default": database_from_url(_postgresql_test_database_url),
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.getenv("TEST_DATABASE_PATH", ":memory:"),
        }
    }
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
# Preserve legacy-suite coverage while focused product-access tests exercise
# each mode explicitly. Runtime configuration defaults new organizations to
# Cost Control in base.py.
BUILDSIGHT_DEFAULT_PRODUCT_MODE = "BOTH"
BUILDSIGHT_PRODUCT_MODE_OVERRIDES = {}
BUILDSIGHT_STAGING = False
BUILDSIGHT_ALLOW_STAGING_COMMANDS_ON_TEST_DATABASE = True
DJANGO_ADMIN_ENABLED = True
SERVE_FRONTEND = False
ACCOUNT_REGISTRATION_ENABLED = True
PASSWORD_RECOVERY_ENABLED = True
ORGANIZATION_CREATION_ENABLED = True
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TASK_STORE_EAGER_RESULT = True
CELERY_RESULT_EXPIRES = 60
CELERY_TASK_DEFAULT_QUEUE = "buildsight"
BACKGROUND_JOB_MAX_ATTEMPTS = 3
BACKGROUND_JOB_RETRY_BACKOFF_SECONDS = 1
BACKGROUND_JOB_RETRY_BACKOFF_MAX_SECONDS = 4
BACKGROUND_JOB_RETENTION_DAYS = 30
BACKGROUND_JOB_CLEANUP_BATCH_SIZE = 100
BACKGROUND_JOB_HEALTH_TIMEOUT_SECONDS = 1
EXPORT_RETENTION_DAYS = 30
EXPORT_CLEANUP_BATCH_SIZE = 100
EXPORT_MAX_CSV_ROWS = 10000
EXPORT_MAX_SNAPSHOT_BYTES = 10 * 1024 * 1024
EXPORT_MAX_FILE_BYTES = 25 * 1024 * 1024
EXPORT_REPORT_VERSION = "paid-beta-report-v1"
AI_ANALYSIS_ALLOW_TEST_PROVIDERS = True
AI_ANALYSIS_ENABLED = True
AI_ANALYSIS_PROVIDER_CLASS = (
    "core.tests.ai_providers.DeterministicFakeAIProvider"
)
AI_ANALYSIS_MODEL_NAME = "deterministic-fake-v1"
AI_ANALYSIS_PROMPT_VERSION = "paid-beta-ai-v1"
AI_ANALYSIS_SCHEMA_VERSION = "paid-beta-ai-v1"
AI_ANALYSIS_TIMEOUT_SECONDS = 5
AI_ANALYSIS_MONTHLY_RUN_LIMIT = 100
AI_ANALYSIS_MONTHLY_ESTIMATED_COST_LIMIT_USD = Decimal("100.000000")
AI_ANALYSIS_ESTIMATED_COST_PER_RUN_USD = Decimal("0.000000")
AI_ANALYSIS_INPUT_COST_PER_MILLION_TOKENS_USD = Decimal("0.000000")
AI_ANALYSIS_OUTPUT_COST_PER_MILLION_TOKENS_USD = Decimal("0.000000")
AI_ANALYSIS_MAX_SNAPSHOT_BYTES = 100000
