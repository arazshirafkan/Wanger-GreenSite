"""Small invariant checks shared by domain entities."""

from datetime import datetime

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
