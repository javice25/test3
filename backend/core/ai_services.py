import hashlib
import json
import uuid
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Max, Sum
from django.utils import timezone
from django.utils.module_loading import import_string

from .ai import (
    AIProvider,
    AIProviderError,
    AIProviderInvalidOutputError,
    AIProviderRateLimitError,
    AIProviderRefusalError,
    AIProviderResponse,
    AIProviderTimeoutError,
    AIProviderUnavailableError,
)
from .ai.schema import validate_ai_result
from .job_services import (
    IdempotencyConflict,
    JobStateConflict,
    NonRetryableJobError,
    RetryableJobError,
    cancel_job,
    complete_job,
    create_job,
    update_job_progress,
)
from .models import (
    AIAnalysis,
    Job,
    Membership,
    Opportunity,
    Organization,
    Parcel,
    StageRecord,
)
from .services import record_audit

SNAPSHOT_SCHEMA_VERSION = 1
MONEY_QUANTUM = Decimal("0.000001")
MAX_STORED_COST = Decimal("99999999.999999")
MILLION = Decimal("1000000")

OPPORTUNITY_INPUT_FIELDS = ("name", "description")
PARCEL_INPUT_FIELDS = (
    "address_line1",
    "address_line2",
    "city",
    "state",
    "postal_code",
    "county",
    "parcel_number",
    "country",
    "lot_size_acres",
    "asking_price",
    "latitude",
    "longitude",
    "zoning_code",
    "notes",
)


class AIAnalysisConflict(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


class AIAnalysisLimitExceeded(AIAnalysisConflict):
    pass


def _json_value(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return {
            str(key): _json_value(nested)
            for key, nested in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def _canonical_json(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )


def _sha256(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def build_ai_input_snapshot(opportunity):
    try:
        parcel = opportunity.parcel
    except Opportunity.parcel.RelatedObjectDoesNotExist as exc:
        raise AIAnalysisConflict(
            "parcel_required",
            "Complete the manual parcel record before running analysis.",
        ) from exc

    snapshot = {
        "snapshot_schema_version": SNAPSHOT_SCHEMA_VERSION,
        "organization_id": str(opportunity.organization_id),
        "opportunity_id": str(opportunity.pk),
        "opportunity": {
            field: _json_value(getattr(opportunity, field))
            for field in OPPORTUNITY_INPUT_FIELDS
        },
        "parcel": {
            field: _json_value(getattr(parcel, field))
            for field in PARCEL_INPUT_FIELDS
        },
    }
    encoded = _canonical_json(snapshot).encode("utf-8")
    if len(encoded) > settings.AI_ANALYSIS_MAX_SNAPSHOT_BYTES:
        raise AIAnalysisConflict(
            "analysis_input_too_large",
            "The opportunity and parcel input is too large to analyze.",
        )
    return snapshot


def ai_input_hash(snapshot):
    return _sha256(_canonical_json(snapshot))


def current_ai_input_hash(opportunity):
    current = (
        Opportunity.objects.select_related("parcel")
        .only(
            "id",
            "organization_id",
            *OPPORTUNITY_INPUT_FIELDS,
            *[f"parcel__{field}" for field in PARCEL_INPUT_FIELDS],
        )
        .get(pk=opportunity.pk)
    )
    return ai_input_hash(build_ai_input_snapshot(current))


def ai_analysis_matches_current_inputs(analysis):
    try:
        return analysis.input_hash == current_ai_input_hash(analysis.opportunity)
    except (Opportunity.DoesNotExist, AIAnalysisConflict):
        return False


def _analysis_request_fingerprint(
    *,
    opportunity,
    input_hash,
    source_analysis,
):
    request_identity = {
        "opportunity_id": str(opportunity.pk),
        "input_hash": input_hash,
        "source_analysis_id": (
            str(source_analysis.pk) if source_analysis is not None else None
        ),
        "provider_class": settings.AI_ANALYSIS_PROVIDER_CLASS,
        "model_name": settings.AI_ANALYSIS_MODEL_NAME,
        "prompt_version": settings.AI_ANALYSIS_PROMPT_VERSION,
        "schema_version": settings.AI_ANALYSIS_SCHEMA_VERSION,
    }
    return _sha256(_canonical_json(request_identity))


def _ensure_analysis_role(*, organization, actor):
    if not actor or not actor.is_authenticated:
        raise PermissionDenied("Authentication is required.")
    if not Membership.objects.filter(
        organization=organization,
        user=actor,
        role__in={
            Membership.Role.OWNER,
            Membership.Role.TEAM_MEMBER,
        },
    ).exists():
        raise PermissionDenied(
            "Your workspace role cannot run or cancel AI analysis."
        )


def _ensure_analysis_stage_current(opportunity):
    if (
        opportunity.status != Opportunity.Status.ACTIVE
        or opportunity.current_stage != 2
    ):
        raise AIAnalysisConflict(
            "analysis_stage_not_current",
            "AI analysis can only run while Feasibility & Due Diligence is the current stage.",
        )
    stage = StageRecord.objects.select_for_update().get(
        opportunity=opportunity,
        sequence=2,
    )
    if (
        stage.key != "analyze_with_ai"
        or stage.status != StageRecord.Status.CURRENT
    ):
        raise AIAnalysisConflict(
            "analysis_stage_not_current",
            "AI analysis can only run while Feasibility & Due Diligence is the current stage.",
        )
    return stage


def _period_bounds(now=None):
    now = now or timezone.now()
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


def _cost_string(value):
    return format(Decimal(value).quantize(MONEY_QUANTUM), "f")


def ai_usage_summary(*, organization):
    period_start, period_end = _period_bounds()
    analyses = AIAnalysis.objects.filter(
        organization=organization,
        created_at__gte=period_start,
        created_at__lt=period_end,
    )
    runs_used = analyses.count()
    cost_used = (
        analyses.aggregate(total=Sum("estimated_cost_usd"))["total"]
        or Decimal("0")
    ).quantize(MONEY_QUANTUM)
    run_limit = settings.AI_ANALYSIS_MONTHLY_RUN_LIMIT
    cost_limit = Decimal(
        settings.AI_ANALYSIS_MONTHLY_ESTIMATED_COST_LIMIT_USD
    ).quantize(MONEY_QUANTUM)
    return {
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "runs_used": runs_used,
        "run_limit": run_limit,
        "runs_remaining": max(run_limit - runs_used, 0),
        "estimated_cost_usd": _cost_string(cost_used),
        "estimated_cost_limit_usd": _cost_string(cost_limit),
        "estimated_cost_remaining_usd": _cost_string(
            max(cost_limit - cost_used, Decimal("0"))
        ),
    }


def _enforce_usage_limits(organization):
    usage = ai_usage_summary(organization=organization)
    if usage["runs_used"] >= usage["run_limit"]:
        raise AIAnalysisLimitExceeded(
            "monthly_analysis_limit_reached",
            "This workspace has reached its monthly AI analysis run limit.",
        )
    current_cost = Decimal(usage["estimated_cost_usd"])
    cost_limit = Decimal(usage["estimated_cost_limit_usd"])
    reserved_cost = Decimal(
        settings.AI_ANALYSIS_ESTIMATED_COST_PER_RUN_USD
    )
    if current_cost + reserved_cost > cost_limit:
        raise AIAnalysisLimitExceeded(
            "monthly_analysis_cost_limit_reached",
            "This workspace has reached its monthly AI analysis cost limit.",
        )


def create_ai_analysis(
    *,
    opportunity,
    actor,
    idempotency_key,
    enqueue=True,
    source_analysis=None,
):
    if not getattr(settings, "AI_ANALYSIS_ENABLED", True):
        raise AIAnalysisConflict(
            "ai_analysis_disabled",
            "AI analysis is disabled in this environment.",
        )
    normalized_key = str(idempotency_key or "").strip()
    if not normalized_key:
        raise ValidationError(
            {"idempotency_key": "Provide a non-empty idempotency key."}
        )
    if len(normalized_key) > 255:
        raise ValidationError(
            {"idempotency_key": "Ensure this value has at most 255 characters."}
        )
    _ensure_analysis_role(
        organization=opportunity.organization,
        actor=actor,
    )

    with transaction.atomic():
        organization = Organization.objects.select_for_update().get(
            pk=opportunity.organization_id
        )
        locked_opportunity = (
            Opportunity.objects.select_for_update(of=("self",))
            .select_related("parcel")
            .get(pk=opportunity.pk, organization=organization)
        )
        snapshot = build_ai_input_snapshot(locked_opportunity)
        input_digest = ai_input_hash(snapshot)
        fingerprint = _analysis_request_fingerprint(
            opportunity=locked_opportunity,
            input_hash=input_digest,
            source_analysis=source_analysis,
        )
        existing = (
            AIAnalysis.objects.select_for_update()
            .filter(
                organization=organization,
                idempotency_key=normalized_key,
            )
            .first()
        )
        if existing:
            if existing.request_fingerprint != fingerprint:
                raise AIAnalysisConflict(
                    "idempotency_conflict",
                    "This idempotency key was already used for a different request.",
                )
            return existing, False

        _ensure_analysis_stage_current(locked_opportunity)
        if source_analysis is not None:
            try:
                source_analysis = AIAnalysis.objects.select_for_update().get(
                    pk=source_analysis.pk,
                    organization=organization,
                    opportunity=locked_opportunity,
                )
            except AIAnalysis.DoesNotExist as exc:
                raise AIAnalysisConflict(
                    "source_analysis_not_found",
                    "The source analysis is not available in this workspace.",
                ) from exc
        _enforce_usage_limits(organization)

        next_version = (
            AIAnalysis.objects.filter(opportunity=locked_opportunity).aggregate(
                highest=Max("version")
            )["highest"]
            or 0
        ) + 1
        analysis = AIAnalysis(
            id=uuid.uuid4(),
            organization=organization,
            opportunity=locked_opportunity,
            version=next_version,
            source_analysis=source_analysis,
            idempotency_key=normalized_key,
            request_fingerprint=fingerprint,
            input_snapshot=snapshot,
            input_hash=input_digest,
            provider="pending",
            model_name=settings.AI_ANALYSIS_MODEL_NAME,
            prompt_version=settings.AI_ANALYSIS_PROMPT_VERSION,
            schema_version=settings.AI_ANALYSIS_SCHEMA_VERSION,
            estimated_cost_usd=Decimal(
                settings.AI_ANALYSIS_ESTIMATED_COST_PER_RUN_USD
            ).quantize(MONEY_QUANTUM),
            created_by=actor,
        )
        try:
            provider = get_ai_provider()
            analysis.provider = provider.provider_name
            job, _ = create_job(
                organization=organization,
                actor=actor,
                job_type=Job.Type.AI_ANALYSIS,
                idempotency_key=normalized_key,
                related_resource_type="ai_analysis",
                related_resource_id=str(analysis.pk),
                enqueue=enqueue,
            )
        except IdempotencyConflict as exc:
            raise AIAnalysisConflict(exc.code, exc.message) from exc
        analysis.job = job
        analysis.save(force_insert=True)
        record_audit(
            organization=organization,
            actor=actor,
            event_type="ai_analysis.queued",
            target=analysis,
            description=f"AI analysis version {analysis.version} queued.",
            metadata={
                "opportunity_id": str(locked_opportunity.pk),
                "version": analysis.version,
                "provider": analysis.provider,
                "model": analysis.model_name,
                "prompt_version": analysis.prompt_version,
                "schema_version": analysis.schema_version,
                "job_id": str(job.pk),
            },
        )
    return analysis, True


def retry_ai_analysis(
    *,
    analysis,
    actor,
    idempotency_key,
    enqueue=True,
):
    _ensure_analysis_role(
        organization=analysis.organization,
        actor=actor,
    )
    if analysis.status not in {
        AIAnalysis.Status.COMPLETED,
        AIAnalysis.Status.FAILED,
        AIAnalysis.Status.CANCELLED,
    }:
        raise AIAnalysisConflict(
            "analysis_not_retryable",
            "Only a completed, failed, or cancelled analysis can be rerun.",
        )
    return create_ai_analysis(
        opportunity=analysis.opportunity,
        actor=actor,
        idempotency_key=idempotency_key,
        enqueue=enqueue,
        source_analysis=analysis,
    )


def get_ai_provider():
    if not getattr(settings, "AI_ANALYSIS_ENABLED", True):
        raise ImproperlyConfigured(
            "AI analysis is disabled in this environment."
        )
    provider_path = str(
        getattr(settings, "AI_ANALYSIS_PROVIDER_CLASS", "") or ""
    ).strip()
    if not provider_path:
        raise ImproperlyConfigured(
            "AI_ANALYSIS_PROVIDER_CLASS is required."
        )
    if (
        not getattr(settings, "AI_ANALYSIS_ALLOW_TEST_PROVIDERS", False)
        and provider_path
        != settings.AI_ANALYSIS_PRODUCTION_PROVIDER_CLASS
    ):
        raise ImproperlyConfigured(
            "Test AI providers are not permitted by normal settings."
        )
    provider_load_failed = False
    try:
        provider_class = import_string(provider_path)
        provider = provider_class()
    except Exception:
        provider_load_failed = True
        provider = None
    if provider_load_failed:
        raise ImproperlyConfigured(
            "AI_ANALYSIS_PROVIDER_CLASS could not be loaded."
        )
    if (
        not isinstance(provider, AIProvider)
        or not isinstance(provider.provider_name, str)
        or not provider.provider_name.strip()
    ):
        raise ImproperlyConfigured(
            "AI_ANALYSIS_PROVIDER_CLASS must implement the provider interface."
        )
    return provider


def _transition_analysis_running(analysis_id):
    with transaction.atomic():
        analysis = (
            AIAnalysis.objects.select_for_update(of=("self",))
            .select_related("job", "opportunity")
            .get(pk=analysis_id)
        )
        if analysis.status == AIAnalysis.Status.CANCELLED:
            return analysis
        if analysis.status not in {
            AIAnalysis.Status.QUEUED,
            AIAnalysis.Status.RUNNING,
        }:
            raise NonRetryableJobError(
                "invalid_analysis_state",
                "The AI analysis is not in a runnable state.",
            )
        if analysis.status == AIAnalysis.Status.QUEUED:
            analysis.status = AIAnalysis.Status.RUNNING
            analysis.started_at = analysis.started_at or timezone.now()
            analysis.safe_error_code = ""
            analysis.safe_error_message = ""
            analysis.save(
                update_fields=[
                    "status",
                    "started_at",
                    "safe_error_code",
                    "safe_error_message",
                    "updated_at",
                ]
            )
            record_audit(
                organization=analysis.organization,
                actor=None,
                event_type="ai_analysis.running",
                target=analysis,
                description=f"AI analysis version {analysis.version} started.",
                metadata={
                    "opportunity_id": str(analysis.opportunity_id),
                    "version": analysis.version,
                    "job_id": str(analysis.job_id),
                },
            )
        return analysis


def _provider_failure(error):
    if isinstance(
        error,
        (
            AIProviderTimeoutError,
            AIProviderRateLimitError,
            AIProviderUnavailableError,
        ),
    ):
        return RetryableJobError(error.code, error.safe_message)
    if isinstance(
        error,
        (AIProviderRefusalError, AIProviderInvalidOutputError),
    ):
        return NonRetryableJobError(error.code, error.safe_message)
    if isinstance(error, AIProviderError):
        return NonRetryableJobError(error.code, error.safe_message)
    return NonRetryableJobError(
        "provider_failure",
        "The analysis provider could not complete the request.",
    )


def _estimated_cost(usage):
    input_tokens = Decimal(usage["input_tokens"])
    output_tokens = Decimal(usage["output_tokens"])
    cost = (
        Decimal(settings.AI_ANALYSIS_ESTIMATED_COST_PER_RUN_USD)
        + (
            input_tokens
            * Decimal(
                settings.AI_ANALYSIS_INPUT_COST_PER_MILLION_TOKENS_USD
            )
            / MILLION
        )
        + (
            output_tokens
            * Decimal(
                settings.AI_ANALYSIS_OUTPUT_COST_PER_MILLION_TOKENS_USD
            )
            / MILLION
        )
    )
    if not cost.is_finite() or cost < 0 or cost > MAX_STORED_COST:
        raise AIProviderInvalidOutputError()
    return cost.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def _record_actual_usage_and_check_limit(
    *,
    analysis_id,
    organization_id,
    usage,
    estimated_cost,
):
    with transaction.atomic():
        organization = Organization.objects.select_for_update().get(
            pk=organization_id
        )
        analysis = AIAnalysis.objects.select_for_update().get(pk=analysis_id)
        period_start, period_end = _period_bounds()
        other_cost = (
            AIAnalysis.objects.filter(
                organization=organization,
                created_at__gte=period_start,
                created_at__lt=period_end,
            )
            .exclude(pk=analysis.pk)
            .aggregate(total=Sum("estimated_cost_usd"))["total"]
            or Decimal("0")
        )
        analysis.usage = usage
        analysis.estimated_cost_usd = estimated_cost
        analysis.save(
            update_fields=[
                "usage",
                "estimated_cost_usd",
                "updated_at",
            ]
        )
        cost_limit = Decimal(
            settings.AI_ANALYSIS_MONTHLY_ESTIMATED_COST_LIMIT_USD
        )
        return other_cost + estimated_cost > cost_limit


def _job_is_cancelled(job_id):
    return Job.objects.filter(
        pk=job_id,
        status=Job.Status.CANCELLED,
    ).exists()


def execute_ai_analysis_job(job):
    if not getattr(settings, "AI_ANALYSIS_ENABLED", True):
        raise NonRetryableJobError(
            "ai_analysis_disabled",
            "AI analysis is disabled in this environment.",
        )
    try:
        analysis = AIAnalysis.objects.select_related("opportunity").get(job=job)
    except AIAnalysis.DoesNotExist as exc:
        raise NonRetryableJobError(
            "analysis_not_found",
            "The AI analysis request could not be found.",
        ) from exc

    analysis = _transition_analysis_running(analysis.pk)
    if analysis.status == AIAnalysis.Status.CANCELLED:
        return analysis
    update_job_progress(job.pk, 15)

    try:
        provider = get_ai_provider()
        if provider.provider_name != analysis.provider:
            raise ImproperlyConfigured(
                "The configured provider does not match the queued analysis."
            )
        response = provider.analyze(
            input_snapshot=analysis.input_snapshot,
            model_name=analysis.model_name,
            prompt_version=analysis.prompt_version,
            schema_version=analysis.schema_version,
            timeout_seconds=settings.AI_ANALYSIS_TIMEOUT_SECONDS,
        )
        if not isinstance(response, AIProviderResponse):
            raise AIProviderInvalidOutputError()
    except Exception as error:
        raise _provider_failure(error) from None

    if _job_is_cancelled(job.pk):
        return cancel_ai_analysis_for_job(job=job, actor=None)

    with transaction.atomic():
        analysis = AIAnalysis.objects.select_for_update().get(pk=analysis.pk)
        if analysis.status == AIAnalysis.Status.CANCELLED:
            return analysis
        if analysis.status != AIAnalysis.Status.RUNNING:
            raise NonRetryableJobError(
                "invalid_analysis_state",
                "The AI analysis is not in a valid state.",
            )
        analysis.status = AIAnalysis.Status.VALIDATING
        analysis.validating_at = timezone.now()
        analysis.save(
            update_fields=["status", "validating_at", "updated_at"]
        )
    update_job_progress(job.pk, 75)

    try:
        normalized_result = validate_ai_result(response.result)
        usage = response.usage.as_dict()
        estimated_cost = _estimated_cost(usage)
    except Exception as error:
        raise _provider_failure(error) from None

    if _job_is_cancelled(job.pk):
        return cancel_ai_analysis_for_job(job=job, actor=None)

    if _record_actual_usage_and_check_limit(
        analysis_id=analysis.pk,
        organization_id=analysis.organization_id,
        usage=usage,
        estimated_cost=estimated_cost,
    ):
        raise NonRetryableJobError(
            "monthly_analysis_cost_limit_reached",
            "This workspace has reached its monthly AI analysis cost limit.",
        )

    with transaction.atomic():
        organization = Organization.objects.select_for_update().get(
            pk=analysis.organization_id
        )
        locked_job = Job.objects.select_for_update().get(pk=job.pk)
        opportunity = Opportunity.objects.select_for_update().get(
            pk=analysis.opportunity_id
        )
        analysis = (
            AIAnalysis.objects.select_for_update()
            .select_related("created_by")
            .get(pk=analysis.pk)
        )
        if (
            analysis.status == AIAnalysis.Status.CANCELLED
            or locked_job.status == Job.Status.CANCELLED
        ):
            if analysis.status != AIAnalysis.Status.CANCELLED:
                analysis.status = AIAnalysis.Status.CANCELLED
                analysis.cancelled_at = timezone.now()
                analysis.safe_error_code = "analysis_cancelled"
                analysis.safe_error_message = "The analysis was cancelled."
                analysis.save(
                    update_fields=[
                        "status",
                        "cancelled_at",
                        "safe_error_code",
                        "safe_error_message",
                        "updated_at",
                    ]
                )
            return analysis
        if analysis.status != AIAnalysis.Status.VALIDATING:
            raise NonRetryableJobError(
                "invalid_analysis_state",
                "The AI analysis is not in a valid state.",
            )
        try:
            locked_parcel = Parcel.objects.select_for_update().get(
                opportunity=opportunity
            )
            opportunity._state.fields_cache["parcel"] = locked_parcel
            input_is_current = (
                analysis.input_hash
                == ai_input_hash(build_ai_input_snapshot(opportunity))
            )
        except (Parcel.DoesNotExist, AIAnalysisConflict):
            input_is_current = False
        previous_analysis_id = opportunity.selected_ai_analysis_id
        analysis.status = AIAnalysis.Status.COMPLETED
        analysis.result = normalized_result
        analysis.result_hash = _sha256(_canonical_json(normalized_result))
        analysis.usage = usage
        analysis.estimated_cost_usd = estimated_cost
        analysis.completed_at = timezone.now()
        analysis.safe_error_code = ""
        analysis.safe_error_message = ""
        analysis.save(
            update_fields=[
                "status",
                "result",
                "result_hash",
                "usage",
                "estimated_cost_usd",
                "completed_at",
                "safe_error_code",
                "safe_error_message",
                "updated_at",
            ]
        )
        if input_is_current:
            opportunity.selected_ai_analysis = analysis
            opportunity.save(
                update_fields=["selected_ai_analysis", "updated_at"]
            )

        if (
            input_is_current
            and previous_analysis_id != analysis.id
        ):
            from .approval_services import stale_material_approvals

            stale_material_approvals(
                opportunity,
                actor=analysis.created_by,
                changed_fields=["selected_ai_analysis"],
            )
        record_audit(
            organization=analysis.organization,
            actor=None,
            event_type="ai_analysis.completed",
            target=analysis,
            description=f"AI analysis version {analysis.version} completed.",
            metadata={
                "opportunity_id": str(analysis.opportunity_id),
                "version": analysis.version,
                "provider": analysis.provider,
                "model": analysis.model_name,
                "prompt_version": analysis.prompt_version,
                "schema_version": analysis.schema_version,
                "usage": usage,
                "estimated_cost_usd": _cost_string(estimated_cost),
                "job_id": str(analysis.job_id),
                "selected": input_is_current,
            },
        )
        from .collaboration_services import schedule_ai_result_notification

        schedule_ai_result_notification(analysis)
        update_job_progress(job.pk, 95)
        complete_job(job.pk)
    return analysis


def sync_ai_analysis_retry(*, job, code, message, will_retry):
    try:
        analysis = AIAnalysis.objects.get(job=job)
    except AIAnalysis.DoesNotExist:
        return None
    with transaction.atomic():
        analysis = AIAnalysis.objects.select_for_update().get(pk=analysis.pk)
        if analysis.status == AIAnalysis.Status.CANCELLED:
            return analysis
        if analysis.status in {
            AIAnalysis.Status.COMPLETED,
            AIAnalysis.Status.FAILED,
        }:
            return analysis
        if will_retry:
            analysis.status = AIAnalysis.Status.QUEUED
            analysis.safe_error_code = str(code)[:100]
            analysis.safe_error_message = str(message)[:500]
            event_type = "ai_analysis.retry"
            description = f"AI analysis version {analysis.version} queued for retry."
            update_fields = [
                "status",
                "safe_error_code",
                "safe_error_message",
                "updated_at",
            ]
        else:
            analysis.status = AIAnalysis.Status.FAILED
            analysis.failed_at = timezone.now()
            analysis.safe_error_code = str(code)[:100]
            analysis.safe_error_message = str(message)[:500]
            event_type = "ai_analysis.failed"
            description = f"AI analysis version {analysis.version} failed."
            update_fields = [
                "status",
                "failed_at",
                "safe_error_code",
                "safe_error_message",
                "updated_at",
            ]
        analysis.save(update_fields=update_fields)
        record_audit(
            organization=analysis.organization,
            actor=None,
            event_type=event_type,
            target=analysis,
            description=description,
            metadata={
                "opportunity_id": str(analysis.opportunity_id),
                "version": analysis.version,
                "error_code": analysis.safe_error_code,
                "job_id": str(job.pk),
            },
        )
        if not will_retry:
            from .collaboration_services import schedule_ai_result_notification

            schedule_ai_result_notification(analysis)
        return analysis


def fail_ai_analysis_for_job(*, job, code, message):
    return sync_ai_analysis_retry(
        job=job,
        code=code,
        message=message,
        will_retry=False,
    )


def cancel_ai_analysis_for_job(*, job, actor):
    try:
        analysis = AIAnalysis.objects.get(job=job)
    except AIAnalysis.DoesNotExist:
        return None
    with transaction.atomic():
        analysis = AIAnalysis.objects.select_for_update().get(pk=analysis.pk)
        if analysis.status == AIAnalysis.Status.CANCELLED:
            return analysis
        if analysis.status in {
            AIAnalysis.Status.COMPLETED,
            AIAnalysis.Status.FAILED,
        }:
            return analysis
        analysis.status = AIAnalysis.Status.CANCELLED
        analysis.cancelled_at = timezone.now()
        analysis.safe_error_code = "analysis_cancelled"
        analysis.safe_error_message = "The analysis was cancelled."
        analysis.save(
            update_fields=[
                "status",
                "cancelled_at",
                "safe_error_code",
                "safe_error_message",
                "updated_at",
            ]
        )
        record_audit(
            organization=analysis.organization,
            actor=actor,
            event_type="ai_analysis.cancelled",
            target=analysis,
            description=f"AI analysis version {analysis.version} cancelled.",
            metadata={
                "opportunity_id": str(analysis.opportunity_id),
                "version": analysis.version,
                "job_id": str(job.pk),
            },
        )
        return analysis


def cancel_ai_analysis(*, analysis, actor):
    _ensure_analysis_role(
        organization=analysis.organization,
        actor=actor,
    )
    if analysis.status == AIAnalysis.Status.CANCELLED:
        return analysis
    if analysis.status in {
        AIAnalysis.Status.COMPLETED,
        AIAnalysis.Status.FAILED,
    }:
        raise AIAnalysisConflict(
            "analysis_not_cancellable",
            "Completed or failed analyses cannot be cancelled.",
        )
    if not analysis.job_id:
        raise AIAnalysisConflict(
            "analysis_job_unavailable",
            "The analysis job is no longer available for cancellation.",
        )
    try:
        job = cancel_job(job=analysis.job, actor=actor)
    except JobStateConflict as exc:
        raise AIAnalysisConflict(exc.code, exc.message) from exc
    cancelled = cancel_ai_analysis_for_job(job=job, actor=actor)
    return cancelled or analysis
