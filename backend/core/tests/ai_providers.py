import json
from math import ceil

from core.ai import AIProvider, AIProviderResponse, AIProviderUsage
from core.ai.schema import UNVERIFIED_NOTICE


class DeterministicFakeAIProvider(AIProvider):
    provider_name = "deterministic_fake"

    def analyze(
        self,
        *,
        input_snapshot,
        model_name,
        prompt_version,
        schema_version,
        timeout_seconds,
    ):
        parcel = input_snapshot.get("parcel") or {}
        address = ", ".join(
            item
            for item in (
                parcel.get("address_line1"),
                parcel.get("city"),
                parcel.get("state"),
            )
            if item
        )
        result = {
            "verdict": "insufficient_information",
            "executive_summary": (
                f"The user-entered parcel data for {address or 'this opportunity'} "
                "is saved, but independent diligence is required before a "
                "development decision."
            ),
            "estimated_yield": {
                "minimum_units": None,
                "maximum_units": None,
                "basis": (
                    "No verified zoning, density, entitlement, or site-capacity "
                    "evidence was supplied."
                ),
            },
            "assumptions": [
                "Assumption: User-entered parcel information is accurate as entered.",
                "Assumption: No external data source has been consulted.",
            ],
            "unknown_information": [
                "Zoning requirements have not been independently verified.",
                "Title and ownership have not been independently verified.",
                "Market demand and pricing have not been independently verified.",
                "Legal constraints have not been independently verified.",
                "Regulatory and permitting requirements have not been independently verified.",
            ],
            "market_considerations": [
                "No verified comparable sales, rents, absorption, or inventory data was provided."
            ],
            "risks": [
                {
                    "risk": "The entered parcel facts may be incomplete or inaccurate.",
                    "severity": "high",
                    "basis": "The analysis uses only user-entered data.",
                },
                {
                    "risk": "Development yield cannot be supported from the current record.",
                    "severity": "high",
                    "basis": "Verified zoning and site constraints are unavailable.",
                },
            ],
            "mitigations": [
                "Obtain independent zoning, title, survey, environmental, and utility diligence.",
                "Have qualified professionals validate market and regulatory assumptions.",
            ],
            "recommended_next_actions": [
                "Verify parcel identity and ownership.",
                "Obtain a written zoning and entitlement review.",
                "Complete site, utility, environmental, legal, and market diligence.",
            ],
            "verification_notice": UNVERIFIED_NOTICE,
        }
        input_size = len(
            json.dumps(input_snapshot, sort_keys=True, separators=(",", ":"))
        )
        output_size = len(
            json.dumps(result, sort_keys=True, separators=(",", ":"))
        )
        return AIProviderResponse(
            result=result,
            usage=AIProviderUsage(
                input_tokens=max(1, ceil(input_size / 4)),
                output_tokens=max(1, ceil(output_size / 4)),
            ),
        )
