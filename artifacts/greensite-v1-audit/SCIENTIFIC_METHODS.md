# Scientific Methods Review

Formulas, inputs, and units are in `docs/ANALYSIS_METHODS.md`. This file records what the audit checked. A match with another program shows numerical agreement, not fitness for a professional decision.

## Geospatial

| Topic | Finding |
| --- | --- |
| Coordinate order | Always x, y. A swap is an error when out of range, and a flag when the stated location shows it. **A swap that stays in range, without a stated location, is not detected.** |
| CRS | Never guessed. Without one, measurements are blocked. |
| Transformations | The best operation is required; otherwise the export fails. The achieved accuracy is not reported. |
| Area and perimeter | Geodesic on the boundary's own ellipsoid. Agrees with geographiclib to 5e-8 and 3e-11 for polygons of 20 m to 10 km radius between latitudes 88° south and north. Both use Karney's algorithms, so this checks the implementation, not the theory. |
| Invalid polygons | Rejected, never repaired. |
| 180° meridian and poles | Rejected with an explanation. |
| Precision | Extremely thin polygons work. Very small and very large sites are flagged. |

A geodesic edge differs from a straight edge in a projection. This matters only for large sites, which are flagged above 100 km².

## Solar geometry

- **Position:** within 0.016° of two separate implementations, for 1901 to 2099.
- **Sunrise and sunset:** good to seconds in the mathematical sense up to latitude 66°. Real refraction and terrain cause differences of minutes.
- **Polar regions:** no sunrise is reported in polar day and night. Beyond latitude 66°, an event next to such a period can be missed.
- **Dates:** the solar day is the one whose noon falls on the local date. Sunset can fall on the next date.
- **Clock changes:** times were correct, but day length was not (H6, fixed).
- **Not included:** radiation, energy yield, and building performance.

## Climate summaries

- Series have a fixed interval, so irregular or duplicate times cannot be stored. **The user must prepare the data, and GreenSite cannot check that work.**
- Missing samples are explicit. Totals and degree days become unknown with any gap. Means are still calculated and flagged.
- Days begin at the supplied start time. With daylight saving, a fixed 24-hour step is not a local calendar day.
- Degree days need daily means and a stated base. Hourly data is not aggregated, and there is no monthly summary.
- **Correct arithmetic does not show that a station represents the site.** The distance to the station is not calculated.

## Facade and shading

- The facade direction is the outward normal, clockwise from true north. A separate three-dimensional ray calculation agrees.
- The result covers one instant, one flat vertical facade, and a wide overhang at the window head.
- **It is a geometric indicator.** It must not be read as annual performance or comfort.

## Uncertainty

No uncertainty is propagated, and none is implied. The report says so.

| Calculation | Could it be propagated? |
| --- | --- |
| Massing, coverage, and floor area ratio | Yes, with standard formulas for products and quotients. Parameters would first need an uncertainty field. |
| Solar position | Yes. The method error is known, and the effect of location error is small. |
| Shaded window height | Yes, numerically. It is very sensitive near grazing sun. |
| Area and perimeter | Needs research. The errors of neighbouring points are related, and surveys rarely state how. |
| Climate mean and degree days | Needs research. Sensor errors are related over time, and representativeness usually dominates. |

## Verdict by method

| Method | Agreement checked | Suitable for |
| --- | --- | --- |
| `site-geometry`, `boundary-orientation` | Yes | Early screening |
| `solar-position` | Yes, two sources | Early screening |
| `solar-day` | Yes, to latitude 66° | Early screening; not near the poles |
| `climate-summary` | By hand only | Describing supplied data |
| `scenario-massing`, `scenario-site-use` | By hand only | Rough comparison |
| `facade-sun-geometry` | Yes | Single instants only |
