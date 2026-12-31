# Release Notes: 1.1.0-rc1

**Release candidate for review. Not a stable release, and not for production.** The package version is `1.1.0rc1`. It is not published anywhere. It continues [1.0.0-rc1](RELEASE_NOTES_1.0.0-rc1.md), which was never published either.

## New

- **Climate files:** the original file is kept with its checksum. Each import has a record with findings, such as missing, implausible, or constant values. Repetitions are refused unless you allow them. Wind direction, dew point, and two more kinds of irradiance can be read.
- **Methods:** quality of climate series, months, wind directions, and the area inside a setback that you state.
- **Uncertainty:** every method states what it does about input, measurement, model, numerical, and scenario uncertainty. Scores have a range if all values state their uncertainty.
- **External engines:** one contract, and an optional comparison of the solar position with pvlib.
- **Interface:** the evidence behind each method, the sources of uncertainty, and what is not supported and why, in English and Persian.

## Changed

- ***Synthetic* is a separate marker** and no longer a classification. A synthetic record still says whether it stands for a measurement, an estimate, or something else.
- Results of a boundary become stale when pyproj, PROJ, the EPSG dataset, Shapely, or GEOS changes.

## Fixed

Times at the limits of the calendar, absurd samples, damaged project imports, impossible observations, and the comparison of wind directions. The [repository audit](../audits/REPOSITORY_AUDIT.md) describes each one.

## Compatibility

- **Database:** upgraded on the first `init` or `serve`. Copy the file first. An old synthetic record becomes *unknown* with the synthetic marker, because its real class was never stored. Run the analyses again.
- **Exports and reports:** schema version 3.0. Exports of 1.0.0-rc1 can be imported.
- **API, breaking:** `synthetic` is not accepted as a classification; use the field `synthetic`. The import of a climate file returns `record` and `series`. A damaged export gives 422 instead of 500.
- **Python:** 3.12, 3.13, 3.14. [TESTING](../TESTING.md) lists the tested systems.

## Known limitations

1. No independent expert has reviewed the methods, the security, or the Persian terms.
2. No authentication. One person, one computer.
3. No terrain, irradiation, PV yield, energy, daylight, carbon, flood, ground, or zoning analysis.
4. The setback is the user's own number and the same on every side. It is not a zoning check.
5. A weather station can differ from the site. GreenSite warns about the distance, not about the climate.
6. The class of a value is what the user states. A false claim of *measured* is not detected.
7. Boundaries across the 180° meridian or around a pole are refused.
8. Single records cannot be edited or deleted, apart from projects, sites, and assumption reviews.
9. There is no license yet.
