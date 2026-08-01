from uuid import UUID

from rest_framework import filters, serializers
from rest_framework.exceptions import NotFound


class StrictOrderingFilter(filters.OrderingFilter):
    """Reject unsupported ordering rather than silently falling back."""

    def get_ordering(self, request, queryset, view):
        raw_ordering = request.query_params.get(self.ordering_param)
        if not raw_ordering:
            return self.get_default_ordering(view)
        requested = [
            item.strip() for item in raw_ordering.split(",") if item.strip()
        ]
        if not requested:
            raise serializers.ValidationError(
                {"ordering": "Choose at least one ordering field."}
            )
        valid = self.remove_invalid_fields(
            queryset,
            requested,
            view,
            request,
        )
        if valid != requested:
            invalid = [
                item for item in requested if item not in set(valid)
            ]
            raise serializers.ValidationError(
                {
                    "ordering": (
                        "Unsupported ordering field: "
                        f"{invalid[0].lstrip('-')}."
                    )
                }
            )
        return valid


def parse_boolean(value, *, field_name):
    normalized = str(value).strip().lower()
    if normalized == "true":
        return True
    if normalized == "false":
        return False
    raise serializers.ValidationError(
        {field_name: "Use true or false."}
    )


def parse_uuid(value, *, field_name):
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        raise serializers.ValidationError(
            {field_name: "Enter a valid identifier."}
        ) from None


def scoped_lookup(queryset, value, *, field_name, detail):
    object_id = parse_uuid(value, field_name=field_name)
    instance = queryset.filter(pk=object_id).first()
    if instance is None:
        raise NotFound(detail)
    return instance


def validate_choice(value, *, choices, field_name):
    allowed = {item for item, _label in choices}
    if value not in allowed:
        raise serializers.ValidationError(
            {field_name: f"Select a valid {field_name.replace('_', ' ')}."}
        )
    return value


def validate_search(request, *, max_length=200):
    value = request.query_params.get("search")
    if value is not None and len(value.strip()) > max_length:
        raise serializers.ValidationError(
            {"search": f"Search text cannot exceed {max_length} characters."}
        )
