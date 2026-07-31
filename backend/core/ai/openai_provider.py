import json
from copy import deepcopy

import openai
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from openai import OpenAI

from .base import (
    AIProvider,
    AIProviderAuthenticationError,
    AIProviderError,
    AIProviderInvalidOutputError,
    AIProviderRateLimitError,
    AIProviderRefusalError,
    AIProviderResponse,
    AIProviderTimeoutError,
    AIProviderUnavailableError,
    AIProviderUsage,
)
from .prompts import build_analysis_prompt
from .prompts.paid_beta_ai_v1 import SYSTEM_INSTRUCTIONS
from .schema import AI_RESULT_JSON_SCHEMA, validate_ai_result


class OpenAIResponsesProvider(AIProvider):
    provider_name = "openai"

    def __init__(self, *, client=None):
        if client is not None:
            self._client = client
            return

        api_key = str(getattr(settings, "OPENAI_API_KEY", "") or "").strip()
        if not api_key:
            raise ImproperlyConfigured(
                "OpenAI API credentials are not configured."
            )
        client_options = {
            "api_key": api_key,
            "max_retries": 0,
        }
        project_id = str(
            getattr(settings, "OPENAI_PROJECT_ID", "") or ""
        ).strip()
        organization_id = str(
            getattr(settings, "OPENAI_ORGANIZATION_ID", "") or ""
        ).strip()
        if project_id:
            client_options["project"] = project_id
        if organization_id:
            client_options["organization"] = organization_id
        self._client = OpenAI(**client_options)

    def analyze(
        self,
        *,
        input_snapshot,
        model_name,
        prompt_version,
        schema_version,
        timeout_seconds,
    ):
        if not isinstance(input_snapshot, dict):
            raise AIProviderError()
        if not isinstance(model_name, str) or not model_name.strip():
            raise AIProviderError()
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or timeout_seconds <= 0
        ):
            raise AIProviderError()

        prompt = build_analysis_prompt(
            input_snapshot=input_snapshot,
            prompt_version=prompt_version,
            schema_version=schema_version,
        )
        provider_error = None
        try:
            response = self._client.responses.create(
                model=model_name,
                instructions=SYSTEM_INSTRUCTIONS,
                input=prompt,
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "buildsight_ai_analysis",
                        "schema": deepcopy(AI_RESULT_JSON_SCHEMA),
                        "strict": True,
                    }
                },
                store=False,
                timeout=timeout_seconds,
            )
        except Exception as error:
            provider_error = self._safe_provider_error(error)
        if provider_error is not None:
            raise provider_error

        return self._normalize_response(response)

    @staticmethod
    def _safe_provider_error(error):
        if isinstance(error, openai.APITimeoutError):
            return AIProviderTimeoutError()
        if isinstance(error, openai.RateLimitError):
            return AIProviderRateLimitError()
        if isinstance(
            error,
            (
                openai.AuthenticationError,
                openai.PermissionDeniedError,
            ),
        ):
            return AIProviderAuthenticationError()
        if isinstance(
            error,
            (
                openai.APIConnectionError,
                openai.ConflictError,
                openai.InternalServerError,
                openai.UnprocessableEntityError,
            ),
        ):
            return AIProviderUnavailableError()
        if isinstance(error, openai.APIStatusError):
            status_code = getattr(error, "status_code", None)
            if status_code in {401, 403}:
                return AIProviderAuthenticationError()
            if status_code == 429:
                return AIProviderRateLimitError()
            if status_code in {408, 409} or (
                isinstance(status_code, int) and status_code >= 500
            ):
                return AIProviderUnavailableError()
        return AIProviderError()

    @staticmethod
    def _normalize_response(response):
        try:
            for output_item in getattr(response, "output", None) or ():
                for content_item in getattr(output_item, "content", None) or ():
                    if getattr(content_item, "type", "") == "refusal":
                        raise AIProviderRefusalError()

            status = getattr(response, "status", None)
            if status == "failed":
                raise AIProviderUnavailableError()
            if status == "incomplete":
                incomplete_details = getattr(
                    response,
                    "incomplete_details",
                    None,
                )
                if (
                    getattr(incomplete_details, "reason", None)
                    == "content_filter"
                ):
                    raise AIProviderRefusalError()
                raise AIProviderInvalidOutputError()

            output_text = getattr(response, "output_text", None)
            if not isinstance(output_text, str) or not output_text.strip():
                raise AIProviderInvalidOutputError()
            result = validate_ai_result(json.loads(output_text))

            provider_usage = getattr(response, "usage", None)
            if provider_usage is None:
                raise AIProviderInvalidOutputError()
            usage = AIProviderUsage(
                input_tokens=getattr(provider_usage, "input_tokens", None),
                output_tokens=getattr(provider_usage, "output_tokens", None),
            )
            usage.as_dict()
        except (
            AIProviderAuthenticationError,
            AIProviderInvalidOutputError,
            AIProviderRateLimitError,
            AIProviderRefusalError,
            AIProviderTimeoutError,
            AIProviderUnavailableError,
        ):
            raise
        except Exception:
            raise AIProviderInvalidOutputError() from None

        return AIProviderResponse(result=result, usage=usage)
