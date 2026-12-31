"""Compare GreenSite solar geometry with independent implementations.

Usage: python verify_solar.py pvlib|astropy|events
Run it in a throwaway environment with this package's src/ on PYTHONPATH.
pvlib and astropy are not GreenSite dependencies. No network access is used.
"""

import math
import random
import sys
from datetime import UTC, date, datetime, timedelta

import numpy as np

from wanger_greensite.analysis.solar import sun_day, sun_position

rng = random.Random(20261231)


def summary(name, values, unit):
    a = np.abs(np.array(values))
    print(f"{name}: n={a.size} max={a.max():.4f} mean={a.mean():.4f} {unit}")


def cases(n):
    start = datetime(1901, 1, 2, tzinfo=UTC)
    seconds = (datetime(2099, 12, 30, tzinfo=UTC) - start).total_seconds()
    for _ in range(n):
        yield (
            math.degrees(math.asin(rng.uniform(-1, 1))) * 85 / 90,
            rng.uniform(-180, 180),
            start + timedelta(seconds=rng.uniform(0, seconds)),
        )


def spa(latitude, longitude, times):
    import pandas as pd
    from pvlib.solarposition import spa_python

    # delta_t=None uses pvlib's estimate for each date.
    return spa_python(pd.DatetimeIndex(times), latitude, longitude, delta_t=None)


def positions(reference, n):
    altitude, azimuth = [], []
    for lat, lon, t in cases(n):
        mine = sun_position(lat, lon, t)
        ref_altitude, ref_azimuth = reference(lat, lon, t)
        altitude.append(mine.altitude - ref_altitude)
        turn = (mine.azimuth - ref_azimuth + 180) % 360 - 180
        azimuth.append(turn * math.cos(math.radians(ref_altitude)))
    summary("altitude difference", altitude, "deg")
    summary("azimuth difference * cos(altitude)", azimuth, "deg")


def by_pvlib(lat, lon, t):
    row = spa(lat, lon, [t]).iloc[0]
    return row["elevation"], row["azimuth"]


def by_astropy(lat, lon, t):
    import astropy.units as u
    from astropy.coordinates import AltAz, EarthLocation, get_sun
    from astropy.time import Time

    time = Time(t.replace(tzinfo=None), scale="utc")
    frame = AltAz(obstime=time, location=EarthLocation(lat=lat * u.deg, lon=lon * u.deg))
    sun = get_sun(time).transform_to(frame)
    return sun.alt.deg, sun.az.deg


def events():
    """Times when SPA altitude is -0.833 degrees, searched outwards from noon."""
    for label, low, high, n in (
        ("|lat| 0-60", 0, 60, 400),
        ("|lat| 60-66", 60, 66, 200),
        ("|lat| 66-89", 66, 89, 600),
    ):
        errors, same_absent, only_mine, only_ref, margins = [], 0, 0, 0, []
        for _ in range(n):
            lat = rng.uniform(low, high) * rng.choice((-1, 1))
            lon = rng.uniform(-180, 180)
            day = date(1950, 1, 1) + timedelta(days=rng.randrange(36_500))
            mine = sun_day(lat, lon, day, UTC)
            for direction, event in ((-1, mine.sunrise), (1, mine.sunset)):
                times = [mine.noon + timedelta(minutes=direction * 2 * i) for i in range(361)]
                h = spa(lat, lon, times)["elevation"].to_numpy() + 0.833
                found = np.flatnonzero((h[:-1] > 0) & (h[1:] <= 0))
                if event is None or not found.size:
                    if event is None and not found.size:
                        same_absent += 1
                    else:
                        only_mine += event is not None
                        only_ref += event is None
                        margins.append(min(abs(h.max()), abs(h.min())))
                    continue
                i = int(found[0])
                fine = [times[i] + timedelta(seconds=direction * s) for s in range(121)]
                hf = spa(lat, lon, fine)["elevation"].to_numpy() + 0.833
                k = int(np.flatnonzero(hf <= 0)[0]) if (hf <= 0).any() else 120
                part = hf[k - 1] / (hf[k - 1] - hf[k]) if k else 0.0
                reference = fine[max(k - 1, 0)] + timedelta(seconds=direction * float(part))
                errors.append((event - reference).total_seconds())
        a = np.abs(errors)
        print(
            f"{label}: {a.size} events, max {a.max():.1f} s, 95th percentile "
            f"{np.percentile(a, 95):.1f} s; both absent {same_absent}; only GreenSite "
            f"{only_mine}; only SPA {only_ref}; largest margin of those "
            f"{max(margins, default=0):.3f} deg"
        )


mode = sys.argv[1]
if mode == "pvlib":
    positions(by_pvlib, 6000)
elif mode == "astropy":
    from astropy.utils import iers

    iers.conf.auto_download = False
    iers.conf.iers_degraded_accuracy = "warn"
    import warnings

    warnings.simplefilter("ignore")
    positions(by_astropy, 1500)
else:
    events()
