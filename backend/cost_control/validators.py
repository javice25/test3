from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator


validate_currency_code = RegexValidator(
    regex=r"^[A-Za-z]{3}$",
    message="Enter a three-letter currency code.",
)


def validate_iana_timezone(value):
    try:
        ZoneInfo(value)
    except (TypeError, ValueError, ZoneInfoNotFoundError) as exc:
        raise ValidationError("Enter a valid IANA time zone.") from exc
