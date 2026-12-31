# ADR 0006: In-House Solar Geometry

- **Status:** Proposed. Implemented in V1 for evaluation; the product owner has not accepted it.
- **Date:** 2026-12-31
- **Decision owners:** Wanger GreenSite project owner (decision pending).

## Context

Project rules forbid reimplementing an established engine without a documented reason and validation plan. V1 needs the sun's position and sunrise and sunset, but not irradiance.

## Options

1. **pvlib** (BSD-3-Clause): established and more accurate, but adds pandas and SciPy. A pvlib environment measured 269 MB.
2. **In-house Meeus/NOAA equations:** about 200 lines with no dependency.

## Proposed decision

Option 2, limited to solar geometry for 1901 to 2099. It is validated against pvlib's implementation of the NREL Solar Position Algorithm and Astropy. Results are in `docs/SCIENTIFIC_VALIDATION.md`, and reference values are part of the test suite.

This choice does not extend to irradiance, transposition, or energy yield. Those must use an established engine.

## Consequences

- GreenSite owns the maintenance and accuracy claims of this method.
- The method sits behind the same engine contract as any external engine, so pvlib can replace it.

## Revisit when

pvlib is added for another reason, or a use needs better accuracy than recorded.
