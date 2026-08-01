from decimal import Decimal, InvalidOperation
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


def validate_nonnegative_finite_decimal(value):
    """Reject negative and non-finite money values at the model boundary."""

    if value is None:
        return
    try:
        decimal_value = value if isinstance(value, Decimal) else Decimal(value)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError("Enter a valid monetary amount.") from exc
    if not decimal_value.is_finite():
        raise ValidationError("Monetary amounts must be finite.")
    if decimal_value < Decimal("0.00"):
        raise ValidationError("Monetary amounts cannot be negative.")
