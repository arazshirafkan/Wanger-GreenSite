# Roadmap for 1.1 and Later

**Status:** proposal by the implementer. The owner decides. Nothing here is a promise.

## In 1.1.0-rc1

| Area | Added | Evidence |
| --- | --- | --- |
| Data | Original climate files, import records, findings | `test_climate_import.py` |
| Climate | Series quality, months, wind directions | `test_climate_methods.py` |
| Feasibility | Area inside a stated setback, and where the block fits | `test_setback.py` |
| Decision support | Range of each score from the stated uncertainties | `test_score_ranges.py` |
| Engines | One contract, and an optional comparison with pvlib | `test_external_engine.py` |
| Uncertainty | Five separate sources for every method | `test_documentation.py` |
| Interface | Status of each method, and the list of what is not supported | Browser tests |

## Not possible yet

| Candidate | What is missing | Exact next step | What can go on meanwhile |
| --- | --- | --- | --- |
| Terrain and slope | An elevation dataset with license, resolution, and height reference | The owner chooses a country and a dataset; then an ADR for Rasterio | Site work without slope |
| PV yield | Irradiance with known quality, module data, validation plan | Choose a data source and its terms; then an ADR for pvlib's PV models | Solar geometry |
| Irradiation on surfaces | The same irradiance data, and shading surroundings | As above | The weather file import already reads the three components |
| Energy demand | A model of constructions, systems, and schedules | A product decision on the smallest useful building model | Massing |
| Daylight | Surroundings and materials in three dimensions | After the building model | Sun on a facade |
| Embodied carbon | Licensed emission factors, quantities of material | Clear the terms of one database | Massing gives areas and volumes |
| Flood, ground | Authoritative local data and professional interpretation | An agreement with an authority or expert | Record them as observations with a source |
| Zoning | Local rules and legal review | One jurisdiction, chosen by the owner | The stated setback |

## Suggested order

1. Expert review of the existing methods ([protocol](../audits/SCIENTIFIC_VALIDATION_REPORT.md)).
2. Terrain from one chosen elevation dataset.
3. Irradiance data, then PV yield with pvlib.

A new method enters only with a reference test, stated limits, and an uncertainty statement.
