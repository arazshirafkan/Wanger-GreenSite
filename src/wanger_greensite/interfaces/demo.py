"""A complete workflow on SYNTHETIC data. No value describes a real site."""

from datetime import UTC, date, datetime

from wanger_greensite.bootstrap import Services
from wanger_greensite.domain.analysis import AnalysisParameters
from wanger_greensite.domain.entities import (
    ClimateVariable,
    EvidenceType,
    ObservedProperty,
    SampleStatistic,
    ScenarioParameter,
    ScenarioParameterName,
)
from wanger_greensite.domain.geometry import BoundaryGeometry, CoordinateReference
from wanger_greensite.domain.quality import Classification, Confidence, Impact
from wanger_greensite.domain.quantities import (
    Quantity,
    StandardUncertainty,
    UncertaintyNotStated,
    Unit,
)

# An 80 m by 50 m rectangle at round grid coordinates.
_BOUNDARY = BoundaryGeometry(
    (
        (
            (
                (500000.0, 5700000.0),
                (500080.0, 5700000.0),
                (500080.0, 5700050.0),
                (500000.0, 5700050.0),
                (500000.0, 5700000.0),
            ),
        ),
    )
)


# An invented uncertainty, to show how it is carried through.
_TOLERANCE = StandardUncertainty(Quantity(0.05, Unit.METRE))


def create_demo(services: Services) -> str:
    """Create the demo records and return the site identifier."""
    project = services.projects.create(
        {"name": "Synthetic demo project", "intended_use": "residential"}
    )
    evidence = services.projects.register_evidence(
        project.id,
        {
            "source_name": "Synthetic demo dataset",
            "evidence_type": EvidenceType.DATASET,
            "synthetic": True,
            "provider": "Wanger GreenSite demo",
        },
    )
    # Every record that uses this source is marked as synthetic.
    source = {"evidence_ids": (evidence.id,)}
    site = services.sites.register(
        project.id, {"name": "Synthetic demo site", "time_zone": "Etc/GMT-1"}
    )
    services.sites.set_boundary(
        site.id,
        _BOUNDARY,
        CoordinateReference("EPSG", "25832"),
        Classification.ASSUMED,
        (evidence.id,),
    )
    for elevation in (101.0, 104.0):
        services.sites.register_observation(
            site.id,
            {
                "observed_property": ObservedProperty.ELEVATION,
                "value": Quantity(elevation, Unit.METRE),
                "classification": Classification.ESTIMATED,
                **source,
            },
        )
    services.sites.register_climate_series(
        site.id,
        {
            "name": "Synthetic week of daily means",
            "variable": ClimateVariable.AIR_TEMPERATURE,
            "statistic": SampleStatistic.MEAN,
            "unit": Unit.CELSIUS,
            "start": datetime(2026, 1, 5, tzinfo=UTC),
            "interval_minutes": 1440,
            "values": (2.0, 4.0, None, 1.0, 0.0, -1.0, 3.0),
            "measurement_location": "Synthetic; no real station",
            "classification": Classification.MODELLED,
            **source,
        },
    )
    services.sites.register_assumption(
        site.id,
        {
            "description": "The site is level.",
            "reason": "No terrain data is available.",
            "origin": "demo author",
            "impact": Impact.HIGH,
            "confidence": Confidence.LOW,
            "synthetic": True,
        },
    )
    parameters = AnalysisParameters(
        instant=datetime(2026, 6, 21, 11, tzinfo=UTC),
        day=date(2026, 6, 21),
        heating_base=Quantity(18.0, Unit.CELSIUS),
    )
    services.analysis.run(site.id, parameters=parameters)
    for name, length, width, floors, azimuth, overhang in (
        ("Slab facing south", 40.0, 12.0, 4, 180.0, 0.5),
        ("Compact block facing south-west", 22.0, 22.0, 4, 225.0, 0.2),
    ):
        scenario = services.sites.create_scenario(
            site.id,
            {
                "name": name,
                "synthetic": True,
                "parameters": tuple(
                    ScenarioParameter(
                        parameter,
                        Quantity(value, unit),
                        "Chosen for the demo",
                        _TOLERANCE if unit is Unit.METRE else UncertaintyNotStated(),
                    )
                    for parameter, value, unit in (
                        (ScenarioParameterName.BUILDING_LENGTH, length, Unit.METRE),
                        (ScenarioParameterName.BUILDING_WIDTH, width, Unit.METRE),
                        (ScenarioParameterName.FLOOR_COUNT, float(floors), Unit.COUNT),
                        (ScenarioParameterName.FLOOR_TO_FLOOR_HEIGHT, 3.0, Unit.METRE),
                        (ScenarioParameterName.MAIN_FACADE_AZIMUTH, azimuth, Unit.DEGREE),
                        (ScenarioParameterName.WINDOW_HEIGHT, 1.5, Unit.METRE),
                        (ScenarioParameterName.OVERHANG_DEPTH, overhang, Unit.METRE),
                        (ScenarioParameterName.SETBACK, 5.0, Unit.METRE),
                    )
                ),
            },
        )
        services.analysis.run(site.id, scenario_id=scenario.id, parameters=parameters)
    return site.id
