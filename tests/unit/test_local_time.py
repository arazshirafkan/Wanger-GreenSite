from datetime import UTC, datetime, timedelta

import pytest

from wanger_greensite.domain.errors import InvalidValueError
from wanger_greensite.domain.local_time import resolve_local_time


@pytest.mark.parametrize(
    ("local", "zone", "offset_hours"),
    [
        (datetime(2026, 1, 15, 12), "Europe/Berlin", 1),
        (datetime(2026, 7, 15, 12), "Europe/Berlin", 2),
        (datetime(2026, 3, 29, 1, 59), "Europe/Berlin", 1),
        (datetime(2026, 3, 29, 3), "Europe/Berlin", 2),
        (datetime(2026, 1, 15, 12), "Australia/Sydney", 11),
        (datetime(2026, 7, 15, 12), "Asia/Kolkata", 5.5),
        # Iran abolished clock changes in 2022.
        (datetime(2021, 7, 1, 12), "Asia/Tehran", 4.5),
        (datetime(2026, 7, 1, 12), "Asia/Tehran", 3.5),
    ],
)
def test_offset_follows_the_date(local: datetime, zone: str, offset_hours: float) -> None:
    resolved = resolve_local_time(local, zone)
    assert resolved.utcoffset() == timedelta(hours=offset_hours)
    assert resolved.replace(tzinfo=None) == local


def test_skipped_and_repeated_times_are_refused() -> None:
    for local, zone, code in (
        (datetime(2026, 3, 29, 2), "Europe/Berlin", "nonexistent_local_time"),
        (datetime(2026, 10, 25, 2), "Europe/Berlin", "ambiguous_local_time"),
        (datetime(2026, 4, 5, 1, 45), "Australia/Lord_Howe", "ambiguous_local_time"),
        (datetime(2011, 12, 30, 12), "Pacific/Apia", "nonexistent_local_time"),
    ):
        with pytest.raises(InvalidValueError) as caught:
            resolve_local_time(local, zone)
        assert caught.value.code == code
    # The hint of an ambiguous time names both instants.
    with pytest.raises(InvalidValueError) as caught:
        resolve_local_time(datetime(2026, 10, 25, 2, 30), "Europe/Berlin")
    assert caught.value.hint and "+02:00" in caught.value.hint and "+01:00" in caught.value.hint


def test_a_time_with_an_offset_is_not_local() -> None:
    with pytest.raises(InvalidValueError):
        resolve_local_time(datetime(2026, 1, 1, tzinfo=UTC), "UTC")
