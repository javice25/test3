import json

from .base import AIProviderInvalidOutputError

UNVERIFIED_NOTICE = (
    "Zoning, title, market, legal, and regulatory information has not been "
    "independently verified."
)
VERDICTS = {
    "proceed",
    "proceed_with_conditions",
    "do_not_proceed",
    "insufficient_information",
}
SEVERITIES = {"low", "medium", "high"}
RESULT_KEYS = {
    "verdict",
    "executive_summary",
    "estimated_yield",
    "assumptions",
    "unknown_information",
    "market_considerations",
    "risks",
    "mitigations",
    "recommended_next_actions",
    "verification_notice",
}
ESTIMATED_YIELD_KEYS = {"minimum_units", "maximum_units", "basis"}
RISK_KEYS = {"risk", "severity", "basis"}

AI_RESULT_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {
            "type": "string",
            "enum": sorted(VERDICTS),
        },
        "executive_summary": {"type": "string"},
        "estimated_yield": {
            "type": "object",
            "properties": {
                "minimum_units": {
                    "type": ["integer", "null"],
                    "minimum": 0,
                },
                "maximum_units": {
                    "type": ["integer", "null"],
                    "minimum": 0,
                },
                "basis": {"type": "string"},
            },
            "required": sorted(ESTIMATED_YIELD_KEYS),
            "additionalProperties": False,
        },
        "assumptions": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 1,
        },
        "unknown_information": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 1,
        },
        "market_considerations": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 1,
        },
        "risks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "risk": {"type": "string"},
                    "severity": {
                        "type": "string",
                        "enum": sorted(SEVERITIES),
                    },
                    "basis": {"type": "string"},
                },
                "required": sorted(RISK_KEYS),
                "additionalProperties": False,
            },
            "minItems": 1,
        },
        "mitigations": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 1,
        },
        "recommended_next_actions": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 1,
        },
        "verification_notice": {
            "type": "string",
            "enum": [UNVERIFIED_NOTICE],
        },
    },
    "required": sorted(RESULT_KEYS),
    "additionalProperties": False,
}


def _nonblank_string(value):
    return isinstance(value, str) and bool(value.strip())


def _validate_string_list(value):
    if not isinstance(value, list) or not value:
        raise AIProviderInvalidOutputError()
    if not all(_nonblank_string(item) for item in value):
        raise AIProviderInvalidOutputError()


def validate_ai_result(value):
    if not isinstance(value, dict) or set(value) != RESULT_KEYS:
        raise AIProviderInvalidOutputError()
    if (
        not _nonblank_string(value["verdict"])
        or value["verdict"] not in VERDICTS
    ):
        raise AIProviderInvalidOutputError()
    if not _nonblank_string(value["executive_summary"]):
        raise AIProviderInvalidOutputError()
    if value["verification_notice"] != UNVERIFIED_NOTICE:
        raise AIProviderInvalidOutputError()

    estimated_yield = value["estimated_yield"]
    if (
        not isinstance(estimated_yield, dict)
        or set(estimated_yield) != ESTIMATED_YIELD_KEYS
        or not _nonblank_string(estimated_yield["basis"])
    ):
        raise AIProviderInvalidOutputError()
    minimum = estimated_yield["minimum_units"]
    maximum = estimated_yield["maximum_units"]
    for units in (minimum, maximum):
        if units is not None and (
            isinstance(units, bool)
            or not isinstance(units, int)
            or units < 0
        ):
            raise AIProviderInvalidOutputError()
    if minimum is not None and maximum is not None and minimum > maximum:
        raise AIProviderInvalidOutputError()

    for key in (
        "assumptions",
        "unknown_information",
        "market_considerations",
        "mitigations",
        "recommended_next_actions",
    ):
        _validate_string_list(value[key])

    unknown_text = " ".join(value["unknown_information"]).lower()
    for required_gap in ("zoning", "title", "market", "legal", "regulatory"):
        if required_gap not in unknown_text:
            raise AIProviderInvalidOutputError()

    risks = value["risks"]
    if not isinstance(risks, list) or not risks:
        raise AIProviderInvalidOutputError()
    for risk in risks:
        if not isinstance(risk, dict) or set(risk) != RISK_KEYS:
            raise AIProviderInvalidOutputError()
        if (
            not _nonblank_string(risk["risk"])
            or not _nonblank_string(risk["severity"])
            or risk["severity"] not in SEVERITIES
            or not _nonblank_string(risk["basis"])
        ):
            raise AIProviderInvalidOutputError()

    return json.loads(json.dumps(value, sort_keys=True))
