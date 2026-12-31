# Scientific Validation

**Status:** automated comparison with independent software, on 2026-12-31. **No independent expert has reviewed the methods.** The numbers describe the tested cases and are not a guarantee.

The scripts are in `validation/`, and their complete output is in `validation/results/`.

## Solar geometry

References: pvlib 0.16.2 (`spa_python`, the NREL Solar Position Algorithm) and Astropy 8.0.3 (`get_sun`). They are not GreenSite dependencies. Cases are random with seed 20261231. Places are uniform on the sphere, and times are uniform from 1901 to 2099. Both references give the centre of the sun without refraction.

### Position

Largest and mean absolute error, in degrees. The azimuth error is multiplied by the cosine of altitude, which gives an angle on the sky.

| Latitude | Reference | Cases | Altitude max / mean | Azimuth max / mean |
| --- | --- | --- | --- | --- |
| 0 to 60 | pvlib | 34,595 | 0.0172 / 0.0033 | 0.0148 / 0.0025 |
| 60 to 85 | pvlib | 5,240 | 0.0089 / 0.0024 | 0.0158 / 0.0039 |
| 85 to 90 | pvlib | 165 | 0.0054 / 0.0024 | 0.0128 / 0.0041 |
| 0 to 60 | Astropy | 5,170 | 0.0174 / 0.0036 | 0.0144 / 0.0027 |
| 60 to 85 | Astropy | 810 | 0.0093 / 0.0025 | 0.0175 / 0.0045 |
| 85 to 90 | Astropy | 20 | 0.0034 / 0.0022 | 0.0118 / 0.0038 |

GreenSite states 0.02° as the method error, which covers every case. Near the zenith and nadir the compass direction itself is less certain (up to 1.1° in these cases), so the stated azimuth error is 0.02° divided by the cosine of altitude.

### Sunrise, sunset, and noon

An event is the time when the altitude of the sun's centre crosses −0.833°. The reference time is found from the reference altitude alone, not from GreenSite's answer. Errors are in seconds: mean / 95th percentile / 99th percentile / maximum.

| Latitude | Reference | Sunrises and sunsets | Sunrise | Sunset | Solar noon |
| --- | --- | --- | --- | --- | --- |
| 0 to 60 | pvlib | 1,800 | 1.1 / 2.8 / 3.4 / 3.9 | 1.3 / 2.8 / 3.2 / 3.8 | 1.0 / 2.3 / 2.6 / 3.2 |
| 60 to 66 | pvlib | 1,200 | 1.8 / 4.2 / 5.2 / 13.2 | 2.4 / 4.6 / 6.6 / 10.7 | 1.0 / 2.5 / 3.3 / 3.7 |
| 66 to 89.5 | pvlib | 1,106 | 4.2 / 13.9 / 27.2 / 42.6 | 4.6 / 14.8 / 25.3 / 63.7 | 1.0 / 2.4 / 2.9 / 3.8 |
| 0 to 60 | Astropy | 180 | 1.0 / 2.7 / 3.4 / 3.7 | 1.4 / 2.7 / 3.2 / 3.3 | 1.0 / 2.4 / 2.6 / 2.9 |
| 60 to 66 | Astropy | 120 | 1.9 / 3.9 / 5.0 / 5.9 | 2.2 / 4.6 / 6.5 / 8.2 | 1.2 / 2.3 / 2.5 / 2.8 |
| 66 to 89.5 | Astropy | 114 | 4.9 / 16.7 / 26.3 / 34.8 | 5.7 / 21.5 / 33.0 / 38.2 | 1.0 / 2.2 / 2.9 / 3.4 |

Largest day-length error in pvlib cases: 4.2 s, 22.9 s, and 88.7 s for the three bands.

**Missing events.** Above latitude 66°, 1,889 events were absent in both GreenSite and pvlib, and 186 in both GreenSite and Astropy (polar day or night). No event was present in only one of them.

**Stated error.** GreenSite states an error for each event: the time by which an altitude error of 0.02° could shift it. None of the 4,520 events above was outside it, and none of the 3,070 in the time zone cases below. Five further events had no limit, because the sun nearly follows the horizon there. Their errors were up to 145 s, and results carry the flag `grazing_sun`.

### The 82-second error in the audit

The audit found errors up to 82 s and three missed events above 66°. There were two causes:

1. The V1 search stopped after four fixed steps. Bisection between the highest and lowest sun of the day replaces it. It finds all events.
2. Near polar day and night the sun crosses the horizon very slowly, so a small angle becomes a long time. No method removes this. GreenSite now states the error of each event instead of one number for all.

### Time zones and dates

Twelve places in thirteen time zones were compared over 2025 and 2026 on their local dates, including every clock change: Berlin, New York, Sydney, Lord Howe (30-minute change), Tehran, Delhi, Urumqi (with its own zone and with that of Shanghai), Kiritimati, Apia, Guayaquil, Tromsø, and Punta Arenas. Local dates agreed in every case. The largest sunrise or sunset error was 5.0 s, and 16.8 s in Tromsø.

| Condition | Result |
| --- | --- |
| Sun does not cross the horizon | Unknown, with the reason (always above or always below) |
| Sun nearly touches the horizon | Time without an error limit, flagged `grazing_sun` |
| Date that the time zone skipped | `failed`, with the reason |
| Beyond latitude 89.5°, or outside 1901 to 2099 | `failed`, with the reason |

### Limits

Real refraction, terrain, and height above the horizon can shift observed events by minutes. The comparison does not include them. The two references share some astronomical constants with the method, so they are independent software, not measurements.

## Geometry

Reference: geographiclib 2.2.1. The polygons have a radius from 20 m to 10 km, between latitudes 89° south and north. Largest relative error:

| Shape | Cases | Area | Perimeter |
| --- | --- | --- | --- |
| Single ring | 1,000 | 2.5e-08 | 8.1e-12 |
| With a hole | 1,000 | 2.1e-08 | 1.3e-11 |
| Two parts | 1,000 | 1.4e-08 | 1.4e-11 |

Shapes across the 180° meridian are refused. The tests also use closed-form ellipsoid formulas and the UTM scale factor.

## Uncertainty propagation

Reference: Monte Carlo sampling with fixed seeds, in `tests/reference/test_uncertainty_reference.py`. For all six massing results, the propagated standard uncertainty is within 2 % of 40,000 samples. Site area, perimeter, coverage, and floor area ratio agree within 6 % with 3,000 randomly moved boundaries of one concave site with a hole. Interval results contain all of 20,000 samples and are at most 11 % wider than their range.

## Not validated

- Agreement with measurements, surveys, or real buildings.
- Usefulness of any indicator for a design decision.
- Climate methods and massing beyond hand-calculated and sampled examples.

[SCIENTIFIC_VALIDATION_REPORT](audits/SCIENTIFIC_VALIDATION_REPORT.md) covers every method, its level of evidence, and the review that is still needed.
