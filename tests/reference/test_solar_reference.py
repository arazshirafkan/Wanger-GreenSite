"""Solar geometry against the NREL Solar Position Algorithm (SPA).

``SPA_POSITIONS`` and ``SPA_DAYS`` were generated on 2026-12-31 with
pvlib 0.16.2, an independent implementation of I. Reda and A. Andreas,
NREL/TP-560-34302. Rise and set are roots of ``spa_python`` elevation = -0.833
degrees within the local date; noon is from ``sun_rise_set_transit_spa``. The
places and times are synthetic. The wider comparison
is described in docs/SCIENTIFIC_VALIDATION.md.
"""

import math
from datetime import UTC, date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from wanger_greensite.analysis.scenario_methods import facade_incidence, shaded_fraction
from wanger_greensite.analysis.solar import sun_day, sun_position
from wanger_greensite.domain.errors import InvalidValueError

SPA_POSITIONS = [
    (52, 9, "2026-06-21T10:00:00+00:00", 57.052, 141.909),
    (52, 9, "2026-12-21T11:00:00+00:00", 14.4063, 174.7803),
    (0, 0, "2026-03-20T09:00:00+00:00", 43.1298, 90.13),
    (-33, 151, "2026-01-15T03:00:00+00:00", 73.0254, 310.899),
    (35, 51, "2026-09-01T05:30:00+00:00", 39.8063, 110.8012),
    (70, 20, "2026-06-21T23:00:00+00:00", 3.4903, 4.1548),
    (-54, -68, "2026-06-21T16:00:00+00:00", 12.2155, 7.9416),
    (45, -100, "1950-04-10T18:00:00+00:00", 51.8619, 163.2598),
    (10, 100, "2049-11-05T02:00:00+00:00", 37.7655, 119.0508),
]
SPA_DAYS = [
    (52, 9, "2026-06-21", 1, "04:03:47", "12:25:48", "20:47:50"),
    (52, 9, "2026-12-21", 1, "08:29:46", "12:22:03", "16:14:19"),
    (-33, 151, "2026-01-15", 10, "05:02:23", "12:05:14", "19:07:46"),
    (35, 51, "2026-09-01", 3, "05:08:31", "11:36:03", "18:03:01"),
    (0, 0, "2026-03-20", 0, "06:04:11", "12:07:26", "18:10:41"),
]


@pytest.mark.parametrize(("lat", "lon", "time", "altitude", "azimuth"), SPA_POSITIONS)
def test_position(lat: float, lon: float, time: str, altitude: float, azimuth: float) -> None:
    sun = sun_position(lat, lon, datetime.fromisoformat(time))
    assert sun.azimuth is not None
    assert sun.altitude == pytest.approx(altitude, abs=0.02)
    off = (sun.azimuth - azimuth + 180) % 360 - 180
    assert off * math.cos(math.radians(altitude)) == pytest.approx(0, abs=0.02)


def test_published_spa_example() -> None:
    """NREL/TP-560-34302, appendix: azimuth 194.34024 degrees.

    The report's zenith of 50.11162 includes refraction. Without it, pvlib's SPA
    gives 50.12795.
    """
    sun = sun_position(39.742476, -105.1786, datetime.fromisoformat("2003-10-17T12:30:30-07:00"))
    assert sun.azimuth == pytest.approx(194.34024, abs=0.02)
    assert 90 - sun.altitude == pytest.approx(50.12795, abs=0.02)


@pytest.mark.parametrize(("lat", "lon", "day", "offset", "rise", "noon", "set_"), SPA_DAYS)
def test_day(
    lat: float, lon: float, day: str, offset: int, rise: str, noon: str, set_: str
) -> None:
    sun = sun_day(lat, lon, date.fromisoformat(day), timezone(timedelta(hours=offset)))
    assert sun.sunrise and sun.sunset
    for actual, expected in ((sun.sunrise.time, rise), (sun.noon, noon), (sun.sunset.time, set_)):
        reference = datetime.fromisoformat(f"{day}T{expected}{offset:+03d}:00")
        assert abs((actual - reference).total_seconds()) < 10


def test_polar_day_and_night_have_no_sunrise() -> None:
    for day in (date(2026, 6, 21), date(2026, 12, 21)):
        sun = sun_day(75, 20, day, UTC)
        assert sun.sunrise is None and sun.sunset is None


@pytest.mark.parametrize("longitude", [-179.0, -90.0, 0.0, 90.0, 179.0])
@pytest.mark.parametrize("offset", [-11, 0, 13])
def test_noon_falls_on_the_requested_local_date(longitude: float, offset: int) -> None:
    zone = timezone(timedelta(hours=offset))
    sun = sun_day(20, longitude, date(2026, 3, 1), zone)
    assert sun.noon.date() == date(2026, 3, 1)
    assert sun.sunrise and sun.sunset and sun.sunrise.time < sun.noon < sun.sunset.time
    position = sun_position(20, longitude, sun.noon)
    assert position.altitude == pytest.approx(sun.noon_altitude, abs=0.01)


def test_same_instant_in_different_time_zones() -> None:
    utc = datetime(2026, 6, 21, 10, tzinfo=UTC)
    assert sun_position(52, 9, utc) == sun_position(
        52, 9, utc.astimezone(timezone(timedelta(hours=5, minutes=30)))
    )


def test_unsupported_years_and_poles() -> None:
    for year in (1900, 2100):
        with pytest.raises(InvalidValueError):
            sun_position(0, 0, datetime(year, 6, 1, tzinfo=UTC))
    assert sun_position(90, 0, datetime(2026, 6, 21, tzinfo=UTC)).azimuth is None


@pytest.mark.parametrize("facade", [0.0, 90.0, 180.0, 225.0])
@pytest.mark.parametrize(("altitude", "azimuth"), [(20.0, 170.0), (60.0, 200.0), (35.0, 80.0)])
def test_overhang_shadow_against_ray_intersection(
    facade: float, altitude: float, azimuth: float
) -> None:
    """Trace the ray from the overhang edge to the wall in east-north-up vectors."""
    alt, az, wall = map(math.radians, (altitude, azimuth, facade))
    to_sun = (math.cos(alt) * math.sin(az), math.cos(alt) * math.cos(az), math.sin(alt))
    normal = (math.sin(wall), math.cos(wall), 0.0)
    cosine = sum(a * b for a, b in zip(to_sun, normal, strict=True))
    incidence = facade_incidence(altitude, azimuth, facade)
    if cosine <= 0:
        assert incidence is None
        return
    assert incidence == pytest.approx(math.degrees(math.acos(cosine)))
    depth, window = 0.6, 1.5
    travel = depth / cosine  # distance along the ray until it meets the wall plane
    assert shaded_fraction(altitude, azimuth, facade, depth, window) == pytest.approx(
        min(1.0, travel * to_sun[2] / window)
    )


def test_no_direct_sun_below_the_horizon() -> None:
    assert facade_incidence(-1, 180, 180) is None
    assert facade_incidence(30, None, 180) is None


def test_grazing_sun_has_no_error_limit() -> None:
    """In Tromsoe the midnight sun starts at about this date in 2026."""
    sun = sun_day(69.6502, 18.9553, date(2026, 5, 18), ZoneInfo("Europe/Oslo"))
    assert sun.sunrise is not None and sun.sunset is None
    assert abs(sun.lowest_before) < 0.05 and sun.lowest_after > 0


def test_event_error_grows_with_latitude_and_covers_a_shifted_sun() -> None:
    errors = []
    for latitude in (0, 45, 60, 66):
        sun = sun_day(latitude, 0, date(2026, 6, 1), UTC)
        assert sun.sunrise and sun.sunrise.error_seconds
        errors.append(sun.sunrise.error_seconds)
        altitude = sun_position(latitude, 0, sun.sunrise.time).altitude
        assert altitude == pytest.approx(-0.833, abs=1e-4)
    assert errors == sorted(errors)
    assert errors[0] == pytest.approx(0.02 * 240 / math.cos(math.radians(22)), rel=0.02)


def test_date_line_places_and_skipped_date() -> None:
    kiritimati = ZoneInfo("Pacific/Kiritimati")  # UTC+14 at longitude -157
    sun = sun_day(1.87, -157.4, date(2026, 3, 1), kiritimati)
    assert sun.noon.date() == date(2026, 3, 1)
    assert sun.sunrise and sun.sunrise.time.date() == date(2026, 3, 1)
    with pytest.raises(InvalidValueError, match="No solar noon"):
        sun_day(-13.8, -171.8, date(2011, 12, 30), ZoneInfo("Pacific/Apia"))
    with pytest.raises(InvalidValueError, match="latitude"):
        sun_day(89.9, 0, date(2026, 6, 1), UTC)


def test_first_and_last_supported_day() -> None:
    for day in (date(1901, 1, 1), date(2099, 12, 31)):
        assert sun_day(40, 0, day, UTC).sunrise is not None


@pytest.mark.parametrize("day", [date(2026, 3, 28), date(2026, 3, 29), date(2026, 3, 30)])
def test_clock_change_does_not_move_the_sun(day: date) -> None:
    berlin = sun_day(52.5, 13.4, day, ZoneInfo("Europe/Berlin"))
    utc = sun_day(52.5, 13.4, day, UTC)
    assert berlin.sunrise and utc.sunrise
    assert berlin.sunrise.time == utc.sunrise.time
    assert berlin.noon == utc.noon
