# Analysis Methods

**Status:** eight methods are implemented. They have automated tests but **no independent expert review**. A passing test is not professional validation.

All methods are deterministic. No language model takes part in any calculation.

## Results and states

A run has one execution per method, with one of these states:

| State | Meaning |
| --- | --- |
| `success` | All outputs were produced. Some may be explicitly "not applicable". |
| `partial` | Some outputs are unknown because the input has gaps. |
| `blocked` | An input is missing, or the analysis is not supported. The reason is given. |
| `failed` | The method could not finish. The reason is given. |

A run with mixed states is `partial`, or `failed` if nothing succeeded.

## site-geometry 1.0

- **Method:** geodesic area and perimeter from PROJ, on the ellipsoid of the boundary's own datum. Compactness is the Polsby-Popper ratio, 4πA/P². The centroid uses a local equal-area projection.
- **Input:** a boundary with a known CRS.
- **Output:** area (m²), perimeter including holes (m), extent and centroid (degrees), compactness (ratio).
- **Checked against:** closed-form ellipsoid area and arc formulas at five latitudes (relative tolerance 1e-5 for area and 1e-6 for perimeter), and the known UTM scale factor (1e-7).
- **Limits:** horizontal area only; not a legal area; input accuracy is not propagated.

## boundary-orientation 1.0

- **Method:** bearing of the long side of the minimum rotated rectangle, and exterior length facing each 90° compass sector, relative to true north.
- **Input:** a boundary with a known CRS.
- **Output:** bearing (degrees, 0 to 180) and four lengths (m). The bearing is unknown if the sides differ by less than 5 %.
- **Checked against:** rectangles constructed at five known bearings (0.01°).
- **Limits:** describes the boundary, not a building's exposure.

## solar-position 1.0

- **Method:** low-accuracy equations from Meeus, *Astronomical Algorithms*, as used by the NOAA solar calculator.
- **Input:** boundary centroid or stated location, and an instant with a UTC offset, from 1901 to 2099.
- **Output:** altitude without refraction, and azimuth from true north (degrees).
- **Checked against:** pvlib 0.16.2's implementation of the NREL Solar Position Algorithm (SPA), at 6,000 random places and times between latitudes 85° south and north, and astropy 8.0.3 at 1,500. The largest differences were 0.016° in altitude and in azimuth, scaled by the cosine of altitude. Ten positions are kept as tests, including the published SPA example.
- **Limits:** geometry only. It does not give irradiance, energy, or shading.

## solar-day 1.1

- **Method:** times when the sun's centre is 90.833° from the zenith. This allows for standard refraction and the solar radius.
- **Input:** location, date, and site time zone.
- **Output:** sunrise, solar noon, and sunset (local time), day length (hours), and noon altitude (degrees). Sunrise and sunset are unknown when the sun does not cross the horizon.
- **Checked against:** times when SPA altitude is −0.833°. The largest difference was 5 seconds up to latitude 60° (800 events), 11 seconds from 60° to 66° (400), and 82 seconds from 66° to 89° (466). Five days are kept as tests.
- **Limits:** real refraction and terrain can shift observed times by minutes. Beyond latitude 66°, three events next to a period of polar day or night were missed.

## climate-summary 1.0

- **Method:** mean, minimum, maximum, and completeness of each series; precipitation total; degree days as Σ max(0, base − T) for heating and Σ max(0, T − base) for cooling.
- **Input:** supplied series only. Degree days need daily means and a base temperature that you state.
- **Checked against:** hand-calculated synthetic examples.
- **Limits:** describes the supplied period, not a climate normal. Gaps are never filled: totals and degree days become unknown.

## scenario-massing 1.0

- **Method:** arithmetic for one rectangular block with identical floors and a flat roof.
- **Input:** length, width, floor count, and floor-to-floor height.
- **Output:** footprint, gross floor area, and exposed wall and roof area (m²), height (m), volume (m³), surface-to-volume ratio (1/m).
- **Checked against:** a hand-calculated example.
- **Limits:** gross floor area is not a statutory definition.

## scenario-site-use 1.0

- **Method:** footprint and gross floor area, each divided by site area.
- **Input:** a boundary with a known CRS, and length, width, and floor count.
- **Checked against:** a hand-calculated example.
- **Limits:** not a zoning check. A coverage below 1 does not show that the block fits inside the boundary.

## facade-sun-geometry 1.0

- **Method:** incidence angle from cos(i) = cos(altitude) · cos(azimuth − facade). The shaded window height is depth · tan(altitude) / cos(azimuth − facade).
- **Input:** location, instant, facade azimuth, window height, and overhang depth.
- **Output:** incidence angle (degrees) and shaded share of the window height (ratio).
- **Checked against:** a separate three-dimensional ray calculation.
- **Limits:** one instant; the overhang is at the window head and wider than the window; surroundings are ignored.

## Comparing scenarios

Only the latest run of each scenario is compared. A note names methods that have results only in an earlier run. Each value carries its classification, and `contains_synthetic_data` marks the whole comparison.

Values are comparable only with the same method, version, unit, and shared inputs (boundary, series, and parameters). Other rows are marked `incompatible` or `missing_values`.

Scoring is optional. You state each weight and the values that score 0 and 1, and the score is linear between them. If one criterion has no usable value, the scenario gets no total. The scores are your judgement, not a sustainability rating.

## Not supported

`analysis/registry.py` lists analyses that return `blocked` with a reason: energy demand, daylight, solar irradiation, PV yield, surrounding shading, embodied carbon, flood risk, geotechnical suitability, and zoning compliance.
