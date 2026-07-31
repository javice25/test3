from dataclasses import dataclass


class AIProviderError(Exception):
    code = "provider_error"
    safe_message = "The analysis provider could not complete the request."


class AIProviderAuthenticationError(AIProviderError):
    code = "provider_authentication_failed"
    safe_message = "The analysis provider credentials were rejected."


class AIProviderTimeoutError(AIProviderError):
    code = "provider_timeout"
    safe_message = "The analysis provider timed out."


class AIProviderRateLimitError(AIProviderError):
    code = "provider_rate_limited"
    safe_message = "The analysis provider is temporarily rate limited."


class AIProviderUnavailableError(AIProviderError):
    code = "provider_unavailable"
    safe_message = "The analysis provider is temporarily unavailable."


class AIProviderRefusalError(AIProviderError):
    code = "provider_refusal"
    safe_message = "The analysis provider declined the request."


class AIProviderInvalidOutputError(AIProviderError):
    code = "invalid_provider_output"
    safe_message = "The analysis provider returned an invalid response."


@dataclass(frozen=True)
class AIProviderUsage:
    input_tokens: int
    output_tokens: int

    def as_dict(self):
        if (
            isinstance(self.input_tokens, bool)
            or isinstance(self.output_tokens, bool)
            or not isinstance(self.input_tokens, int)
            or not isinstance(self.output_tokens, int)
            or self.input_tokens < 0
            or self.output_tokens < 0
        ):
            raise AIProviderInvalidOutputError()
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.input_tokens + self.output_tokens,
        }


@dataclass(frozen=True)
class AIProviderResponse:
    result: dict
    usage: AIProviderUsage


class AIProvider:
    provider_name = ""

    def analyze(
        self,
        *,
        input_snapshot,
        model_name,
        prompt_version,
        schema_version,
        timeout_seconds,
    ):
        raise NotImplementedError
