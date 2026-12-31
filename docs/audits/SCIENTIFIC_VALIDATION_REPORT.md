# Scientific Validation Report

- **Date:** 2026-12-31. **Scope:** all methods of version 1.1.0-rc1.
- **No independent expert has reviewed any method.** This report describes comparisons and tests that the implementer ran. It is not a professional approval.

Agreement between two programs shows that the equations are implemented alike. It does not show that a result is right for a real site.

## Levels of evidence

| Level | Meaning |
| --- | --- |
| **A** | Compared with independent software |
| **B** | Compared with closed formulas, published examples, or sampling |
| **C** | Compared with examples calculated by hand |
| **D** | Not supported by a comparison yet |

No method has the level *validated against measurements*, because no measured site data is available.

| Method | Level | Reference | Largest difference found |
| --- | --- | --- | --- |
| Site area and perimeter | A, B | geographiclib 2.2.1, 3,000 shapes; ellipsoid formulas | Area 2.5e-08, perimeter 1.4e-11, relative |
| Boundary orientation | B | Rectangles built at known geodesic bearings | See the tolerance in `test_geometry_reference.py` |
| Solar position | A, B | pvlib 0.16.2 (NREL algorithm), 40,000 cases; Astropy 8.0.3, 6,000 cases; example in NREL/TP-560-34302 | 0.0175°; stated as 0.02° |
| Sunrise, sunset, noon | A | The same programs, 4,520 events | 63.7 s near polar day; each event states its own limit, and none exceeded it |
| Climate summary, degree days | C | Hand-calculated series | None |
| Climate quality, months | C | Hand-calculated series, leap years | None |
| Wind summary | C | Counts by hand; generated series turned by 45° | None |
| Massing | C, B | Hand calculation; Monte Carlo for the uncertainty | Uncertainty within 2 % of 40,000 samples |
| Site coverage and floor area ratio | C, B | The same, with 3,000 moved boundaries | Uncertainty within 6 % |
| Setback area | B | Formulas for a rectangle, triangle, L-shape, and hole; 72,000 random placements | Below 0.1 % for the shapes; within sampling error for the placements |
| Sun on a facade | B | Separate three-dimensional ray calculation | See `test_solar_reference.py` |
| pvlib comparison | D for the results | Only the adapter is tested | Marked *experimental* |

All comparisons of area, solar position, and events were **run again** for this report. The numbers equal the recorded ones; only the running times differ.

## Per method

Equations, assumptions, inputs, units, coordinate systems, and limits are in [ANALYSIS_METHODS](../ANALYSIS_METHODS.md). Details of the comparisons are in [SCIENTIFIC_VALIDATION](../SCIENTIFIC_VALIDATION.md). The points below are what a reviewer should question first.

| Method | Singular or difficult cases | How they are handled |
| --- | --- | --- |
| Area, perimeter | 180° meridian, poles, invalid rings | Refused |
| Orientation | Nearly square site | Bearing is unknown, with a flag |
| Solar position | Zenith, nadir, poles | Azimuth is unknown |
| Sunrise, sunset | Sun follows the horizon | No time limit is stated, flag `grazing_sun` |
| Wind | Calm air; 0° and 360° | Calm has no direction; both are north |
| Months | Missing samples; samples stamped at the end of an hour | Month left out; midnight sample belongs to the day before |
| Setback | Inner corners, holes, site split in parts, block that just fits | Arcs with 256 chords per circle; contact is allowed within 1 mm |

## Uncertainty

Five sources are kept apart: input, measurement, model, numerical, and scenario. Every method states what it does about each one, in the API, the interface, and the report. Where no number is known, the statement is *not quantified*. None was invented.

Uncertainty is carried through for massing, area, perimeter, coverage, floor area ratio, and climate means and totals. The other results say why it is not.

## Tests

`tests/scientific/` has formula, boundary, random, property-based, coordinate-system, invalid-input, and tolerance tests. `tests/reference/` has the older reference values. Generated input is the same on every run.

One tolerance needs an explanation: the same corners in UTM, degrees, and Web Mercator may differ by 0.1 % in area, because an edge is straight in only one of the systems. This is a property of the definition, not an error.

## Pending expert review

| Topic | Who | What to check | How |
| --- | --- | --- | --- |
| Area and perimeter | Licensed surveyor | Difference from an official plan of at least five surveyed parcels | Import each boundary with its CRS, compare areas, and record the difference and its cause |
| Solar times | Building physicist or astronomer | That −0.833°, no refraction in the altitude, and the 0.02° statement suit early design | Repeat `validation/verify_solar.py`; compare ten places with an official almanac |
| Climate methods | Climatologist | Completeness rule, end stamps, calm limit, and the use of station data for a site | Compare one station year with the summary of its weather service |
| Massing and setback | Architect or planner | That the names and definitions match local practice | Three real designs with known areas |
| Persian terms | Persian-speaking building professional | Terms in the interface and report | Read one complete report |

**Status of all five: pending.** Until then, results are for early screening only.

## Not possible now

Irradiation, PV yield, energy demand, daylight, embodied carbon, flood risk, terrain slope, ground conditions, and zoning stay blocked. Each one lacks authoritative data, a suitable model, or both. `GET /api/v1/unsupported-analyses` gives the reason for each.
