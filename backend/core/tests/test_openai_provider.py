import json
import traceback
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import openai
from django.core.exceptions import ImproperlyConfigured, PermissionDenied
from django.test import SimpleTestCase, TestCase, override_settings

from core.ai import (
    AIProviderAuthenticationError,
    AIProviderError,
    AIProviderInvalidOutputError,
    AIProviderRateLimitError,
    AIProviderRefusalError,
    AIProviderTimeoutError,
    AIProviderUnavailableError,
)
from core.ai.openai_provider import OpenAIResponsesProvider
from core.ai.prompts.paid_beta_ai_v1 import SYSTEM_INSTRUCTIONS
from core.ai.schema import AI_RESULT_JSON_SCHEMA
from core.ai_services import create_ai_analysis, execute_ai_analysis_job, get_ai_provider
from core.job_services import begin_job_attempt
from core.models import (
    AIAnalysis,
    AuditEvent,
    Job,
    Notification,
    Opportunity,
    Parcel,
)
from core.tasks import execute_job

from .ai_providers import DeterministicFakeAIProvider
from .helpers import verified_user, workspace_for


class OpenAIResponsesProviderTests(SimpleTestCase):
    model_name = "configured-test-model"

    def setUp(self):
        self.snapshot = {
            "snapshot_schema_version": 1,
            "organization_id": "11111111-1111-1111-1111-111111111111",
            "opportunity_id": "22222222-2222-2222-2222-222222222222",
            "opportunity": {
                "name": "Cedar Ridge",
                "description": "Frozen opportunity",
            },
            "parcel": {
                "address_line1": "1250 Cedar Avenue",
                "zoning_code": "SF-3",
            },
        }
        self.valid_result = DeterministicFakeAIProvider().analyze(
            input_snapshot=self.snapshot,
            model_name="test",
            prompt_version="paid-beta-ai-v1",
            schema_version="paid-beta-ai-v1",
            timeout_seconds=5,
        ).result

    def provider_response(
        self,
        *,
        output_text=None,
        usage=True,
        output=None,
        status="completed",
        incomplete_reason=None,
    ):
        if output_text is None:
            output_text = json.dumps(self.valid_result)
        return SimpleNamespace(
            output_text=output_text,
            output=[] if output is None else output,
            status=status,
            incomplete_details=(
                SimpleNamespace(reason=incomplete_reason)
                if incomplete_reason
                else None
            ),
            usage=(
                SimpleNamespace(input_tokens=137, output_tokens=83)
                if usage
                else None
            ),
        )

    def analyze(self, client):
        return OpenAIResponsesProvider(client=client).analyze(
            input_snapshot=self.snapshot,
            model_name=self.model_name,
            prompt_version="paid-beta-ai-v1",
            schema_version="paid-beta-ai-v1",
            timeout_seconds=37,
        )

    @staticmethod
    def status_error(error_class, status_code, message):
        request = httpx.Request(
            "POST",
            "https://api.openai.com/v1/responses",
        )
        response = httpx.Response(status_code, request=request)
        return error_class(message, response=response, body=None)

    def test_success_uses_responses_strict_schema_and_provider_usage(self):
        client = Mock()
        client.responses.create.return_value = self.provider_response()

        response = self.analyze(client)

        self.assertEqual(response.result, self.valid_result)
        self.assertEqual(response.usage.input_tokens, 137)
        self.assertEqual(response.usage.output_tokens, 83)
        request = client.responses.create.call_args.kwargs
        self.assertEqual(request["model"], self.model_name)
        self.assertEqual(request["instructions"], SYSTEM_INSTRUCTIONS)
        self.assertEqual(request["timeout"], 37)
        self.assertFalse(request["store"])
        self.assertEqual(
            request["text"]["format"],
            {
                "type": "json_schema",
                "name": "buildsight_ai_analysis",
                "schema": AI_RESULT_JSON_SCHEMA,
                "strict": True,
            },
        )
        self.assertIn('"name":"Cedar Ridge"', request["input"])
        self.assertNotIn("gpt-5.6-sol", str(request))

    def test_versioned_prompt_enforces_evidence_and_professional_boundaries(
        self,
    ):
        normalized = " ".join(SYSTEM_INSTRUCTIONS.lower().split())
        for required_term in (
            "frozen opportunity and parcel snapshot",
            "never invent missing parcel",
            "zoning",
            "entitlement",
            "utility",
            "environmental",
            "market",
            "financial",
            "legal",
            "unknown_information",
            "user-entered facts",
            "assumption",
            "verification_notice",
            "engineering",
            "appraisal",
            "lending",
            "investment advice",
            "qualified professionals",
        ):
            with self.subTest(required_term=required_term):
                self.assertIn(required_term, normalized)

    @override_settings(
        OPENAI_API_KEY="",
        OPENAI_PROJECT_ID="",
        OPENAI_ORGANIZATION_ID="",
    )
    @patch("core.ai.openai_provider.OpenAI")
    def test_missing_api_key_fails_closed_without_constructing_client(
        self,
        openai_client,
    ):
        with self.assertRaisesMessage(
            ImproperlyConfigured,
            "OpenAI API credentials are not configured.",
        ):
            OpenAIResponsesProvider()
        openai_client.assert_not_called()

    def test_authentication_failure_is_sanitized(self):
        client = Mock()
        secret = "sk-client-owned-secret"
        client.responses.create.side_effect = self.status_error(
            openai.AuthenticationError,
            401,
            f"Invalid key {secret}",
        )

        with self.assertRaises(AIProviderAuthenticationError) as raised:
            self.analyze(client)

        self.assertNotIn(secret, str(raised.exception))
        self.assertIsNone(raised.exception.__cause__)

    def test_timeout_is_retryable_and_sanitized(self):
        client = Mock()
        request = httpx.Request(
            "POST",
            "https://api.openai.com/v1/responses",
        )
        client.responses.create.side_effect = openai.APITimeoutError(request)

        with self.assertRaises(AIProviderTimeoutError) as raised:
            self.analyze(client)

        self.assertIsNone(raised.exception.__cause__)

    def test_rate_limit_is_retryable_and_sanitized(self):
        client = Mock()
        client.responses.create.side_effect = self.status_error(
            openai.RateLimitError,
            429,
            "Rate limit detail that must not escape",
        )

        with self.assertRaises(AIProviderRateLimitError) as raised:
            self.analyze(client)

        self.assertIsNone(raised.exception.__cause__)

    def test_provider_refusal_is_detected_without_retaining_text(self):
        client = Mock()
        client.responses.create.return_value = self.provider_response(
            output_text="",
            output=[
                SimpleNamespace(
                    content=[
                        SimpleNamespace(
                            type="refusal",
                            refusal="provider refusal detail",
                        )
                    ]
                )
            ],
        )

        with self.assertRaises(AIProviderRefusalError) as raised:
            self.analyze(client)

        self.assertNotIn("provider refusal detail", str(raised.exception))

    def test_unavailable_provider_is_retryable_and_sanitized(self):
        client = Mock()
        client.responses.create.side_effect = self.status_error(
            openai.InternalServerError,
            503,
            "Upstream host detail",
        )

        with self.assertRaises(AIProviderUnavailableError) as raised:
            self.analyze(client)

        self.assertIsNone(raised.exception.__cause__)

    def test_malformed_structured_output_is_rejected(self):
        client = Mock()
        client.responses.create.return_value = self.provider_response(
            output_text=json.dumps({"verdict": "proceed"}),
        )

        with self.assertRaises(AIProviderInvalidOutputError):
            self.analyze(client)

    def test_missing_provider_usage_is_rejected(self):
        client = Mock()
        client.responses.create.return_value = self.provider_response(
            usage=False,
        )

        with self.assertRaises(AIProviderInvalidOutputError):
            self.analyze(client)

    def test_secret_bearing_unexpected_exception_is_not_chained(self):
        client = Mock()
        secret = "sk-secret-in-exception"
        client.responses.create.side_effect = RuntimeError(
            f"{secret}; raw prompt and raw response"
        )

        with self.assertRaises(AIProviderError) as raised:
            self.analyze(client)

        rendered = f"{raised.exception!r} {raised.exception}"
        rendered += "".join(
            traceback.format_exception(raised.exception)
        )
        self.assertNotIn(secret, rendered)
        self.assertNotIn("raw prompt", rendered)
        self.assertIsNone(raised.exception.__cause__)
        self.assertIsNone(raised.exception.__context__)

    @override_settings(
        OPENAI_API_KEY="server-key",
        OPENAI_PROJECT_ID="project-id",
        OPENAI_ORGANIZATION_ID="organization-id",
    )
    @patch("core.ai.openai_provider.OpenAI")
    def test_server_only_account_scope_is_passed_to_sdk(
        self,
        openai_client,
    ):
        OpenAIResponsesProvider()

        openai_client.assert_called_once_with(
            api_key="server-key",
            max_retries=0,
            project="project-id",
            organization="organization-id",
        )

    @override_settings(
        AI_ANALYSIS_ALLOW_TEST_PROVIDERS=False,
        AI_ANALYSIS_PROVIDER_CLASS=(
            "core.tests.ai_providers.DeterministicFakeAIProvider"
        ),
    )
    def test_normal_settings_reject_test_provider_path(self):
        with self.assertRaisesMessage(
            ImproperlyConfigured,
            "Test AI providers are not permitted by normal settings.",
        ):
            get_ai_provider()


@override_settings(
    AI_ANALYSIS_PROVIDER_CLASS=(
        "core.ai.openai_provider.OpenAIResponsesProvider"
    ),
    AI_ANALYSIS_MODEL_NAME="configured-test-model",
    OPENAI_API_KEY="test-only-key",
    OPENAI_PROJECT_ID="",
    OPENAI_ORGANIZATION_ID="",
    AI_ANALYSIS_MONTHLY_RUN_LIMIT=100,
    AI_ANALYSIS_MONTHLY_ESTIMATED_COST_LIMIT_USD=Decimal("100.000000"),
    AI_ANALYSIS_ESTIMATED_COST_PER_RUN_USD=Decimal("0.000000"),
    AI_ANALYSIS_INPUT_COST_PER_MILLION_TOKENS_USD=Decimal("0.000000"),
    AI_ANALYSIS_OUTPUT_COST_PER_MILLION_TOKENS_USD=Decimal("0.000000"),
)
class OpenAIProviderTenantIntegrationTests(TestCase):
    def setUp(self):
        self.owner = verified_user("openai-owner@example.com")
        self.organization = workspace_for(self.owner, "OpenAI Workspace")
        self.opportunity = self.create_opportunity(
            organization=self.organization,
            actor=self.owner,
            name="Authorized Parcel",
            address="10 Tenant Avenue",
        )
        self.other_owner = verified_user("openai-other@example.com")
        self.other_organization = workspace_for(
            self.other_owner,
            "Other OpenAI Workspace",
        )
        self.other_opportunity = self.create_opportunity(
            organization=self.other_organization,
            actor=self.other_owner,
            name="Foreign Secret Parcel",
            address="99 Cross Tenant Road",
        )

    @staticmethod
    def create_opportunity(*, organization, actor, name, address):
        opportunity = Opportunity.objects.create(
            organization=organization,
            name=name,
            description="Frozen customer opportunity",
            current_stage=2,
            created_by=actor,
        )
        Parcel.objects.create(
            opportunity=opportunity,
            address_line1=address,
            city="Austin",
            state="TX",
            postal_code="78701",
            county="Travis",
            parcel_number=f"PID-{organization.pk}",
            lot_size_acres=Decimal("2.0000"),
            asking_price=Decimal("1000000.00"),
            zoning_code="SF-3",
        )
        return opportunity

    @patch("core.ai.openai_provider.OpenAI")
    def test_mocked_openai_receives_only_authorized_tenant_snapshot(
        self,
        openai_client,
    ):
        with self.assertRaises(PermissionDenied):
            create_ai_analysis(
                opportunity=self.other_opportunity,
                actor=self.owner,
                idempotency_key="cross-tenant-blocked",
                enqueue=False,
            )
        self.assertFalse(AIAnalysis.objects.exists())

        valid_result = DeterministicFakeAIProvider().analyze(
            input_snapshot={},
            model_name="test",
            prompt_version="paid-beta-ai-v1",
            schema_version="paid-beta-ai-v1",
            timeout_seconds=5,
        ).result
        client = Mock()
        client.responses.create.return_value = SimpleNamespace(
            output_text=json.dumps(valid_result),
            output=[],
            status="completed",
            incomplete_details=None,
            usage=SimpleNamespace(input_tokens=200, output_tokens=100),
        )
        openai_client.return_value = client

        analysis, created = create_ai_analysis(
            opportunity=self.opportunity,
            actor=self.owner,
            idempotency_key="authorized-analysis",
            enqueue=False,
        )
        self.assertTrue(created)
        job = begin_job_attempt(analysis.job_id)
        execute_ai_analysis_job(job)

        prompt = client.responses.create.call_args.kwargs["input"]
        self.assertIn("Authorized Parcel", prompt)
        self.assertIn("10 Tenant Avenue", prompt)
        self.assertIn(str(self.organization.pk), prompt)
        self.assertNotIn("Foreign Secret Parcel", prompt)
        self.assertNotIn("99 Cross Tenant Road", prompt)
        analysis.refresh_from_db()
        self.assertEqual(analysis.organization, self.organization)
        self.assertEqual(analysis.status, AIAnalysis.Status.COMPLETED)

    @patch("core.ai.openai_provider.OpenAI")
    def test_provider_secret_never_reaches_persisted_or_celery_surfaces(
        self,
        openai_client,
    ):
        secret = "sk-client-secret-that-must-not-escape"
        client = Mock()
        client.responses.create.side_effect = RuntimeError(
            f"{secret}; raw prompt; raw response"
        )
        openai_client.return_value = client
        analysis, _ = create_ai_analysis(
            opportunity=self.opportunity,
            actor=self.owner,
            idempotency_key="secret-sanitization",
            enqueue=False,
        )

        task_result = execute_job.apply(
            args=[str(analysis.job_id)],
            throw=False,
        )

        self.assertTrue(task_result.failed())
        analysis.refresh_from_db()
        analysis.job.refresh_from_db()
        self.assertEqual(analysis.status, AIAnalysis.Status.FAILED)
        self.assertEqual(analysis.safe_error_code, "provider_error")
        self.assertEqual(analysis.job.status, Job.Status.FAILED)
        self.assertIsNone(analysis.result)
        persisted_surfaces = {
            "analysis_error": analysis.safe_error_message,
            "job_error": analysis.job.safe_error_message,
            "celery_result": str(task_result.result),
            "audit": list(
                AuditEvent.objects.filter(
                    organization=self.organization
                ).values("description", "metadata")
            ),
            "notifications": list(
                Notification.objects.filter(
                    organization=self.organization
                ).values("title", "message")
            ),
        }
        rendered = json.dumps(persisted_surfaces, default=str)
        self.assertNotIn(secret, rendered)
        self.assertNotIn("raw prompt", rendered)
        self.assertNotIn("raw response", rendered)
