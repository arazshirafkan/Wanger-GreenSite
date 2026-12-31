"""Conversion of local civil time to an unambiguous instant."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from wanger_greensite.domain.errors import InvalidValueError
from wanger_greensite.domain.validation import require_aware


def resolve_local_time(local: datetime, time_zone: str) -> datetime:
    """Return the instant that clocks in ``time_zone`` showed as ``local``.

    A time that was skipped or repeated by a clock change is refused, because
    choosing one would be a guess.
    """
    if local.tzinfo is not None:
        raise InvalidValueError("A local time must not have a UTC offset.")
    zone = ZoneInfo(time_zone)
    first, second = (local.replace(tzinfo=zone, fold=fold) for fold in (0, 1))
    require_aware(first, "Local time")
    if first.astimezone(UTC).astimezone(zone).replace(tzinfo=None) != local:
        raise InvalidValueError(
            f"This local time does not exist in {time_zone}, because clocks skipped it.",
            code="nonexistent_local_time",
        )
    if first.utcoffset() != second.utcoffset():
        raise InvalidValueError(
            f"This local time occurred twice in {time_zone}.",
            code="ambiguous_local_time",
            hint=f"State the instant with its UTC offset: {first.isoformat()} or "
            f"{second.isoformat()}.",
        )
    return first
