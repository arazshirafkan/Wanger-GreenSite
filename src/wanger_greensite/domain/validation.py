"""Small invariant checks shared by domain entities."""

from datetime import UTC, datetime

from wanger_greensite.domain.errors import InvalidValueError

MAX_TEXT = 4000


def require_text(value: str, field: str, *, max_length: int = MAX_TEXT) -> None:
    if not value.strip():
        raise InvalidValueError(f"{field} must not be blank.")
    if len(value) > max_length:
        raise InvalidValueError(f"{field} is longer than {max_length} characters.")


def require_aware(value: datetime | None, field: str) -> None:
    if value is not None and value.utcoffset() is None:
        raise InvalidValueError(f"{field} needs a time zone or UTC offset.")
    try:
        if value is not None:
            value.astimezone(UTC)
    except OverflowError as error:
        raise InvalidValueError(f"{field} is outside the supported dates.") from error


def require_version(value: int) -> None:
    if value < 1:
        raise InvalidValueError("A record version starts at 1.")
