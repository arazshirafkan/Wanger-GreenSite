"""Compare GreenSite solar geometry with pvlib (NREL SPA) or Astropy.

Usage: python verify_solar.py pvlib|astropy positions|events|places OUTPUT.json
See validation/README.md. The references are not GreenSite dependencies.
"""

import json
import math
import platform
import random
import sys
import time
import warnings
from datetime import UTC, date, datetime, timedelta
from importlib.metadata import version
from zoneinfo import ZoneInfo

import numpy as np

from wanger_greensite import __version__
from wanger_greensite.analysis.solar import MAX_ANGLE_ERROR_DEG, sun_day, sun_position

SEED = 20261231
HORIZON = -0.833
rng = random.Random(SEED)
warnings.simplefilter("ignore")


def pvlib_sun(lat, lon, times):
    import pandas as pd
    from pvlib.solarposition import spa_python

    # delta_t=None uses pvlib's estimate of TT - UT for each date.
    frame = spa_python(pd.DatetimeIndex(times), lat, lon, delta_t=None)
    return frame["elevation"].to_numpy(), frame["azimuth"].to_numpy()


def astropy_sun(lat, lon, times):
    import astropy.units as u
    from astropy.coordinates import AltAz, EarthLocation, get_sun
    from astropy.time import Time

    moments = Time([t.astimezone(UTC).replace(tzinfo=None) for t in times], scale="utc")
    place = EarthLocation(lat=lat * u.deg, lon=lon * u.deg)
    sun = get_sun(moments).transform_to(AltAz(obstime=moments, location=place))
    return sun.alt.deg, sun.az.deg


def distribution(errors):
    a = np.abs(np.asarray(errors, dtype=float))
    if not a.size:
        return {"count": 0}
    percentiles = {f"p{p}": float(np.percentile(a, p)) for p in (50, 95, 99)}
    return {"count": int(a.size), "mean": float(a.mean()), **percentiles, "max": float(a.max())}


def positions(reference, n):
    """Random places (uniform on the sphere) and instants from 1901 to 2099."""
    start = datetime(1901, 1, 2, tzinfo=UTC)
    span = (datetime(2099, 12, 30, tzinfo=UTC) - start).total_seconds()
    bands = {}
    for _ in range(n):
        lat = math.degrees(math.asin(rng.uniform(-1, 1)))
        lon = rng.uniform(-180, 180)
        # Several instants for each place keep the reference fast.
        times = [start + timedelta(seconds=rng.uniform(0, span)) for _ in range(5)]
        altitudes, azimuths = reference(lat, lon, times)
        size = abs(lat)
        name = "|lat| 0-60" if size < 60 else "|lat| 60-85" if size < 85 else "|lat| 85-90"
        band = bands.setdefault(name, ([], [], []))
        for t, altitude, azimuth in zip(times, altitudes, azimuths, strict=True):
            mine = sun_position(lat, lon, t)
            turn = (mine.azimuth - azimuth + 180) % 360 - 180
            band[0].append(mine.altitude - altitude)
            band[1].append(turn * math.cos(math.radians(altitude)))
            if altitude < 80:
                band[2].append(turn)
    return {
        name: {
            "altitude_error_deg": distribution(a),
            "azimuth_error_times_cos_altitude_deg": distribution(z),
            "azimuth_error_deg_below_80_deg_altitude": distribution(raw),
        }
        for name, (a, z, raw) in sorted(bands.items())
    }


def crossing(function, start, step, count):
    """Return the first time at which ``function`` falls through zero."""
    times = [start + timedelta(seconds=step * i) for i in range(count)]
    values = function(times)
    found = np.flatnonzero((values[:-1] > 0) & (values[1:] <= 0))
    if not found.size:
        return None
    i = int(found[0])
    if abs(step) <= 2:
        part = float(values[i] / (values[i] - values[i + 1]))
        return times[i] + timedelta(seconds=step * part)
    return crossing(function, times[i], math.copysign(2, step), int(abs(step) / 2) + 1)


class Tally:
    def __init__(self):
        self.errors = {"noon": [], "sunrise": [], "sunset": [], "day_length": []}
        self.limited, self.outside, self.no_limit = 0, [], []
        self.absent, self.disagreements = 0, []

    def add(self, reference, lat, lon, day, zone):
        mine = sun_day(lat, lon, day, zone)

        def east(times):
            altitude, azimuth = reference(lat, lon, times)
            return np.sin(np.radians(azimuth)) * np.cos(np.radians(altitude))

        def height(times):
            return reference(lat, lon, times)[0] - HORIZON

        # The sun crosses the meridian from east to west at noon. The search starts from
        # mean solar noon, not from GreenSite's answer.
        midnight = datetime(day.year, day.month, day.day, tzinfo=UTC)
        mean_noon = midnight + timedelta(hours=12 - lon / 15)
        for shift in (-1, 0, 1):
            guess = mean_noon + timedelta(days=shift)
            noon = crossing(east, guess - timedelta(minutes=25), 200, 16)
            if noon is not None and noon.astimezone(zone).date() == day:
                break
        else:
            raise AssertionError(f"no reference noon: {lat} {lon} {day} {zone}")
        self.errors["noon"].append((mine.noon - noon).total_seconds())

        around = [noon + timedelta(minutes=4 * i) for i in range(-45, 46)]
        peak = around[int(np.argmax(height(around)))]
        found = {}
        for name, direction, event in (
            ("sunrise", -1, mine.sunrise),
            ("sunset", 1, mine.sunset),
        ):
            # The lowest sun comes within three hours of midnight.
            expected = crossing(height, peak, direction * 240, 226)
            if expected is None and event is None:
                self.absent += 1
            elif expected is None or event is None:
                night = [noon + timedelta(minutes=direction * 4 * i) for i in range(135, 226)]
                margin = min(abs(height(around).max()), abs(height(night).min()))
                self.disagreements.append((margin, f"{name} {lat:.4f} {lon:.4f} {day}"))
            elif event.error_seconds is None:
                self.no_limit.append((event.time - expected).total_seconds())
            else:
                error = (event.time - expected).total_seconds()
                found[name] = error
                self.errors[name].append(error)
                self.limited += 1
                if abs(error) > event.error_seconds:
                    self.outside.append((abs(error), event.error_seconds, lat, lon, str(day)))
        if len(found) == 2:
            self.errors["day_length"].append(found["sunset"] - found["sunrise"])

    def result(self):
        return {
            "error_seconds": {k: distribution(v) for k, v in self.errors.items()},
            "events_with_a_stated_limit": self.limited,
            "events_outside_their_stated_limit": len(self.outside),
            "worst_outside": max(self.outside, default=None),
            "events_without_a_limit_error_seconds": distribution(self.no_limit),
            "absent_in_both": self.absent,
            "present_in_only_one": len(self.disagreements),
            "largest_margin_of_those_deg": max((m for m, _ in self.disagreements), default=None),
        }


def events(reference, n):
    result = {}
    for low, high, share in ((0, 60, 0.3), (60, 66, 0.2), (66, 89.5, 0.5)):
        tally = Tally()
        for _ in range(int(n * share)):
            lat = rng.uniform(low, high) * rng.choice((-1, 1))
            day = date(1901, 1, 2) + timedelta(days=rng.randrange(72_600))
            tally.add(reference, lat, rng.uniform(-180, 180), day, UTC)
        result[f"|lat| {low}-{high}"] = tally.result()
    return result


# Public coordinates of cities. The zones cover clock changes, half-hour offsets, the date
# line, a zone far from its longitude, and polar day and night.
PLACES = {
    "Europe/Berlin": (52.52, 13.40),
    "America/New_York": (40.71, -74.01),
    "Australia/Sydney": (-33.87, 151.21),
    "Australia/Lord_Howe": (-31.55, 159.08),
    "Asia/Tehran": (35.69, 51.39),
    "Asia/Kolkata": (28.61, 77.21),
    "Asia/Urumqi": (43.83, 87.62),
    "Asia/Shanghai": (43.83, 87.62),
    "Pacific/Kiritimati": (1.87, -157.43),
    "Pacific/Apia": (-13.83, -171.76),
    "America/Guayaquil": (-0.18, -78.47),
    "Europe/Oslo": (69.65, 18.96),
    "America/Punta_Arenas": (-53.16, -70.91),
}


def places(reference, step):
    """Whole years with local dates, including every date on which the clock changes."""
    result = {}
    for name, (lat, lon) in PLACES.items():
        zone, tally = ZoneInfo(name), Tally()
        changes = 0
        for offset in range(730):
            day = date(2025, 1, 1) + timedelta(days=offset)
            midnight = datetime(day.year, day.month, day.day, tzinfo=zone)
            changed = midnight.utcoffset() != (midnight + timedelta(days=1)).utcoffset()
            changes += changed
            if changed or offset % step == 0:
                tally.add(reference, lat, lon, day, zone)
        result[name] = {"clock_changes": changes, **tally.result()}
    return result


def main():
    library, mode, output = sys.argv[1:]
    reference = {"pvlib": pvlib_sun, "astropy": astropy_sun}[library]
    if library == "astropy":
        from astropy.utils import iers

        iers.conf.auto_download = False
        iers.conf.iers_degraded_accuracy = "warn"
    fast = library == "pvlib"
    run = {
        "positions": lambda: positions(reference, 8000 if fast else 1200),
        "events": lambda: events(reference, 3000 if fast else 300),
        "places": lambda: places(reference, 7 if fast else 60),
    }[mode]
    began = time.monotonic()
    results = run()
    document = {
        "greensite": __version__,
        "reference": f"{library} {version(library)}",
        "numpy": np.__version__,
        "python": platform.python_version(),
        "mode": mode,
        "seed": SEED,
        "assumed_angle_error_deg": MAX_ANGLE_ERROR_DEG,
        "seconds": round(time.monotonic() - began),
        "results": results,
    }
    with open(output, "w", encoding="utf-8") as file:
        file.write(json.dumps(document, indent=1) + "\n")


main()
