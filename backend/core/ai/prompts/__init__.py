from django.core.exceptions import ImproperlyConfigured

from .paid_beta_ai_v1 import (
    PROMPT_VERSION as PAID_BETA_AI_V1,
    build_prompt as build_paid_beta_ai_v1_prompt,
)

SUPPORTED_SCHEMA_VERSION = "paid-beta-ai-v1"


def build_analysis_prompt(*, input_snapshot, prompt_version, schema_version):
    if prompt_version != PAID_BETA_AI_V1:
        raise ImproperlyConfigured(
            "The configured AI analysis prompt version is not supported."
        )
    if schema_version != SUPPORTED_SCHEMA_VERSION:
        raise ImproperlyConfigured(
            "The configured AI analysis schema version is not supported."
        )
    return build_paid_beta_ai_v1_prompt(input_snapshot=input_snapshot)


__all__ = (
    "PAID_BETA_AI_V1",
    "SUPPORTED_SCHEMA_VERSION",
    "build_analysis_prompt",
)
