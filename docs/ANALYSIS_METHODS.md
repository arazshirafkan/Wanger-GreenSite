# Analysis Methods

**Status:** eight methods are implemented. They have automated tests but **no independent expert review**. A passing test is not professional validation.

All methods are deterministic. No language model takes part in any calculation.

## Results and states

A run has one execution per method. Each execution has its own identity, inputs, input fingerprint, method version, and software versions.

| State | Meaning |
| --- | --- |
| `running` | Started. If it stays so, the program stopped before it finished. |
| `succeeded` | All outputs were produced. Some may be explicitly "not applicable". |
| `partial` | Some outputs are unknown because the input has gaps. |
| `blocked` | An input is missing or invalid, or the analysis is not supported. The reason is given. |
| `failed` | The method could not finish. The reason is given. |

A run with mixed states is `partial`, or `failed` if nothing succeeded. There is no *pending* state, because runs are not queued.

Validity is separate and is judged again on every read:

| Validity | Meaning |
| --- | --- |
| `current` | The inputs and the method are unchanged |
| `stale` | The boundary, location, time zone, set of climate series, source evidence, or method version has changed since |
| `superseded` | A newer execution answers the same question with the same parameters |
| `no_results` | The execution produced nothing |

Reports, findings, and comparisons use current results only. The history keeps the others. Scenarios cannot be edited, so their results do not become stale through them.

## Uncertainty

- **Standard and expanded** uncertainties are combined to first order, as in JCGM 100:2008, 5.1.2, if the inputs are independent. Above 20 % of an input, this approximation is not used.
- **Intervals** give the worst case.
- **Not propagated** always has a reason, for example that an input has no stated uncertainty. It does not mean exact.
- **Method error bound** is the largest expected deviation of the solar method. It leaves out the uncertainty of the inputs.

`GET /api/v1/analysis-methods` states every method's inputs, conditions, errors, units, and limits.

## site-geometry 1.1

- **Method:** geodesic area and perimeter from PROJ, on the ellipsoid of the boundary's own datum. Compactness is the Polsby-Popper ratio, 4πA/P². The centroid uses a local equal-area projection.
- **Input:** a boundary with a known CRS.
- **Output:** area (m²), perimeter including holes (m), extent and centroid (degrees), compactness (ratio).
- **Checked against:** closed-form ellipsoid area and arc formulas at five latitudes (relative tolerance 1e-5 for area and 1e-6 for perimeter), and the known UTM scale factor (1e-7).
- **Uncertainty:** if the boundary states the standard uncertainty of its coordinates, area and perimeter carry it, to first order and with independent errors between vertices. Checked against Monte Carlo sampling. It is not used if it is too large for the shape.
- **Limits:** horizontal area only; not a legal area. An error common to all vertices is not covered: a shift does not change the area, but a wrong scale does.

## boundary-orientation 1.0

- **Method:** bearing of the long side of the minimum rotated rectangle, and exterior length facing each 90° compass sector, relative to true north.
- **Input:** a boundary with a known CRS.
- **Output:** bearing (degrees, 0 to 180) and four lengths (m). The bearing is unknown if the sides differ by less than 5 %.
- **Checked against:** rectangles constructed at five known bearings (0.01°).
- **Limits:** describes the boundary, not a building's exposure.

## solar-position 1.1

- **Method:** low-accuracy equations from Meeus, *Astronomical Algorithms*, as used by the NOAA solar calculator.
- **Input:** boundary centroid or stated location, and an instant with a UTC offset, from 1901 to 2099.
- **Output:** altitude without refraction, and azimuth from true north (degrees).
- **Checked against:** pvlib and Astropy at 46,000 random places and times. The largest altitude difference was 0.0174°. See [SCIENTIFIC_VALIDATION](SCIENTIFIC_VALIDATION.md). Ten positions are kept as tests, including the published SPA example.
- **Limits:** geometry only. It does not give irradiance, energy, or shading.

## solar-day 2.0

- **Method:** times when the sun's centre is 90.833° from the zenith. This allows for standard refraction and the solar radius. Each time is found by bisection between the highest and lowest sun.
- **Input:** location, date, and site time zone.
- **Output:** sunrise, solar noon, and sunset (local time), day length (elapsed hours), and noon altitude (degrees). Each time has its own error bound. Sunrise and sunset are unknown when the sun does not cross the horizon.
- **Checked against:** pvlib and Astropy, including polar day and night and clock changes. Up to latitude 60°, the largest sunrise or sunset difference was 5 seconds.
- **Limits:** real refraction and terrain can shift observed times by minutes. Close to polar day and night the error grows, and a result without a bound is flagged. Latitudes beyond 89.5° are not supported.

## climate-summary 2.1

- **Method:** mean, minimum, maximum, and completeness of each series; precipitation total; degree days as Σ max(0, base − T) for heating and Σ max(0, T − base) for cooling.
- **Input:** supplied series only. Degree days need daily means and a base temperature that you state.
- **Checked against:** hand-calculated synthetic examples.
- **Limits:** describes the supplied period, not a climate normal. Gaps are never filled: the execution is `partial`, and totals and degree days become unknown. A series from a point more than 10 km away is flagged. This distance is a convention of this project, not a scientific limit. Samples outside the fixed limits of the WMO guidelines for automatic weather stations are flagged. Wind directions get no mean or extremes.

## scenario-massing 1.1

- **Method:** arithmetic for one rectangular block with identical floors and a flat roof.
- **Input:** length, width, floor count, and floor-to-floor height.
- **Output:** footprint, gross floor area, and exposed wall and roof area (m²), height (m), volume (m³), surface-to-volume ratio (1/m).
- **Checked against:** a hand-calculated example.
- **Uncertainty:** carried through if it is stated for the parameters; checked against Monte Carlo sampling.
- **Limits:** gross floor area is not a statutory definition.

## scenario-site-use 1.2

- **Method:** footprint and gross floor area, each divided by site area.
- **Input:** a boundary with a known CRS, and length, width, and floor count.
- **Checked against:** a hand-calculated example.
- **Uncertainty:** carried through if the block and the boundary both state it.
- **Limits:** not a zoning check. A coverage below 1 does not show that the block fits inside the boundary.

## facade-sun-geometry 1.1

- **Method:** incidence angle from cos(i) = cos(altitude) · cos(azimuth − facade). The shaded window height is depth · tan(altitude) / cos(azimuth − facade).
- **Input:** location, instant, facade azimuth, window height, and overhang depth.
- **Output:** incidence angle (degrees) and shaded share of the window height (ratio).
- **Checked against:** a separate three-dimensional ray calculation.
- **Limits:** one instant; the overhang is at the window head and wider than the window; surroundings are ignored.

## Sun path diagram

The diagram in the web interface uses the equations of `solar-position` every ten minutes on 21 March, 21 June, and 21 December. It is a picture, not a stored result: it has no execution record and does not enter comparisons or findings.

## Comparing scenarios

The comparison uses the current result of each scenario for each indicator, also if they come from different runs. The first scenario is the baseline.

| Row state | Meaning |
| --- | --- |
| `comparable` | Same method, version, unit, and shared inputs (boundary, series, and parameters) |
| `incompatible` | One of these differs. No difference is calculated. |
| `stale` | Only outdated results exist. Run the analysis again. |
| `missing_values` | A scenario has no value |

Each value has its classification and uncertainty, and `contains_synthetic_data` marks the whole comparison.

Scoring is optional. You state each weight and the values that score 0 and 1, and the score is linear between them. Values outside the range are limited, with a note. If one criterion has no usable value, the scenario gets no total. Each weight is also halved and doubled to show whether the order changes. The scores are your judgement, not a sustainability rating.

## Not supported

`analysis/registry.py` lists analyses that return `blocked` with a reason: energy demand, daylight, solar irradiation, PV yield, surrounding shading, embodied carbon, flood risk, geotechnical suitability, and zoning compliance.
