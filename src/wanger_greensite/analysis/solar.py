"""Solar geometry from the low-accuracy equations of Meeus, as used by NOAA.

Source: J. Meeus, Astronomical Algorithms, 2nd ed., chapters 25 and 28, and the
NOAA Global Monitoring Laboratory solar calculation details. Accuracy measured
against an independent implementation is recorded in docs/ANALYSIS_METHODS.md.

This is geometry only. It says nothing about irradiance, cloud, or shading.
"""

import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, tzinfo

from wanger_greensite.domain.errors import InvalidValueError

FIRST_YEAR, LAST_YEAR = 1901, 2099
# Sun centre at rise and set: 34' standard refraction + 16' solar radius.
RISE_SET_ZENITH_DEG = 90.833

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
class SunDay:
    noon: datetime
    noon_altitude: float
    # None for both when the sun does not cross the horizon on this day.
    sunrise: datetime | None
    sunset: datetime | None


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
    midnight = datetime(day.year, day.month, day.day, tzinfo=zone).astimezone(UTC)
    noon = _transit(longitude, midnight)
    if noon < midnight:
        noon = _transit(longitude, midnight + timedelta(days=1))
    elif noon >= midnight + timedelta(days=1):
        noon = _transit(longitude, midnight - timedelta(days=1))
    declination = sun_coordinates(noon).declination
    sunrise = _horizon_crossing(latitude, noon, -1)
    sunset = _horizon_crossing(latitude, noon, 1)
    if sunrise is None or sunset is None:
        sunrise = sunset = None
    return SunDay(
        noon=noon.astimezone(zone),
        noon_altitude=90 - abs(latitude - declination),
        sunrise=sunrise and sunrise.astimezone(zone),
        sunset=sunset and sunset.astimezone(zone),
    )


def _transit(longitude: float, reference: datetime) -> datetime:
    """Return solar noon for the UTC calendar date of ``reference``."""
    base = reference.replace(hour=0, minute=0, second=0, microsecond=0)
    noon = base + timedelta(minutes=720 - 4 * longitude)
    for _ in range(2):
        equation = sun_coordinates(noon).equation_of_time
        noon = base + timedelta(minutes=720 - 4 * longitude - equation)
    return noon


def _horizon_crossing(latitude: float, noon: datetime, direction: int) -> datetime | None:
    phi = math.radians(latitude)
    noon_equation = sun_coordinates(noon).equation_of_time
    event = noon
    for _ in range(4):
        sun = sun_coordinates(event)
        delta = math.radians(sun.declination)
        denominator = math.cos(phi) * math.cos(delta)
        if abs(denominator) < 1e-9:
            return None
        cosine = (
            math.cos(math.radians(RISE_SET_ZENITH_DEG)) - math.sin(phi) * math.sin(delta)
        ) / denominator
        if abs(cosine) > 1:
            return None
        event = noon + timedelta(
            minutes=direction * 4 * math.degrees(math.acos(cosine))
            - (sun.equation_of_time - noon_equation)
        )
    return event
