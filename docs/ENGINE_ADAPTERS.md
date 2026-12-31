# External Engines

**Status:** the contract is implemented and tested. One adapter exists: a comparison of the solar position with pvlib. It is optional, off by default, and proposed in [ADR 0010](decisions/0010-external-engine-contract.md). No other engine is connected.

## The contract

An adapter implements `ExternalEngine` in `analysis/contracts.py`. The workflow in `application/analysis.py` does the rest, so every engine is treated in the same way.

| Topic | Rule |
| --- | --- |
| Identity | `software` gives the name and version of the engine. It is stored with the execution. |
| Version | The method version includes the engine version. Another engine version makes old results `stale`. |
| Absent engine | `unavailable` gives the reason. The execution is `blocked` with `engine_unavailable`. |
| Input check | Required inputs are declared. The workflow blocks the method if one is missing or invalid. |
| Output | `IndicatorOutput` with declared names and units. An undeclared name or another unit makes the execution `failed`. Values that are not finite are refused. |
| Errors | Any exception makes the execution `failed`. The user sees a general reason, and the details go to the log. Nothing is stored as a result. |
| Record | Status, start time, duration, inputs, input fingerprint, software versions, and engine are stored |
| Provenance | The workflow adds evidence, classification, synthetic marker, and quality flags. An adapter cannot remove them. |
| Uncertainty | The method states what it does about each source of uncertainty |
| Repetition | The stored inputs and versions are enough to run it again. A test compares two runs. |
| Authority | An engine has its own indicator names and runs only when it is named. GreenSite refuses to start with an engine that declares a name of its own methods. **It cannot replace a project record or a result.** |

`tests/scientific/test_external_engine.py` checks these rules with a fake engine that gives wrong units, wrong names, and errors.

Not covered yet, because no engine needs it: a time limit, separate processes, cancelling, large result files, and progress. An engine that runs for minutes, such as EnergyPlus, needs them first.

## Evaluation

Versions and licenses come from PyPI metadata or the license file of the project on 2026-12-31. "Checked here" says what this project did with the tool, not what others did. Costs are effort, as an engineering judgement. None of these tools has a license fee according to its license file.

| Tool | Purpose | Input and output | License | Platforms of the package | Checked here | Integration effort | Upkeep | Main limit for GreenSite | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pyproj 3.8.0, with PROJ | Coordinate systems, geodesic measures | Coordinates and CRS codes | MIT | Linux, macOS, Windows | Used; compared with geographiclib and formulas | Done | Low | Needs grid files for some datums | In use |
| Shapely 2.2.0 | Plane geometry | Python geometry | BSD-3-Clause; bundles GEOS (LGPL-2.1) | Linux, macOS, Windows | Used; compared with formulas | Done | Low | Works in the plane only | In use |
| pvlib 0.16.2 | Sun, irradiance, PV | Tables of numbers | BSD-3-Clause | Any | Solar position only | Low; adapter exists | Low | PV yield needs irradiance data and module data | Optional |
| NREL SAM (NREL-PySAM 8.0.0) | PV yield and finance | Dictionaries, weather files | BSD-3-Clause | Linux, macOS, Windows | No | Medium | Medium; the package is being renamed to NLR-PySAM | Same data gap as pvlib | Later |
| EnergyPlus | Hourly building energy | IDF or epJSON and EPW in; SQL and CSV out | Own BSD-like license; rules for the use of the name | Not checked | No | High | Medium: input format changes with versions | Needs constructions, systems, and schedules, which GreenSite has no model for | After a building model exists |
| OpenStudio 3.11.0 | Builds EnergyPlus models | OSM | BSD-like | Linux, macOS, Windows | No | High | High | Second model beside Wanger's own | Only if EnergyPlus is chosen |
| Ladybug Tools | Workflows around the engines | JSON models | **AGPL-3.0** | Any | No | Medium | High: frequent releases | License | Blocked: legal review |
| Radiance 6.1 | Daylight | Text scene files, command line | Own BSD-like license; name restriction | Not checked | No | High | Low | Needs three-dimensional surroundings and materials | Later |
| Daysim | Annual daylight | Radiance scenes | Own agreement with conditions | Not checked | No | High | Unknown: newest announcement found is from 2013 | No sign of current upkeep | Not recommended |
| GeoPandas 1.2.1 | Tables with geometry | Shapefile, GeoPackage | BSD-3-Clause | Any | No | Low | Medium: pandas and GDAL | GreenSite handles one boundary at a time | Not needed |
| Rasterio 1.5.2 | Elevation and other rasters | GeoTIFF | BSD-3-Clause | Linux, macOS, Windows | No | Medium | Medium: GDAL | Needs a chosen elevation dataset with its license | First step for terrain |
| IfcOpenShell 0.9.0 | IFC files | IFC | LGPL-3.0-or-later | Linux, macOS, Windows | No | High | Medium | Boundary and scenario blocks only cover a small part of IFC | Later |

**Standards.** IFC is the open exchange format for buildings, and an importer must check its units and georeferencing. GeoJSON is supported now. GeoPackage and GeoTIFF would come with Rasterio.

Commercial tools are in [INTEGRATION_CATALOG](INTEGRATION_CATALOG.md).

## Adding an engine

1. Write a decision record that covers the points of the *Integration strategy gate* in [ROADMAP](ROADMAP.md).
2. Write the adapter in `adapters/`. Import the engine inside `execute`, so that GreenSite starts without it.
3. Name the indicators so that they cannot be confused with those of GreenSite.
4. Test the adapter against published reference cases of the engine, and against wrong answers.
5. Document the method in [ANALYSIS_METHODS](ANALYSIS_METHODS.md).

An adapter that agrees with the engine shows that the adapter works. It does not validate the engine for a real site.
