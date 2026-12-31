from datetime import UTC, datetime
from typing import Any

import pytest

from wanger_greensite.domain.entities import (
    ClimateSeries,
    ClimateVariable,
    Evidence,
    EvidenceType,
    FileMetadata,
    Observation,
    ObservedProperty,
    Project,
    SampleStatistic,
    Scenario,
    ScenarioParameter,
    ScenarioParameterName,
    Site,
)
from wanger_greensite.domain.errors import InvalidValueError, UnitError
from wanger_greensite.domain.quality import Classification
from wanger_greensite.domain.quantities import Quantity, Unit, Unknown, UnknownReason

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def observation(**changes: Any) -> Observation:
    fields: dict[str, Any] = {
        "id": "o",
        "site_id": "s",
        "created_at": NOW,
        "observed_property": ObservedProperty.ELEVATION,
        "value": Quantity(10, Unit.METRE),
        "classification": Classification.ESTIMATED,
        "evidence_ids": (),
    }
    return Observation(**{**fields, **changes})


def series(**changes: Any) -> ClimateSeries:
    fields: dict[str, Any] = {
        "id": "c",
        "site_id": "s",
        "created_at": NOW,
        "name": "Synthetic",
        "variable": ClimateVariable.AIR_TEMPERATURE,
        "statistic": SampleStatistic.MEAN,
        "unit": Unit.CELSIUS,
        "start": NOW,
        "interval_minutes": 60,
        "values": (1.0, None, 3.0),
        "classification": Classification.ESTIMATED,
        "synthetic": True,
        "evidence_ids": ("e",),
        "measurement_location": "Synthetic",
    }
    return ClimateSeries(**{**fields, **changes})


def test_unknown_project_fields_stay_unknown() -> None:
    project = Project("p", "Name", NOW, NOW)
    assert project.country is None and project.intended_use is None


@pytest.mark.parametrize(
    "changes", [{"name": " "}, {"country": "Germany"}, {"language": "Deutsch!"}]
)
def test_invalid_project_is_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(InvalidValueError):
        Project(**{"id": "p", "name": "N", "created_at": NOW, "updated_at": NOW, **changes})


def test_unknown_time_zone_name_is_rejected() -> None:
    with pytest.raises(InvalidValueError):
        Site("s", "p", "Name", NOW, NOW, time_zone="Mars/Olympus")


@pytest.mark.parametrize("classification", [Classification.MEASURED, Classification.OBSERVED])
def test_measured_value_needs_evidence_method_and_time(classification: Classification) -> None:
    complete = {"evidence_ids": ("e",), "method": "Level survey", "observed_at": NOW}
    observation(classification=classification, **complete)
    for missing in complete:
        partial = {k: v for k, v in complete.items() if k != missing}
        with pytest.raises(InvalidValueError):
            observation(classification=classification, **partial)


def test_assumption_cannot_be_an_observation() -> None:
    with pytest.raises(InvalidValueError, match="assumed"):
        observation(classification=Classification.ASSUMED)


def test_missing_observation_value_must_be_explicit() -> None:
    with pytest.raises(InvalidValueError):
        observation(value=None)
    unknown = Unknown(UnknownReason.NOT_AVAILABLE, "No survey")
    assert observation(value=unknown).value is unknown


def test_observation_checks_apply_to_unclassified_values() -> None:
    with pytest.raises(UnitError):
        observation(classification=Classification.UNKNOWN, value=Quantity(1, Unit.METRE_PER_SECOND))


@pytest.mark.parametrize(
    ("prop", "value"),
    [
        (ObservedProperty.RELATIVE_HUMIDITY, Quantity(101, Unit.PERCENT)),
        (ObservedProperty.AIR_TEMPERATURE, Quantity(-300, Unit.CELSIUS)),
        (ObservedProperty.WIND_SPEED, Quantity(-1, Unit.METRE_PER_SECOND)),
        (ObservedProperty.DESCRIPTIVE, Quantity(1, Unit.METRE)),
    ],
)
def test_impossible_observations_are_rejected(prop: ObservedProperty, value: Quantity) -> None:
    with pytest.raises(InvalidValueError):
        observation(observed_property=prop, value=value)


def test_naive_times_are_rejected() -> None:
    with pytest.raises(InvalidValueError):
        observation(observed_at=datetime(2026, 1, 1))
    with pytest.raises(InvalidValueError):
        series(start=datetime(2026, 1, 1))


def test_evidence_period_and_checksum() -> None:
    with pytest.raises(InvalidValueError):
        Evidence(
            "e",
            "p",
            "Source",
            EvidenceType.DATASET,
            True,
            NOW,
            observed_from=NOW,
            observed_to=datetime(2025, 1, 1, tzinfo=UTC),
        )
    with pytest.raises(InvalidValueError):
        FileMetadata("a.csv", sha256="ABC")


def test_series_keeps_missing_samples_missing() -> None:
    s = series()
    assert s.present_values == (1.0, 3.0)
    assert s.completeness == pytest.approx(2 / 3)


@pytest.mark.parametrize(
    "changes",
    [
        {"values": ()},
        {"values": (float("nan"),)},
        {"evidence_ids": ()},
        {"interval_minutes": 0},
        {"statistic": SampleStatistic.TOTAL},
        {"variable": ClimateVariable.PRECIPITATION, "unit": Unit.MILLIMETRE},
        {"variable": ClimateVariable.RELATIVE_HUMIDITY, "unit": Unit.PERCENT, "values": (120.0,)},
        {
            "variable": ClimateVariable.WIND_SPEED,
            "unit": Unit.METRE_PER_SECOND,
            "values": (-999.0,),
        },
    ],
)
def test_invalid_series_is_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(InvalidValueError):
        series(**changes)


def test_series_unit_must_match_variable() -> None:
    with pytest.raises(UnitError):
        series(unit=Unit.METRE)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        (ScenarioParameterName.FLOOR_COUNT, Quantity(2.5, Unit.COUNT)),
        (ScenarioParameterName.BUILDING_LENGTH, Quantity(0, Unit.METRE)),
        (ScenarioParameterName.MAIN_FACADE_AZIMUTH, Quantity(360, Unit.DEGREE)),
        (ScenarioParameterName.OVERHANG_DEPTH, Quantity(-1, Unit.METRE)),
    ],
)
def test_invalid_scenario_parameter(name: ScenarioParameterName, value: Quantity) -> None:
    with pytest.raises(InvalidValueError):
        ScenarioParameter(name, value, "Reason")


def test_scenario_rejects_duplicate_parameters() -> None:
    length = ScenarioParameter(
        ScenarioParameterName.BUILDING_LENGTH, Quantity(10, Unit.METRE), "Reason"
    )
    with pytest.raises(InvalidValueError):
        Scenario("c", "s", "Name", NOW, (length, length))
