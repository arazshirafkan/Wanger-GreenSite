"""Solar geometry from the low-accuracy equations of Meeus, as used by NOAA.

Source: J. Meeus, Astronomical Algorithms, 2nd ed., chapters 25 and 28, and the
NOAA Global Monitoring Laboratory solar calculation details. Accuracy measured
against an independent implementation is recorded in docs/SCIENTIFIC_VALIDATION.md.

This is geometry only. It says nothing about irradiance, cloud, or shading.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, tzinfo

from wanger_greensite.domain.errors import InvalidValueError

FIRST_YEAR, LAST_YEAR = 1901, 2099
# Sun centre at rise and set: 34' standard refraction + 16' solar radius.
RISE_SET_ZENITH_DEG = 90.833
# Rounded up from the largest difference found against two reference
# implementations. See docs/SCIENTIFIC_VALIDATION.md.
MAX_ANGLE_ERROR_DEG = 0.02
# Closer to a pole the daily motion no longer dominates the seasonal motion.
MAX_EVENT_LATITUDE = 89.5

_J2000 = datetime(2000, 1, 1, 12, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class SunCoordinates:
    declination: float  # degrees
    equation_of_time: float  # minutes


@dataclass(frozen=True, slots=True)
class SunPosition:
    altitude: float  # degrees above the horizon, without refraction
    azimuth: float | None  # degrees clockwise from true north


@dataclass(frozen=True, slots=True)
class HorizonCrossing:
    time: datetime
    # How far an altitude error of MAX_ANGLE_ERROR_DEG can shift the time. None:
    # such an error could make the event disappear.
    error_seconds: float | None


@dataclass(frozen=True, slots=True)
class SunDay:
    noon: datetime
    noon_altitude: float
    sunrise: HorizonCrossing | None
    sunset: HorizonCrossing | None
    # Highest and lowest altitude relative to the rise and set altitude, in degrees.
    highest: float
    lowest_before: float
    lowest_after: float


def _require_supported(year: int) -> None:
    if not FIRST_YEAR <= year <= LAST_YEAR:
        raise InvalidValueError(f"Solar geometry supports years {FIRST_YEAR} to {LAST_YEAR}.")


def sun_coordinates(instant: datetime) -> SunCoordinates:
    # UTC is used in place of terrestrial time; the effect is below 0.001 degrees.
    t = (instant - _J2000).total_seconds() / (86_400 * 36_525)
    mean_longitude = math.radians((280.46646 + t * (36_000.76983 + t * 0.0003032)) % 360)
    anomaly = math.radians(357.52911 + t * (35_999.05029 - 0.0001537 * t))
    eccentricity = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    centre = (
        math.sin(anomaly) * (1.914602 - t * (0.004817 + 0.000014 * t))
        + math.sin(2 * anomaly) * (0.019993 - 0.000101 * t)
        + math.sin(3 * anomaly) * 0.000289
    )
    node = math.radians(125.04 - 1934.136 * t)
    apparent = mean_longitude + math.radians(centre - 0.00569 - 0.00478 * math.sin(node))
    obliquity = math.radians(
        23
        + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60) / 60
        + 0.00256 * math.cos(node)
    )
    y = math.tan(obliquity / 2) ** 2
    equation = (
        y * math.sin(2 * mean_longitude)
        - 2 * eccentricity * math.sin(anomaly)
        + 4 * eccentricity * y * math.sin(anomaly) * math.cos(2 * mean_longitude)
        - 0.5 * y**2 * math.sin(4 * mean_longitude)
        - 1.25 * eccentricity**2 * math.sin(2 * anomaly)
    )
    return SunCoordinates(
        declination=math.degrees(math.asin(math.sin(obliquity) * math.sin(apparent))),
        equation_of_time=4 * math.degrees(equation),
    )


def sun_position(latitude: float, longitude: float, instant: datetime) -> SunPosition:
    utc = instant.astimezone(UTC)
    _require_supported(utc.year)
    return _position(latitude, longitude, utc)


def sun_path(
    latitude: float, longitude: float, day: date, zone: tzinfo, step_minutes: int = 10
) -> list[tuple[datetime, SunPosition]]:
    """Return positions through one local civil day, at even steps of elapsed time."""
    _require_supported(day.year)
    begin, end = (
        datetime(d.year, d.month, d.day, tzinfo=zone).astimezone(UTC)
        for d in (day, day + timedelta(days=1))
    )
    count = (end - begin) // timedelta(minutes=step_minutes)
    times = [begin + timedelta(minutes=step_minutes * n) for n in range(count + 1)]
    return [(t.astimezone(zone), _position(latitude, longitude, t)) for t in times]


def _position(latitude: float, longitude: float, utc: datetime) -> SunPosition:
    sun = sun_coordinates(utc)
    minutes = utc.hour * 60 + utc.minute + (utc.second + utc.microsecond / 1e6) / 60
    hour_angle = math.radians((minutes + sun.equation_of_time + 4 * longitude) / 4 - 180)
    phi, delta = math.radians(latitude), math.radians(sun.declination)
    sine = math.sin(phi) * math.sin(delta) + math.cos(phi) * math.cos(delta) * math.cos(hour_angle)
    altitude = math.degrees(math.asin(max(-1.0, min(1.0, sine))))
    # Azimuth is undefined at the zenith, the nadir, and the poles.
    if abs(altitude) > 89.99 or abs(latitude) > 89.99:
        return SunPosition(altitude, None)
    azimuth = math.atan2(
        math.sin(hour_angle),
        math.cos(hour_angle) * math.sin(phi) - math.tan(delta) * math.cos(phi),
    )
    return SunPosition(altitude, (math.degrees(azimuth) + 180) % 360)


def sun_day(latitude: float, longitude: float, day: date, zone: tzinfo) -> SunDay:
    """Return the solar day whose noon falls on the local civil date ``day``."""
    _require_supported(day.year)
    if abs(latitude) > MAX_EVENT_LATITUDE:
        raise InvalidValueError(
            f"Sunrise and sunset are not supported beyond latitude {MAX_EVENT_LATITUDE}."
        )
    utc_day = datetime(day.year, day.month, day.day, tzinfo=UTC)
    noons = (_transit(longitude, utc_day + timedelta(days=n)) for n in (-1, 0, 1))
    noon = next((n for n in noons if n.astimezone(zone).date() == day), None)
    if noon is None:
        raise InvalidValueError("No solar noon falls on this date in the stated time zone.")

    def height(seconds: float) -> float:
        """Altitude above the rise and set altitude, relative to solar noon."""
        instant = noon + timedelta(seconds=seconds)
        return _position(latitude, longitude, instant).altitude + RISE_SET_ZENITH_DEG - 90

    peak = _extreme(height, 0, 1)
    before, after = _extreme(height, -HALF_DAY_S, -1), _extreme(height, HALF_DAY_S, -1)

    def crossing(trough: float) -> HorizonCrossing | None:
        # The altitude changes in one direction only between the peak and a trough.
        found = _root(height, peak, trough, 0.0)
        if found is None:
            return None
        limits = [
            _root(height, peak, trough, e) for e in (-MAX_ANGLE_ERROR_DEG, MAX_ANGLE_ERROR_DEG)
        ]
        known = [abs(limit - found) for limit in limits if limit is not None]
        time = (noon + timedelta(seconds=found)).astimezone(zone)
        return HorizonCrossing(time, max(known) if len(known) == 2 else None)

    return SunDay(
        noon=noon.astimezone(zone),
        noon_altitude=90 - abs(latitude - sun_coordinates(noon).declination),
        sunrise=crossing(before),
        sunset=crossing(after),
        highest=height(peak),
        lowest_before=height(before),
        lowest_after=height(after),
    )


HALF_DAY_S = 43_200.0
_GOLDEN = (math.sqrt(5) - 1) / 2


def _extreme(height: Callable[[float], float], centre: float, sign: int) -> float:
    """Find the highest (sign 1) or lowest (-1) point within three hours of ``centre``.

    It differs from the transit because the declination changes during the day.
    """
    low, high = centre - 10_800, centre + 10_800
    while high - low > 0.01:
        width = _GOLDEN * (high - low)
        first, second = high - width, low + width
        if sign * height(first) > sign * height(second):
            high = second
        else:
            low = first
    return (low + high) / 2


def _root(
    height: Callable[[float], float], peak: float, trough: float, level: float
) -> float | None:
    """Bisect for the time between ``peak`` and ``trough`` at which height equals ``level``."""
    above, below = peak, trough
    if height(above) <= level or height(below) > level:
        return None
    while abs(above - below) > 0.001:
        middle = (above + below) / 2
        if height(middle) > level:
            above = middle
        else:
            below = middle
    return (above + below) / 2


def _transit(longitude: float, reference: datetime) -> datetime:
    """Return solar noon for the UTC calendar date of ``reference``."""
    base = reference.replace(hour=0, minute=0, second=0, microsecond=0)
    noon = base + timedelta(minutes=720 - 4 * longitude)
    for _ in range(2):
        equation = sun_coordinates(noon).equation_of_time
        noon = base + timedelta(minutes=720 - 4 * longitude - equation)
    return noon
